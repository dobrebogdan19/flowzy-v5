"""
FlowzyAI v5.0 - FIX-MANUAL-1 Defects 5, 6, 7 (date resolution)

All three transcript defects share resolve_day_outcome()/
build_day_outcome_message() (app/services/ai_service.py) and are exercised
through the same collecting-phase "awaiting day" state, frozen to the
transcript's own date (2026-08-23).

  #5: a bare day number ("12") with no month, resolving into the past, must
      ask which month rather than reporting DAY_IN_THE_PAST.
  #6: "25+7" must not be confidently misread as 25 July (dateparser reading
      "+" as a day/month separator) - must be DAY_NOT_UNDERSTOOD.
  #7: a bare month name ("august") is an incomplete date, not a request
      beyond the booking window.
"""
from datetime import date

import pytest

from app.messages import get_message
from app.services.ai_service import _day_phrase_from_entry
from tests.harness.conversation import Conversation

TODAY = date(2026, 8, 23)  # matches the manual-testing transcript's own date
MONDAY = {
    "date": "2026-08-24", "day_name": "luni", "day": 24, "month": "august",
    "slots": ["09:00", "09:30"],
}
TUESDAY = {
    "date": "2026-09-08", "day_name": "marți", "day": 8, "month": "septembrie",
    "slots": ["10:00"],
}


async def _reach_awaiting_day(convo, calendar_fake, days):
    calendar_fake.set_slots_available(days=days)
    await convo.run(["vreau o programare", "Tuns bărbați", "Ion Popescu", "ion@test.ro"])


@pytest.mark.api
async def test_defect5_bare_day_number_past_asks_which_month(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    freeze_today(TODAY)
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await _reach_awaiting_day(convo, calendar_fake, [MONDAY, TUESDAY])
    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "day", convo

    # "12" - bare day number, no month. 12 August already passed (today is
    # the 23rd) - must NOT be silently read as "12 August, in the past".
    turn = await convo.send("12")

    assert turn.message == get_message("ASK_WHICH_MONTH", "ro"), convo
    assert turn.message != get_message("DAY_IN_THE_PAST", "ro").format(
        next_day=_day_phrase_from_entry(MONDAY, is_english=False, capitalize=False)
    ), convo
    state = await convo.booking_state(db_session)
    assert state["day"] is None, convo
    assert state["awaiting_field"] == "day", convo
    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_defect5_bare_day_number_future_still_matches_normally(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    """Regression guard for #5's own explicit boundary: a bare number that
    resolves into the FUTURE in the current month keeps working exactly as
    before - only the past case changes."""
    freeze_today(TODAY)
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await _reach_awaiting_day(convo, calendar_fake, [MONDAY, TUESDAY])

    turn = await convo.send("24")

    state = await convo.booking_state(db_session)
    assert state["day"] == "2026-08-24", convo
    assert state["awaiting_field"] == "time", convo
    assert turn.message != get_message("ASK_WHICH_MONTH", "ro"), convo
    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_defect6_plus_sign_is_not_understood_not_a_wrong_date(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    freeze_today(TODAY)
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await _reach_awaiting_day(convo, calendar_fake, [MONDAY, TUESDAY])

    # "25+7" - dateparser used to read "+" as a separator like "/" or ".",
    # confidently (and wrongly) resolving to 25 July.
    turn = await convo.send("25+7")

    assert turn.message == get_message("DAY_NOT_UNDERSTOOD", "ro"), convo
    assert "iulie" not in turn.message.lower(), turn.message
    state = await convo.booking_state(db_session)
    assert state["day"] is None, convo
    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_defect6_closed_weekday_day_capitalized_sentence_initial(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    """The transcript's own second half of Defect 6: the closed-weekday
    reply rendered the sentence-initial weekday lowercase ("duminică, 25
    iulie nu lucrăm."). Reproduced here via a real closed Sunday against
    sample_client's own schedule (which has no Sunday hours at all)."""
    freeze_today(date(2026, 8, 17))  # Monday, one week before the target Sunday
    sample_client.service_durations = {"Tuns bărbați": 30}
    assert sample_client.schedule["sunday"] is None
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await _reach_awaiting_day(convo, calendar_fake, [MONDAY])

    turn = await convo.send("duminică")

    assert turn.message.startswith("Duminică,"), turn.message
    assert "nu lucrăm" in turn.message, turn.message
    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_defect7_bare_month_name_asks_which_day(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    freeze_today(TODAY)
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await _reach_awaiting_day(convo, calendar_fake, [MONDAY, TUESDAY])

    # "august" - the CURRENT month, bare, no day. Must not be treated as a
    # request beyond the booking window.
    turn = await convo.send("august")

    assert turn.message == get_message("ASK_DAY_IN_MONTH", "ro").format(month="august"), convo
    assert "Momentan pot face" not in turn.message, turn.message  # DAY_BEYOND_WINDOW wording
    state = await convo.booking_state(db_session)
    assert state["day"] is None, convo
    assert state["awaiting_field"] == "day", convo
    assert openai_fake.call_count == 0, convo
