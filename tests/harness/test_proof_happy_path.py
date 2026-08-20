"""
FlowzyAI v5.0 - T1's required proof test (BACKEND-ROADMAP.md T1 Acceptance)

Exactly one test: a booking driven entirely over HTTP through the harness,
asserting one appointment row with correct fields, one recorded calendar
event, one recorded email, and zero GPT calls. Scenario suites are T2/T3,
not this file.
"""
from datetime import date

import pytest
from sqlalchemy import select

from app.models import Appointment
from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_clean_five_field_booking_end_to_end(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    # T3d.5 (D38): the "2026-08-25" below is hardcoded - freeze "today"
    # safely before it so create_appointment()'s real no-past-bookings
    # guard doesn't reject it once the actual calendar catches up (see
    # tests/harness/conftest.py's freeze_today fixture docstring).
    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[{
        "date": "2026-08-25", "day_name": "marți", "day": 25,
        "month": "august", "slots": ["10:00", "10:30", "11:00"],
    }])

    convo = Conversation(client, sample_client.client_id)
    *_, final = await convo.run([
        "vreau o programare",
        "Tuns bărbați",
        "Ion Popescu",
        "ion@test.ro",
        "marți",
        "10:00",
        "da",
    ])

    assert final.data["appointment_created"] is True, convo
    apt_id = final.data["appointment_details"]["id"]

    result = await db_session.execute(
        select(Appointment).where(Appointment.appointment_id == apt_id)
    )
    appt = result.scalar_one()
    assert appt.customer_name == "Ion Popescu"
    assert appt.customer_email == "ion@test.ro"
    assert appt.service == "Tuns bărbați"
    assert appt.appointment_date.isoformat() == "2026-08-25"
    assert appt.appointment_time.strftime("%H:%M") == "10:00"

    assert calendar_fake.events_created_count == 1, convo
    assert len(sent_emails) == 1, convo
    assert sent_emails[0]["to"] == "ion@test.ro"
    assert openai_fake.call_count == 0, convo
