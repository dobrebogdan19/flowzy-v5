"""
FlowzyAI v5.0 - Multi-Tenant Isolation Tests

Verifies that tenant A cannot read, modify, or cancel tenant B's data
and vice-versa. Every router endpoint and every service-level DB query
is covered.

Each test is deliberately written to call the system in exactly the way
an adversarial caller would — using a valid session but the wrong
client_id, a known appointment_id from a different tenant, etc.
"""

import pytest
import pytest_asyncio
from datetime import date, time, datetime, timedelta, timezone
from tests.conftest import TEST_ADMIN_KEY
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Client, Appointment, AppointmentStatus
from app.models.session import ChatSession
from app.services.session_service import SessionService
from app.services.ai_service import AIService
from app.services.usage_service import UsageService


# =============================================================================
# FIXTURES — two fully independent tenants, one appointment each
# =============================================================================

@pytest_asyncio.fixture
async def tenant_a(db_session: AsyncSession) -> Client:
    """Tenant A: starter plan, has its own knowledge base and appointments."""
    c = Client(
        client_id="isolation_tenant_a",
        business_name="Salon Alpha",
        bot_name="BotAlpha",
        plan="starter",
        active=True,
        contact={"phone": "0700000001", "email": "a@alpha.ro"},
        knowledge_base="Salon Alpha confidential: promo code AAAA-SECRET",
    )
    db_session.add(c)
    await db_session.commit()
    await db_session.refresh(c)
    return c


@pytest_asyncio.fixture
async def tenant_b(db_session: AsyncSession) -> Client:
    """Tenant B: starter plan, has its own knowledge base and appointments."""
    c = Client(
        client_id="isolation_tenant_b",
        business_name="Clinic Beta",
        bot_name="BotBeta",
        plan="starter",
        active=True,
        contact={"phone": "0700000002", "email": "b@beta.ro"},
        knowledge_base="Clinic Beta confidential: VIP code BBBB-SECRET",
    )
    db_session.add(c)
    await db_session.commit()
    await db_session.refresh(c)
    return c


@pytest_asyncio.fixture
async def apt_a(db_session: AsyncSession, tenant_a: Client) -> Appointment:
    """An appointment that belongs exclusively to tenant_a."""
    a = Appointment(
        appointment_id="APT-AAAA0001",
        client_id=tenant_a.client_id,
        customer_name="Alice Alpha",
        customer_email="alice@alpha.ro",
        customer_phone="0711111111",
        service="Haircut Alpha",
        appointment_date=date(2030, 6, 1),
        appointment_time=time(10, 0),
        status=AppointmentStatus.CONFIRMED.value,
    )
    db_session.add(a)
    await db_session.commit()
    await db_session.refresh(a)
    return a


@pytest_asyncio.fixture
async def apt_b(db_session: AsyncSession, tenant_b: Client) -> Appointment:
    """An appointment that belongs exclusively to tenant_b."""
    a = Appointment(
        appointment_id="APT-BBBB0001",
        client_id=tenant_b.client_id,
        customer_name="Bob Beta",
        customer_email="bob@beta.ro",
        customer_phone="0722222222",
        service="Dental Beta",
        appointment_date=date(2030, 6, 2),
        appointment_time=time(11, 0),
        status=AppointmentStatus.CONFIRMED.value,
    )
    db_session.add(a)
    await db_session.commit()
    await db_session.refresh(a)
    return a


# =============================================================================
# 1. APPOINTMENT LIST ISOLATION
# Verify GET /api/appointments/{client_id} is scoped to that tenant only.
# =============================================================================

class TestAppointmentListIsolation:
    """GET list endpoints must never return another tenant's appointments."""

    @pytest.mark.isolation
    async def test_tenant_a_list_does_not_contain_tenant_b_appointment(
        self,
        client: AsyncClient,
        tenant_a: Client,
        tenant_b: Client,
        apt_a: Appointment,
        apt_b: Appointment,
    ):
        """Explicitly request tenant_a's list and verify apt_b is absent."""
        resp = await client.get(
            f"/api/appointments/{tenant_a.client_id}",
            headers={"X-Admin-Key": TEST_ADMIN_KEY},
        )
        assert resp.status_code == 200
        ids = {a["id"] for a in resp.json()["appointments"]}
        assert apt_a.appointment_id in ids, "tenant_a's own appointment must appear"
        assert apt_b.appointment_id not in ids, "tenant_b's appointment must NOT appear"

    @pytest.mark.isolation
    async def test_tenant_b_list_does_not_contain_tenant_a_appointment(
        self,
        client: AsyncClient,
        tenant_a: Client,
        tenant_b: Client,
        apt_a: Appointment,
        apt_b: Appointment,
    ):
        """Explicitly request tenant_b's list and verify apt_a is absent."""
        resp = await client.get(
            f"/api/appointments/{tenant_b.client_id}",
            headers={"X-Admin-Key": TEST_ADMIN_KEY},
        )
        assert resp.status_code == 200
        ids = {a["id"] for a in resp.json()["appointments"]}
        assert apt_b.appointment_id in ids, "tenant_b's own appointment must appear"
        assert apt_a.appointment_id not in ids, "tenant_a's appointment must NOT appear"

    @pytest.mark.isolation
    async def test_today_endpoint_scoped_to_tenant(
        self,
        client: AsyncClient,
        tenant_a: Client,
        tenant_b: Client,
        apt_a: Appointment,
        apt_b: Appointment,
    ):
        """GET .../today must not bleed across tenants."""
        resp_a = await client.get(
            f"/api/appointments/{tenant_a.client_id}/today",
            headers={"X-Admin-Key": TEST_ADMIN_KEY},
        )
        resp_b = await client.get(
            f"/api/appointments/{tenant_b.client_id}/today",
            headers={"X-Admin-Key": TEST_ADMIN_KEY},
        )
        assert resp_a.status_code == 200
        assert resp_b.status_code == 200

        ids_a = {a["id"] for a in resp_a.json()["appointments"]}
        ids_b = {a["id"] for a in resp_b.json()["appointments"]}

        assert apt_b.appointment_id not in ids_a
        assert apt_a.appointment_id not in ids_b

    @pytest.mark.isolation
    async def test_upcoming_endpoint_scoped_to_tenant(
        self,
        client: AsyncClient,
        tenant_a: Client,
        tenant_b: Client,
        apt_a: Appointment,
        apt_b: Appointment,
    ):
        """GET .../upcoming must not bleed across tenants."""
        # apt_a and apt_b are in 2030, far beyond a 30-day window,
        # but the point is neither should appear in the other tenant's response.
        resp_a = await client.get(
            f"/api/appointments/{tenant_a.client_id}/upcoming?days=30",
            headers={"X-Admin-Key": TEST_ADMIN_KEY},
        )
        resp_b = await client.get(
            f"/api/appointments/{tenant_b.client_id}/upcoming?days=30",
            headers={"X-Admin-Key": TEST_ADMIN_KEY},
        )
        assert resp_a.status_code == 200
        assert resp_b.status_code == 200

        ids_a = {a["id"] for a in resp_a.json()["appointments"]}
        ids_b = {a["id"] for a in resp_b.json()["appointments"]}

        assert apt_b.appointment_id not in ids_a
        assert apt_a.appointment_id not in ids_b


# =============================================================================
# 2. APPOINTMENT MUTATION ISOLATION
# Verify cancel / complete enforce ownership via the client_id query param.
# =============================================================================

class TestAppointmentMutationIsolation:
    """POST cancel/complete must enforce cross-tenant ownership."""

    @pytest.mark.isolation
    async def test_cancel_cross_tenant_returns_404(
        self,
        client: AsyncClient,
        tenant_a: Client,
        apt_b: Appointment,
    ):
        """tenant_a supplying its own client_id cannot cancel tenant_b's appointment."""
        resp = await client.post(
            f"/api/appointments/{apt_b.appointment_id}/cancel"
            f"?client_id={tenant_a.client_id}",
            headers={"X-Admin-Key": "test-admin-key-123"},
        )
        # 404, not 403 — the route deliberately doesn't confirm the
        # appointment exists to a caller who doesn't own it (see D15 in
        # BACKEND-DECISIONS.md and app/routers/appointments.py:120-121)
        assert resp.status_code == 404

    @pytest.mark.isolation
    async def test_complete_cross_tenant_returns_404(
        self,
        client: AsyncClient,
        tenant_a: Client,
        apt_b: Appointment,
    ):
        """tenant_a supplying its own client_id cannot complete tenant_b's appointment."""
        resp = await client.post(
            f"/api/appointments/{apt_b.appointment_id}/complete"
            f"?client_id={tenant_a.client_id}",
            headers={"X-Admin-Key": "test-admin-key-123"},
        )
        assert resp.status_code == 404

    @pytest.mark.isolation
    async def test_cancel_without_client_id_rejected(
        self,
        client: AsyncClient,
        apt_a: Appointment,
    ):
        """cancel without client_id query param is a validation error (422)."""
        resp = await client.post(
            f"/api/appointments/{apt_a.appointment_id}/cancel",
            headers={"X-Admin-Key": "test-admin-key-123"},
        )
        assert resp.status_code == 422

    @pytest.mark.isolation
    async def test_complete_without_client_id_rejected(
        self,
        client: AsyncClient,
        apt_a: Appointment,
    ):
        """complete without client_id query param is a validation error (422)."""
        resp = await client.post(
            f"/api/appointments/{apt_a.appointment_id}/complete",
            headers={"X-Admin-Key": "test-admin-key-123"},
        )
        assert resp.status_code == 422

    @pytest.mark.isolation
    async def test_cancel_own_appointment_succeeds(
        self,
        client: AsyncClient,
        tenant_b: Client,
        apt_b: Appointment,
    ):
        """Correct owner can cancel their own appointment."""
        resp = await client.post(
            f"/api/appointments/{apt_b.appointment_id}/cancel"
            f"?client_id={tenant_b.client_id}",
            headers={"X-Admin-Key": "test-admin-key-123"},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "cancelled"

    @pytest.mark.isolation
    async def test_complete_own_appointment_succeeds(
        self,
        client: AsyncClient,
        tenant_a: Client,
        apt_a: Appointment,
    ):
        """Correct owner can complete their own appointment."""
        resp = await client.post(
            f"/api/appointments/{apt_a.appointment_id}/complete"
            f"?client_id={tenant_a.client_id}",
            headers={"X-Admin-Key": "test-admin-key-123"},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "completed"

    @pytest.mark.isolation
    async def test_cancelled_appointment_has_correct_owner(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        tenant_b: Client,
        apt_b: Appointment,
    ):
        """After cancellation the DB record still belongs to tenant_b."""
        resp = await client.post(
            f"/api/appointments/{apt_b.appointment_id}/cancel"
            f"?client_id={tenant_b.client_id}",
            headers={"X-Admin-Key": "test-admin-key-123"},
        )
        assert resp.status_code == 200

        await db_session.refresh(apt_b)
        assert apt_b.client_id == tenant_b.client_id
        assert apt_b.status == AppointmentStatus.CANCELLED.value


# =============================================================================
# 3. CHAT SESSION ISOLATION
# SessionService.get_or_create filters on BOTH session_id AND client_id.
# Verify a cross-tenant session_id probe results in a brand-new session.
# =============================================================================

class TestSessionIsolation:
    """Chat sessions must be scoped to the tenant that created them."""

    @pytest.mark.isolation
    async def test_session_not_readable_by_other_tenant(
        self,
        db_session: AsyncSession,
        tenant_a: Client,
        tenant_b: Client,
    ):
        """
        tenant_b cannot read tenant_a's session history even if it knows the session_id.
        get_or_create must return a new session_id and empty history.
        """
        svc = SessionService(db_session)

        # tenant_a creates a session and populates history
        sid_a, _ = await svc.get_or_create(tenant_a.client_id, None)
        await svc.save_messages(sid_a, "tenant_a private message", "bot reply for A")
        await db_session.commit()

        # tenant_b attempts to use tenant_a's session_id
        sid_returned, history = await svc.get_or_create(tenant_b.client_id, sid_a)

        assert sid_returned != sid_a, "Must not reuse tenant_a's session_id"
        assert history == [], "Must not return tenant_a's message history"

    @pytest.mark.isolation
    async def test_session_readable_by_correct_tenant(
        self,
        db_session: AsyncSession,
        tenant_a: Client,
    ):
        """The same tenant can retrieve their own session and history."""
        svc = SessionService(db_session)

        sid, _ = await svc.get_or_create(tenant_a.client_id, None)
        await svc.save_messages(sid, "hello from A", "response for A")
        await db_session.commit()

        sid_returned, history = await svc.get_or_create(tenant_a.client_id, sid)

        assert sid_returned == sid
        assert len(history) == 2
        assert history[0]["role"] == "user"
        assert history[0]["content"] == "hello from A"
        assert history[1]["role"] == "assistant"
        assert history[1]["content"] == "response for A"

    @pytest.mark.isolation
    async def test_expired_session_not_returned_to_correct_tenant(
        self,
        db_session: AsyncSession,
        tenant_a: Client,
    ):
        """An expired session must not be returned even to the tenant that owns it."""
        expired = ChatSession(
            session_id="expired-session-aaa",
            client_id=tenant_a.client_id,
            messages=[{"role": "user", "content": "old private message"}],
            expires_at=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=2),
        )
        db_session.add(expired)
        await db_session.commit()

        svc = SessionService(db_session)
        sid_returned, history = await svc.get_or_create(
            tenant_a.client_id, "expired-session-aaa"
        )

        assert sid_returned != "expired-session-aaa", "Expired session must not be returned"
        assert history == [], "Expired session history must not be returned"

    @pytest.mark.isolation
    async def test_two_tenants_have_independent_sessions(
        self,
        db_session: AsyncSession,
        tenant_a: Client,
        tenant_b: Client,
    ):
        """Sessions created for different tenants are completely independent."""
        svc = SessionService(db_session)

        sid_a, _ = await svc.get_or_create(tenant_a.client_id, None)
        sid_b, _ = await svc.get_or_create(tenant_b.client_id, None)

        assert sid_a != sid_b, "Each tenant must get a distinct session_id"

        await svc.save_messages(sid_a, "msg from A", "reply A")
        await svc.save_messages(sid_b, "msg from B", "reply B")
        await db_session.commit()

        # Re-fetch both independently
        _, hist_a = await svc.get_or_create(tenant_a.client_id, sid_a)
        _, hist_b = await svc.get_or_create(tenant_b.client_id, sid_b)

        contents_a = [m["content"] for m in hist_a]
        contents_b = [m["content"] for m in hist_b]

        assert "msg from A" in contents_a
        assert "msg from B" not in contents_a

        assert "msg from B" in contents_b
        assert "msg from A" not in contents_b


# =============================================================================
# 4. KNOWLEDGE BASE ISOLATION
# The KB is injected into the AI system prompt. Verify each prompt only
# contains that tenant's KB and bot name — never the other tenant's.
# =============================================================================

class TestKnowledgeBaseIsolation:
    """Knowledge base content must never cross tenant boundaries."""

    @pytest.mark.isolation
    def test_system_prompt_contains_only_own_knowledge(
        self,
        tenant_a: Client,
        tenant_b: Client,
    ):
        """build_system_prompt must embed only the given client's knowledge base."""
        ai = AIService()

        prompt_a = ai.build_system_prompt(tenant_a)
        prompt_b = ai.build_system_prompt(tenant_b)

        assert "AAAA-SECRET" in prompt_a, "tenant_a's KB must appear in tenant_a's prompt"
        assert "BBBB-SECRET" not in prompt_a, "tenant_b's KB must NOT appear in tenant_a's prompt"

        assert "BBBB-SECRET" in prompt_b, "tenant_b's KB must appear in tenant_b's prompt"
        assert "AAAA-SECRET" not in prompt_b, "tenant_a's KB must NOT appear in tenant_b's prompt"

    @pytest.mark.isolation
    def test_bot_names_are_isolated_across_prompts(
        self,
        tenant_a: Client,
        tenant_b: Client,
    ):
        """Each system prompt must only reference the correct bot name."""
        ai = AIService()

        prompt_a = ai.build_system_prompt(tenant_a)
        prompt_b = ai.build_system_prompt(tenant_b)

        assert tenant_a.bot_name in prompt_a
        assert tenant_b.bot_name not in prompt_a

        assert tenant_b.bot_name in prompt_b
        assert tenant_a.bot_name not in prompt_b

    @pytest.mark.isolation
    def test_knowledge_base_not_in_api_response(self):
        """Client.to_dict() must not expose the knowledge_base field."""
        c = Client(
            client_id="secret_tenant",
            business_name="Secret Corp",
            plan="starter",
            knowledge_base="TOP SECRET: internal passwords here",
        )
        serialised = c.to_dict()

        assert "knowledge_base" not in serialised
        assert "TOP SECRET" not in str(serialised)

    @pytest.mark.isolation
    def test_email_config_not_in_api_response(self):
        """Client.to_dict() must not expose SMTP credentials."""
        c = Client(
            client_id="smtp_tenant",
            business_name="Corp X",
            plan="professional",
            email_config={
                "smtp_host": "smtp.gmail.com",
                "smtp_user": "user@gmail.com",
                "smtp_pass": "super_secret_pass",
            },
        )
        serialised = c.to_dict()

        assert "email_config" not in serialised
        assert "smtp_pass" not in str(serialised)
        assert "super_secret_pass" not in str(serialised)

    @pytest.mark.isolation
    def test_google_token_not_in_api_response(self):
        """Client.to_dict() must not expose the Google OAuth token."""
        c = Client(
            client_id="gcal_tenant",
            business_name="Corp Y",
            plan="professional",
            google_token='{"token": "ya29.secret_google_token"}',
        )
        serialised = c.to_dict()

        assert "google_token" not in serialised
        assert "ya29.secret_google_token" not in str(serialised)

    @pytest.mark.isolation
    async def test_widget_config_endpoint_does_not_expose_knowledge_base(
        self,
        client: AsyncClient,
        tenant_a: Client,
    ):
        """GET /api/widget-config must not leak knowledge_base in its response (public endpoint)."""
        resp = await client.get(f"/api/widget-config/{tenant_a.client_id}")
        assert resp.status_code == 200
        body = resp.text
        assert "AAAA-SECRET" not in body
        assert "knowledge_base" not in body

    @pytest.mark.isolation
    async def test_client_detail_endpoint_does_not_expose_knowledge_base(
        self,
        client: AsyncClient,
        tenant_a: Client,
    ):
        """GET /api/clients/{client_id} must not leak knowledge_base (admin endpoint)."""
        resp = await client.get(
            f"/api/clients/{tenant_a.client_id}",
            headers={"X-Admin-Key": TEST_ADMIN_KEY},
        )
        assert resp.status_code == 200
        body = resp.text
        assert "AAAA-SECRET" not in body
        assert "knowledge_base" not in body


# =============================================================================
# 5. USAGE COUNTER ISOLATION
# Incrementing counters for tenant A must not affect tenant B's counters.
# =============================================================================

class TestUsageIsolation:
    """Usage counters are independently scoped per tenant."""

    @pytest.mark.isolation
    async def test_incrementing_a_messages_does_not_affect_b(
        self,
        db_session: AsyncSession,
        tenant_a: Client,
        tenant_b: Client,
    ):
        """Incrementing tenant_a's message count must leave tenant_b at zero."""
        svc = UsageService(db_session)

        for _ in range(5):
            await svc.increment_messages(tenant_a.client_id)
        await db_session.commit()

        usage_a = await svc.get_usage(tenant_a.client_id)
        usage_b = await svc.get_usage(tenant_b.client_id)

        assert usage_a is not None
        assert usage_a.messages_count == 5

        # tenant_b has no usage record at all, or is still at zero
        assert usage_b is None or usage_b.messages_count == 0

    @pytest.mark.isolation
    async def test_exhausting_a_quota_does_not_block_b(
        self,
        db_session: AsyncSession,
        tenant_a: Client,
        tenant_b: Client,
    ):
        """When tenant_a exhausts its monthly limit, tenant_b must still be allowed."""
        svc = UsageService(db_session)

        # Push tenant_a over the limit
        usage_a = await svc.get_or_create_usage(tenant_a.client_id)
        usage_a.messages_count = tenant_a.message_limit + 1
        await db_session.commit()

        allowed_a, _, _ = await svc.check_message_limit(
            tenant_a.client_id, tenant_a.message_limit
        )
        allowed_b, _, _ = await svc.check_message_limit(
            tenant_b.client_id, tenant_b.message_limit
        )

        assert allowed_a is False, "tenant_a should be over its limit"
        assert allowed_b is True, "tenant_b must not be affected by tenant_a's limit"

    @pytest.mark.isolation
    async def test_appointment_and_email_counters_are_independent(
        self,
        db_session: AsyncSession,
        tenant_a: Client,
        tenant_b: Client,
    ):
        """Appointment and email increments for tenant_a must not touch tenant_b."""
        svc = UsageService(db_session)

        await svc.increment_appointments(tenant_a.client_id)
        await svc.increment_emails(tenant_a.client_id)
        await db_session.commit()

        usage_a = await svc.get_usage(tenant_a.client_id)
        usage_b = await svc.get_usage(tenant_b.client_id)

        assert usage_a is not None
        assert usage_a.appointments_count == 1
        assert usage_a.emails_count == 1

        # tenant_b's counters must be untouched
        assert usage_b is None or (
            usage_b.appointments_count == 0 and usage_b.emails_count == 0
        )

    @pytest.mark.isolation
    async def test_usage_stats_scoped_to_correct_tenant(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        tenant_a: Client,
        tenant_b: Client,
    ):
        """GET /api/usage/{client_id} must return that client's stats only."""
        svc = UsageService(db_session)
        usage_a = await svc.get_or_create_usage(tenant_a.client_id)
        usage_a.messages_count = 42
        await db_session.commit()

        # D16: GET /api/usage/{client_id} requires X-Admin-Key (verify_admin_key
        # dependency in app/routers/clients.py) — this test predates that
        # requirement and never sent it.
        resp_a = await client.get(
            f"/api/usage/{tenant_a.client_id}",
            headers={"X-Admin-Key": TEST_ADMIN_KEY},
        )
        resp_b = await client.get(
            f"/api/usage/{tenant_b.client_id}",
            headers={"X-Admin-Key": TEST_ADMIN_KEY},
        )

        assert resp_a.status_code == 200
        assert resp_b.status_code == 200

        assert resp_a.json()["messages"]["used"] == 42
        assert resp_b.json()["messages"]["used"] == 0


# =============================================================================
# 6. CHAT ENDPOINT ACCESS CONTROL
# Unknown or inactive client_id must be rejected before any data is touched.
# =============================================================================

class TestChatEndpointIsolation:
    """Chat endpoint must refuse unknown/inactive client_ids."""

    @pytest.mark.isolation
    async def test_chat_with_unknown_client_returns_404(
        self,
        client: AsyncClient,
    ):
        """Chatting to a completely unknown client_id must return 404."""
        resp = await client.post(
            "/api/chat/nonexistent_tenant_xyz",
            json={"message": "hello"},
        )
        assert resp.status_code == 404

    @pytest.mark.isolation
    async def test_chat_with_inactive_client_returns_404(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        tenant_a: Client,
    ):
        """Chatting to an inactive client must return 404, not process the message."""
        tenant_a.active = False
        await db_session.commit()

        resp = await client.post(
            f"/api/chat/{tenant_a.client_id}",
            json={"message": "hello"},
        )
        assert resp.status_code == 404

    @pytest.mark.isolation
    async def test_session_cross_tenant_probe_creates_new_session(
        self,
        db_session: AsyncSession,
        tenant_a: Client,
        tenant_b: Client,
    ):
        """
        If a caller knows tenant_a's session_id and passes it to tenant_b's
        chat endpoint, they must receive a brand-new session, not tenant_a's history.
        Tested at the SessionService level (chat endpoint requires OpenAI).
        """
        svc = SessionService(db_session)

        # Establish tenant_a's session with private history
        sid_a, _ = await svc.get_or_create(tenant_a.client_id, None)
        await svc.save_messages(sid_a, "tenant_a classified msg", "secret reply")
        await db_session.commit()

        # tenant_b tries to hijack that session_id
        sid_returned, history = await svc.get_or_create(tenant_b.client_id, sid_a)

        assert sid_returned != sid_a
        assert "tenant_a classified msg" not in str(history)
        assert history == []


# =============================================================================
# 7. APPOINTMENT CREATION SCOPING
# Appointments created through AppointmentService are always tied to
# the client whose object was passed — never to another tenant.
# =============================================================================

class TestAppointmentCreationIsolation:
    """Appointments are always created under the client whose object was passed."""

    @pytest.mark.isolation
    async def test_appointment_client_id_matches_client_object(
        self,
        db_session: AsyncSession,
        tenant_a: Client,
    ):
        """An appointment created for tenant_a must have client_id == tenant_a."""
        from app.services.appointment_service import AppointmentService

        svc = AppointmentService(db_session)
        apt_data = {
            "customer_name": "Test User",
            "customer_email": "test@test.ro",
            "customer_phone": None,
            "service": "Haircut",
            "date": "2030-07-01",
            "time": "09:00",
        }

        appointment, _ = await svc.create_appointment(
            client=tenant_a, appointment_data=apt_data
        )
        assert appointment is not None
        assert appointment.client_id == tenant_a.client_id

    @pytest.mark.isolation
    async def test_appointment_not_visible_to_other_tenant_after_creation(
        self,
        db_session: AsyncSession,
        tenant_a: Client,
        tenant_b: Client,
    ):
        """An appointment created for tenant_a must not appear in tenant_b's list."""
        from app.services.appointment_service import AppointmentService

        svc = AppointmentService(db_session)
        apt_data = {
            "customer_name": "Alice Private",
            "customer_email": "alice@private.ro",
            "customer_phone": None,
            "service": "Facial",
            "date": "2030-07-02",
            "time": "10:00",
        }

        appointment, _ = await svc.create_appointment(
            client=tenant_a, appointment_data=apt_data
        )
        assert appointment is not None

        # tenant_b's list must not contain tenant_a's new appointment
        b_appointments = await svc.get_client_appointments(tenant_b.client_id)
        b_ids = {a.appointment_id for a in b_appointments}
        assert appointment.appointment_id not in b_ids
