"""
FlowzyAI v5.0 - FIX-D (D56) unit coverage: `build_system_prompt()`'s new
`is_first_turn` parameter, across all four branches it touches (STARTER
EN/RO, PROFESSIONAL EN/RO) — the harness-level tests in
tests/harness/test_d56_fix_d_repeated_greeting.py only exercise the
PROFESSIONAL RO branch through a real HTTP conversation; this file proves
the other three branches got the same fix, directly.
"""
import pytest

from app.models.client import Client
from app.services.ai_service import AIService


def _client(**kw):
    defaults = dict(
        client_id="x", business_name="Test", bot_name="Bot",
        plan="professional", widget_config={"language": "ro"},
        contact={}, schedule={}, knowledge_base="", service_durations={},
    )
    defaults.update(kw)
    return Client(**defaults)


class TestIsFirstTurnDefaultsTrue:
    @pytest.mark.unit
    def test_no_is_first_turn_arg_behaves_like_first_turn(self):
        """Existing callers (and existing tests) that don't pass
        is_first_turn must see unchanged behavior — the greeting template
        still shown."""
        ai = AIService()
        prompt = ai.build_system_prompt(_client())
        assert "Template salutare" in prompt, prompt


class TestProfessionalPlanRomanian:
    @pytest.mark.unit
    def test_first_turn_shows_greeting_and_allows_emoji(self):
        ai = AIService()
        prompt = ai.build_system_prompt(_client(), {"phase": "idle"}, is_first_turn=True)
        assert "Template salutare" in prompt, prompt
        assert "maxim 2 emoji" in prompt, prompt
        assert "Conversația este deja în desfășurare" not in prompt, prompt

    @pytest.mark.unit
    def test_later_turn_hides_greeting_and_forbids_emoji(self):
        ai = AIService()
        prompt = ai.build_system_prompt(_client(), {"phase": "idle"}, is_first_turn=False)
        assert "Template salutare" not in prompt, prompt
        assert "Salutări (bună, salut" not in prompt, prompt
        assert "fără emoji" in prompt, prompt
        assert "maxim 2 emoji" not in prompt, prompt
        assert "Conversația este deja în desfășurare" in prompt, prompt
        # The old static line is still present too - the fix adds a
        # stronger, explicit instruction, it doesn't remove the existing one.
        assert "NU te prezenta din nou" in prompt, prompt


class TestProfessionalPlanEnglish:
    @pytest.mark.unit
    def test_first_turn_shows_greeting_and_allows_emoji(self):
        ai = AIService()
        prompt = ai.build_system_prompt(
            _client(widget_config={"language": "en"}), {"phase": "idle"}, is_first_turn=True,
        )
        assert "Greetings template" in prompt, prompt
        assert "max 2 emoji" in prompt, prompt

    @pytest.mark.unit
    def test_later_turn_hides_greeting_and_forbids_emoji(self):
        ai = AIService()
        prompt = ai.build_system_prompt(
            _client(widget_config={"language": "en"}), {"phase": "idle"}, is_first_turn=False,
        )
        assert "Greetings template" not in prompt, prompt
        assert "Greetings (hi, hello" not in prompt, prompt
        assert "no emoji" in prompt, prompt
        assert "max 2 emoji" not in prompt, prompt
        assert "already in progress" in prompt, prompt


class TestStarterPlanBothLanguages:
    """Starter plan has no calendar feature - a different branch in
    build_system_prompt() with its own copy of the same rules/greeting
    lines. Every message a Starter client sends goes through this branch,
    so the same fix must apply here too."""

    @pytest.mark.unit
    def test_starter_ro_later_turn(self):
        ai = AIService()
        c = _client(plan="starter", widget_config={"language": "ro"})
        assert "calendar" not in c.features  # sanity: really is the STARTER branch
        prompt = ai.build_system_prompt(c, None, is_first_turn=False)
        assert "Template salutare" not in prompt, prompt
        assert "fără emoji" in prompt, prompt
        assert "Conversația este deja în desfășurare" in prompt, prompt

    @pytest.mark.unit
    def test_starter_en_later_turn(self):
        ai = AIService()
        c = _client(plan="starter", widget_config={"language": "en"})
        assert "calendar" not in c.features
        prompt = ai.build_system_prompt(c, None, is_first_turn=False)
        assert "Greetings template" not in prompt, prompt
        assert "no emoji" in prompt, prompt
        assert "already in progress" in prompt, prompt


class TestAnsweringQuestionForbidsBookingReoffer:
    @pytest.mark.unit
    def test_ro(self):
        ai = AIService()
        prompt = ai.build_system_prompt(
            _client(), {"phase": "collecting", "service": "Tuns bărbați"},
            answering_question=True, is_first_turn=False,
        )
        assert "NU oferi să faci o programare" in prompt, prompt
        assert "NU cere tu următorul câmp" in prompt, prompt

    @pytest.mark.unit
    def test_en(self):
        ai = AIService()
        prompt = ai.build_system_prompt(
            _client(widget_config={"language": "en"}),
            {"phase": "collecting", "service": "Haircut"},
            answering_question=True, is_first_turn=False,
        )
        assert "do NOT offer to book an appointment" in prompt, prompt
        assert "ask for the next booking field yourself" in prompt, prompt
