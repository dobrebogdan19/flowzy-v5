"""
FlowzyAI v5.0 - FIX-MANUAL-1 Defect 4

The manual-testing transcript's bot reply "Email invalid. Ce email ai?" is
informal and not the approved wording. Investigated: INVALID_EMAIL
(app/messages.py) is the only site that ever renders this text — grepped
`app/` for "Email invalid"/"invalid email" and found exactly one call site
(app/routers/chat.py, the "Invalid email short-circuit"), which always goes
through get_message("INVALID_EMAIL", ...). Not a second hardcoded site the
T0.6c inventory missed — the key's OWN approved text was informal since
T0.6c and nobody had flagged register on it specifically until this session.
Fixed by correcting the key's text, not by adding routing (it was already
routed through app/messages.py).
"""
import pytest

from app.messages import get_message, MESSAGES


@pytest.mark.unit
def test_invalid_email_ro_is_formal():
    text = get_message("INVALID_EMAIL", "ro")
    assert "ce email ai" not in text.lower(), text
    assert "email invalid" in text.lower(), text


@pytest.mark.unit
def test_invalid_email_en_unaffected():
    """English has no T-V distinction — confirms the RO-only fix didn't
    touch the EN variant."""
    assert get_message("INVALID_EMAIL", "en") == "Invalid email. What's your email?"


@pytest.mark.unit
def test_no_other_informal_te_literal_survives_in_a_reachable_key():
    """D-Manual-1 #4's own instruction: grep for any other surviving
    informal literal in a reachable path. These five keys were found
    informal during this session's sweep of app/messages.py and are NOT
    part of the nine transcript defects — reported as Findings, not fixed,
    per the task's explicit instruction not to widen scope beyond what the
    transcript evidenced. This test pins that they are still there (so the
    Finding stays visible/traceable) rather than silently claiming victory
    over the whole file."""
    known_still_informal = {
        "ASK_TIME_NO_SLOTS": "vrei",
        "CANCELLED_MID_FLOW": "vrei",
        "SESSION_ALREADY_DONE": "ta",
        "APPOINTMENT_CREATE_EXCEPTION": "Te rog",
        "SERVICE_CHANGE_ACK_EMAIL": "tău",
        "SERVICE_CHANGE_ACK_DAY": "preferi",
        "SCHEDULE_INFO_NO_DATA": "te pot ajuta",
    }
    for key, marker in known_still_informal.items():
        assert marker.lower() in MESSAGES[key]["ro"].lower(), (
            f"{key} no longer contains {marker!r} — if this was fixed, "
            f"great, but update this test (and BACKEND-STATE.md's Finding) "
            f"to reflect it rather than leaving a stale pin."
        )
