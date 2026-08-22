"""
FlowzyAI v5.0 - Usage Model
Database model for tracking client usage (messages, appointments, emails)
"""

from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Index, Boolean
from sqlalchemy.orm import relationship
from datetime import datetime, timezone

from app.database import Base


class Usage(Base):
    """
    Usage tracking model.
    Tracks messages, appointments, and emails per client per month.
    Automatically resets monthly.
    """
    __tablename__ = "usages"
    
    # Primary key
    id = Column(Integer, primary_key=True, index=True)
    
    # Foreign key to client
    client_id = Column(String(100), ForeignKey("clients.client_id", ondelete="CASCADE"), nullable=False)
    
    # Period (YYYY-MM format for monthly tracking)
    period = Column(String(7), nullable=False, index=True)  # e.g., "2025-01"
    
    # Counters
    messages_count = Column(Integer, default=0)
    appointments_count = Column(Integer, default=0)
    emails_count = Column(Integer, default=0)

    # T5 (D45): once-per-period owner notification flags. Flipped via a
    # conditional UPDATE ("... WHERE ... = false") inside the same atomic
    # increment transaction, not read-then-write, so two concurrent requests
    # crossing a threshold at once cannot both win the right to send.
    warned_80_sent = Column(Boolean, default=False, nullable=False)
    limit_reached_sent = Column(Boolean, default=False, nullable=False)

    # Metadata
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    
    # Relationship
    client = relationship("Client", back_populates="usages")
    
    # Composite index for efficient queries
    __table_args__ = (
        Index('ix_usage_client_period', 'client_id', 'period', unique=True),
    )
    
    def __repr__(self):
        return f"<Usage {self.client_id} {self.period}: {self.messages_count} msgs>"
    
    @classmethod
    def current_period(cls) -> str:
        """Get current period string (YYYY-MM)"""
        return datetime.now(timezone.utc).strftime("%Y-%m")
    
    def to_dict(self) -> dict:
        """Convert to dictionary for API responses"""
        return {
            "client_id": self.client_id,
            "period": self.period,
            "messages": self.messages_count,
            "appointments": self.appointments_count,
            "emails": self.emails_count,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None
        }


class RateLimit(Base):
    """
    Rate limiting tracking.
    Tracks requests per minute/hour for abuse prevention.
    """
    __tablename__ = "rate_limits"
    
    id = Column(Integer, primary_key=True, index=True)
    
    # Identifier (client_id or IP address)
    identifier = Column(String(100), nullable=False, index=True)
    identifier_type = Column(String(20), default="client")  # client, ip
    
    # Time window
    window_start = Column(DateTime, nullable=False)
    window_type = Column(String(10), default="minute")  # minute, hour
    
    # Counter
    request_count = Column(Integer, default=0)
    
    # Spam detection
    last_message_hash = Column(String(64), nullable=True)
    repeated_message_count = Column(Integer, default=0)
    
    __table_args__ = (
        Index('ix_ratelimit_identifier_window', 'identifier', 'window_start', 'window_type'),
    )
    
    def __repr__(self):
        return f"<RateLimit {self.identifier}: {self.request_count} in {self.window_type}>"
