"""
FlowzyAI v5.0 - Tests for T0.10's turn classification.

One test class per row of the approved behaviour table (see the T0.10
session log entry in docs/BACKEND-STATE.md for the full table). Unit tests
cover the new pure classification helpers directly; API tests drive
/api/chat/{client_id} end to end and assert both the customer-visible
outcome and whether AIService.chat() was called.
"""
import pytest

from app.services.ai_service import (
    AIService, find_service_candidates, is_question_signal,
    classify_question_topic, contains_obscenity,
)


class _StubCalendarService:
    def __init__(self, days=None):
        self._days = days or []

    async def get_next_available_days(self, n, service_duration_minutes=None):
        return self._days


def _fake_calendar(monkeypatch, days=None):
    monkeypatch.setattr(
        "app.routers.chat.get_calendar_service",
        lambda client: _StubCalendarService(days),
    )


def _fail_gpt(monkeypatch):
    """D5-style guard: fail the test loudly if GPT is ever called."""
    async def _fail_if_called(self, *args, **kwargs):
        raise AssertionError("AIService.chat() was called — expected zero GPT calls")
    monkeypatch.setattr(AIService, "chat", _fail_if_called)


def _stub_gpt(monkeypatch, answer="Prețul detartrajului este 150 RON."):
    """Stub GPT to succeed once, recording every call's messages."""
    calls = []

    async def _fake_chat(self, messages, max_tokens=500, temperature=0.7, client_id=None, language='ro'):
        calls.append(messages)
        return (answer, {"model": "stub"})

    monkeypatch.setattr(AIService, "chat", _fake_chat)
    return calls


def _raise_gpt(monkeypatch):
    """Simulate the OpenAI call failing (e.g. exhausted retries) after commit."""
    async def _fake_chat(self, *args, **kwargs):
        raise RuntimeError("simulated network failure")
    monkeypatch.setattr(AIService, "chat", _fake_chat)


# ─── Pure-function unit tests ─────────────────────────────────────────────

class TestFindServiceCandidates:
    SERVICES = {"plomba simpla": 45, "plomba medie": 60, "detartraj": 30, "implant dentar": 90}

    @pytest.mark.unit
    def test_ambiguous_prefix_returns_all_candidates(self):
        assert set(find_service_candidates("plomba", self.SERVICES)) == {"plomba simpla", "plomba medie"}

    @pytest.mark.unit
    def test_unambiguous_prefix_returns_single_candidate(self):
        assert find_service_candidates("implant", self.SERVICES) == ["implant dentar"]

    @pytest.mark.unit
    def test_exact_substring_returns_single_candidate(self):
        assert find_service_candidates("vreau detartraj te rog", self.SERVICES) == ["detartraj"]

    @pytest.mark.unit
    def test_no_match_returns_empty_list(self):
        assert find_service_candidates("bla bla", self.SERVICES) == []


class TestIsQuestionSignal:
    @pytest.mark.unit
    @pytest.mark.parametrize("msg", [
        "cât costă detartrajul?", "ce servicii aveți", "care e programul",
        "cum ajung la voi?", "unde sunteți", "de ce nu răspundeți",
    ])
    def test_ro_question_signals_detected(self, msg):
        assert is_question_signal(msg, "ro") is True

    @pytest.mark.unit
    @pytest.mark.parametrize("msg", [
        "what services do you have?", "how much does it cost", "do you have parking",
    ])
    def test_en_question_signals_detected(self, msg):
        assert is_question_signal(msg, "en") is True

    @pytest.mark.unit
    @pytest.mark.parametrize("msg", ["detartraj", "Ion Popescu", "marți", "da", "nu"])
    def test_plain_answers_have_no_question_signal(self, msg):
        assert is_question_signal(msg, "ro") is False


class TestClassifyQuestionTopic:
    @pytest.mark.unit
    def test_services_question(self):
        assert classify_question_topic("ce servicii aveți?") == "services"

    @pytest.mark.unit
    def test_schedule_question(self):
        assert classify_question_topic("ce program aveți?") == "schedule"

    @pytest.mark.unit
    def test_price_question_is_other(self):
        assert classify_question_topic("cât costă detartrajul?") == "other"

    @pytest.mark.unit
    def test_programare_substring_does_not_false_positive_as_schedule(self):
        """'programare' contains the letters 'program' but is a different word —
        \\bprogram\\b must not match inside it."""
        assert classify_question_topic("câte zile durează o programare?") != "schedule"

    # ─── T3d.5 (S21, D38): Romanian definite-article/plural forms ─────────

    @pytest.mark.unit
    def test_schedule_question_definite_article_program(self):
        """'programul' (definite article) - S21's own table example, missed
        by the pre-fix \\bprogram\\b."""
        assert classify_question_topic("care e programul?") == "schedule"

    @pytest.mark.unit
    def test_schedule_question_definite_article_orar(self):
        assert classify_question_topic("care e orarul?") == "schedule"

    @pytest.mark.unit
    def test_schedule_question_plural_forms(self):
        assert classify_question_topic("care sunt programele voastre?") == "schedule"
        assert classify_question_topic("care sunt orarele voastre?") == "schedule"

    @pytest.mark.unit
    def test_schedule_booking_verbs_still_not_misclassified(self):
        """The widened pattern must still exclude the whole booking-verb
        family sharing the same 'program' root - not just the one
        substring case the pre-existing test above already covers."""
        assert classify_question_topic("vreau să mă programez") != "schedule"
        assert classify_question_topic("m-ați programat corect?") != "schedule"

    @pytest.mark.unit
    def test_services_question_definite_article(self):
        """'serviciile' (definite plural) - the same blind spot as S21's
        schedule regex, found during T3d.5's own audit (D38)."""
        assert classify_question_topic("care sunt serviciile voastre?") == "services"

    @pytest.mark.unit
    def test_services_question_tratamente_definite_article(self):
        assert classify_question_topic("care sunt tratamentele oferite?") == "services"


class TestContainsObscenity:
    @pytest.mark.unit
    def test_blocklisted_word_detected(self):
        assert contains_obscenity("pula mea") is True

    @pytest.mark.unit
    def test_legitimate_name_not_flagged(self):
        assert contains_obscenity("Ion Popescu") is False

    @pytest.mark.unit
    def test_substring_of_blocked_word_not_flagged(self):
        """Whole-word match only — a name that merely contains a blocked
        fragment must not be rejected."""
        assert contains_obscenity("Prostina Ionescu") is False


# ─── Row 1 / Defect 1: FRESH_INTENT ───────────────────────────────────────

class TestFreshIntentNotOfftopic:
    @pytest.mark.api
    async def test_programare_turn_one_asks_for_service_not_redirect(
        self, client, db_session, sample_client, monkeypatch
    ):
        sample_client.service_durations = {"detartraj": 30}
        await db_session.commit()
        _fake_calendar(monkeypatch)
        _fail_gpt(monkeypatch)

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "programare"},
        )
        assert response.status_code == 200
        data = response.json()
        assert "finalizăm programarea" not in data["message"].lower()
        assert "serviciu" in data["message"].lower()


# ─── Row 2 / Defect 2: AMBIGUOUS_SERVICE ──────────────────────────────────

class TestAmbiguousServiceDisambiguation:
    @pytest.mark.api
    async def test_partial_match_with_two_candidates_asks_which(
        self, client, db_session, sample_client, monkeypatch
    ):
        sample_client.service_durations = {"plomba simpla": 45, "plomba medie": 60}
        await db_session.commit()
        _fake_calendar(monkeypatch)
        _fail_gpt(monkeypatch)

        r1 = await client.post(f"/api/chat/{sample_client.client_id}", json={"message": "vreau o programare"})
        session_id = r1.json()["session_id"]
        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "plomba", "session_id": session_id},
        )
        assert response.status_code == 200
        data = response.json()
        msg = data["message"].lower()
        assert "plomba simpla" in msg and "plomba medie" in msg
        assert "finalizăm programarea" not in msg


# ─── Row 4 / Defect 4: INVALID_NAME ───────────────────────────────────────

class TestInvalidNameObscenity:
    async def _to_name_step(self, client, sample_client, monkeypatch):
        _fake_calendar(monkeypatch)
        r1 = await client.post(f"/api/chat/{sample_client.client_id}", json={"message": "vreau o programare"})
        session_id = r1.json()["session_id"]
        await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "detartraj", "session_id": session_id},
        )
        return session_id

    @pytest.mark.api
    async def test_obscenity_rejected_reject_reject_explain_accept(
        self, client, db_session, sample_client, monkeypatch
    ):
        # T0.6f Defect 2: the reject-twice-then-accept rule was widened to
        # reject, reject, explain, accept — see BACKEND-DECISIONS.md D25.
        sample_client.service_durations = {"detartraj": 30}
        await db_session.commit()
        _fail_gpt(monkeypatch)
        session_id = await self._to_name_step(client, sample_client, monkeypatch)

        r2 = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "pula mea", "session_id": session_id},
        )
        assert "nu am înțeles numele" in r2.json()["message"].lower()

        r3 = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "fut", "session_id": session_id},
        )
        assert "nu am înțeles numele" in r3.json()["message"].lower()

        # Third consecutive obscene reply — explained, not silently accepted.
        r4 = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "coaie", "session_id": session_id},
        )
        assert "numele dumneavoastră complet" in r4.json()["message"].lower()

        # Fourth attempt — accepted, flow continues (asks email).
        r5 = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "shit", "session_id": session_id},
        )
        assert "email" in r5.json()["message"].lower()

    @pytest.mark.api
    async def test_legitimate_uncommon_name_not_rejected(
        self, client, db_session, sample_client, monkeypatch
    ):
        sample_client.service_durations = {"detartraj": 30}
        await db_session.commit()
        _fail_gpt(monkeypatch)
        session_id = await self._to_name_step(client, sample_client, monkeypatch)

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "Xochitl Nnamdi", "session_id": session_id},
        )
        assert "nu am înțeles numele" not in response.json()["message"].lower()


# ─── Rows 3 & 9: QUESTION(services) / QUESTION(schedule) — Python, 0 GPT ──

class TestDirectFieldQuestionsStayPython:
    async def _to_email_step(self, client, sample_client, monkeypatch):
        _fake_calendar(monkeypatch)
        r1 = await client.post(f"/api/chat/{sample_client.client_id}", json={"message": "vreau o programare"})
        session_id = r1.json()["session_id"]
        await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "detartraj", "session_id": session_id},
        )
        await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "Ion Popescu", "session_id": session_id},
        )
        return session_id

    @pytest.mark.api
    async def test_services_question_mid_flow_answered_and_re_asks_pending_field(
        self, client, db_session, sample_client, monkeypatch
    ):
        sample_client.service_durations = {"detartraj": 30, "albire": 60}
        await db_session.commit()
        _fail_gpt(monkeypatch)
        session_id = await self._to_email_step(client, sample_client, monkeypatch)

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "ce servicii aveți?", "session_id": session_id},
        )
        msg = response.json()["message"].lower()
        assert "detartraj" in msg and "albire" in msg
        assert "email" in msg

    @pytest.mark.api
    async def test_schedule_question_mid_flow_answered_and_re_asks_pending_field(
        self, client, db_session, sample_client, monkeypatch
    ):
        sample_client.service_durations = {"detartraj": 30}
        await db_session.commit()
        _fail_gpt(monkeypatch)
        session_id = await self._to_email_step(client, sample_client, monkeypatch)

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "ce program aveți?", "session_id": session_id},
        )
        msg = response.json()["message"].lower()
        assert "email" in msg


# ─── Row 8: QUESTION(other) — no direct field, escalate to GPT ───────────

class TestOtherQuestionEscalatesToGpt:
    @pytest.mark.api
    async def test_price_question_mid_flow_calls_gpt_once_and_re_asks_field(
        self, client, db_session, sample_client, monkeypatch
    ):
        sample_client.service_durations = {"detartraj": 30}
        await db_session.commit()
        _fake_calendar(monkeypatch)
        calls = _stub_gpt(monkeypatch, answer="Detartrajul costă 150 RON.")

        r1 = await client.post(f"/api/chat/{sample_client.client_id}", json={"message": "vreau o programare"})
        session_id = r1.json()["session_id"]
        await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "detartraj", "session_id": session_id},
        )
        await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "Ion Popescu", "session_id": session_id},
        )
        # Service and name already collected — this turn extracts nothing, so
        # it's a pure QUESTION (not QUESTION_AND_ANSWER), pending field is email.
        # (Note: a price question while awaiting_field=="name" specifically is
        # intercepted earlier by the pre-existing, out-of-scope Universal name
        # re-ask — see the T0.10 report's Findings.)
        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "cât costă?", "session_id": session_id},
        )
        assert len(calls) == 1
        msg = response.json()["message"]
        assert "150 RON" in msg
        assert "email" in msg.lower()


# ─── Row 10: QUESTION_AND_ANSWER — commit before GPT, survive GPT failure ─

class TestQuestionAndAnswerCommitsBeforeGpt:
    @pytest.mark.api
    async def test_question_plus_answer_commits_service_and_calls_gpt_once(
        self, client, db_session, sample_client, monkeypatch
    ):
        sample_client.service_durations = {"detartraj": 30}
        await db_session.commit()
        _fake_calendar(monkeypatch)
        calls = _stub_gpt(monkeypatch, answer="Detartrajul costă 150 RON.")

        r1 = await client.post(f"/api/chat/{sample_client.client_id}", json={"message": "vreau o programare"})
        session_id = r1.json()["session_id"]
        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "cât costă detartrajul? vreau detartraj", "session_id": session_id},
        )
        assert len(calls) == 1
        msg = response.json()["message"]
        assert "150 RON" in msg
        # Service was committed AND the flow moved on to asking for the name —
        # not restarted, not stuck re-asking for the service.
        assert "numiți" in msg.lower() or "cheamă" in msg.lower()

    @pytest.mark.api
    async def test_gpt_failure_does_not_lose_the_committed_field(
        self, client, db_session, sample_client, monkeypatch
    ):
        sample_client.service_durations = {"detartraj": 30}
        await db_session.commit()
        _fake_calendar(monkeypatch)
        _raise_gpt(monkeypatch)

        r1 = await client.post(f"/api/chat/{sample_client.client_id}", json={"message": "vreau o programare"})
        session_id = r1.json()["session_id"]
        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "cât costă detartrajul? vreau detartraj", "session_id": session_id},
        )
        # Request still succeeds with a graceful fallback — not a 500.
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "eroare tehnică" in data["message"].lower()

        from sqlalchemy import select
        from app.models.session import ChatSession
        from app.services.session_service import get_booking_state
        result = await db_session.execute(select(ChatSession).where(ChatSession.session_id == session_id))
        state = get_booking_state(result.scalar_one().messages)
        assert state["service"] == "detartraj"


# ─── Row 13: NONE_OF_THESE — canned Python redirect, 0 GPT ───────────────

class TestNoneOfTheseStaysPython:
    @pytest.mark.api
    async def test_no_signal_offtopic_message_gets_canned_redirect_zero_gpt(
        self, client, db_session, sample_client, monkeypatch
    ):
        sample_client.service_durations = {"detartraj": 30}
        await db_session.commit()
        _fake_calendar(monkeypatch)
        _fail_gpt(monkeypatch)

        r1 = await client.post(f"/api/chat/{sample_client.client_id}", json={"message": "vreau o programare"})
        session_id = r1.json()["session_id"]
        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "îmi place mult pisica mea", "session_id": session_id},
        )
        assert response.status_code == 200
        msg = response.json()["message"].lower()
        assert "finalizăm programarea" in msg
        assert "serviciu" in msg
