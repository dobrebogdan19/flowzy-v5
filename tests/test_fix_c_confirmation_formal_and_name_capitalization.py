"""
FlowzyAI v5.0 - FIX-C: the final booking confirmation must be formal and
must capitalize the customer's name.

Session 54's fix:
  1. `demo_professional_ro`'s own `widget_config.confirmation_message`
     (clients/demo_professional_ro/config.json) used informal address
     ("Te așteptăm", "Vei primi") — the one client config field that task
     was authorized to edit. Fixed with Dobre's supplied replacement text.
  2. Every site that renders the customer's typed name back to them
     (the widget confirmation template, FINAL_CONFIRMATION, and the
     confirmation email body) rendered it exactly as typed, so a
     lowercase-typed name ("valentin") appeared lowercase in the reply.
     Fixed with `app.utils.text.capitalize_name()`, applied at each
     render site — the stored `booking_state["name"]` / `Appointment.
     customer_name` value itself is untouched (D-Manual style: display-time
     fix, not a storage-time rewrite, to avoid touching what the 9-file
     `customer_name` test surface already pins).

Session 55 (D55) extended the same "last thing a patient reads" fix one
channel over: `demo_professional_ro`'s `email_template.body` was also
informal ("Dragă {client_name}, Îți confirmăm... Te rugăm...") — the
client-config restriction was lifted for this one field, same reasoning as
`confirmation_message`. Fixed with Dobre's supplied replacement text.
"""
import json
import re
from pathlib import Path

import pytest

from app.services.ai_service import build_final_confirmation_message
from app.utils.text import capitalize_name

CLIENTS_DIR = Path(__file__).resolve().parent.parent / "clients"

# Same T-V informal-marker sweep as test_manual1_defect1_greetings.py's
# TestDefect1AllClientConfigsHaveFormalGreetings (D19) — "ta" excluded there
# for the same business-name collision reason, kept excluded here too.
_INFORMAL_RE = re.compile(r'\b(te|tău|ți|tu)\b', re.IGNORECASE)


class TestCapitalizeName:
    @pytest.mark.unit
    def test_single_lowercase_word(self):
        assert capitalize_name("valentin") == "Valentin"

    @pytest.mark.unit
    def test_two_word_name_capitalizes_both(self):
        assert capitalize_name("valentin popescu") == "Valentin Popescu"

    @pytest.mark.unit
    def test_already_capitalized_is_unchanged(self):
        assert capitalize_name("Ion Popescu") == "Ion Popescu"

    @pytest.mark.unit
    def test_rest_of_word_is_not_lowercased(self):
        # Only the first letter of each word is touched — an internal
        # capital (as in a name typed "mcDonald") is left alone rather
        # than being mangled to "Mcdonald".
        assert capitalize_name("mcDonald") == "McDonald"

    @pytest.mark.unit
    def test_empty_and_falsy_pass_through(self):
        assert capitalize_name("") == ""
        assert capitalize_name(None) is None


class TestFinalConfirmationCapitalizesName:
    """build_final_confirmation_message() is the FINAL_CONFIRMATION render
    site, live at five app/routers/chat.py call sites (SC2, SC2Q, SC3, and
    both email-correction reconfirm sites)."""

    @pytest.mark.unit
    def test_two_word_lowercase_name_ro(self):
        state = {
            "service": "detartraj", "day": "2026-08-25", "day_name": "MARȚI 25 AUGUST",
            "time": "10:00", "name": "valentin popescu", "email": "v@test.ro",
        }
        msg = build_final_confirmation_message(state, None, "ro")
        assert "Valentin Popescu" in msg, msg
        assert "valentin popescu" not in msg, msg

    @pytest.mark.unit
    def test_single_lowercase_name_en(self):
        state = {
            "service": "cleaning", "day": "2026-08-25", "day_name": "TUESDAY 25 AUGUST",
            "time": "10:00", "name": "john", "email": "j@test.com",
        }
        msg = build_final_confirmation_message(state, None, "en")
        assert "under John" in msg, msg


class TestAllClientConfirmationMessagesAreFormal:
    """Mirrors test_manual1_defect1_greetings.py's config sweep, but for
    `confirmation_message` instead of the greeting fields — the field this
    task was authorized to edit. Reads the real clients/*/config.json files
    directly, the same ones a live widget serves from."""

    @pytest.mark.unit
    def test_every_ro_client_confirmation_message_is_formal(self):
        checked = []
        for config_path in sorted(CLIENTS_DIR.glob("*/config.json")):
            data = json.loads(config_path.read_text(encoding="utf-8"))
            widget = data.get("widget_config", {})
            if widget.get("language", "ro") != "ro":
                continue
            text = widget.get("confirmation_message")
            if not text:
                continue
            checked.append(config_path.parent.name)
            assert not _INFORMAL_RE.search(text), (
                f"{config_path.parent.name}/confirmation_message is informal: {text!r}"
            )
        assert "demo_professional_ro" in checked, (
            f"demo_professional_ro was not found with a confirmation_message to "
            f"check — checked: {sorted(checked)}"
        )

    @pytest.mark.unit
    def test_demo_professional_ro_confirmation_message_specifically(self):
        config_path = CLIENTS_DIR / "demo_professional_ro" / "config.json"
        data = json.loads(config_path.read_text(encoding="utf-8"))
        text = data["widget_config"]["confirmation_message"]
        assert "te așteptăm" not in text.lower(), text
        assert "vei primi" not in text.lower(), text
        assert "vă așteptăm" in text.lower(), text
        assert "veți primi" in text.lower(), text
        # placeholders unchanged — same shape the substitution code (chat.py)
        # already knows how to fill.
        for placeholder in ("{name}", "{service}", "{date}", "{time}"):
            assert placeholder in text, text


class TestAllClientEmailTemplatesAreFormal:
    """Same shape as TestAllClientConfirmationMessagesAreFormal above, but
    for `email_template.body` — the confirmation email a customer actually
    receives and keeps. D55 (Session 55): checks the three literal markers
    Dobre named ("Îți", "Te rugăm", "Dragă"), not the broader T-V regex —
    this field only has one prior informal example
    (`demo_professional_ro`) and those are its exact informal words."""

    _MARKERS = ("Îți", "Te rugăm", "Dragă")

    @pytest.mark.unit
    def test_every_email_template_body_has_no_informal_marker(self):
        checked = []
        for config_path in sorted(CLIENTS_DIR.glob("*/config.json")):
            data = json.loads(config_path.read_text(encoding="utf-8"))
            body = (data.get("email_template") or {}).get("body")
            if not body:
                continue
            checked.append(config_path.parent.name)
            lowered = body.lower()
            for marker in self._MARKERS:
                assert marker.lower() not in lowered, (
                    f"{config_path.parent.name}/email_template.body contains "
                    f"informal marker {marker!r}: {body!r}"
                )
        assert "demo_professional_ro" in checked, (
            f"demo_professional_ro was not found with an email_template.body "
            f"to check — checked: {sorted(checked)}"
        )

    @pytest.mark.unit
    def test_demo_professional_ro_email_body_specifically(self):
        config_path = CLIENTS_DIR / "demo_professional_ro" / "config.json"
        data = json.loads(config_path.read_text(encoding="utf-8"))
        body = data["email_template"]["body"]
        assert "dragă" not in body.lower(), body
        assert "îți" not in body.lower(), body
        assert "te rugăm" not in body.lower(), body
        assert "vă confirmăm" in body.lower(), body
        assert "vă rugăm" in body.lower(), body
        for placeholder in ("{client_name}", "{service}", "{date}", "{time}", "{phone}", "{business_name}"):
            assert placeholder in body, body
