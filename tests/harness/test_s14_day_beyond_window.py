"""
FlowzyAI v5.0 - T3b S14 (docs/SCENARII-COMPORTAMENT.md, Grupa 3)

Customer names a date well beyond the calendar fake's scanned window. The
window is set explicitly (two days, ending 2026-08-25) so the expected
{last_day} is known ahead of time - then asserted against
available_days[-1] computed at runtime, not a hardcoded day count, per the
task's own instruction. The requested date (2026-09-15) is deliberately a
real open weekday (Tuesday) so this cannot be mistaken for the
closed-weekday outcome (S12) - being beyond the window is the only reason
it fails.
"""
import pytest
from datetime import date

from app.messages import get_message
from app.services.ai_service import _day_phrase_from_entry
from tests.harness.conversation import Conversation

MONDAY = {
    "date": "2026-08-24", "day_name": "luni", "day": 24, "month": "august",
    "slots": ["09:00", "09:30"],
}
TUESDAY = {
    "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
    "slots": ["10:00", "10:30"],
}


@pytest.mark.api
async def test_s14_date_beyond_window_shows_real_last_day_and_phone(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    # A narrow, explicit window - only these two days are "available".
    calendar_fake.set_slots_available(days=[MONDAY, TUESDAY])

    convo = Conversation(client, sample_client.client_id)
    await convo.run([
        "vreau o programare",
        "Tuns bărbați",
        "Ion Popescu",
        "ion@test.ro",
    ])
    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "day", convo

    # 2026-09-15 is a real open Tuesday (not closed), well past the
    # window's own last day (2026-08-25) - beyond-window, not full,
    # not closed-weekday.
    requested = date(2026, 9, 15)
    assert requested.weekday() == 1  # Tuesday - open per schedule
    assert requested.isoformat() > TUESDAY["date"]

    t = await convo.send("15 septembrie")

    expected_last_day = _day_phrase_from_entry(TUESDAY, is_english=False, capitalize=False)
    expected_phone = (sample_client.contact or {}).get("phone", "")
    assert expected_phone, "fixture must have a real phone to assert against"
    expected_msg = get_message("DAY_BEYOND_WINDOW", "ro").format(
        last_day=expected_last_day, phone=expected_phone,
    )
    assert t.message == expected_msg, convo
    assert expected_phone in t.message, convo

    state = await convo.booking_state(db_session)
    assert state["day"] is None, convo
    assert state["awaiting_field"] == "day", convo

    assert openai_fake.call_count == 0, convo
