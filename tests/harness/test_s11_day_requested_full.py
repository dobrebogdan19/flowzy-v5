"""
FlowzyAI v5.0 - T3b S11 (docs/SCENARII-COMPORTAMENT.md, Grupa 3)

Customer already picked a day, then - instead of giving a time - names a
DIFFERENT day that turns out to have no free slots. `get_next_available_days()`
never returns a full day (a real Google Calendar integration only reports
days it actually has room on), so "full" has to be established
independently here: the fake's available_days list simply omits the
requested date, while a LATER date in the same scanned window is present -
that shape is what makes resolve_day_outcome() classify it as FULL rather
than BEYOND_WINDOW (which is the "requested date is past available_days[-1]"
case, S14's scenario, not this one).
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
# 2026-08-25 (Tuesday) is deliberately NOT in this list - it's a real
# open weekday per sample_client.schedule and it sits chronologically
# BEFORE the next listed day below, so it reads as "full", not
# "beyond the scanned window".
WEDNESDAY = {
    "date": "2026-08-26", "day_name": "miercuri", "day": 26, "month": "august",
    "slots": ["14:00", "14:30"],
}


@pytest.mark.api
async def test_s11_full_day_requested_instead_of_time_keeps_old_day(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()

    # Sanity check on the fixture's own shape, per the task's explicit
    # instruction: Tuesday 2026-08-25 is a real open weekday (sample_client's
    # schedule has no closed weekdays Mon-Fri) and falls chronologically
    # between the two listed available days (<=  the window's last day) -
    # exactly what makes it "full" rather than "beyond window".
    _requested = date(2026, 8, 25)
    assert _requested.weekday() == 1  # Tuesday
    assert MONDAY["date"] < _requested.isoformat() < WEDNESDAY["date"]

    calendar_fake.set_slots_available(days=[MONDAY, WEDNESDAY])

    convo = Conversation(client, sample_client.client_id)
    await convo.run([
        "vreau o programare",
        "Tuns bărbați",
        "Ion Popescu",
        "ion@test.ro",
        "luni",
    ])
    state = await convo.booking_state(db_session)
    assert state["day"] == "2026-08-24", convo
    assert state["awaiting_field"] == "time", convo

    # ── Instead of a time, names a different day that turns out full ──
    t = await convo.send("25 august")

    # D-Manual-1 #6: {day} opens DAY_REQUESTED_FULL's sentence, so it is
    # capitalized - {next_day} below stays lowercase (mid-sentence).
    expected_full_day = _day_phrase_from_entry(_synthetic_day_entry(_requested), is_english=False, capitalize=True)
    expected_next_day = _day_phrase_from_entry(WEDNESDAY, is_english=False, capitalize=False)
    expected_msg = get_message("DAY_REQUESTED_FULL", "ro").format(
        day=expected_full_day, next_day=expected_next_day, first_slot=WEDNESDAY["slots"][0],
    )
    assert t.message == expected_msg, convo

    state = await convo.booking_state(db_session)
    # The OLD day (Monday, already selected) must survive untouched.
    assert state["day"] == "2026-08-24", convo
    assert state["awaiting_field"] == "time", convo
    assert state["service"] == "Tuns bărbați", convo
    assert state["name"] == "Ion Popescu", convo
    assert state["email"] == "ion@test.ro", convo

    assert openai_fake.call_count == 0, convo
