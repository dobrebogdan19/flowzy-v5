import hmac
import re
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

# T4.5 (D44, Gap 3). Same charset CLAUDE.md documents for client_id and
# main.py's /demo/{client_id} already enforces on its own. A value outside
# this set (a NUL byte, whitespace, quotes, "/", etc.) can never be a real
# client_id - reject it here, before it reaches any DB query. Postgres's
# UTF8 wire-protocol validation rejects a NUL byte outright
# (asyncpg.exceptions.CharacterNotInRepertoireError) if it ever reaches a
# bound query parameter; SQLite's TEXT affinity accepts it silently. This
# is the narrowest point that covers every route taking a client_id,
# because it runs before any of them touch the database, regardless of
# which service method or query each one happens to use downstream.
_CLIENT_ID_SHAPE_RE = re.compile(r'^[a-zA-Z0-9_-]+$')


def validate_client_id_shape(client_id: str) -> str:
    """FastAPI dependency: 404 on a malformed client_id, before any DB
    query runs. A shape mismatch can never resolve to a real tenant, so
    404 (not 400/422) matches what every other "no such client" path in
    this codebase already returns - it does not tell an attacker anything
    a normal typo wouldn't already reveal."""
    if not _CLIENT_ID_SHAPE_RE.match(client_id):
        raise HTTPException(status_code=404, detail="Client not found")
    return client_id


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

    # T4.5 (D44, Gap 3): reject a malformed client_id before it ever
    # reaches the query below - see validate_client_id_shape's own
    # docstring for why this must run here, not only on the routes that
    # don't go through this dependency at all.
    validate_client_id_shape(client_id)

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
