from fastapi import Request, HTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from collections import defaultdict
from datetime import datetime, timedelta
import asyncio


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, requests_per_minute: int = 30, requests_per_hour: int = 500):
        super().__init__(app)
        self.requests_per_minute = requests_per_minute
        self.requests_per_hour = requests_per_hour
        # {ip: [(timestamp, endpoint), ...]}
        self.requests = defaultdict(list)
        self.lock = asyncio.Lock()

    async def dispatch(self, request: Request, call_next):
        # Behind Railway's reverse proxy the actual IP is in X-Forwarded-For.
        # Take the leftmost entry (original client), fall back to the TCP host.
        forwarded_for = request.headers.get("x-forwarded-for", "")
        client_ip = (
            forwarded_for.split(",")[0].strip()
            or (request.client.host if request.client else "unknown")
        )

        # Skip rate limiting for non-API endpoints and test environments
        if not request.url.path.startswith("/api/"):
            return await call_next(request)

        import os
        if os.getenv("ENVIRONMENT") == "testing":
            return await call_next(request)

        now = datetime.utcnow()

        async with self.lock:
            cutoff_time = now - timedelta(hours=1)
            self.requests[client_ip] = [
                (timestamp, endpoint) for timestamp, endpoint in self.requests[client_ip]
                if timestamp > cutoff_time
            ]

            inactive_ips = [ip for ip, reqs in list(self.requests.items()) if not reqs]
            for ip in inactive_ips:
                del self.requests[ip]

            minute_ago = now - timedelta(minutes=1)
            requests_this_minute = len([
                (ts, ep) for ts, ep in self.requests[client_ip]
                if ts > minute_ago
            ])

            hour_ago = now - timedelta(hours=1)
            requests_this_hour = len([
                (ts, ep) for ts, ep in self.requests[client_ip]
                if ts > hour_ago
            ])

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

            self.requests[client_ip].append((now, request.url.path))

        response = await call_next(request)

        response.headers["X-RateLimit-Limit"] = str(self.requests_per_minute)
        response.headers["X-RateLimit-Remaining"] = str(
            self.requests_per_minute - requests_this_minute - 1
        )

        return response
