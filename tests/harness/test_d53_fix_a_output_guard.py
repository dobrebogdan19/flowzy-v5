"""
FlowzyAI v5.0 - FIX-A (D53): GPT must never confirm a booking.

Real manual-testing transcripts (two of them - see D53):
  1. "consult" -> "luni, 24 august, ora 15" -> "vali, vali.test@test.com"
     against demo_professional_ro. The bot replied with a full booking
     confirmation ("Vă rezerv programarea ... Veți primi un email de
     confirmare ..."). No appointment row, no calendar event, no email.
  2. "consultation" (English) -> "today" -> "ten am". Confirmed for a
     Sunday, when the clinic is closed.

Root cause (verified directly against the real 11-service
demo_professional_ro table, not assumed - see D53): NOT the fuzzy-tier
edit-distance cap the task brief suspected. find_fuzzy_service_guess() is
never even reached from idle phase - it only runs inside the
already-entered collecting-phase SC4 block. The actual break is
find_service_in_message()'s idle-entry use: it's a single-value API that
collapses an ambiguous 2+-way PREFIX match ("consult" prefix-matches BOTH
"consultatie" and "consultatie de urgenta") to None, and is_booking_intent()
alone doesn't fire on a bare service fragment either - so the FSM was never
entered at all and the turn fell through to the idle GPT path.

Layer 1 (below): idle-entry now also checks find_service_candidates() when
the single-value lookup is empty; 2+ candidates enters collecting phase and
asks which, via the exact AMBIGUOUS_SERVICE mechanism SC4 already uses
(T0.6e/D24/D33/D36) - zero GPT calls.

Layer 2 (below): contains_booking_confirmation_language() (ai_service.py)
applied to GPT's raw reply at all three ai_service.chat() call sites in
chat.py, keyed on the REAL _appointment_created_this_turn fact - never on
phase, never on message content. Replaces the old, dead
"# FIX A: False confirmation blocker" that only ever ran when
booking_state.get("phase") was "scheduling"/"collecting" - never "idle",
which is exactly where both real transcripts stayed.
"""
import logging

import pytest
from sqlalchemy import select

from app.messages import get_message
from app.models import Appointment
from app.services.ai_service import contains_booking_confirmation_language
from tests.harness.conversation import Conversation

# Exact copy of clients/demo_professional_ro/config.json's service_durations
# (same fixture data test_manual1_defect3_fuzzy_real_services.py uses) -
# "consultatie" and "consultatie de urgenta" are the pair whose shared
# "consult" prefix is the real defect's own trigger.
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

# The real hallucinated reply from transcript 1, verbatim.
TRANSCRIPT_1_HALLUCINATION = (
    "Vă mulțumesc, domnule Vali! Vă rezerv programarea pentru consultația "
    "de luni, 24 august, la ora 15:00. Veți primi un email de confirmare "
    "la adresa vali.test@test.com."
)


async def _appointment_count(db_session) -> int:
    result = await db_session.execute(select(Appointment))
    return len(result.scalars().all())


# ─── Layer 1: idle-entry now catches an ambiguous prefix ────────────────────

@pytest.mark.api
async def test_consult_prefix_enters_booking_flow_and_asks_which(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    """"consult" prefix-matches two real services - must enter the FSM and
    ask which, exactly like the collecting-phase AMBIGUOUS_SERVICE case
    already does for the same ambiguity found one phase later."""
    sample_client.service_durations = dict(DEMO_PROFESSIONAL_RO_SERVICES)
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    turn = await convo.send("consult")

    assert turn.message == get_message("AMBIGUOUS_SERVICE", "ro").format(
        a="consultatie de urgenta", b="consultatie"
    ), convo
    state = await convo.booking_state(db_session)
    assert state["phase"] == "collecting", convo
    assert state["service"] is None, convo
    assert state["pending_disambiguation"] == ["consultatie de urgenta", "consultatie"], convo
    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_detart_prefix_also_enters_and_asks_which(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    """Second example named in the task brief - same ambiguity shape,
    different service pair ("detartraj" / "detartraj ultrasonic")."""
    sample_client.service_durations = dict(DEMO_PROFESSIONAL_RO_SERVICES)
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    turn = await convo.send("detart")

    assert turn.message == get_message("AMBIGUOUS_SERVICE", "ro").format(
        a="detartraj ultrasonic", b="detartraj"
    ), convo
    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_extrac_prefix_single_match_unaffected_by_layer_1(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    """Regression guard: a prefix with exactly ONE match ("extrac" ->
    "extractie simpla" alone) must keep its existing silent-accept
    behaviour - Layer 1 only changes the 2+-candidate case."""
    sample_client.service_durations = dict(DEMO_PROFESSIONAL_RO_SERVICES)
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    turn = await convo.send("extrac")

    assert "Care serviciu" not in turn.message, convo
    state = await convo.booking_state(db_session)
    assert state["service"] == "extractie simpla", convo
    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_no_match_after_idle_triggered_ambiguity_clears_and_falls_through(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    """The escape hatch (T0.6e) must still hold when the disambiguation was
    triggered from idle rather than from collecting: a reply matching
    neither candidate clears pending_disambiguation and falls through,
    never traps the customer repeating the same question forever."""
    sample_client.service_durations = dict(DEMO_PROFESSIONAL_RO_SERVICES)
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await convo.send("consult")
    turn = await convo.send("nu stiu, ce recomandati?")

    state = await convo.booking_state(db_session)
    assert state.get("pending_disambiguation") in (None, []), convo
    # Must not still be re-asking the same ambiguous pair verbatim - the
    # pending state was cleared, not silently kept.
    assert turn.message != get_message("AMBIGUOUS_SERVICE", "ro").format(
        a="consultatie de urgenta", b="consultatie"
    ), convo


# ─── Layer 2: the output guard, at each of the three GPT call sites ────────

@pytest.mark.api
async def test_idle_path_guard_catches_hallucinated_confirmation(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, caplog
):
    """Transcript 1's own exact hallucinated reply, scripted verbatim.
    "consultation" (English, against an RO client) deliberately does NOT
    prefix-match any real service (Layer 1 is out of scope for it, per the
    task) - this proves Layer 2 alone stops the false confirmation, with
    nothing from Layer 1 helping."""
    sample_client.service_durations = dict(DEMO_PROFESSIONAL_RO_SERVICES)
    await db_session.commit()
    caplog.set_level(logging.ERROR)
    openai_fake.script([TRANSCRIPT_1_HALLUCINATION])

    convo = Conversation(client, sample_client.client_id)
    turn = await convo.send("consultation")

    assert turn.message == get_message("BOOKING_CONFIRMATION_GUARD_REDIRECT", "ro"), convo
    assert "Vă rezerv" not in turn.message, convo
    assert "vali.test@test.com" not in turn.message, convo
    assert openai_fake.call_count == 1, convo
    assert await _appointment_count(db_session) == 0, convo

    guard_errors = [
        r for r in caplog.records
        if r.levelno == logging.ERROR and "D53-GUARD" in r.getMessage()
    ]
    assert guard_errors, "expected an ERROR log for the blocked confirmation:\n" + "\n".join(
        r.getMessage() for r in caplog.records
    )


@pytest.mark.api
async def test_idle_path_guard_catches_confirmation_for_a_closed_day(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    """Transcript 2's own shape: an English customer, a bare "today"/"ten
    am" style request that confirms a booking for a day the clinic is
    closed (sample_client's schedule has sunday: None). The guard must
    catch this exactly the same way, with no dependence on which day GPT
    happened to hallucinate - and no Appointment row can exist afterward,
    since Layer 2 only ever blocks text, it never touches the DB."""
    sample_client.service_durations = dict(DEMO_PROFESSIONAL_RO_SERVICES)
    await db_session.commit()
    openai_fake.script([
        "Thank you! I have booked your consultation for Sunday at 10:00 AM. "
        "You will receive a confirmation email shortly."
    ])

    convo = Conversation(client, sample_client.client_id)
    turn = await convo.send("consultation")

    assert turn.message == get_message("BOOKING_CONFIRMATION_GUARD_REDIRECT", "ro"), convo
    assert "sunday" not in turn.message.lower(), convo
    assert await _appointment_count(db_session) == 0, convo


@pytest.mark.api
async def test_collecting_phase_question_escalation_guard_fires(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, caplog
):
    """Covers app/routers/chat.py's SECOND ai_service.chat() call site
    (collecting-phase QUESTION(other) escalation) - the idle-path test
    above only proves the THIRD. No pre-existing guard covered this site at
    all before D53 (the old "FIX A" block only wrapped the idle/general
    call), so this is a genuine new-coverage test, not a regression pin."""
    sample_client.service_durations = dict(DEMO_PROFESSIONAL_RO_SERVICES)
    await db_session.commit()
    caplog.set_level(logging.ERROR)
    openai_fake.script([
        "Da, avem parcare. Am rezervat deja programarea dumneavoastră, pe curând!"
    ])

    convo = Conversation(client, sample_client.client_id)
    await convo.send("vreau o programare")
    await convo.send("detartraj")
    turn = await convo.send("aveți parcare?")

    assert "am rezervat" not in turn.message.lower(), convo
    assert get_message("BOOKING_CONFIRMATION_GUARD_REDIRECT", "ro") in turn.message, convo
    assert openai_fake.call_count == 1, convo
    assert await _appointment_count(db_session) == 0, convo
    guard_errors = [
        r for r in caplog.records
        if r.levelno == logging.ERROR and "D53-GUARD" in r.getMessage()
    ]
    assert guard_errors, convo


@pytest.mark.api
async def test_scheduling_phase_sc2q_escalation_guard_fires(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, caplog
):
    """Covers the FIRST ai_service.chat() call site (SC2Q - a question
    asked at the confirmation screen). Also had zero guard coverage before
    D53."""
    sample_client.service_durations = dict(DEMO_PROFESSIONAL_RO_SERVICES)
    await db_session.commit()
    caplog.set_level(logging.ERROR)
    calendar_fake.set_slots_available(days=[{
        "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
        "slots": ["10:00", "10:30", "11:00"],
    }])
    openai_fake.script([
        "Da, avem parcare. V-am programat deja, pe curând!"
    ])

    convo = Conversation(client, sample_client.client_id)
    await convo.run([
        "vreau o programare", "detartraj", "Ion Popescu",
        "ion@test.ro", "marți", "10:00",
    ])
    turn = await convo.send("aveți parcare?")

    assert "v-am programat" not in turn.message.lower(), convo
    assert get_message("BOOKING_CONFIRMATION_GUARD_REDIRECT", "ro") in turn.message, convo
    assert openai_fake.call_count == 1, convo
    assert await _appointment_count(db_session) == 0, convo
    guard_errors = [
        r for r in caplog.records
        if r.levelno == logging.ERROR and "D53-GUARD" in r.getMessage()
    ]
    assert guard_errors, convo


@pytest.mark.api
async def test_guard_does_not_fire_on_a_real_fsm_confirmation(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails,
    freeze_today, monkeypatch,
):
    """The assertion that proves the guard isn't too broad: a genuine,
    Python-authored FINAL_CONFIRMATION ("Vă rezerv ... Confirmați?") contains
    "Vă rezerv" - one of the guard's own trigger phrases. It must pass
    through completely untouched, because it never goes through GPT at all
    (D5) - AIService.chat is monkeypatched to raise if called, same
    technique test_t07_defects.py's TestD5ZeroGptCallsPreserved uses."""
    from datetime import date

    from app.services.ai_service import AIService

    async def _fail_if_called(*args, **kwargs):
        raise AssertionError("AIService.chat() was called for a clean booking")

    monkeypatch.setattr(AIService, "chat", _fail_if_called)

    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = dict(DEMO_PROFESSIONAL_RO_SERVICES)
    await db_session.commit()
    calendar_fake.set_slots_available(days=[{
        "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
        "slots": ["10:00", "10:30", "11:00"],
    }])

    convo = Conversation(client, sample_client.client_id)
    confirm_turn = await convo.run([
        "vreau o programare", "detartraj", "Ion Popescu",
        "ion@test.ro", "marți", "10:00",
    ])
    confirm = confirm_turn[-1]
    # FINAL_CONFIRMATION reaching the customer verbatim, unblocked, IS the
    # assertion - if the guard were scoped too broadly (e.g. against the
    # final response string instead of GPT's raw output) this would have
    # been replaced with BOOKING_CONFIRMATION_GUARD_REDIRECT instead.
    assert "vă rezerv" in confirm.message.lower(), convo
    assert confirm.message != get_message("BOOKING_CONFIRMATION_GUARD_REDIRECT", "ro"), convo

    final = await convo.send("da")
    assert final.data["appointment_created"] is True, convo
    # AFTER_BOOKING_DEFAULT wording must also pass through untouched.
    assert final.message != get_message("BOOKING_CONFIRMATION_GUARD_REDIRECT", "ro"), convo
    assert await _appointment_count(db_session) == 1, convo


# ─── Full transcript replay: never a bare claim ─────────────────────────────

@pytest.mark.api
async def test_transcript_1_sequence_never_ends_in_a_bare_confirmation(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    """The exact three messages from transcript 1, replayed verbatim
    against the fixed code. Whatever the outcome (a real FSM confirmation
    backed by a real row, or a redirect/re-ask), no turn's message may
    contain booking-confirmation language unless that same turn's
    appointment_created is True."""
    sample_client.service_durations = dict(DEMO_PROFESSIONAL_RO_SERVICES)
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await convo.send("consult")
    await convo.send("luni, 24 august, ora 15")
    await convo.send("vali, vali.test@test.com")

    for turn in convo.turns:
        if contains_booking_confirmation_language(turn.message):
            assert turn.data.get("appointment_created") is True, (
                f"turn {turn.index} contains confirmation language with no "
                f"real appointment:\n{convo}"
            )

    assert await _appointment_count(db_session) == 0, convo
    assert openai_fake.call_count == 0, convo


# ─── Structural hole-check: every ai_service.chat() call site is guarded ───

def test_every_ai_service_chat_call_site_is_guarded():
    """D53's own review note: a guard with a hole is not a guard. Rather
    than trust "there are three sites, I wrapped three", this reads
    app/routers/chat.py's actual source and asserts the two counts match -
    a future GPT call site added without a paired guard call fails this
    test immediately, regardless of line numbers or how many sites exist by
    then."""
    import inspect
    import app.routers.chat as chat_module

    src = inspect.getsource(chat_module)
    # "await ai_service.chat(" (not the bare substring "ai_service.chat(")
    # so this only counts real invocations, not the several comments/
    # docstrings in this file that mention "ai_service.chat()" in prose.
    chat_call_count = src.count("await ai_service.chat(")
    # Likewise: only actual calls ("_apply_confirmation_guard(" immediately
    # followed by real arguments on the next non-blank token), not the
    # `def _apply_confirmation_guard(` line or its docstring's own mentions
    # of the name. The def line is the only site with "def " right before
    # it; every call site is "= _apply_confirmation_guard(".
    guard_invocations = src.count("= _apply_confirmation_guard(")
    assert chat_call_count == 3, (
        f"expected exactly 3 ai_service.chat() call sites (verified via grep "
        f"during D53), found {chat_call_count} - update this test AND make "
        f"sure the new site is guarded before changing the number"
    )
    assert guard_invocations == chat_call_count, (
        f"{chat_call_count} ai_service.chat() call sites but only "
        f"{guard_invocations} _apply_confirmation_guard() calls - at least "
        f"one GPT call site is unguarded"
    )
