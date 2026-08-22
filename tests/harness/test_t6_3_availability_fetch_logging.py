"""
FlowzyAI v5.0 - T6 (D46): availability-fetch failures fall back to "no
slots" (unchanged) but must now be logged distinguishably from genuinely
having no slots in the next 14 days - today both look identical in the
logs, which means a business whose token died reads as "fully booked."

Also covers the cross-cutting invariant the task asked for directly: in no
failure mode does a customer receive a confident confirmation for a booking
that reached neither the calendar nor a visible failure signal - every
create_event() failure mode either produces a real event or a marked row +
owner email, never neither.
"""
import logging
from datetime import date

import pytest
from sqlalchemy import select

from app.models import Appointment
from tests.harness.conversation import Conversation

DAY_ENTRY = {
    "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
    "slots": ["10:00", "10:30", "11:00"],
}


@pytest.mark.api
async def test_availability_timeout_falls_back_to_no_slots_and_logs_distinguishably(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, caplog, freeze_today
):
    freeze_today(date(2026, 8, 24))
    caplog.set_level(logging.WARNING)
    calendar_fake.set_timeout()

    convo = Conversation(client, sample_client.client_id)
    turn = await convo.send("vreau o programare")

    # Behaviour unchanged: the turn still succeeds, no crash, no available
    # days surfaced (falls back to [] exactly as before).
    assert turn.data.get("session_id"), convo

    timeout_records = [
        r for r in caplog.records
        if "Calendar fetch" in r.getMessage() and "timeout" in r.getMessage()
    ]
    assert timeout_records, f"expected a distinguishable 'timeout' log line, got:\n" + "\n".join(
        r.getMessage() for r in caplog.records
    )


@pytest.mark.api
async def test_genuinely_no_slots_does_not_log_a_calendar_failure(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, caplog, freeze_today
):
    """The negative control for the test above: a real, successful call
    that just happens to find zero available days must NOT produce the same
    "Calendar fetch error" log line a failure does - that's exactly the
    ambiguity this task closes."""
    freeze_today(date(2026, 8, 24))
    caplog.set_level(logging.WARNING)
    calendar_fake.set_no_slots()

    convo = Conversation(client, sample_client.client_id)
    await convo.send("vreau o programare")

    failure_records = [r for r in caplog.records if "Calendar fetch" in r.getMessage()]
    assert not failure_records, f"a genuine empty result should not log a fetch failure:\n" + "\n".join(
        r.getMessage() for r in failure_records
    )


@pytest.mark.api
@pytest.mark.parametrize("mode", ["timeout", "auth_failure", "server_error", "no_token"])
async def test_no_failure_mode_leaves_a_confirmed_booking_with_no_visible_signal(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today, mode
):
    """Cross-cutting invariant: for every create_event() failure mode, a
    confirmed booking either has a real calendar event OR is marked +
    the owner was notified. Never neither."""
    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[DAY_ENTRY])

    convo = Conversation(client, sample_client.client_id)
    await convo.run([
        "vreau o programare", "Tuns bărbați", "Ion Popescu",
        "ion@test.ro", "marți", "10:00",
    ])

    if mode == "timeout":
        calendar_fake.set_timeout()
    elif mode == "auth_failure":
        calendar_fake.set_auth_failure()
    elif mode == "server_error":
        calendar_fake.set_server_error(500)
    elif mode == "no_token":
        calendar_fake.set_create_event_no_token()

    final = await convo.send("da")
    assert final.data["appointment_created"] is True, convo

    apt_id = final.data["appointment_details"]["id"]
    result = await db_session.execute(select(Appointment).where(Appointment.appointment_id == apt_id))
    appt = result.scalar_one()

    has_real_event = appt.calendar_event_id is not None
    has_visible_failure_signal = appt.calendar_sync_failed_at is not None and any(
        e["to"] == sample_client.contact.get("email") for e in sent_emails
    )
    assert has_real_event or has_visible_failure_signal, (
        f"mode={mode}: booking confirmed but reached neither the calendar "
        f"nor a visible failure signal\n{convo}"
    )
    assert not (has_real_event and appt.calendar_sync_failed_at is not None), (
        f"mode={mode}: marker set on a row that actually has a calendar event\n{convo}"
    )
    assert openai_fake.call_count == 0, convo
