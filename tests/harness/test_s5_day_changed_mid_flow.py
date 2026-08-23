"""
FlowzyAI v5.0 - T3a S5 (docs/SCENARII-COMPORTAMENT.md, Grupa 2)

Customer reaches the time question, then changes their mind about the day
("de fapt miercuri") instead of giving a time. The bot must acknowledge the
new day, drop the stale time, and ask for a time on the NEW day - not echo
the old day, not silently ignore the change.
"""
import pytest

from app.messages import get_message
from app.services.ai_service import _format_times, _day_phrase_from_entry
from tests.harness.conversation import Conversation

TUESDAY = {
    "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
    "slots": ["10:00", "10:30", "11:00"],
}
WEDNESDAY = {
    "date": "2026-08-26", "day_name": "miercuri", "day": 26, "month": "august",
    "slots": ["09:00", "14:00"],
}


@pytest.mark.api
async def test_s5_day_changed_mid_flow_drops_stale_time_and_acks_new_day(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[TUESDAY, WEDNESDAY])

    convo = Conversation(client, sample_client.client_id)
    await convo.run([
        "vreau o programare",
        "Tuns bărbați",
        "Ion Popescu",
        "ion@test.ro",
        "marți",
    ])
    state = await convo.booking_state(db_session)
    assert state["day"] == "2026-08-25", convo
    assert state["awaiting_field"] == "time", convo

    # ── Changes their mind about the day instead of giving a time ──
    t = await convo.send("de fapt miercuri")

    # D-Manual-1 #6: DAY_CHANGED_ACK ends with a period, so ASK_TIME_WITH_SLOTS'
    # own "{day} am liber..." opens a NEW sentence right after it — capitalized,
    # matching generate_booking_message()'s own ASK_TIME_WITH_SLOTS branch. Used
    # to render capitalize=False here (a real inconsistency, fixed this session —
    # see the transcript's "duminică, 25 iulie nu lucrăm." defect, same root cause).
    expected_day_phrase = _day_phrase_from_entry(WEDNESDAY, is_english=False, capitalize=True)
    expected_times = _format_times(WEDNESDAY["slots"], is_english=False)
    expected_ask = get_message("ASK_TIME_WITH_SLOTS", "ro").format(day=expected_day_phrase, times=expected_times)
    expected_msg = get_message("DAY_CHANGED_ACK", "ro") + " " + expected_ask
    assert t.message == expected_msg, convo

    state = await convo.booking_state(db_session)
    assert state["day"] == "2026-08-26", convo
    assert state["time"] is None, convo
    # Other collected fields untouched
    assert state["service"] == "Tuns bărbați", convo
    assert state["name"] == "Ion Popescu", convo
    assert state["email"] == "ion@test.ro", convo

    assert openai_fake.call_count == 0, convo
