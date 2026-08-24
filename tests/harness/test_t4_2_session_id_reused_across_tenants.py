"""
FlowzyAI v5.0 - T4 item 2 (docs/BACKEND-ROADMAP.md T4)

A session_id created by tenant A is replayed against tenant B's own
`POST /api/chat/{client_id}` route. Existing coverage
(`tests/test_isolation.py::TestSessionIsolation`,
`TestChatEndpointIsolation::test_session_cross_tenant_probe_creates_new_session`)
proves this at the `SessionService` level directly. This proves it through
the real route, with a booking actually in progress on tenant A's side (a
name field holding a marker string), asserting the marker never reaches
tenant B's reply, tenant B's stored booking_state, or tenant B's session
row - and that tenant A's own session is untouched by the probe.
"""
import pytest
from sqlalchemy import select

from app.messages import get_message
from app.models.session import ChatSession
from app.services.session_service import get_booking_state
from tests.harness.conversation import Conversation

MARKER_A = "MarcajConfidentialTenantA-Popescu"


@pytest.mark.api
@pytest.mark.isolation
async def test_tenant_a_session_id_replayed_against_tenant_b_gets_fresh_session(
    client, db_session, two_tenant_clients, demo_professional_en_client,
    calendar_fake, openai_fake,
):
    professional, _starter = two_tenant_clients
    professional.service_durations = {"Consultație inițială": 30}
    await db_session.commit()

    convo_a = Conversation(client, professional.client_id)
    await convo_a.run(["vreau o programare", "Consultație inițială", MARKER_A])
    session_id_a = convo_a.session_id
    state_a_before = await convo_a.booking_state(db_session)
    assert state_a_before["name"] == MARKER_A, convo_a
    assert state_a_before["awaiting_field"] == "email", convo_a

    # Probe: hand tenant A's session_id to tenant B's own route directly -
    # a message tenant B's is_booking_intent() recognizes, so a leaked
    # session would show up as tenant B skipping straight to ASK_NAME (or
    # worse, ASK_EMAIL with MARKER_A's name already filled) instead of
    # starting its own fresh collecting flow at ASK_SERVICE.
    convo_b = Conversation(client, demo_professional_en_client.client_id)
    convo_b.session_id = session_id_a
    turn = await convo_b.send("I'd like an appointment")

    assert turn.session_id != session_id_a, convo_b
    assert MARKER_A not in turn.message, convo_b
    assert MARKER_A not in str(turn.data), convo_b
    # FIX-C (Session 55, D55): ASK_SERVICE no longer truncates to six -
    # matches test_s4's own update.
    assert turn.message == get_message("ASK_SERVICE", "en").format(
        services=", ".join(list(demo_professional_en_client.service_durations.keys()))
    ), convo_b

    state_b = await convo_b.booking_state(db_session)
    assert state_b["phase"] == "collecting", convo_b
    assert state_b["awaiting_field"] == "service", convo_b
    assert state_b["name"] is None, convo_b

    # Zero GPT calls - "I'd like an appointment" is Python-only (matches S4).
    assert openai_fake.call_count == 0, (convo_a, convo_b)

    # Tenant A's own session is untouched by the probe.
    result = await db_session.execute(
        select(ChatSession).where(ChatSession.session_id == session_id_a)
    )
    session_a_row = result.scalar_one()
    assert session_a_row.client_id == professional.client_id
    state_a_after = get_booking_state(session_a_row.messages)
    assert state_a_after["name"] == MARKER_A, session_a_row.messages

    # The new session_id tenant B actually got belongs to tenant B, not A.
    result_b = await db_session.execute(
        select(ChatSession).where(ChatSession.session_id == turn.session_id)
    )
    session_b_row = result_b.scalar_one()
    assert session_b_row.client_id == demo_professional_en_client.client_id
