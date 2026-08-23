"""
FlowzyAI v5.0 - Chat Session Model
Persistent chat sessions in PostgreSQL
"""

import uuid
from datetime import datetime, timedelta, timezone
from sqlalchemy import Column, String, Text, DateTime, Integer, Boolean, JSON
from app.database import Base


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(36), unique=True, nullable=False, index=True)
    client_id = Column(String(100), nullable=False, index=True)
    # T8.5 (D51): NOT populated anywhere in this codebase - grepped and
    # confirmed. GDPR erasure/export instead scan `messages` content for
    # the email (SessionService._find_customer_sessions()). If this column
    # were written on booking, both lookups could become an exact indexed
    # match instead of a substring scan - a bigger change than T8.5, see
    # D51's Finding.
    customer_email = Column(String(255), nullable=True, index=True)
    messages = Column(JSON, default=list)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    expires_at = Column(DateTime, nullable=False)

    @staticmethod
    def generate_id() -> str:
        return str(uuid.uuid4())

    @staticmethod
    def default_expiry() -> datetime:
        return datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=1)
