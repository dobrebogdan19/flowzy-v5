import json
from datetime import datetime, timedelta
from typing import Optional, List, Tuple
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from app.models.session import ChatSession
from app.utils.logger import get_logger

logger = get_logger(__name__)

SESSION_TTL_HOURS = 1
MAX_MESSAGES_PER_SESSION = 20
SESSION_RETENTION_DAYS = 30  # D13/D47

DEFAULT_BOOKING_STATE = {
    "phase": "idle",
    "service": None,
    "name": None,
    "email": None,
    "day": None,
    "day_name": None,
    "day_slots": [],
    "time": None,
    "proposed_time": None,
    "awaiting_field": None,
    "awaiting_booking_confirm": False,
    "name_reject_count": 0,
    "pending_disambiguation": None,
}


_VALID_BOOKING_PHASES = {"idle", "collecting", "scheduling", "done"}


def get_booking_state(history: list) -> dict:
    """Extract booking state from session history (last system_state entry)."""
    for msg in reversed(history):
        if msg.get("role") == "system_state":
            try:
                state = json.loads(msg.get("content"))
            except (TypeError, json.JSONDecodeError):
                return dict(DEFAULT_BOOKING_STATE)
            if not isinstance(state, dict) or state.get("phase") not in _VALID_BOOKING_PHASES:
                return dict(DEFAULT_BOOKING_STATE)

            merged = dict(DEFAULT_BOOKING_STATE)
            merged.update(state)

            # Migrate the old day-dict format (BOOKING_MEMORY_FIX.md v1) to the
            # current flat date-string + separate day_name shape.
            day = merged.get("day")
            if isinstance(day, dict):
                merged["day"] = day.get("date")
                merged["day_name"] = (
                    f"{day.get('day_name', '').upper()} {day.get('day')} {day.get('month', '')}".strip()
                )

            return merged
    return dict(DEFAULT_BOOKING_STATE)


class SessionService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_or_create(self, client_id: str, session_id: Optional[str]) -> Tuple[str, list]:
        if session_id:
            result = await self.db.execute(
                select(ChatSession).where(
                    ChatSession.session_id == session_id,
                    ChatSession.client_id == client_id,
                    ChatSession.expires_at > datetime.utcnow()
                )
            )
            session = result.scalar_one_or_none()
            if session:
                return session.session_id, session.messages or []

        new_session = ChatSession(
            session_id=ChatSession.generate_id(),
            client_id=client_id,
            messages=[],
            expires_at=ChatSession.default_expiry()
        )
        self.db.add(new_session)
        await self.db.flush()
        return new_session.session_id, []

    async def peek_active_session(self, client_id: str, session_id: str) -> Optional[list]:
        """T5 (D45): read-only lookup of an existing, non-expired session's
        messages. Unlike get_or_create(), never creates a session row —
        used where a caller needs to know a session's state (e.g. booking
        phase) before deciding whether to touch the session at all."""
        result = await self.db.execute(
            select(ChatSession).where(
                ChatSession.session_id == session_id,
                ChatSession.client_id == client_id,
                ChatSession.expires_at > datetime.utcnow()
            )
        )
        session = result.scalar_one_or_none()
        return session.messages if session else None

    async def save_messages(self, session_id: str, user_msg: str, ai_msg: str,
                            booking_state: Optional[dict] = None):
        result = await self.db.execute(
            select(ChatSession).where(ChatSession.session_id == session_id)
        )
        session = result.scalar_one_or_none()
        if not session:
            return

        messages = session.messages or []
        # Remove previous system_state entries to keep only latest
        messages = [m for m in messages if m.get("role") != "system_state"]
        messages.append({"role": "user", "content": user_msg})
        messages.append({"role": "assistant", "content": ai_msg})
        if booking_state is not None:
            messages.append({"role": "system_state", "content": json.dumps(booking_state)})
        session.messages = messages[-MAX_MESSAGES_PER_SESSION:]
        flag_modified(session, "messages")
        session.updated_at = datetime.utcnow()
        session.expires_at = ChatSession.default_expiry()
        await self.db.flush()

    async def tag_session_email(self, session_id: str, email: str) -> None:
        """Store customer email tag in session for GDPR erasure support."""
        result = await self.db.execute(
            select(ChatSession).where(ChatSession.session_id == session_id)
        )
        session = result.scalar_one_or_none()
        if not session:
            return
        messages = session.messages or []
        # Remove previous email_tag entries, keep only latest
        messages = [m for m in messages if m.get("role") != "email_tag"]
        messages.append({"role": "email_tag", "content": email.lower()})
        session.messages = messages[-MAX_MESSAGES_PER_SESSION:]
        flag_modified(session, "messages")
        session.updated_at = datetime.utcnow()
        await self.db.flush()

    async def _find_customer_sessions(self, client_id: str, customer_email: str) -> List[ChatSession]:
        """T8.5 (D51): the one lookup both GDPR erasure and GDPR export are
        built on - a single source of truth so the two can never silently
        drift apart on "what counts as this customer's session data".
        Filters in Python (not SQL) because the JSON `messages` column needs
        to work identically across SQLite and PG, and because there is no
        indexed column to filter on instead - see ChatSession.customer_email
        (`app/models/session.py`), declared but never populated; using it
        here would make this an exact-match query instead of a substring
        scan, but that is a bigger change than this task (Finding filed,
        docs/BACKEND-STATE.md)."""
        result = await self.db.execute(
            select(ChatSession).where(ChatSession.client_id == client_id)
        )
        sessions = result.scalars().all()

        email_lower = customer_email.lower()
        matches = []
        for session in sessions:
            messages = session.messages or []
            parts = []
            for m in messages:
                c = m.get("content", "")
                parts.append(c if isinstance(c, str) else "")
            content = " ".join(parts).lower()
            if email_lower in content:
                matches.append(session)
        return matches

    async def get_customer_sessions(self, client_id: str, customer_email: str) -> List[ChatSession]:
        """T8.5 (D51): read-only counterpart to delete_customer_sessions(),
        for GDPR export - same lookup, so export returns exactly what
        erasure would remove, never more or less."""
        return await self._find_customer_sessions(client_id, customer_email)

    async def delete_customer_sessions(self, client_id: str, customer_email: str) -> int:
        """
        GDPR right-to-erasure: deletes sessions containing the customer email.
        """
        sessions = await self._find_customer_sessions(client_id, customer_email)

        deleted = 0
        for session in sessions:
            await self.db.delete(session)
            deleted += 1

        if deleted:
            await self.db.flush()

        return deleted

    async def cleanup_expired(self) -> int:
        """D13/D47: retention is 30 days from creation, not the 1-hour
        `expires_at` usability TTL - those are different mechanisms.
        `expires_at` still gates whether get_or_create()/peek_active_session()
        treat a session as continuable; this only deletes the row once it's
        past retention. Plain conditional DELETE - safe to run concurrently
        from multiple workers (D47): each run only removes rows already past
        the cutoff, so re-running a moment later (or at the same time, from
        another worker) never touches a row another run wouldn't also be
        entitled to delete."""
        cutoff = datetime.utcnow() - timedelta(days=SESSION_RETENTION_DAYS)
        result = await self.db.execute(
            delete(ChatSession).where(ChatSession.created_at < cutoff)
        )
        count = result.rowcount
        if count > 0:
            await self.db.commit()
            logger.info(f"🧹 Retention cleanup: deleted {count} chat sessions older than {SESSION_RETENTION_DAYS} days")
        return count
