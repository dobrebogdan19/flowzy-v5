"""
FlowzyAI v5.0 - FIX-MANUAL-1 Defect 1 (docs/BACKEND-STATE.md T0.9,
Session 16/T0.6f, Session 22)

The manual-testing transcript's very first bot message was informal
("Cu ce te pot ajuta azi?"), contradicting D19 (formal address for every
client). Two independent sources of the same defect, both fixed this
session:

  1. app/services/ai_service.py's hardcoded RO fallback greeting, used by
     every client with no configured `greeting_template` (T0.9's Finding).
  2. `demo_professional_ro`'s own `greeting_template` (Session 16/T0.6f's
     Finding) plus three more client configs found informal during this
     session's audit of all 10 client folders.

These are prompt-content/config assertions, not conversational-flow ones —
GPT's actual reply is scripted in the harness, so the harness cannot prove
GPT follows the prompt. What CAN be proven directly: the fallback string
itself, and every client config's greeting field, contain no informal
address markers.
"""
import json
from pathlib import Path

import pytest

from app.models.client import Client
from app.services.ai_service import AIService

CLIENTS_DIR = Path(__file__).resolve().parent.parent / "clients"

# T-V informal markers that must never appear in a greeting a customer reads
# (D19), checked as whole words. Deliberately excludes "ta" — a real
# informal-possessive marker in isolation, but "Casa Ta Imobiliare" (a real
# client's own business NAME, demo_starter) makes it too collision-prone for
# a blanket word-boundary scan across arbitrary business names.
import re
_INFORMAL_RE = re.compile(r'\b(te|tău|ți|tu)\b', re.IGNORECASE)


def _make_client(business_name="Test", bot_name="Bot", widget_config=None):
    return Client(
        client_id="x", business_name=business_name, bot_name=bot_name,
        plan="professional", widget_config=widget_config or {"language": "ro"},
        contact={}, schedule={}, knowledge_base="", service_durations={},
    )


class TestDefect1CodeFallbackGreetingIsFormal:
    @pytest.mark.unit
    def test_ro_fallback_greeting_has_no_informal_address(self):
        """A RO client with no greeting_template hits ai_service.py's own
        hardcoded fallback — this is the T0.9 Finding, fixed this session."""
        ai = AIService()
        client = _make_client(widget_config={"language": "ro"})
        prompt = ai.build_system_prompt(client)
        # The fallback greeting is quoted into the prompt as 'Template
        # salutare: "..."' — pull that line out rather than scanning the
        # whole prompt (which legitimately contains "te"/"tu" inside the
        # tone-rule's OWN "forbidden words" examples).
        greeting_line = next(
            line for line in prompt.split("\n") if line.startswith("Template salutare:")
        )
        assert not _INFORMAL_RE.search(greeting_line), greeting_line
        assert "vă pot ajuta" in greeting_line.lower(), greeting_line

    @pytest.mark.unit
    def test_en_fallback_greeting_unaffected(self):
        """English has no T-V distinction — nothing to fix, confirms the RO
        fix didn't touch the EN branch."""
        ai = AIService()
        client = _make_client(widget_config={"language": "en"})
        prompt = ai.build_system_prompt(client)
        greeting_line = next(
            line for line in prompt.split("\n") if line.startswith("Greetings template:")
        )
        assert "how can i help you" in greeting_line.lower(), greeting_line


class TestDefect1AllClientConfigsHaveFormalGreetings:
    """Read every real clients/*/config.json directly (not a fixture) — the
    same files a live widget actually serves from. Only welcome_message and
    greeting_template are in scope (the greeting fields this task was
    authorized to edit); no other field is asserted on here."""

    @pytest.mark.unit
    def test_every_ro_client_greeting_field_is_formal(self):
        checked = []
        for config_path in sorted(CLIENTS_DIR.glob("*/config.json")):
            data = json.loads(config_path.read_text(encoding="utf-8"))
            widget = data.get("widget_config", {})
            language = widget.get("language", "ro")
            if language != "ro":
                continue
            for field in ("welcome_message", "greeting_template"):
                text = widget.get(field)
                if not text:
                    continue
                checked.append((config_path.parent.name, field, text))
                assert not _INFORMAL_RE.search(text), (
                    f"{config_path.parent.name}/{field} is informal: {text!r}"
                )
        # Sanity: this test must actually have inspected the clients the
        # defect report named, not silently matched nothing.
        checked_clients = {c for c, _, _ in checked}
        for expected in (
            "demo_professional_ro", "demo_starter", "demo_starter_ro", "dobre_starter",
        ):
            assert expected in checked_clients, (
                f"{expected} was not found with a greeting field to check — "
                f"checked: {sorted(checked_clients)}"
            )

    @pytest.mark.unit
    def test_demo_professional_ro_greeting_template_specifically(self):
        """The exact field/client Session 16 (T0.6f) and this session's
        transcript both named."""
        config_path = CLIENTS_DIR / "demo_professional_ro" / "config.json"
        data = json.loads(config_path.read_text(encoding="utf-8"))
        greeting = data["widget_config"]["greeting_template"]
        assert "te pot ajuta" not in greeting.lower(), greeting
        assert "vă pot ajuta" in greeting.lower(), greeting
