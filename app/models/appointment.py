"""
FlowzyAI v5.0 - Appointment Model
Database model for appointments/bookings
"""

from sqlalchemy import Column, Integer, String, DateTime, Date, Time, ForeignKey, Text, Enum, Index, text
from sqlalchemy.orm import relationship
from datetime import datetime, date, time, timezone
import enum

from app.database import Base


class AppointmentStatus(str, enum.Enum):
    """Appointment status enum"""
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    COMPLETED = "completed"
    NO_SHOW = "no_show"


class Appointment(Base):
    """
    Appointment model.
    Stores all booking information with status tracking.
    """
    __tablename__ = "appointments"
    
    # Primary key
    id = Column(Integer, primary_key=True, index=True)
    
    # Unique appointment ID (for customer reference)
    appointment_id = Column(String(20), unique=True, nullable=False, index=True)
    # Format: APT-XXXXXXXX
    
    # Foreign key to client
    client_id = Column(String(100), ForeignKey("clients.client_id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Customer info
    customer_name = Column(String(255), nullable=False)
    customer_email = Column(String(255), nullable=True)
    customer_phone = Column(String(50), nullable=True)
    
    # Appointment details
    service = Column(String(255), nullable=False)
    appointment_date = Column(Date, nullable=False, index=True)
    appointment_time = Column(Time, nullable=False)
    duration_minutes = Column(Integer, default=60)
    
    # Status
    status = Column(String(20), default=AppointmentStatus.CONFIRMED.value, index=True)
    
    # Google Calendar integration
    calendar_event_id = Column(String(255), nullable=True)
    # T6 (D46): set when the calendar write failed after the row was already
    # committed (revoked/expired token, timeout, generic error, or a token
    # refresh failure). NULL means either sync succeeded or the client has
    # no calendar feature enabled — combine with calendar_event_id IS NULL
    # to find affected rows.
    calendar_sync_failed_at = Column(DateTime, nullable=True)
    
    # Email tracking
    confirmation_email_sent = Column(DateTime, nullable=True)
    reminder_email_sent = Column(DateTime, nullable=True)
    
    # Notes
    notes = Column(Text, nullable=True)
    
    # Session tracking (which chat session created this)
    session_id = Column(String(100), nullable=True)
    
    # Metadata
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    
    # Relationship
    client = relationship("Client", back_populates="appointments")
    
    # Indexes for common queries
    __table_args__ = (
        Index('ix_apt_client_date', 'client_id', 'appointment_date'),
        Index('ix_apt_status_date', 'status', 'appointment_date'),
        # T3e.5 (D41): one slot, one appointment - the real double-booking
        # guard (migration 008_add_appt_slot_unique). Declared here too,
        # not just in the migration, so tests/conftest.py's/tests/harness/
        # conftest.py's Base.metadata.create_all() (which builds schema
        # from these model definitions, not from the Alembic chain) also
        # creates it - otherwise every test database would silently lack
        # the one constraint this whole fix is about. Partial (WHERE
        # status != 'cancelled') so a cancelled appointment doesn't
        # permanently block its slot from being rebooked - the same
        # exclusion the pre-existing existence-check query already
        # applies, not a new rule invented here.
        Index(
            'uq_apt_active_slot', 'client_id', 'appointment_date', 'appointment_time',
            unique=True,
            postgresql_where=text("status != 'cancelled'"),
            sqlite_where=text("status != 'cancelled'"),
        ),
    )
    
    def __repr__(self):
        return f"<Appointment {self.appointment_id}: {self.customer_name} on {self.appointment_date}>"
    
    @property
    def datetime(self) -> datetime:
        """Get full datetime of appointment"""
        return datetime.combine(self.appointment_date, self.appointment_time)
    
    @property
    def is_past(self) -> bool:
        """Check if appointment is in the past"""
        return self.datetime < datetime.now()
    
    @property
    def is_today(self) -> bool:
        """Check if appointment is today"""
        return self.appointment_date == date.today()
    
    def to_dict(self) -> dict:
        """Convert to dictionary for API responses"""
        return {
            "id": self.appointment_id,
            "client_id": self.client_id,
            "customer": {
                "name": self.customer_name,
                "email": self.customer_email,
                "phone": self.customer_phone
            },
            "service": self.service,
            "date": self.appointment_date.isoformat(),
            "time": self.appointment_time.strftime("%H:%M"),
            "duration_minutes": self.duration_minutes,
            "status": self.status,
            "calendar_event_id": self.calendar_event_id,
            "created_at": self.created_at.isoformat() if self.created_at else None
        }
    
    @classmethod
    def generate_id(cls) -> str:
        """Generate unique appointment ID"""
        import uuid
        return f"APT-{uuid.uuid4().hex[:8].upper()}"
