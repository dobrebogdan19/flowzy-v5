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
def test_all_seven_session_51_keys_are_now_formal():
    """D-Manual-1 #4's own instruction: grep for any other surviving
    informal literal in a reachable path. These seven keys were found
    informal during Session 51's sweep of app/messages.py and were NOT part
    of the nine transcript defects — reported as Findings at the time, not
    fixed, per that task's explicit instruction not to widen scope beyond
    what the transcript evidenced.

    FIX-C (Session 55, D55) applied Dobre's approved formal rewrite to five
    of the seven immediately; the other two, APPOINTMENT_CREATE_EXCEPTION
    and SCHEDULE_INFO_NO_DATA, were held back one round because Dobre's
    supplied text for both introduces a `{phone}` placeholder neither key's
    live call site formatted in at the time — applying it as-is would have
    leaked a literal "{phone}" to a customer. Dobre's follow-up approved
    wiring `phone` into those call sites (chat.py:1157, 1451, 2011) the
    same way every other `{phone}`-rendering site already does
    (`(client.contact or {}).get("phone", "")`), closing the gap — all
    seven keys are formal now. See TestFixCApprovedFormalRewrites below for
    byte-identical pins on all seven, and
    tests/harness/test_fix_c_phone_placeholder_wiring.py for proof neither
    of the last two ever renders a literal "{phone}"."""
    known_formerly_informal = {
        "ASK_TIME_NO_SLOTS": "vrei",
        "CANCELLED_MID_FLOW": "vrei",
        "SESSION_ALREADY_DONE": "ta",
        "APPOINTMENT_CREATE_EXCEPTION": "Te rog",
        "SERVICE_CHANGE_ACK_EMAIL": "tău",
        "SERVICE_CHANGE_ACK_DAY": "preferi",
        "SCHEDULE_INFO_NO_DATA": "te pot ajuta",
    }
    for key, marker in known_formerly_informal.items():
        assert marker.lower() not in MESSAGES[key]["ro"].lower(), (
            f"{key} still contains the old informal marker {marker!r}: "
            f"{MESSAGES[key]['ro']!r}"
        )


class TestFixCApprovedFormalRewrites:
    """FIX-C (Session 55, D55): Dobre's supplied replacement text for five
    of the seven keys above, applied verbatim. Pinned byte-for-byte, same
    convention as TestT06cByteIdenticalRewire in test_messages.py — this is
    D22-style supplied copy replacing a placeholder, not a stale-test
    judgment call, so the old informal assertions above are gone rather than
    weakened."""

    @pytest.mark.unit
    def test_ask_time_no_slots(self):
        assert MESSAGES["ASK_TIME_NO_SLOTS"]["ro"] == (
            "Pentru {day} nu mai am ore libere. Vă pot propune altă zi?"
        )
        assert MESSAGES["ASK_TIME_NO_SLOTS"]["en"] == (
            "I don't have any free times left for {day}. Can I suggest another day?"
        )

    @pytest.mark.unit
    def test_cancelled_mid_flow(self):
        assert MESSAGES["CANCELLED_MID_FLOW"]["ro"] == (
            "Am anulat programarea. Dacă vă răzgândiți, îmi spuneți."
        )
        assert MESSAGES["CANCELLED_MID_FLOW"]["en"] == (
            "I've cancelled the booking. If you change your mind, just let me know."
        )

    @pytest.mark.unit
    def test_session_already_done(self):
        assert MESSAGES["SESSION_ALREADY_DONE"]["ro"] == (
            "Programarea a fost finalizată. Dacă doriți altceva, îmi spuneți."
        )
        assert MESSAGES["SESSION_ALREADY_DONE"]["en"] == (
            "The booking has been completed. If you'd like anything else, just let me know."
        )

    @pytest.mark.unit
    def test_service_change_ack_email(self):
        svc = "albire profesionala"
        assert MESSAGES["SERVICE_CHANGE_ACK_EMAIL"]["ro"].format(service=svc) == (
            f"Am schimbat la {svc}. Pe ce adresă de email să trimit confirmarea?"
        )
        assert MESSAGES["SERVICE_CHANGE_ACK_EMAIL"]["en"].format(service=svc) == (
            f"Switched to {svc}. What email address should I send the confirmation to?"
        )

    @pytest.mark.unit
    def test_service_change_ack_day(self):
        svc = "albire profesionala"
        assert MESSAGES["SERVICE_CHANGE_ACK_DAY"]["ro"].format(service=svc) == (
            f"Am schimbat la {svc}. În ce zi doriți programarea?"
        )
        assert MESSAGES["SERVICE_CHANGE_ACK_DAY"]["en"].format(service=svc) == (
            f"Switched to {svc}. What day would you like to book?"
        )

    @pytest.mark.unit
    def test_appointment_create_exception(self):
        # Approved with a {phone} placeholder once the call site (chat.py:1157)
        # was wired to format it — see BACKEND-DECISIONS.md D55's addendum.
        phone = "0721 234 567"
        assert MESSAGES["APPOINTMENT_CREATE_EXCEPTION"]["ro"].format(phone=phone) == (
            f"Nu am putut finaliza programarea. Vă rugăm să sunați la {phone}."
        )
        assert MESSAGES["APPOINTMENT_CREATE_EXCEPTION"]["en"].format(phone=phone) == (
            f"We couldn't complete the booking. Please call {phone}."
        )

    @pytest.mark.unit
    def test_schedule_info_no_data(self):
        # Approved with a {phone} placeholder once both call sites
        # (chat.py:1451, 2011) were wired to format it.
        phone = "0721 234 567"
        assert MESSAGES["SCHEDULE_INFO_NO_DATA"]["ro"].format(phone=phone) == (
            f"Nu am programul la îndemână. Vă rugăm să sunați la {phone}."
        )
        assert MESSAGES["SCHEDULE_INFO_NO_DATA"]["en"].format(phone=phone) == (
            f"I don't have the schedule on hand. Please call {phone}."
        )
