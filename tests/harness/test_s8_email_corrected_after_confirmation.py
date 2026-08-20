"""
FlowzyAI v5.0 - T3a S8 (docs/SCENARII-COMPORTAMENT.md, Grupa 2)

Customer reaches FINAL_CONFIRMATION, then corrects the email ("stai,
emailul e ion.corect@exemplu.ro"). The bot must acknowledge, re-display the
confirmation with the new email, and must not book under the old address.

Investigated as T3a.5's own Defect 2 before writing this test, per the
task's explicit "verify, don't assume" instruction. Finding: this exact
message is NOT a simple affirmation (`_is_simple_affirmation` requires the
first word to be an affirmation word - "stai" isn't one), so it never
reaches SC-CONFIRM's affirmation branch (the one Session 12's original
Finding and T0.6d's fix were about) at all - it takes SC2's own,
independent path, which already had its own T0.7-era email-correction
check. Reproduced directly: already worked correctly before this session
touched anything. No code change was needed for S8 itself; this test is
the proof, written as part of the same task that fixed S7 and S10.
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
async def test_s8_email_corrected_after_confirmation_is_reconfirmed(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    # T3d.5 (D38): see test_s1's own comment - same hardcoded DAY_ENTRY date.
    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[DAY_ENTRY])

    convo = Conversation(client, sample_client.client_id)
    await convo.run([
        "vreau o programare",
        "Tuns bărbați",
        "Ion Popescu",
        "ion@exemplu.ro",
        "marți",
        "10:00",
    ])
    state = await convo.booking_state(db_session)
    assert state["phase"] == "scheduling", convo
    assert state["email"] == "ion@exemplu.ro", convo

    # ── Corrects the email after seeing FINAL_CONFIRMATION ──
    t = await convo.send("stai, emailul e ion.corect@exemplu.ro")

    expected_day = _day_phrase_from_entry(DAY_ENTRY, is_english=False, capitalize=False)
    expected_ack = get_message("EMAIL_CHANGED_MID_FLOW", "ro").format(email="ion.corect@exemplu.ro")
    expected_confirmation = (
        get_message("FINAL_CONFIRMATION", "ro").format(
            service="Tuns bărbați", day=expected_day, time="10:00", name="Ion Popescu",
        ) + " " + get_message("FINAL_CONFIRMATION_EMAIL_LINE", "ro").format(email="ion.corect@exemplu.ro")
    )
    assert t.message == expected_ack + " " + expected_confirmation, convo

    state = await convo.booking_state(db_session)
    assert state["email"] == "ion.corect@exemplu.ro", convo
    assert state["phase"] == "scheduling", convo
    assert t.data.get("appointment_created") is not True, convo

    # ── Confirms with "da" - must book under the CORRECTED email ──
    t2 = await convo.send("da")
    assert t2.data["appointment_created"] is True, convo
    assert sent_emails[0]["to"] == "ion.corect@exemplu.ro", convo

    assert openai_fake.call_count == 0, convo
