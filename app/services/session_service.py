"""
FlowzyAI v5.0 - Session Service
Persistent session management via PostgreSQL
"""

from datetime import datetime, timedelta
from typing import Optional, List, Tuple
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.session import ChatSession
from app.utils.logger import get_logger

logger = get_logger(__name__)

SESSION_TTL_HOURS = 1
MAX_MESSAGES_PER_SESSION = 20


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

    async def save_messages(self, session_id: str, user_msg: str, ai_msg: str):
        result = await self.db.execute(
            select(ChatSession).where(ChatSession.session_id == session_id)
        )
        session = result.scalar_one_or_none()
        if not session:
            return

        messages = session.messages or []
        messages.append({"role": "user", "content": user_msg})
        messages.append({"role": "assistant", "content": ai_msg})
        session.messages = messages[-MAX_MESSAGES_PER_SESSION:]
        session.updated_at = datetime.utcnow()
        session.expires_at = ChatSession.default_expiry()
        await self.db.flush()

    async def cleanup_expired(self) -> int:
        result = await self.db.execute(
            delete(ChatSession).where(ChatSession.expires_at < datetime.utcnow())
        )
        count = result.rowcount
        if count > 0:
            await self.db.commit()
            logger.info(f"🧹 Cleaned up {count} expired sessions")
        return count
