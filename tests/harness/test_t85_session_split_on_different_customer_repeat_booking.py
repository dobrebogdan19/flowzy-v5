"""
T8.5 (D51) - a completed booking followed by a new one, with a DIFFERENT
customer's email, must not share a ChatSession row with the first booking.

Companion to tests/harness/test_s26_repeat_booking.py (T3e.5, D41): S26
proves the *same* customer can book twice in one conversation without being
blocked. This file proves the session-splitting fix chat.py gained for
T8.5 (D51) - triggered at the same "done" + is_booking_intent() site S26's
own fix lives at - correctly separates two DIFFERENT customers' data into
two ChatSession rows, and that GDPR export for one of them never surfaces
the other's content.
"""
from datetime import date

import pytest
from sqlalchemy import select

from app.models import Appointment
from app.models.session import ChatSession
from tests.conftest import TEST_ADMIN_KEY
from tests.harness.conversation import Conversation


@pytest.mark.api
@pytest.mark.isolation
async def test_different_email_repeat_booking_gets_a_new_session_row(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    days = [{
        "date": "2026-08-25", "day_name": "marți", "day": 25,
        "month": "august", "slots": ["10:00", "10:30", "11:00"],
    }]
    calendar_fake.set_slots_available(days=days)

    convo = Conversation(client, sample_client.client_id)
    await convo.run([
        "vreau o programare", "Tuns bărbați", "Alice Popescu",
        "alice@example.com", "marți", "10:00", "da",
    ])
    state = await convo.booking_state(db_session)
    assert state["phase"] == "done", convo
    session_id_a = convo.session_id

    turn = await convo.send("mai vreau una")

    state2 = await convo.booking_state(db_session)
    assert state2["phase"] == "collecting", convo
    assert state2["awaiting_field"] == "service", convo
    # Not just cleared fields (S26 already proves that) - a genuinely
    # different ChatSession row.
    session_id_b = convo.session_id
    assert session_id_b != session_id_a, convo

    await convo.run(["Tuns bărbați", "Bob Ionescu", "bob@example.com", "marți"])
    await convo.send("10:30")
    final = await convo.send("da")
    assert final.data["appointment_created"] is True, convo
    assert convo.session_id == session_id_b, convo  # no further split mid-booking-B

    # Two appointments, two customers, correctly attributed.
    result = await db_session.execute(
        select(Appointment).where(Appointment.client_id == sample_client.client_id)
    )
    rows = {a.customer_email: a for a in result.scalars().all()}
    assert set(rows.keys()) == {"alice@example.com", "bob@example.com"}
    assert calendar_fake.events_created_count == 2, convo
    assert len(sent_emails) == 2, convo

    # The two ChatSession rows' content does not mix.
    session_a = (await db_session.execute(
        select(ChatSession).where(ChatSession.session_id == session_id_a)
    )).scalar_one()
    session_b = (await db_session.execute(
        select(ChatSession).where(ChatSession.session_id == session_id_b)
    )).scalar_one()

    content_a = " ".join(
        m.get("content", "") for m in (session_a.messages or []) if isinstance(m.get("content"), str)
    )
    content_b = " ".join(
        m.get("content", "") for m in (session_b.messages or []) if isinstance(m.get("content"), str)
    )
    assert "alice@example.com" in content_a
    assert "bob@example.com" not in content_a
    assert "bob@example.com" in content_b
    assert "alice@example.com" not in content_b

    assert openai_fake.call_count == 0, convo  # D5


@pytest.mark.api
@pytest.mark.isolation
async def test_export_for_second_customer_does_not_include_first_customers_content(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    """The point of the split: GDPR export for the second customer (Bob)
    must not hand back anything Alice typed, even though both bookings
    happened in what looked like one continuous browser conversation."""
    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    days = [{
        "date": "2026-08-25", "day_name": "marți", "day": 25,
        "month": "august", "slots": ["10:00", "10:30", "11:00"],
    }]
    calendar_fake.set_slots_available(days=days)

    convo = Conversation(client, sample_client.client_id)
    await convo.run([
        "vreau o programare", "Tuns bărbați", "Alice Popescu",
        "alice@example.com", "marți", "10:00", "da",
    ])
    await convo.send("mai vreau una")
    await convo.run(["Tuns bărbați", "Bob Ionescu", "bob@example.com", "marți"])
    await convo.send("10:30")
    final = await convo.send("da")
    assert final.data["appointment_created"] is True, convo

    resp = await client.get(
        f"/gdpr/data-export/{sample_client.client_id}/bob@example.com",
        headers={"X-Admin-Key": TEST_ADMIN_KEY},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()

    exported_emails = {a["customer_email"] for a in body["appointments"]}
    assert exported_emails == {"bob@example.com"}

    exported_content = " ".join(
        m.get("content", "")
        for s in body["chat_sessions"]
        for m in s["messages"]
        if isinstance(m.get("content"), str)
    )
    assert "alice@example.com" not in exported_content
    assert "Alice Popescu" not in exported_content
