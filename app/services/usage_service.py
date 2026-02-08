"""
FlowzyAI v5.0 - Usage Service
Handles usage tracking, rate limiting, and spam detection
"""

import hashlib
from datetime import datetime, timedelta
from typing import Optional, Tuple
from sqlalchemy import select, update, delete, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.models import Usage, RateLimit, Client
from app.config import get_settings
from app.utils.logger import get_logger

logger = get_logger(__name__)
settings = get_settings()


class UsageService:
    """
    Service for tracking usage and enforcing limits.
    Handles:
    - Message counting per client per month
    - Rate limiting (requests/minute, requests/hour)
    - Spam detection (repeated messages)
    """
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    # =========================================================================
    # USAGE TRACKING
    # =========================================================================
    
    async def get_usage(self, client_id: str, period: Optional[str] = None) -> Optional[Usage]:
        """Get usage for a client in a specific period"""
        if period is None:
            period = Usage.current_period()
        
        result = await self.db.execute(
            select(Usage).where(
                Usage.client_id == client_id,
                Usage.period == period
            )
        )
        return result.scalar_one_or_none()
    
    async def get_or_create_usage(self, client_id: str) -> Usage:
        """Get current period usage or create if not exists"""
        period = Usage.current_period()
        usage = await self.get_usage(client_id, period)
        
        if not usage:
            usage = Usage(
                client_id=client_id,
                period=period,
                messages_count=0,
                appointments_count=0,
                emails_count=0
            )
            self.db.add(usage)
            await self.db.flush()
            logger.info(f"📊 Created usage record for {client_id} ({period})")
        
        return usage
    
    async def increment_messages(self, client_id: str, count: int = 1) -> Usage:
        """Increment message count"""
        usage = await self.get_or_create_usage(client_id)
        usage.messages_count += count
        usage.updated_at = datetime.utcnow()
        await self.db.flush()
        return usage
    
    async def increment_appointments(self, client_id: str, count: int = 1) -> Usage:
        """Increment appointment count"""
        usage = await self.get_or_create_usage(client_id)
        usage.appointments_count += count
        usage.updated_at = datetime.utcnow()
        await self.db.flush()
        return usage
    
    async def increment_emails(self, client_id: str, count: int = 1) -> Usage:
        """Increment email count"""
        usage = await self.get_or_create_usage(client_id)
        usage.emails_count += count
        usage.updated_at = datetime.utcnow()
        await self.db.flush()
        return usage
    
    async def check_message_limit(self, client_id: str, limit: int) -> Tuple[bool, int, int]:
        """
        Check if client has reached message limit.
        
        Returns:
            Tuple of (allowed: bool, current: int, limit: int)
        """
        usage = await self.get_or_create_usage(client_id)
        allowed = usage.messages_count < limit
        return (allowed, usage.messages_count, limit)
    
    async def get_usage_stats(self, client_id: str) -> dict:
        """Get detailed usage statistics for a client"""
        usage = await self.get_or_create_usage(client_id)
        
        # Get client for limits
        result = await self.db.execute(
            select(Client).where(Client.client_id == client_id)
        )
        client = result.scalar_one_or_none()
        
        if not client:
            return {"error": "Client not found"}
        
        return {
            "client_id": client_id,
            "period": usage.period,
            "messages": {
                "used": usage.messages_count,
                "limit": client.message_limit,
                "remaining": max(0, client.message_limit - usage.messages_count),
                "percentage": round(usage.messages_count / client.message_limit * 100, 1)
            },
            "appointments": usage.appointments_count,
            "emails": usage.emails_count,
            "plan": client.plan
        }
    
    # =========================================================================
    # RATE LIMITING
    # =========================================================================
    
    async def check_rate_limit(
        self, 
        identifier: str, 
        identifier_type: str = "client",
        max_per_minute: int = None,
        max_per_hour: int = None
    ) -> Tuple[bool, str]:
        """
        Check rate limits for an identifier.
        
        Returns:
            Tuple of (allowed: bool, reason: str)
        """
        if max_per_minute is None:
            max_per_minute = settings.RATE_LIMIT_REQUESTS_PER_MINUTE
        if max_per_hour is None:
            max_per_hour = settings.RATE_LIMIT_REQUESTS_PER_HOUR
        
        now = datetime.utcnow()
        minute_start = now.replace(second=0, microsecond=0)
        hour_start = now.replace(minute=0, second=0, microsecond=0)
        
        # Check minute limit
        minute_count = await self._get_request_count(
            identifier, identifier_type, minute_start, "minute"
        )
        if minute_count >= max_per_minute:
            logger.warning(
                f"⚠️ [{identifier}] Rate limit (minute) exceeded"
            )
            return (False, f"Rate limit exceeded. Max {max_per_minute} requests per minute.")
        
        # Check hour limit
        hour_count = await self._get_request_count(
            identifier, identifier_type, hour_start, "hour"
        )
        if hour_count >= max_per_hour:
            logger.warning(
                f"⚠️ [{identifier}] Rate limit (hour) exceeded"
            )
            return (False, f"Rate limit exceeded. Max {max_per_hour} requests per hour.")
        
        # Increment counters
        await self._increment_request_count(identifier, identifier_type, minute_start, "minute")
        await self._increment_request_count(identifier, identifier_type, hour_start, "hour")
        
        return (True, "OK")
    
    async def _get_request_count(
        self, 
        identifier: str, 
        identifier_type: str,
        window_start: datetime,
        window_type: str
    ) -> int:
        """Get request count for a time window"""
        result = await self.db.execute(
            select(RateLimit.request_count).where(
                RateLimit.identifier == identifier,
                RateLimit.identifier_type == identifier_type,
                RateLimit.window_start == window_start,
                RateLimit.window_type == window_type
            )
        )
        count = result.scalar_one_or_none()
        return count or 0
    
    async def _increment_request_count(
        self,
        identifier: str,
        identifier_type: str,
        window_start: datetime,
        window_type: str
    ):
        """Increment request count, creating record if needed"""
        # Try to find existing record
        result = await self.db.execute(
            select(RateLimit).where(
                RateLimit.identifier == identifier,
                RateLimit.identifier_type == identifier_type,
                RateLimit.window_start == window_start,
                RateLimit.window_type == window_type
            )
        )
        rate_limit = result.scalar_one_or_none()
        
        if rate_limit:
            rate_limit.request_count += 1
        else:
            rate_limit = RateLimit(
                identifier=identifier,
                identifier_type=identifier_type,
                window_start=window_start,
                window_type=window_type,
                request_count=1
            )
            self.db.add(rate_limit)
        
        await self.db.flush()
    
    # =========================================================================
    # SPAM DETECTION
    # =========================================================================
    
    async def check_spam(
        self, 
        identifier: str, 
        message: str,
        threshold: int = None
    ) -> Tuple[bool, str]:
        """
        Check if message is spam (repeated identical messages).
        
        Returns:
            Tuple of (is_spam: bool, reason: str)
        """
        if threshold is None:
            threshold = settings.SPAM_DETECTION_THRESHOLD
        
        # Hash the message
        message_hash = hashlib.sha256(message.encode()).hexdigest()[:64]
        
        now = datetime.utcnow()
        window_start = now.replace(second=0, microsecond=0)
        
        # Get rate limit record
        result = await self.db.execute(
            select(RateLimit).where(
                RateLimit.identifier == identifier,
                RateLimit.window_start == window_start,
                RateLimit.window_type == "minute"
            )
        )
        rate_limit = result.scalar_one_or_none()
        
        if rate_limit:
            if rate_limit.last_message_hash == message_hash:
                rate_limit.repeated_message_count += 1
                
                if rate_limit.repeated_message_count >= threshold:
                    logger.warning(
                        f"🚫 [{identifier}] Spam detected: {rate_limit.repeated_message_count} repeated messages"
                    )
                    return (True, f"Spam detected. Please don't send the same message repeatedly.")
            else:
                rate_limit.last_message_hash = message_hash
                rate_limit.repeated_message_count = 1
            
            await self.db.flush()
        
        return (False, "OK")
    
    # =========================================================================
    # CLEANUP
    # =========================================================================
    
    async def cleanup_old_rate_limits(self, hours: int = 24):
        """Delete rate limit records older than X hours"""
        cutoff = datetime.utcnow() - timedelta(hours=hours)
        
        result = await self.db.execute(
            delete(RateLimit).where(RateLimit.window_start < cutoff)
        )
        
        if result.rowcount > 0:
            logger.info(f"🧹 Cleaned up {result.rowcount} old rate limit records")
