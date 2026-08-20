"""
FlowzyAI v5.0 - T2 S2 (docs/SCENARII-COMPORTAMENT.md, Grupa 1)

Client supplies all five fields in a single opening message. The bot must
skip every field it already has and, since nothing is missing, go straight
to FINAL_CONFIRMATION - not re-ask anything, not drop the name.

Fixed by T2.5 (D32) - see docs/BACKEND-STATE.md's T2.5 log entry and this
file's own history: Session 25 found this scenario failed against current
code (the customer's name was silently dropped by
`extract_all_fields()`'s composite-mode guard, `ai_service.py:382-386`),
filed as a Finding, and this test was not written until the defect was
fixed.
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


@pytest.mark.api
async def test_s2_all_fields_in_one_message_skips_straight_to_confirmation(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    # T3d.5 (D38): see test_s1's own comment - same hardcoded DAY_ENTRY date.
    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[DAY_ENTRY])

    convo = Conversation(client, sample_client.client_id)

    # ── Turn 1: everything at once -> straight to FINAL_CONFIRMATION ──
    t1 = await convo.send("vreau Tuns bărbați marți la 10, sunt Ion Popescu, ion@exemplu.ro")

    expected_day = _day_phrase_from_entry(DAY_ENTRY, is_english=False, capitalize=False)
    expected_confirmation = (
        get_message("FINAL_CONFIRMATION", "ro").format(
            service="Tuns bărbați", day=expected_day, time="10:00", name="Ion Popescu",
        ) + " " + get_message("FINAL_CONFIRMATION_EMAIL_LINE", "ro").format(email="ion@exemplu.ro")
    )
    assert t1.message == expected_confirmation, convo

    # ── All five fields extracted from the single turn; nothing re-asked ──
    state = await convo.booking_state(db_session)
    assert state["phase"] == "scheduling", convo
    assert state["service"] == "Tuns bărbați", convo
    assert state["name"] == "Ion Popescu", convo
    assert state["email"] == "ion@exemplu.ro", convo
    assert state["day"] == "2026-08-25", convo
    assert state["time"] == "10:00", convo

    # ── The extracted composite data is real, not just present in state:
    #    confirming books correctly, same as any field-by-field booking. ──
    t2 = await convo.send("da")
    assert t2.data["appointment_created"] is True, convo
    apt_id = t2.data["appointment_details"]["id"]
    result = await db_session.execute(
        select(Appointment).where(Appointment.appointment_id == apt_id)
    )
    appt = result.scalar_one()
    assert appt.customer_name == "Ion Popescu", convo
    assert appt.customer_email == "ion@exemplu.ro", convo
    assert appt.service == "Tuns bărbați", convo
    assert appt.appointment_date.isoformat() == "2026-08-25", convo
    assert appt.appointment_time.strftime("%H:%M") == "10:00", convo

    assert calendar_fake.events_created_count == 1, convo
    assert len(sent_emails) == 1, convo
    assert sent_emails[0]["to"] == "ion@exemplu.ro", convo

    # ── D5: zero GPT calls across the entire booking ──
    assert openai_fake.call_count == 0, convo
