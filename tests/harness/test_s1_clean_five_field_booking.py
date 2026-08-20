"""
FlowzyAI v5.0 - T2 S1 (docs/SCENARII-COMPORTAMENT.md, Grupa 1)

Clean five-field booking, field by field: service -> name -> email -> day ->
time -> confirm. Every turn asserted (phase, awaiting_field, populated
fields, exact bot wording), not just the end state - per T2's own roadmap
acceptance ("each state transition is asserted, not just the end state").

Uses `.send()` per turn (not `.run()`) per tests/harness/README.md's own
convention: this is exactly the case it describes - a test that needs to
inspect every single turn, not just get through boilerplate to the one that
matters.
"""
from datetime import date

import pytest
from sqlalchemy import select

from app.messages import get_message
from app.models import Appointment
from app.services.ai_service import _format_times, _build_schedule_summary, _day_phrase_from_entry
from tests.harness.conversation import Conversation

DAY_ENTRY = {
    "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
    "slots": ["10:00", "10:30", "11:00"],
}


@pytest.mark.api
async def test_s1_clean_five_field_booking_every_turn_asserted(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    # T3d.5 (D38): DAY_ENTRY's date is hardcoded - freeze "today" safely
    # before it so create_appointment()'s real no-past-bookings guard
    # doesn't reject it once the actual calendar catches up.
    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[DAY_ENTRY])

    convo = Conversation(client, sample_client.client_id)

    # ── Turn 1: "vreau o programare" -> ASK_SERVICE, idle -> collecting ──
    t1 = await convo.send("vreau o programare")
    assert t1.message == get_message("ASK_SERVICE", "ro").format(services="Tuns bărbați"), convo
    state = await convo.booking_state(db_session)
    assert state["phase"] == "collecting", convo
    assert state["awaiting_field"] == "service", convo
    assert state["service"] is None, convo

    # ── Turn 2: service -> ASK_NAME ──
    t2 = await convo.send("Tuns bărbați")
    assert t2.message == get_message("ASK_NAME", "ro").format(service="Tuns bărbați"), convo
    state = await convo.booking_state(db_session)
    assert state["phase"] == "collecting", convo
    assert state["awaiting_field"] == "name", convo
    assert state["service"] == "Tuns bărbați", convo
    assert state["name"] is None, convo

    # ── Turn 3: name -> ASK_EMAIL ──
    t3 = await convo.send("Ion Popescu")
    assert t3.message == get_message("ASK_EMAIL", "ro"), convo
    state = await convo.booking_state(db_session)
    assert state["phase"] == "collecting", convo
    assert state["awaiting_field"] == "email", convo
    assert state["name"] == "Ion Popescu", convo
    assert state["email"] is None, convo

    # ── Turn 4: email -> ASK_DAY_WITH_SCHEDULE ──
    t4 = await convo.send("ion@test.ro")
    expected_schedule = _build_schedule_summary(sample_client.schedule, is_english=False)
    assert t4.message == get_message("ASK_DAY_WITH_SCHEDULE", "ro").format(schedule_summary=expected_schedule), convo
    state = await convo.booking_state(db_session)
    assert state["phase"] == "collecting", convo
    assert state["awaiting_field"] == "day", convo
    assert state["email"] == "ion@test.ro", convo
    assert state["day"] is None, convo

    # ── Turn 5: day -> ASK_TIME_WITH_SLOTS ──
    t5 = await convo.send("marți")
    expected_day_cap = _day_phrase_from_entry(DAY_ENTRY, is_english=False, capitalize=True)
    expected_times = _format_times(DAY_ENTRY["slots"], is_english=False)
    assert t5.message == get_message("ASK_TIME_WITH_SLOTS", "ro").format(day=expected_day_cap, times=expected_times), convo
    state = await convo.booking_state(db_session)
    assert state["phase"] == "collecting", convo
    assert state["awaiting_field"] == "time", convo
    assert state["day"] == "2026-08-25", convo
    assert state["time"] is None, convo

    # ── Turn 6: time -> all fields complete -> FINAL_CONFIRMATION ──
    t6 = await convo.send("10:00")
    expected_day_lower = _day_phrase_from_entry(DAY_ENTRY, is_english=False, capitalize=False)
    expected_confirmation = (
        get_message("FINAL_CONFIRMATION", "ro").format(
            service="Tuns bărbați", day=expected_day_lower, time="10:00", name="Ion Popescu",
        ) + " " + get_message("FINAL_CONFIRMATION_EMAIL_LINE", "ro").format(email="ion@test.ro")
    )
    assert t6.message == expected_confirmation, convo
    state = await convo.booking_state(db_session)
    assert state["phase"] == "scheduling", convo
    assert state["time"] == "10:00", convo
    assert state["service"] == "Tuns bărbați", convo
    assert state["name"] == "Ion Popescu", convo
    assert state["email"] == "ion@test.ro", convo

    # ── Turn 7: "da" -> Python creates the appointment, no GPT ──
    t7 = await convo.send("da")
    assert t7.data["appointment_created"] is True, convo
    apt_id = t7.data["appointment_details"]["id"]
    expected_after_booking = get_message("AFTER_BOOKING_DEFAULT", "ro").format(
        business_name=sample_client.business_name, service="Tuns bărbați",
        day=expected_day_lower, time="10:00", email="ion@test.ro",
        phone=(sample_client.contact or {}).get("phone", ""),
    )
    assert t7.message == expected_after_booking, convo
    state = await convo.booking_state(db_session)
    assert state["phase"] == "done", convo

    result = await db_session.execute(
        select(Appointment).where(Appointment.appointment_id == apt_id)
    )
    appt = result.scalar_one()
    assert appt.client_id == sample_client.client_id, convo
    assert appt.customer_name == "Ion Popescu", convo
    assert appt.customer_email == "ion@test.ro", convo
    assert appt.service == "Tuns bărbați", convo
    assert appt.appointment_date.isoformat() == "2026-08-25", convo
    assert appt.appointment_time.strftime("%H:%M") == "10:00", convo
    assert appt.session_id == convo.session_id, convo
    assert appt.calendar_event_id == "fake-event-1", convo

    # ── Calendar event: title/description match the documented default format ──
    assert calendar_fake.events_created_count == 1, convo
    event = calendar_fake.events_created[0]
    assert event["summary"] == "Tuns bărbați - Ion Popescu", convo
    assert event["description"] == "Client: Ion Popescu\nEmail: ion@test.ro\nServiciu: Tuns bărbați", convo

    # ── Exactly one email, to the right address ──
    assert len(sent_emails) == 1, convo
    assert sent_emails[0]["to"] == "ion@test.ro", convo

    # ── Re-sending the confirmation ("da" again) must not create a second appointment ──
    t8 = await convo.send("da")
    assert t8.message == get_message("SESSION_ALREADY_DONE", "ro"), convo
    assert "appointment_created" not in t8.data or t8.data["appointment_created"] is False, convo

    result = await db_session.execute(
        select(Appointment).where(Appointment.client_id == sample_client.client_id)
    )
    all_appointments = result.scalars().all()
    assert len(all_appointments) == 1, convo
    assert calendar_fake.events_created_count == 1, convo
    assert len(sent_emails) == 1, convo

    # ── D5: zero GPT calls across the entire clean booking ──
    assert openai_fake.call_count == 0, convo
