"""
FlowzyAI v5.0 - D53 (FIX-A) Layer 2: unit tests for the output guard itself.

Pure function tests, no DB/HTTP - prove the guard's pass/block decision is
driven strictly by the `appointment_created` argument (a real fact the
caller must supply), never inferred from phase or from anything in the
reply text beyond whether it contains confirmation language. This is the
contract Dobre's review specifically asked be tested directly: a change
that later wires a new appointment-creation path to this guard incorrectly
(hardcodes False, or forgets to pass the real flag) is exactly what these
tests would catch - they pin the CONTRACT, not today's three call sites'
line numbers (those are covered separately, by the structural grep-based
test in tests/harness/test_d53_fix_a_output_guard.py).
"""
import logging

from app.messages import get_message
from app.routers.chat import _apply_confirmation_guard
from app.services.ai_service import contains_booking_confirmation_language


def test_confirmation_phrases_detected_ro_and_en():
    assert contains_booking_confirmation_language("Vă rezerv programarea dumneavoastră.")
    assert contains_booking_confirmation_language("Am rezervat deja, pe curând!")
    assert contains_booking_confirmation_language("V-am programat pentru mâine.")
    assert contains_booking_confirmation_language("Programarea este confirmată.")
    assert contains_booking_confirmation_language("Vă așteptăm la ora 15:00.")
    assert contains_booking_confirmation_language("Veți primi un email de confirmare.")
    assert contains_booking_confirmation_language("Am notat programarea dumneavoastră.")
    assert contains_booking_confirmation_language("I've booked your appointment.")
    assert contains_booking_confirmation_language("You will receive a confirmation email shortly.")
    assert contains_booking_confirmation_language("We'll see you at 3pm!")


def test_ordinary_replies_do_not_trigger_the_detector():
    assert not contains_booking_confirmation_language("Ce serviciu doriți?")
    assert not contains_booking_confirmation_language("What service would you like?")
    assert not contains_booking_confirmation_language("Vă pot programa acum. Pentru ce serviciu doriți programare?")
    assert not contains_booking_confirmation_language("Da, avem parcare gratuită.")


def test_guard_blocks_confirmation_language_when_no_appointment_was_created(caplog):
    caplog.set_level(logging.ERROR)
    result = _apply_confirmation_guard(
        "Vă rezerv programarea, pe curând!", "ro",
        appointment_created=False,
        client_id="test_client", session_id="sess-1", phase="idle",
    )
    assert result == get_message("BOOKING_CONFIRMATION_GUARD_REDIRECT", "ro")
    assert any("D53-GUARD" in r.getMessage() for r in caplog.records), (
        "expected an ERROR log line naming the guard, got:\n"
        + "\n".join(r.getMessage() for r in caplog.records)
    )


def test_guard_passes_confirmation_language_through_when_appointment_was_really_created():
    """The real-fact contract: the SAME text blocked above must pass
    through completely unchanged the moment appointment_created is True -
    proving the decision is driven by that argument, not by phase, not by a
    blanket assumption that GPT output is never trustworthy."""
    text = "Vă rezerv programarea, pe curând!"
    result = _apply_confirmation_guard(
        text, "ro",
        appointment_created=True,
        client_id="test_client", session_id="sess-1", phase="scheduling",
    )
    assert result == text


def test_guard_leaves_ordinary_replies_untouched_regardless_of_appointment_created():
    text = "Ce serviciu doriți?"
    for created in (True, False):
        result = _apply_confirmation_guard(
            text, "ro", appointment_created=created,
            client_id="test_client", session_id="sess-1", phase="idle",
        )
        assert result == text


def test_guard_uses_english_redirect_for_english_language():
    result = _apply_confirmation_guard(
        "I've booked your appointment, see you then!", "en",
        appointment_created=False,
        client_id="test_client", session_id="sess-1", phase="idle",
    )
    assert result == get_message("BOOKING_CONFIRMATION_GUARD_REDIRECT", "en")


def test_guard_never_fires_regardless_of_phase_when_appointment_was_created():
    """phase must play no role in the decision - only appointment_created
    does. Sweeps every real phase value the FSM uses."""
    text = "Am rezervat programarea dumneavoastră."
    for phase in ("idle", "collecting", "scheduling", "done", None):
        result = _apply_confirmation_guard(
            text, "ro", appointment_created=True,
            client_id="test_client", session_id="sess-1", phase=phase,
        )
        assert result == text, f"guard fired despite appointment_created=True at phase={phase!r}"
