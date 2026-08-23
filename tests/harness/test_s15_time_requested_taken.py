"""
FlowzyAI v5.0 - T3b S15 (docs/SCENARII-COMPORTAMENT.md, Grupa 3)

Customer asks for a time not in the day's slots. The table requires BOTH
the nearest free time AND the full list in the same reply
("TIME_REQUESTED_TAKEN + cea mai apropiată liberă + lista completă") - of
chat.py's two "time not in slots" short-circuits, only the `_rejected_time`
one (fires when the nearest slot is more than 3h away, `_nearest_slot()`'s
own cutoff) appends the full ASK_TIME_WITH_SLOTS list; the other
(`proposed_time`, a near-miss) renders only the nearest and asks to
confirm it, with no list. This test uses a request far enough from every
slot (irregular spacing, so the >4-slot summary names three literal slots
rather than synthesizing a range boundary) to land on the `_rejected_time`
path the table describes.
"""
import re

import pytest

from app.messages import get_message
from app.services.ai_service import _day_phrase_from_entry, _format_times
from tests.harness.conversation import Conversation

# Irregular spacing (30/45/45/120 min gaps) - _format_times() takes the
# "first three + a few more" branch for >4 slots here, not the "range"
# branch (which synthesizes an end-of-range boundary that is not itself a
# bookable slot - the wrong fixture shape for an anti-invention check).
MONDAY = {
    "date": "2026-08-24", "day_name": "luni", "day": 24, "month": "august",
    "slots": ["09:00", "09:30", "10:15", "11:00", "13:00"],
}
REQUESTED_TIME = "20:00"  # >3h from every slot (nearest is 13:00, 420 min away)


@pytest.mark.api
async def test_s15_time_taken_shows_nearest_and_full_list_no_invention(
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
        "luni",
    ])
    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "time", convo

    t = await convo.send(f"la ora {REQUESTED_TIME}")

    # D-Manual-1 #6: ASK_TIME_WITH_SLOTS opens a new sentence right after
    # TIME_REQUESTED_TAKEN's own question mark — capitalized.
    expected_day = _day_phrase_from_entry(MONDAY, is_english=False, capitalize=True)
    expected_times = _format_times(MONDAY["slots"], is_english=False)
    # The full list is a summary (first three + "și încă câteva ore"), not
    # every slot named individually - confirms it went through
    # _format_times() rather than a raw ", ".join(slots) dump.
    assert expected_times == "la 09:00, 09:30, 10:15 și încă câteva ore"
    expected_msg = (
        get_message("TIME_REQUESTED_TAKEN", "ro").format(time=REQUESTED_TIME, nearest="13:00")
        + " "
        + get_message("ASK_TIME_WITH_SLOTS", "ro").format(day=expected_day, times=expected_times)
    )
    assert t.message == expected_msg, convo

    # Anti-invention: every HH:MM token in the reply is either the
    # customer's own echoed-back request (not a claim of availability) or
    # an actual slot from that day - never a fabricated "available" time.
    tokens = re.findall(r'\b\d{2}:\d{2}\b', t.message)
    assert tokens, "expected at least one time token in the reply"
    for tok in tokens:
        assert tok == REQUESTED_TIME or tok in MONDAY["slots"], (
            f"{tok!r} reads as available but is not in day_slots: {t.message!r}"
        )

    state = await convo.booking_state(db_session)
    assert state["time"] is None, convo
    assert state["day"] == "2026-08-24", convo

    assert openai_fake.call_count == 0, convo
