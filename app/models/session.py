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
    customer_email = Column(String(255), nullable=True, index=True)  # populated on booking for GDPR erasure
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
