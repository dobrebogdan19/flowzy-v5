"""
FlowzyAI v5.0 - FIX-MANUAL-1 Defect 8

Manual-testing transcript, at FINAL_CONFIRMATION: customer sends "am alt
email" (announces intent, no address yet) - the bot re-rendered the
unchanged confirmation, ignoring it. Then "dobrebogdan696@" (the new,
syntactically invalid address) - read as a date attempt ("Nu am înțeles
ziua."), not an email.

S7/S8 already prove email correction works when the new address arrives in
the SAME message as the correction. A human announces first, then types -
this is the two-message case S7/S8's own fixtures never exercised.
"""
from datetime import date

import pytest

from app.messages import get_message
from app.services.ai_service import _day_phrase_from_entry
from tests.harness.conversation import Conversation

DAY_ENTRY = {
    "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
    "slots": ["10:00", "10:30", "11:00"],
}


@pytest.mark.api
async def test_announce_then_address_two_messages_reconfirms(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[DAY_ENTRY])

    convo = Conversation(client, sample_client.client_id)
    await convo.run([
        "vreau o programare", "Tuns bărbați", "Ion Popescu",
        "ion@exemplu.ro", "marți", "10:00",
    ])
    state = await convo.booking_state(db_session)
    assert state["phase"] == "scheduling", convo
    assert state["email"] == "ion@exemplu.ro", convo

    # ── Turn 1: announces intent, no address yet — must be acknowledged,
    #    not ignored (the transcript's own bug: confirmation re-rendered
    #    unchanged, as if nothing was said). ──
    t1 = await convo.send("am alt email")
    assert t1.message == get_message("ASK_EMAIL", "ro"), convo
    state = await convo.booking_state(db_session)
    assert state["email"] == "ion@exemplu.ro", convo  # unchanged so far
    assert state["phase"] == "scheduling", convo

    # ── Turn 2: the new address alone — must be read as an email, not a
    #    date, even though it's syntactically invalid. ──
    t2 = await convo.send("dobrebogdan696@")
    assert t2.message == get_message("INVALID_EMAIL", "ro"), convo
    assert t2.message != get_message("DAY_NOT_UNDERSTOOD", "ro"), convo

    # ── Turn 3: a real address — captured, confirmation re-shown. ──
    t3 = await convo.send("dobrebogdan696@gmail.com")
    expected_day = _day_phrase_from_entry(DAY_ENTRY, is_english=False, capitalize=False)
    expected_ack = get_message("EMAIL_CHANGED_MID_FLOW", "ro").format(email="dobrebogdan696@gmail.com")
    expected_confirmation = (
        get_message("FINAL_CONFIRMATION", "ro").format(
            service="Tuns bărbați", day=expected_day, time="10:00", name="Ion Popescu",
        ) + " " + get_message("FINAL_CONFIRMATION_EMAIL_LINE", "ro").format(email="dobrebogdan696@gmail.com")
    )
    assert t3.message == expected_ack + " " + expected_confirmation, convo
    state = await convo.booking_state(db_session)
    assert state["email"] == "dobrebogdan696@gmail.com", convo
    assert state["phase"] == "scheduling", convo

    # ── Confirms — must book under the corrected address. ──
    t4 = await convo.send("da")
    assert t4.data["appointment_created"] is True, convo
    assert sent_emails[0]["to"] == "dobrebogdan696@gmail.com", convo

    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_announce_intent_does_not_fire_for_unrelated_abort_phrase(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    """D52's own risk check: "schimb"/"altul" are already claimed by
    _is_abort() (cancels the WHOLE booking) - the email-change-intent
    detector deliberately excludes those words so the two mechanisms never
    compete for the same message."""
    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[DAY_ENTRY])

    convo = Conversation(client, sample_client.client_id)
    await convo.run([
        "vreau o programare", "Tuns bărbați", "Ion Popescu",
        "ion@exemplu.ro", "marți", "10:00",
    ])

    t = await convo.send("vreau sa schimb serviciul")
    # Whatever _is_abort()'s own existing behavior is, it must not be the
    # email-correction ask — the two must not collide.
    assert t.message != get_message("ASK_EMAIL", "ro"), convo
