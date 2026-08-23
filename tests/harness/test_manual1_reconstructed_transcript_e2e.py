"""
FlowzyAI v5.0 - FIX-MANUAL-1, end-to-end replay

IMPORTANT LIMITATION, reported rather than hidden: the task's own "THE
TRANSCRIPT" section was not filled in for this session (its placeholder
line, "[lipește aici conversația exact cum ai trimis-o]", was left
verbatim rather than replaced with the actual pasted conversation). What
exists is the set of exact quotes embedded in each of the nine defect
write-ups. This test chains those quotes into ONE plausible ordered
conversation against demo_professional_ro's real 11-service table and date
context (2026-08-23) - it is a reconstruction from the quoted fragments,
NOT a verbatim replay of the original session. Where the fragments don't
specify an exact preceding state (e.g. what field was pending when "am alt
email" was sent), the most defect-consistent state is chosen and stated
explicitly in a comment.

Each defect is also covered by its own, more tightly-scoped test file
(test_manual1_defect{N}_*.py) - this file exists for the task's own
"assert the whole transcript replays without any of the nine defects
recurring" requirement, at the fidelity that's actually available.
"""
from datetime import date

import pytest

from app.messages import get_message
from tests.harness.conversation import Conversation

DEMO_PROFESSIONAL_RO_SERVICES = {
    "consultatie": 30,
    "consultatie de urgenta": 30,
    "detartraj": 45,
    "detartraj ultrasonic": 60,
    "albire profesionala": 90,
    "plomba simpla": 45,
    "plomba medie": 60,
    "extractie simpla": 30,
    "tratament de canal": 90,
    "coroana ceramica": 60,
    "implant dentar": 120,
}

TODAY = date(2026, 8, 23)
MONDAY = {
    "date": "2026-08-24", "day_name": "luni", "day": 24, "month": "august",
    "slots": ["09:00", "09:30"],
}
TUESDAY = {
    "date": "2026-09-08", "day_name": "marți", "day": 8, "month": "septembrie",
    "slots": ["10:00"],
}


@pytest.mark.api
async def test_reconstructed_transcript_no_defect_recurs(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    freeze_today(TODAY)
    sample_client.service_durations = dict(DEMO_PROFESSIONAL_RO_SERVICES)
    await db_session.commit()
    calendar_fake.set_slots_available(days=[MONDAY, TUESDAY])
    # GPT is only reached for the idle-phase crown question (Defect 2) - one
    # scripted reply, using ONLY real services, proving the anti-invention
    # prompt is in force rather than proving GPT obeys it (the fake can't
    # test that on its own).
    openai_fake.script([
        "Nu am informația asta. Vă pot spune ce servicii avem, sau ne puteți "
        "suna la 0721 234 567."
    ])

    convo = Conversation(client, sample_client.client_id)

    # ── Defect 2: idle-phase question about a non-existent service.
    #    ("alta coroana ai?" itself is skipped here - it contains "coroana",
    #    a real substring of "coroana ceramica", so find_service_in_message()
    #    now (correctly) reads it as implicit booking intent rather than a
    #    question; verified directly in test_manual1_defect2's own file.
    #    "aveti coroane din zirconiu?" avoids that collision.) ──
    t1 = await convo.send("aveti coroane din zirconiu?")
    assert openai_fake.call_count == 1, convo
    assert "zirconiu" not in t1.message.lower(), convo

    # ── Defect 1: greeting formality is a prompt/config property (see
    #    test_manual1_defect1), not something this HTTP-level replay can
    #    observe once a real conversation is already underway - skipped
    #    here by design, not by oversight. ──

    await convo.send("vreau o programare")

    # ── Defect 3: "coroane" (plural) must guess "coroana ceramica". ──
    t2 = await convo.send("coroane")
    assert t2.message == get_message("SERVICE_GUESS_CONFIRM", "ro").format(
        service="coroana ceramica"
    ), convo
    await convo.send("da")
    state = await convo.booking_state(db_session)
    assert state["service"] == "coroana ceramica", convo

    await convo.send("Ion Popescu")

    # ── Defect 4: a syntactically invalid address gets the formal
    #    INVALID_EMAIL text, not the transcript's own informal one. ──
    t3 = await convo.send("nu e valid asta@")
    assert t3.message == get_message("INVALID_EMAIL", "ro"), convo
    assert "ce email ai" not in t3.message.lower(), convo

    await convo.send("ion@exemplu.ro")

    # ── Defect 5: bare day number resolving into the past asks which month. ──
    t4 = await convo.send("12")
    assert t4.message == get_message("ASK_WHICH_MONTH", "ro"), convo

    # ── Defect 6: "25+7" must not resolve to a confidently wrong date. ──
    t5 = await convo.send("25+7")
    assert t5.message == get_message("DAY_NOT_UNDERSTOOD", "ro"), convo
    assert "iulie" not in t5.message.lower(), convo

    # ── Defect 7: a bare month name asks which day, not beyond-window. ──
    t6 = await convo.send("august")
    assert t6.message == get_message("ASK_DAY_IN_MONTH", "ro").format(month="august"), convo

    # Resolve to a real day/time so the conversation can reach confirmation.
    await convo.send("luni")
    await convo.send("09:00")
    state = await convo.booking_state(db_session)
    assert state["phase"] == "scheduling", convo

    # ── Defect 8: announce-then-address email correction, two messages. ──
    t7 = await convo.send("am alt email")
    assert t7.message == get_message("ASK_EMAIL", "ro"), convo
    t8 = await convo.send("dobrebogdan696@")
    assert t8.message == get_message("INVALID_EMAIL", "ro"), convo
    assert t8.message != get_message("DAY_NOT_UNDERSTOOD", "ro"), convo
    t9 = await convo.send("dobrebogdan696@gmail.com")
    assert "dobrebogdan696@gmail.com" in t9.message, convo

    final = await convo.send("da")
    assert final.data["appointment_created"] is True, convo
    assert sent_emails[0]["to"] == "dobrebogdan696@gmail.com", convo

    # ── Defect 9 is a same-reply duplication, only reachable while GPT is
    #    answering a mid-booking question (see test_manual1_defect9) - not
    #    naturally part of this particular reconstructed sequence, since
    #    the only GPT call above (turn 1) happens before a service exists
    #    to have a "pending field" duplicated against. Covered on its own. ──

    # Exactly one GPT call for the whole conversation - every other turn
    # above is a Python short-circuit.
    assert openai_fake.call_count == 1, convo
