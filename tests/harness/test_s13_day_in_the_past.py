"""
FlowzyAI v5.0 - T3b S13 (docs/SCENARII-COMPORTAMENT.md, Grupa 3)

Customer names a date earlier in the current year ("10 august" when today
is the 20th). This is D21's own regression to guard: dateparser's
PREFER_DATES_FROM="future" setting means a bare month+day resolved through
the relative-date path would silently roll forward to next year instead of
being recognised as already past.
`_extract_explicit_calendar_date()` exists specifically to give an explicit
calendar reference ("10 august") a literal, no-rollover reading - this test
is what would catch that guard regressing.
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


@pytest.mark.api
async def test_s13_past_date_does_not_roll_to_next_year(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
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

    # "10 august" - 10 days before today (2026-08-20), same year. Must NOT
    # resolve to 2027-08-10 (the future-rollover regression), and must NOT
    # be the "n-am înțeles" (not-understood) message either.
    t = await convo.send("10 august")

    expected_next_day = _day_phrase_from_entry(MONDAY, is_english=False, capitalize=False)
    expected_msg = get_message("DAY_IN_THE_PAST", "ro").format(next_day=expected_next_day)
    assert t.message == expected_msg, convo
    assert t.message != get_message("DAY_NOT_UNDERSTOOD", "ro"), convo

    state = await convo.booking_state(db_session)
    assert state["day"] is None, convo
    assert state["awaiting_field"] == "day", convo

    assert openai_fake.call_count == 0, convo
