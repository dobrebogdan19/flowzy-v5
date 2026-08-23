"""
FlowzyAI v5.0 - Client Model
Database model for client configuration and metadata
"""

from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, JSON
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
import json
import secrets

from app.database import Base
from app.utils.crypto import EncryptedText, EncryptedJSON


class Client(Base):
    """
    Client model - stores all client configuration.
    Replaces config.json with database persistence.
    """
    __tablename__ = "clients"
    
    # Primary key
    id = Column(Integer, primary_key=True, index=True)
    
    # Client identifier (folder name)
    client_id = Column(String(100), unique=True, nullable=False, index=True)

    # Per-client API key for authenticating the appointment read endpoints
    # (X-Client-Key header). Never exposed via to_dict().
    api_key = Column(String(64), unique=True, nullable=False, index=True,
                      default=lambda: secrets.token_urlsafe(32))

    # Business info
    business_name = Column(String(255), nullable=False)
    business_type = Column(String(50), default="general")
    bot_name = Column(String(100), default="Asistent")

    # D42: which guardrail applies to this client's professional-advice
    # deflection (S22). A missing/None value fails safe to health-sensitive
    # (D23's medical guardrail keeps running) — see
    # app/services/ai_service.py::is_health_vertical().
    vertical = Column(String(50), nullable=True)
    
    # Plan
    plan = Column(String(20), default="starter", index=True)  # starter, professional, business
    active = Column(Boolean, default=True, index=True)
    
    # Contact info (JSON)
    contact = Column(JSON, default=dict)
    # Structure: {"phone": "...", "email": "...", "address": "..."}
    
    # Schedule for Professional+ (JSON)
    schedule = Column(JSON, nullable=True)
    # Structure: {"monday": {"start": 9, "end": 18}, ...}
    
    # Widget config (JSON)
    widget_config = Column(JSON, default=dict)
    # Structure: {"primary_color": "#10b981", "bot_avatar": "🤖", ...}
    
    # Email config for Professional+ (T8/D50: encrypted at rest - EncryptedJSON)
    email_config = Column(EncryptedJSON, nullable=True)
    # Structure: {"smtp_user": "...", "smtp_pass": "...", ...}
    
    # Email template for Professional+ (JSON)
    email_template = Column(JSON, nullable=True)
    # Structure: {"subject": "...", "body": "..."}
    
    # Knowledge base content
    knowledge_base = Column(Text, default="")
    
    # Google Calendar token (T8/D50: encrypted at rest - EncryptedText)
    google_token = Column(EncryptedText, nullable=True)
    
    # Calendar config
    calendar_config = Column(JSON, nullable=True)
    # Structure: {"calendar_id": "primary", "event_title_template": "...", "event_description_template": "..."}

    # Appointment slot duration in minutes (15, 30, 45, 60, 90, 120)
    slot_duration_minutes = Column(Integer, default=60, nullable=False)

    # Per-service duration overrides (overrides slot_duration_minutes for named services)
    service_durations = Column(JSON, nullable=True)
    # Structure: {"detartraj": 45, "consultatie": 30, "albire profesionala": 90}

    # Metadata
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    last_activity = Column(DateTime, nullable=True)
    
    # Relationships
    usages = relationship("Usage", back_populates="client", cascade="all, delete-orphan")
    appointments = relationship("Appointment", back_populates="client", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<Client {self.client_id} ({self.plan})>"
    
    @property
    def features(self) -> list:
        """Get features based on plan"""
        features_map = {
            "starter": ["chatbot"],
            "professional": ["chatbot", "calendar", "email"],
            "business": ["chatbot", "calendar", "email", "whatsapp", "api"]
        }
        return features_map.get(self.plan, ["chatbot"])
    
    @property
    def message_limit(self) -> int:
        """Get message limit based on plan"""
        limits = {"starter": 2000, "professional": 5000, "business": 10000}
        return limits.get(self.plan, 500)
    
    @property
    def token_limit(self) -> int:
        """Get token limit based on plan"""
        limits = {"starter": 500, "professional": 700, "business": 1000}
        return limits.get(self.plan, 500)
    
    def to_dict(self) -> dict:
        """Convert to dictionary for API responses"""
        return {
            "client_id": self.client_id,
            "business_name": self.business_name,
            "business_type": self.business_type,
            "bot_name": self.bot_name,
            "plan": self.plan,
            "active": self.active,
            "contact": self.contact or {},
            "schedule": self.schedule,
            "widget_config": self.widget_config or {},
            "features": self.features,
            "message_limit": self.message_limit,
            "token_limit": self.token_limit,
            "slot_duration_minutes": self.slot_duration_minutes,
            "service_durations": self.service_durations or {},
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "last_activity": self.last_activity.isoformat() if self.last_activity else None
        }
    
    @classmethod
    def from_config_dict(cls, client_id: str, config: dict, knowledge: str = "") -> "Client":
        """
        Create Client instance from config.json dictionary.
        Used for migrating from JSON to DB.
        """
        return cls(
            client_id=client_id,
            business_name=config.get("business_name", "Business"),
            business_type=config.get("business_type", "general"),
            vertical=config.get("vertical"),
            bot_name=config.get("bot_name", "Asistent"),
            plan=config.get("plan", "starter"),
            active=config.get("active", True),
            contact=config.get("contact", {}),
            schedule=config.get("schedule"),
            widget_config=config.get("widget_config", {}),
            email_config=config.get("email_config"),
            email_template=config.get("email_template"),
            calendar_config=config.get("calendar_config"),
            slot_duration_minutes=config.get("slot_duration_minutes", 60),
            service_durations=config.get("service_durations"),
            knowledge_base=knowledge
        )
