"""
FlowzyAI v5.0 - Rate Limiting Middleware
Protects API from abuse and excessive requests
"""

from fastapi import Request, HTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from collections import defaultdict
from datetime import datetime, timedelta
import asyncio


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Rate limiting middleware - limits requests per IP per time window
    """
    
    def __init__(self, app, requests_per_minute: int = 30, requests_per_hour: int = 500):
        super().__init__(app)
        self.requests_per_minute = requests_per_minute
        self.requests_per_hour = requests_per_hour
        
        # Track requests: {ip: [(timestamp, endpoint), ...]}
        self.requests = defaultdict(list)
        self.lock = asyncio.Lock()
    
    async def dispatch(self, request: Request, call_next):
        """
        Check rate limits before processing request
        """
        # Get client IP
        client_ip = request.client.host if request.client else "unknown"
        
        # Skip rate limiting for non-API endpoints
        if not request.url.path.startswith("/api/"):
            return await call_next(request)
        
        now = datetime.utcnow()
        
        async with self.lock:
            # Clean old requests (older than 1 hour)
            cutoff_time = now - timedelta(hours=1)
            self.requests[client_ip] = [
                (timestamp, endpoint) for timestamp, endpoint in self.requests[client_ip]
                if timestamp > cutoff_time
            ]
            
            # Clean up completely inactive IPs (no requests after cleanup)
            inactive_ips = [
                ip for ip, reqs in list(self.requests.items())
                if not reqs  # Empty list after cleanup
            ]
            for ip in inactive_ips:
                del self.requests[ip]
            
            # Count requests in last minute
            minute_ago = now - timedelta(minutes=1)
            requests_this_minute = len([
                (ts, ep) for ts, ep in self.requests[client_ip]
                if ts > minute_ago
            ])
            
            # Count requests in last hour
            hour_ago = now - timedelta(hours=1)
            requests_this_hour = len([
                (ts, ep) for ts, ep in self.requests[client_ip]
                if ts > hour_ago
            ])
            
            # Check limits
            if requests_this_minute >= self.requests_per_minute:
                raise HTTPException(
                    status_code=429,
                    detail="Too many requests. Max 30 per minute."
                )
            
            if requests_this_hour >= self.requests_per_hour:
                raise HTTPException(
                    status_code=429,
                    detail="Too many requests. Max 500 per hour."
                )
            
            # Record this request
            self.requests[client_ip].append((now, request.url.path))
        
        # Process request
        response = await call_next(request)
        
        # Add rate limit headers
        response.headers["X-RateLimit-Limit"] = str(self.requests_per_minute)
        response.headers["X-RateLimit-Remaining"] = str(
            self.requests_per_minute - requests_this_minute - 1
        )
        
        return response
