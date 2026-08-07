import hmac
import secrets
from fastapi import Depends, HTTPException
from fastapi.security import APIKeyHeader
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.models import Client

_api_key_header = APIKeyHeader(name="X-Admin-Key", auto_error=False)
_client_key_header = APIKeyHeader(name="X-Client-Key", auto_error=False)


async def verify_admin_key(api_key: str = Depends(_api_key_header)) -> bool:
    """
    Timing-safe check for X-Admin-Key header.
    Returns 503 if ADMIN_API_KEY isn't configured, 403 if the key is wrong/missing.
    """
    settings = get_settings()
    if not settings.ADMIN_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="Admin API key not configured on this server",
        )
    if not api_key or not hmac.compare_digest(api_key, settings.ADMIN_API_KEY):
        raise HTTPException(
            status_code=403,
            detail="Invalid or missing X-Admin-Key header",
        )
    return True


async def verify_client_key(
    client_id: str,
    client_key: str = Depends(_client_key_header),
    admin_key: str = Depends(_api_key_header),
    db: AsyncSession = Depends(get_db),
) -> bool:
    """
    Per-client auth for the appointment read endpoints.
    A valid X-Admin-Key overrides this check. Otherwise X-Client-Key must
    match the api_key of the Client identified by the path's client_id.
    """
    settings = get_settings()
    if admin_key and settings.ADMIN_API_KEY and hmac.compare_digest(admin_key, settings.ADMIN_API_KEY):
        return True

    if not client_key:
        raise HTTPException(
            status_code=401,
            detail="Missing X-Client-Key header",
        )

    result = await db.execute(select(Client).where(Client.client_id == client_id))
    client = result.scalar_one_or_none()
    if not client:
        raise HTTPException(
            status_code=401,
            detail="Unknown client_id",
        )

    if not secrets.compare_digest(client_key, client.api_key):
        raise HTTPException(
            status_code=403,
            detail="Invalid X-Client-Key header",
        )

    return True
