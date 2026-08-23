"""
FlowzyAI v5.0 - T3b S12 (docs/SCENARII-COMPORTAMENT.md, Grupa 3)

Customer asks for Sunday - a day sample_client is closed per its own
`schedule` (both saturday and sunday are `None`). The {next_day} rendered
must be the real, schedule-grounded next open day (available_days[0]) -
not an invented placeholder - which is what "programul real al firmei"
means here: DAY_OUTSIDE_WORKING_HOURS has no separate hours-listing
placeholder of its own (only {day}/{next_day}), so "the real schedule, not
an invented one" is proven by asserting {next_day} against the actual
available_days[0] entry the fake produced, computed through the same
private helper every other test in this suite uses, not hand-typed.
"""
import pytest
from datetime import date

from app.messages import get_message
from app.services.ai_service import _day_phrase_from_entry, _synthetic_day_entry
from tests.harness.conversation import Conversation

MONDAY = {
    "date": "2026-08-24", "day_name": "luni", "day": 24, "month": "august",
    "slots": ["09:00", "09:30"],
}


@pytest.mark.api
async def test_s12_closed_sunday_shows_real_next_open_day(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    # Finding (Session 46/T6.5, BACKEND-STATE.md): this test used to rely on
    # the real wall clock to make "duminică" resolve to the hardcoded
    # 2026-08-23 below - true only while "today" was still before that date.
    # Frozen to the Monday one week prior so "duminică" (next Sunday,
    # future-preferring) always resolves to 2026-08-23 regardless of when
    # this test actually runs. Same mechanism as T3d.5 (D38).
    freeze_today(date(2026, 8, 17))
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    assert sample_client.schedule["sunday"] is None, "fixture must model a real closed day"
    calendar_fake.set_slots_available(days=[MONDAY])

    convo = Conversation(client, sample_client.client_id)
    await convo.run([
        "vreau o programare",
        "Tuns bărbați",
        "Ion Popescu",
        "ion@test.ro",
    ])
    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "day", convo
    assert state["day"] is None, convo

    t = await convo.send("duminică")

    requested_sunday = date(2026, 8, 23)
    assert requested_sunday.weekday() == 6  # Sunday
    # D-Manual-1 #6: {day} opens DAY_OUTSIDE_WORKING_HOURS's sentence, so it
    # is capitalized - {next_day} below stays lowercase (mid-sentence).
    expected_day = _day_phrase_from_entry(_synthetic_day_entry(requested_sunday), is_english=False, capitalize=True)
    expected_next_day = _day_phrase_from_entry(MONDAY, is_english=False, capitalize=False)
    expected_msg = get_message("DAY_OUTSIDE_WORKING_HOURS", "ro").format(day=expected_day, next_day=expected_next_day)
    assert t.message == expected_msg, convo

    state = await convo.booking_state(db_session)
    assert state["day"] is None, convo
    assert state["awaiting_field"] == "day", convo

    assert openai_fake.call_count == 0, convo
