"""
FlowzyAI v5.0 - Usage Service
Handles usage tracking, rate limiting, and spam detection
"""

import hashlib
from datetime import date, datetime, timedelta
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

# T5 (D45): the fraction of a client's plan limit that triggers the
# once-per-period 80% owner warning. The 100% threshold is the plan limit
# itself (client.message_limit) — no separate constant needed.
WARNING_THRESHOLD_FRACTION = 0.8


def _reset_date_for_period(period: str) -> date:
    """First day of the calendar month AFTER `period` ("YYYY-MM") —
    exactly when Usage.current_period() starts returning a new value for
    this client, so it is the correct answer to "when does the counter
    reset" without depending on the real clock (a pure function of the
    already-known period string)."""
    year, month = (int(p) for p in period.split("-"))
    return date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)


def _format_reset_date(d: date, lang: str) -> str:
    """"1 septembrie 2026" / "1 September 2026" — reuses the app's own RO
    month-name table and RO->EN mapping (app.services.ai_service) rather
    than a new one, and matches the day-month(-year) order the app's other
    EN date rendering already uses (_day_phrase_from_entry's "Monday 30
    March", not the US "March 30" order) — this app's one EN client
    (demo_professional_en) is UK-configured ("+44..."), so day-month order
    reads as the natural convention, not an import from RO word order."""
    from app.services.ai_service import _RO_MONTH_NAMES, _RO_TO_EN_MONTH

    ro_month = _RO_MONTH_NAMES[d.month]
    if lang == "en":
        return f"{d.day} {_RO_TO_EN_MONTH[ro_month]} {d.year}"
    return f"{d.day} {ro_month} {d.year}"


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
        """
        Get current period usage or create if not exists.

        D45: uses INSERT ... ON CONFLICT DO NOTHING (not a plain SELECT-then-
        INSERT) so two concurrent first-ever requests for the same
        client_id/period cannot both observe "no row" and then both try to
        insert one, which would raise IntegrityError on the loser. The
        conflict target is the (client_id, period) unique index — an
        existing row is left untouched, then re-selected.
        """
        period = Usage.current_period()
        dialect_insert = pg_insert if self.db.bind.dialect.name == "postgresql" else sqlite_insert
        stmt = dialect_insert(Usage).values(
            client_id=client_id, period=period,
            messages_count=0, appointments_count=0, emails_count=0,
        ).on_conflict_do_nothing(index_elements=["client_id", "period"])
        await self.db.execute(stmt)

        # populate_existing=True: a raw Core DML statement (the upsert
        # above) does not sync an already-loaded ORM object of the same
        # identity sitting in this session's identity map — without this,
        # a caller that already holds a stale in-memory Usage for this
        # client_id/period (e.g. from an earlier get_or_create_usage() call
        # in the same request) would get that same stale object back
        # instead of a value reflecting the row this statement just wrote.
        # Confirmed directly before adding this (D45).
        result = await self.db.execute(
            select(Usage)
            .where(Usage.client_id == client_id, Usage.period == period)
            .execution_options(populate_existing=True)
        )
        usage = result.scalar_one()
        return usage

    async def _get_client(self, client_id: str) -> Optional[Client]:
        result = await self.db.execute(
            select(Client).where(Client.client_id == client_id)
        )
        return result.scalar_one_or_none()

    async def increment_messages(self, client_id: str, count: int = 1) -> Usage:
        """
        Atomically increment the per-period message counter.

        D45: a single INSERT ... ON CONFLICT DO UPDATE SET messages_count =
        messages_count + :count (not the old get_or_create_usage() then
        `usage.messages_count += count` then flush), which closes the
        lost-update race under concurrent requests for the same
        client_id/period: the previous version could read a stale count in
        Python, then overwrite the DB's already-newer value with a plain
        assignment.

        Committed immediately (`self.db.commit()`, below), on this SAME
        session — not deferred to whatever the caller commits at the end
        of its own request — so the resulting row lock is held only for
        this one statement's duration, not for the rest of the caller's
        transaction. The previous version's row lock lived as long as the
        caller's entire request (chat.py's get_db() commits once, at the
        very end), which is what fully serialized concurrent requests for
        the same client end to end, not just raced them (Session 37
        Finding, D41's "Revisit if").

        A separate connection for just this statement (e.g. its own
        get_db_session()) was tried first and rejected: SQLite (the
        default local/test backend) blocks a second connection's write
        against ANY uncommitted write on the first — including a plain
        flush()-without-commit — which is exactly the shape several
        existing unit tests use (`UsageService(db_session)` called
        directly, no HTTP layer, nothing committed until test teardown);
        a second connection would deadlock against them (confirmed
        directly before choosing this design). Same connection, explicit
        early commit, has none of that problem — it is exactly the commit
        the caller would have issued anyway, just moved earlier.

        Committing here also commits whatever the caller already flushed
        earlier in the same request (e.g. chat.py's save_messages() call
        immediately before most increment_messages() call sites) —
        deliberate, not incidental: nothing in the booking flow depends on
        an earlier flush in the same turn being rolled back if something
        LATER in that turn fails, and decision 4 (what counts, D45) already
        treats "the message reached the bot's own logic" as final,
        independent of what happens afterward.

        The `.returning(Usage)` on the upsert itself (rather than a
        separate SELECT afterward) matters here, not just as a minor
        optimization: an extra round trip BETWEEN the upsert and the
        commit extends exactly the row-lock window this whole design
        exists to keep short. Confirmed directly (this task) with a
        genuinely-concurrent timing test: adding one extra SELECT before
        commit turned a "20 concurrent increments cost about 1 single
        increment" result back into something close to full serialization,
        because Postgres held the row lock across that extra round trip
        too. The 80%/100% owner-notification check therefore runs
        strictly AFTER this commit, as its own short follow-up
        transaction (see _maybe_flip_notification_flag) — it needs the
        row again only on the rare call that crosses a threshold, not on
        every call.
        """
        period = Usage.current_period()
        dialect_insert = pg_insert if self.db.bind.dialect.name == "postgresql" else sqlite_insert
        stmt = dialect_insert(Usage).values(
            client_id=client_id, period=period, messages_count=count,
        ).on_conflict_do_update(
            index_elements=["client_id", "period"],
            set_={
                "messages_count": Usage.messages_count + count,
                "updated_at": datetime.utcnow(),
            },
        ).returning(Usage)
        result = await self.db.execute(stmt)
        usage = result.scalar_one()
        await self.db.commit()

        to_notify = await self._maybe_flip_notification_flag(usage, client_id)

        if to_notify:
            await self._notify_owner(client_id, to_notify, usage.messages_count, usage.period)

        return usage

    async def _maybe_flip_notification_flag(self, usage: Usage, client_id: str) -> Optional[str]:
        """Returns "limit_reached", "warning_80", or None — the kind of
        owner notification that just became this request's responsibility
        to send (having won the conditional UPDATE), if any. Reads the
        plan limit from `client.message_limit` (D45: derived from the
        client's plan, not a literal here).

        Runs as its own short transaction, AFTER increment_messages()'s
        own commit — see that method's docstring for why the two are not
        combined. The common case (nowhere near a threshold) costs one
        read-only SELECT and no write at all."""
        client = await self._get_client(client_id)
        if client is None:
            return None
        limit = client.message_limit

        if usage.messages_count >= limit and not usage.limit_reached_sent:
            # Also marks warned_80_sent (crossing the limit necessarily
            # means crossing 80% too, by construction) so a LATER call for
            # this same over-limit period can never fall through to the
            # elif below and send a stale 80% warning after the 100%
            # notice already went out. Without this, a jump that skips
            # straight past 80% to >=100% in one call (only possible today
            # via increment_messages(count>1), never a real chat.py call
            # site, but not worth depending on that) would leave
            # warned_80_sent False forever, and the very next over-limit
            # call would hit the elif and fire the 80% email AFTER the
            # 100% one — confirmed directly while building this test.
            result = await self.db.execute(
                update(Usage)
                .where(Usage.id == usage.id, Usage.limit_reached_sent.is_(False))
                .values(limit_reached_sent=True, warned_80_sent=True)
            )
            await self.db.commit()
            if result.rowcount:
                usage.limit_reached_sent = True
                usage.warned_80_sent = True
                return "limit_reached"
        elif usage.messages_count >= int(limit * WARNING_THRESHOLD_FRACTION) and not usage.warned_80_sent:
            result = await self.db.execute(
                update(Usage)
                .where(Usage.id == usage.id, Usage.warned_80_sent.is_(False))
                .values(warned_80_sent=True)
            )
            await self.db.commit()
            if result.rowcount:
                usage.warned_80_sent = True
                return "warning_80"
        return None

    async def _notify_owner(self, client_id: str, kind: str, used: int, period: str) -> None:
        """Sends the 80%/100% owner alert. D45: wording approved by Dobre
        (app/messages.py OWNER_QUOTA_WARNING_80 / OWNER_QUOTA_LIMIT_REACHED)."""
        from app.messages import get_message

        client = await self._get_client(client_id)
        if not client:
            return
        owner_email = (client.contact or {}).get("email")
        if not owner_email:
            logger.warning(f"⚠️ [{client_id}] No owner contact email — cannot send quota alert")
            return

        limit = client.message_limit
        language = (client.widget_config or {}).get("language", "ro")
        lang = language if language == "en" else "ro"
        reset_date = _format_reset_date(_reset_date_for_period(period), lang)
        key = "OWNER_QUOTA_LIMIT_REACHED" if kind == "limit_reached" else "OWNER_QUOTA_WARNING_80"
        body = get_message(key, lang).format(
            business_name=client.business_name,
            used=used,
            limit=limit,
            reset_date=reset_date,
        )
        subject_key = "OWNER_QUOTA_LIMIT_REACHED_SUBJECT" if kind == "limit_reached" else "OWNER_QUOTA_WARNING_80_SUBJECT"
        subject = get_message(subject_key, lang).format(business_name=client.business_name)

        from app.services.email_service import get_email_service
        email_svc = get_email_service(client)
        await email_svc.send_owner_alert(owner_email, subject, body)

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
