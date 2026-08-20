"""
FlowzyAI v5.0 - T3a S9 (docs/SCENARII-COMPORTAMENT.md, Grupa 2)

Customer says "nu" at FINAL_CONFIRMATION. The bot must not create the
appointment and must go back to picking a time - and "nu" itself must not
be misread as a date (T0.7 Defect 2's own regression: dateparser's
permissive pass used to resolve bare negation words to a date).

S9's own "Testul verifică" list (unlike S5-S8) never names an exact
message to assert - it's entirely state/side-effect based - so this test,
unlike the others in this group, does not pin exact wording.
"""
import pytest
from datetime import date
from sqlalchemy import select

from app.models import Appointment
from app.services.ai_service import _resolve_relative_date
from tests.harness.conversation import Conversation

DAY_ENTRY = {
    "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
    "slots": ["10:00", "10:30", "11:00"],
}


@pytest.mark.api
async def test_s9_no_at_confirmation_cancels_booking_and_returns_to_time(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[DAY_ENTRY])

    convo = Conversation(client, sample_client.client_id)
    await convo.run([
        "vreau o programare",
        "Tuns bărbați",
        "Ion Popescu",
        "ion@test.ro",
        "marți",
        "10:00",
    ])
    state = await convo.booking_state(db_session)
    assert state["phase"] == "scheduling", convo
    assert state["day"] == "2026-08-25", convo
    assert state["time"] == "10:00", convo

    # ── "nu" at the confirmation screen ──
    await convo.send("nu")

    state = await convo.booking_state(db_session)
    assert state["phase"] == "collecting", convo
    assert state["time"] is None, convo
    # "nu" must not be misread as a date (T0.7 Defect 2 regression) - the
    # day the customer already picked must survive untouched.
    assert state["day"] == "2026-08-25", convo
    # Other collected fields untouched
    assert state["service"] == "Tuns bărbați", convo
    assert state["name"] == "Ion Popescu", convo
    assert state["email"] == "ion@test.ro", convo

    # ── Direct regression check on the mechanism itself, not just the
    #    behavioural symptom - the same property T0.7's own test pins. ──
    assert _resolve_relative_date("nu", date.today()) is None

    # ── No appointment, no calendar event, no email ──
    result = await db_session.execute(
        select(Appointment).where(Appointment.client_id == sample_client.client_id)
    )
    assert result.scalars().all() == [], convo
    assert calendar_fake.events_created_count == 0, convo
    assert len(sent_emails) == 0, convo

    assert openai_fake.call_count == 0, convo
