"""
FlowzyAI v5.0 - T6 (D46): the calendar_sync_failed_at marker and the owner
alert email.

Dobre's decision: keep the appointment row, mark it, notify the owner
immediately - do not fail the booking, do not change what the customer
sees. These tests prove: the marker is set only on rows that actually
failed (never on a clean booking), the owner email fires with the right
content for a revoked token (both the raising shape and the silent-no-token
Shape A - D46 addition 1, the more serious of the two because nothing else
in the codebase signals it), and the customer's own confirmation message is
byte-identical to a clean booking's.
"""
from datetime import date

import pytest
from sqlalchemy import select

from app.messages import get_message
from app.models import Appointment
from app.services.ai_service import _day_phrase_from_entry
from tests.harness.conversation import Conversation

DAY_ENTRY = {
    "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
    "slots": ["10:00", "10:30", "11:00"],
}


def _expected_after_booking(sample_client, day_entry=DAY_ENTRY):
    day_lower = _day_phrase_from_entry(day_entry, is_english=False, capitalize=False)
    return get_message("AFTER_BOOKING_DEFAULT", "ro").format(
        business_name=sample_client.business_name, service="Tuns bărbați",
        day=day_lower, time="10:00", email="ion@test.ro",
        phone=(sample_client.contact or {}).get("phone", ""),
    )


async def _run_booking(client, db_session, sample_client, calendar_fake, freeze_today):
    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[DAY_ENTRY])

    convo = Conversation(client, sample_client.client_id)
    *_, final = await convo.run([
        "vreau o programare", "Tuns bărbați", "Ion Popescu",
        "ion@test.ro", "marți", "10:00", "da",
    ])
    return convo, final


@pytest.mark.api
async def test_clean_booking_marker_stays_null_and_no_owner_email(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    convo, final = await _run_booking(client, db_session, sample_client, calendar_fake, freeze_today)
    assert final.data["appointment_created"] is True, convo

    apt_id = final.data["appointment_details"]["id"]
    result = await db_session.execute(select(Appointment).where(Appointment.appointment_id == apt_id))
    appt = result.scalar_one()
    assert appt.calendar_event_id == "fake-event-1", convo
    assert appt.calendar_sync_failed_at is None, convo

    # Only the customer confirmation - no owner alert on a clean booking.
    assert len(sent_emails) == 1, convo
    assert sent_emails[0]["to"] == "ion@test.ro", convo
    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_revoked_token_raised_marks_row_and_notifies_owner(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[DAY_ENTRY])

    convo = Conversation(client, sample_client.client_id)
    await convo.run([
        "vreau o programare", "Tuns bărbați", "Ion Popescu",
        "ion@test.ro", "marți", "10:00",
    ])
    calendar_fake.set_auth_failure()
    final = await convo.send("da")

    assert final.data["appointment_created"] is True, convo
    # The customer sees the exact same confirmation a clean booking gets -
    # no caveat, no mention of the calendar failure.
    assert final.message == _expected_after_booking(sample_client), convo

    apt_id = final.data["appointment_details"]["id"]
    result = await db_session.execute(select(Appointment).where(Appointment.appointment_id == apt_id))
    appt = result.scalar_one()
    assert appt.calendar_event_id is None, convo
    assert appt.calendar_sync_failed_at is not None, convo

    # Both the owner alert (the calendar block runs first) and the
    # customer's own confirmation went out - order isn't the point.
    assert len(sent_emails) == 2, convo
    recipients = {e["to"] for e in sent_emails}
    assert recipients == {"ion@test.ro", sample_client.contact["email"]}, convo
    owner_email = next(e for e in sent_emails if e["to"] == sample_client.contact["email"])
    assert sample_client.business_name in owner_email["subject"], convo
    assert "Ion Popescu" in owner_email["body"], convo
    assert "ion@test.ro" in owner_email["body"], convo
    assert "Tuns bărbați" in owner_email["body"], convo
    assert "2026-08-25" in owner_email["body"], convo
    assert "10:00" in owner_email["body"], convo
    assert apt_id in owner_email["body"], convo
    assert get_message("CALENDAR_FAILURE_REASON_REVOKED_TOKEN", "ro") in owner_email["body"], convo
    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_shape_a_silent_no_token_still_marks_row_and_notifies_owner(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    """D46 addition 1: a token dead before any call is attempted raises
    NOTHING today (_authenticate() swallows it, create_event() just returns
    None). Narrowing the except clauses does not touch this path by itself
    - the falsy-return branch has to be handled too, or this exact scenario
    (the one Dobre described - a booking confirms, nothing reaches the
    calendar, nobody is told) stays silent."""
    convo, final = await _run_booking(
        client, db_session, sample_client,
        calendar_fake.set_create_event_no_token(), freeze_today,
    )
    assert final.data["appointment_created"] is True, convo
    assert final.message == _expected_after_booking(sample_client), convo

    apt_id = final.data["appointment_details"]["id"]
    result = await db_session.execute(select(Appointment).where(Appointment.appointment_id == apt_id))
    appt = result.scalar_one()
    assert appt.calendar_event_id is None, convo
    assert appt.calendar_sync_failed_at is not None, convo

    assert len(sent_emails) == 2, convo
    owner_email = next(e for e in sent_emails if e["to"] == sample_client.contact["email"])
    assert get_message("CALENDAR_FAILURE_REASON_REVOKED_TOKEN", "ro") in owner_email["body"], convo
    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_marker_set_only_on_the_row_that_actually_failed(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    """Two bookings, same client: one succeeds, one fails. The marker must
    not leak onto the row that worked."""
    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    two_day_entry = {
        "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
        "slots": ["10:00", "10:30", "11:00"],
    }
    calendar_fake.set_slots_available(days=[two_day_entry])

    convo1 = Conversation(client, sample_client.client_id)
    *_, final1 = await convo1.run([
        "vreau o programare", "Tuns bărbați", "Ion Popescu",
        "ion@test.ro", "marți", "10:00", "da",
    ])
    assert final1.data["appointment_created"] is True, convo1

    calendar_fake.set_auth_failure()
    convo2 = Conversation(client, sample_client.client_id)
    *_, final2 = await convo2.run([
        "vreau o programare", "Tuns bărbați", "Maria Ionescu",
        "maria@test.ro", "marți", "10:30", "da",
    ])
    assert final2.data["appointment_created"] is True, convo2

    result = await db_session.execute(
        select(Appointment).where(Appointment.client_id == sample_client.client_id)
        .order_by(Appointment.appointment_time)
    )
    appts = result.scalars().all()
    assert len(appts) == 2
    ok, failed = appts[0], appts[1]
    assert ok.customer_name == "Ion Popescu"
    assert ok.calendar_sync_failed_at is None
    assert ok.calendar_event_id is not None
    assert failed.customer_name == "Maria Ionescu"
    assert failed.calendar_sync_failed_at is not None
    assert failed.calendar_event_id is None
    assert openai_fake.call_count == 0
