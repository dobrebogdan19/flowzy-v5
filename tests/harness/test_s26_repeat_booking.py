"""
FlowzyAI v5.0 - T3e.5 S26 (docs/SCENARII-COMPORTAMENT.md, Grupa 6)

Fixed this session (D41): chat.py's `phase == "done"` check used to block
every message unconditionally. Now a message carrying booking intent
(is_booking_intent(), the same mechanism a brand-new conversation already
uses - not a second one) resets to a fresh idle/collecting state and
starts a new booking in the same conversation. Everything else in the
done phase is unchanged.
"""
from datetime import date

import pytest
from sqlalchemy import select

from app.models import Appointment
from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_s26_same_customer_books_twice(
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
        "vreau o programare", "Tuns bărbați", "Ion Popescu",
        "ion@test.ro", "marți", "10:00", "da",
    ])
    state = await convo.booking_state(db_session)
    assert state["phase"] == "done", convo

    turn = await convo.send("mai vreau una")

    state2 = await convo.booking_state(db_session)
    assert state2["phase"] == "collecting", convo
    assert state2["awaiting_field"] == "service", convo
    # The second booking must not inherit the first's time or day.
    assert state2["time"] is None, convo
    assert state2["day"] is None, convo
    assert state2["service"] is None, convo
    assert state2["name"] is None, convo
    assert state2["email"] is None, convo

    await convo.run(["Tuns bărbați", "Ion Popescu", "ion@test.ro", "marți"])
    await convo.send("10:30")
    final = await convo.send("da")
    assert final.data["appointment_created"] is True, convo

    result = await db_session.execute(
        select(Appointment).where(Appointment.client_id == sample_client.client_id)
    )
    rows = result.scalars().all()
    assert len(rows) == 2, convo
    times = {r.appointment_time.strftime("%H:%M") for r in rows}
    assert times == {"10:00", "10:30"}, convo

    assert calendar_fake.events_created_count == 2, convo
    assert len(sent_emails) == 2, convo

    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_s26_done_phase_still_blocks_unrelated_messages(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    """Everything else in the done phase is unchanged - a message with no
    booking intent still gets SESSION_ALREADY_DONE, not GPT."""
    from app.messages import get_message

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
        "vreau o programare", "Tuns bărbați", "Ion Popescu",
        "ion@test.ro", "marți", "10:00", "da",
    ])

    turn = await convo.send("mulțumesc!")
    assert turn.message == get_message("SESSION_ALREADY_DONE", "ro"), convo
    state = await convo.booking_state(db_session)
    assert state["phase"] == "done", convo
    assert openai_fake.call_count == 0, convo
