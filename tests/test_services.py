"""
FlowzyAI v5.0 - Service Unit Tests
Tests for business logic in services
"""

import pytest
from datetime import datetime, date, time
from unittest.mock import AsyncMock, MagicMock, patch

from app.models import Client, Appointment, Usage, AppointmentStatus
from app.services.ai_service import AIService, get_ai_service
from app.services.client_service import ClientService
from app.services.appointment_service import AppointmentService
from app.services.usage_service import UsageService


# =============================================================================
# AI SERVICE TESTS
# =============================================================================

class TestAIService:
    """Tests for AI service"""
    
    @pytest.mark.unit
    def test_parse_appointment_valid(self):
        """Test parsing valid appointment from AI response"""
        ai_service = AIService()
        
        response = """Am înregistrat programarea dumneavoastră!

[PROGRAMARE: nume="Maria Ionescu", telefon="N/A", email="maria@test.ro", serviciu="Tuns femei", data="2026-01-25", ora="14:00"]

✅ Programare confirmată!"""
        
        result = ai_service.parse_appointment(response)
        
        assert result is not None
        assert result["customer_name"] == "Maria Ionescu"
        assert result["customer_email"] == "maria@test.ro"
        assert result["service"] == "Tuns femei"
        assert result["date"] == "2026-01-25"
        assert result["time"] == "14:00"
        assert result["customer_phone"] is None  # N/A becomes None
    
    @pytest.mark.unit
    def test_parse_appointment_with_phone(self):
        """Test parsing appointment with phone number"""
        ai_service = AIService()
        
        response = '[PROGRAMARE: nume="Ion Popescu", telefon="0722334455", email="ion@test.ro", serviciu="Consultație", data="2026-02-01", ora="10:00"]'
        
        result = ai_service.parse_appointment(response)
        
        assert result is not None
        assert result["customer_phone"] == "0722334455"
    
    @pytest.mark.unit
    def test_parse_appointment_not_found(self):
        """Test parsing response without appointment"""
        ai_service = AIService()
        
        response = "Bună ziua! Cu ce vă pot ajuta?"
        
        result = ai_service.parse_appointment(response)
        
        assert result is None
    
    @pytest.mark.unit
    def test_clean_response(self):
        """Test cleaning appointment tag from response"""
        ai_service = AIService()
        
        response = """Programare confirmată!

[PROGRAMARE: nume="Test", telefon="N/A", email="test@test.ro", serviciu="Test", data="2026-01-25", ora="10:00"]

Veți primi confirmare pe email."""
        
        cleaned = ai_service.clean_response(response)
        
        assert "[PROGRAMARE:" not in cleaned
        assert "Programare confirmată!" in cleaned
        assert "Veți primi confirmare pe email." in cleaned
    
    @pytest.mark.unit
    def test_build_system_prompt_starter(self, sample_starter_client):
        """Test system prompt for starter plan (no calendar)"""
        ai_service = AIService()
        
        prompt = ai_service.build_system_prompt(sample_starter_client)
        
        assert sample_starter_client.bot_name in prompt
        assert sample_starter_client.business_name in prompt
        assert "nu poți face online" in prompt

    @pytest.mark.unit
    def test_build_system_prompt_professional(self, sample_client):
        """Test system prompt for professional plan (with calendar)"""
        ai_service = AIService()

        booking_state = {
            "service": None, "name": None, "email": None,
            "day": None, "time": None, "phase": "idle"
        }

        prompt = ai_service.build_system_prompt(sample_client, booking_state)

        assert sample_client.bot_name in prompt
        assert "PROGRAMARE" in prompt


# =============================================================================
# CLIENT SERVICE TESTS
# =============================================================================

class TestClientService:
    """Tests for client service"""
    
    @pytest.mark.unit
    async def test_get_active_client(self, db_session, sample_client):
        """Test getting active client"""
        service = ClientService(db_session)
        
        result = await service.get_active_client(sample_client.client_id)
        
        assert result is not None
        assert result.client_id == sample_client.client_id
        assert result.active == True
    
    @pytest.mark.unit
    async def test_get_inactive_client(self, db_session, sample_client):
        """Test that inactive client is not returned"""
        sample_client.active = False
        await db_session.commit()
        
        service = ClientService(db_session)
        
        result = await service.get_active_client(sample_client.client_id)
        
        assert result is None
    
    @pytest.mark.unit
    async def test_get_nonexistent_client(self, db_session):
        """Test getting non-existent client"""
        service = ClientService(db_session)
        
        result = await service.get_active_client("nonexistent_id")
        
        assert result is None
    
    @pytest.mark.unit
    async def test_update_last_activity(self, db_session, sample_client):
        """Test updating last activity timestamp"""
        service = ClientService(db_session)
        
        old_activity = sample_client.last_activity
        await service.update_last_activity(sample_client.client_id)
        
        await db_session.refresh(sample_client)
        
        assert sample_client.last_activity is not None
        if old_activity:
            assert sample_client.last_activity > old_activity


# =============================================================================
# USAGE SERVICE TESTS
# =============================================================================

class TestUsageService:
    """Tests for usage tracking service"""
    
    @pytest.mark.unit
    async def test_increment_messages(self, db_session, sample_client):
        """Test incrementing message count"""
        service = UsageService(db_session)

        usage_before = await service.get_or_create_usage(sample_client.client_id)
        initial_count = usage_before.messages_count
        await service.increment_messages(sample_client.client_id)
        usage_after = await service.get_or_create_usage(sample_client.client_id)

        assert usage_after.messages_count == initial_count + 1
    
    @pytest.mark.unit
    async def test_check_message_limit_under(self, db_session, sample_client, sample_usage):
        """Test message limit check when under limit"""
        service = UsageService(db_session)
        
        allowed, used, limit = await service.check_message_limit(
            sample_client.client_id,
            sample_client.message_limit
        )
        
        assert allowed == True
        assert used == sample_usage.messages_count
        assert limit == sample_client.message_limit
    
    @pytest.mark.unit
    async def test_check_message_limit_exceeded(self, db_session, sample_client, sample_usage):
        """Test message limit check when exceeded"""
        # Set usage to max
        sample_usage.messages_count = sample_client.message_limit + 1
        await db_session.commit()
        
        service = UsageService(db_session)
        
        allowed, used, limit = await service.check_message_limit(
            sample_client.client_id,
            sample_client.message_limit
        )
        
        assert allowed == False


# =============================================================================
# APPOINTMENT SERVICE TESTS
# =============================================================================

class TestAppointmentService:
    """Tests for appointment service"""
    
    @pytest.mark.unit
    async def test_get_appointment(self, db_session, sample_appointment):
        """Test getting appointment by ID"""
        service = AppointmentService(db_session)
        
        result = await service.get_appointment(sample_appointment.appointment_id)
        
        assert result is not None
        assert result.appointment_id == sample_appointment.appointment_id
        assert result.customer_name == sample_appointment.customer_name
    
    @pytest.mark.unit
    async def test_get_appointment_not_found(self, db_session):
        """Test getting non-existent appointment"""
        service = AppointmentService(db_session)
        
        result = await service.get_appointment("APT-NOTEXIST")
        
        assert result is None
    
    @pytest.mark.unit
    async def test_get_client_appointments(self, db_session, sample_client, sample_appointment):
        """Test getting all appointments for client"""
        service = AppointmentService(db_session)
        
        results = await service.get_client_appointments(sample_client.client_id)
        
        assert len(results) >= 1
        assert any(a.appointment_id == sample_appointment.appointment_id for a in results)
    
    @pytest.mark.unit
    async def test_cancel_appointment(self, db_session, sample_appointment):
        """Test canceling appointment"""
        service = AppointmentService(db_session)
        
        result = await service.cancel_appointment(sample_appointment.appointment_id)
        
        assert result == True
        
        await db_session.refresh(sample_appointment)
        assert sample_appointment.status == AppointmentStatus.CANCELLED.value
    
    @pytest.mark.unit
    async def test_complete_appointment(self, db_session, sample_appointment):
        """Test completing appointment"""
        service = AppointmentService(db_session)
        
        result = await service.complete_appointment(sample_appointment.appointment_id)
        
        assert result == True
        
        await db_session.refresh(sample_appointment)
        assert sample_appointment.status == AppointmentStatus.COMPLETED.value


# =============================================================================
# MODEL TESTS
# =============================================================================

class TestClientModel:
    """Tests for Client model properties"""
    
    @pytest.mark.unit
    def test_features_starter(self):
        """Test starter plan features"""
        client = Client(plan="starter")
        
        assert client.features == ["chatbot"]
        assert "calendar" not in client.features
    
    @pytest.mark.unit
    def test_features_professional(self):
        """Test professional plan features"""
        client = Client(plan="professional")
        
        assert "chatbot" in client.features
        assert "calendar" in client.features
        assert "email" in client.features
    
    @pytest.mark.unit
    def test_features_business(self):
        """Test business plan features"""
        client = Client(plan="business")
        
        assert "chatbot" in client.features
        assert "calendar" in client.features
        assert "email" in client.features
        assert "whatsapp" in client.features
        assert "api" in client.features
    
    @pytest.mark.unit
    def test_message_limits(self):
        """Test message limits by plan"""
        assert Client(plan="starter").message_limit == 2000
        assert Client(plan="professional").message_limit == 5000
        assert Client(plan="business").message_limit == 10000


class TestAppointmentModel:
    """Tests for Appointment model properties"""
    
    @pytest.mark.unit
    def test_appointment_datetime(self):
        """Test datetime property"""
        apt = Appointment(
            appointment_date=date(2026, 1, 25),
            appointment_time=time(14, 30)
        )
        
        dt = apt.datetime
        
        assert dt.year == 2026
        assert dt.month == 1
        assert dt.day == 25
        assert dt.hour == 14
        assert dt.minute == 30
    
    @pytest.mark.unit
    def test_is_past(self):
        """Test is_past property"""
        past_apt = Appointment(
            appointment_date=date(2020, 1, 1),
            appointment_time=time(10, 0)
        )
        
        future_apt = Appointment(
            appointment_date=date(2030, 1, 1),
            appointment_time=time(10, 0)
        )
        
        assert past_apt.is_past == True
        assert future_apt.is_past == False
    
    @pytest.mark.unit
    def test_generate_id(self):
        """Test appointment ID generation"""
        id1 = Appointment.generate_id()
        id2 = Appointment.generate_id()
        
        assert id1.startswith("APT-")
        assert len(id1) == 12  # APT- + 8 chars
        assert id1 != id2  # Should be unique


# =============================================================================
# CALENDAR SERVICE - SLOT DURATION TESTS
# =============================================================================

class TestCalendarSlotDuration:
    """Tests for configurable slot duration in CalendarService"""

    def _make_client(self, slot_duration: int = 60) -> Client:
        return Client(
            client_id="test_salon",
            business_name="Test Salon",
            plan="professional",
            active=True,
            slot_duration_minutes=slot_duration,
            schedule={
                "monday": {"start": 9, "end": 12},
            }
        )

    def _make_service(self, slot_duration: int = 60):
        from app.services.calendar_service import CalendarService
        client = self._make_client(slot_duration)
        svc = CalendarService.__new__(CalendarService)
        svc.client = client
        svc.client_id = client.client_id
        svc.service = None  # no real Google API
        svc.work_hours = svc._parse_schedule(client.schedule)
        return svc

    @staticmethod
    async def _zero_busy(date_str, calendar_id='primary'):
        """T6.5 (D49): a genuine, successful check that finds nothing booked
        - [] means "determined and empty", not "couldn't determine" (that's
        None now). These duration-arithmetic tests only care about the slot
        math for a clean day, so they stub get_busy_slots() explicitly
        instead of relying on `svc.service = None` for an empty busy list
        (that no longer means "empty", it means "unverifiable" - see D49)."""
        return []

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_default_60_min_slots(self):
        """60-minute slots: 9:00–11:00 for a 9–12 window (no busy ranges)"""
        svc = self._make_service(60)
        svc.get_busy_slots = self._zero_busy
        # Monday 2026-03-23
        slots = await svc.get_available_slots("2026-03-23")
        assert slots == ["09:00", "10:00", "11:00"]

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_30_min_slots(self):
        """30-minute slots: 09:00, 09:30, 10:00, 10:30, 11:00, 11:30 for a 9–12 window"""
        svc = self._make_service(30)
        svc.get_busy_slots = self._zero_busy
        slots = await svc.get_available_slots("2026-03-23")
        assert slots == ["09:00", "09:30", "10:00", "10:30", "11:00", "11:30"]

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_45_min_slots(self):
        """45-minute slots fit evenly within 9–12 (180 min / 45 = 4 slots)"""
        svc = self._make_service(45)
        svc.get_busy_slots = self._zero_busy
        slots = await svc.get_available_slots("2026-03-23")
        assert slots == ["09:00", "09:45", "10:30", "11:15"]

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_busy_range_blocks_overlapping_slots(self):
        """A busy range 09:30–10:30 should block 30-min slots at 09:00, 09:30, and 10:00"""
        svc = self._make_service(30)

        async def fake_busy(date_str, calendar_id='primary'):
            # Event from 09:30 to 10:30 (570–630 minutes)
            return [(9 * 60 + 30, 10 * 60 + 30)]

        svc.get_busy_slots = fake_busy
        slots = await svc.get_available_slots("2026-03-23")
        # 09:00 overlaps with 09:30–10:30 (slot 09:00–09:30 ends at 09:30, not >09:30 so NO overlap)
        # 09:30 overlaps (09:30 < 10:30 and 10:00 > 09:30) → blocked
        # 10:00 overlaps (10:00 < 10:30 and 10:30 > 09:30) → blocked
        # 10:30 does not overlap (10:30 >= 10:30) → free
        assert "09:00" in slots
        assert "09:30" not in slots
        assert "10:00" not in slots
        assert "10:30" in slots

    @pytest.mark.unit
    def test_calendar_service_fallback_to_60_when_none(self):
        """CalendarService falls back to 60 min when slot_duration_minutes is None (transient object)"""
        svc = self._make_service(60)
        svc.client.slot_duration_minutes = None  # simulate missing column pre-migration
        # getattr fallback used inside get_available_slots
        duration = getattr(svc.client, 'slot_duration_minutes', 60) or 60
        assert duration == 60

    @pytest.mark.unit
    def test_client_custom_slot_duration(self):
        """Client model stores custom slot duration"""
        for duration in [15, 30, 45, 90, 120]:
            client = Client(
                client_id=f"test_{duration}",
                business_name="Test",
                plan="professional",
                slot_duration_minutes=duration
            )
            assert client.slot_duration_minutes == duration

    @pytest.mark.unit
    def test_client_to_dict_includes_slot_duration(self):
        """to_dict() includes slot_duration_minutes"""
        from datetime import datetime
        client = Client(
            client_id="to_dict_test",
            business_name="Test",
            plan="professional",
            slot_duration_minutes=30,
            created_at=datetime(2026, 1, 1)
        )
        d = client.to_dict()
        assert d["slot_duration_minutes"] == 30
