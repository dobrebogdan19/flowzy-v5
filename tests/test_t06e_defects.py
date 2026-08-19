"""
FlowzyAI v5.0 - Tests for T0.6e's four defects, observed live after T0.6d:
  1. Day resolution must run in the scheduling phase too, not just collecting.
  2. A reply to the bot's own disambiguation question must be recognised.
  3. Name (structural vowel/length check) and email (non-address-while-
     pending routes to INVALID_EMAIL, not off-topic) validation.
  4. Medical-advice guardrail — GPT must never answer a symptom question.

Each class targets one defect from docs/BACKEND-PROMPTS.md's T0.6e spec.
"""
import json
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.models.session import ChatSession
from app.services.session_service import get_booking_state
from app.services.ai_service import (
    AIService, is_medical_advice_request, match_disambiguation_reply,
    is_structurally_invalid_name,
    _RO_DAY_NAMES_BY_WEEKDAY, _RO_MONTH_NAMES,
)


class _StubCalendarService:
    """Fakes the external Google Calendar boundary — no network calls in tests."""

    def __init__(self, days=None):
        self._days = days or []

    async def get_next_available_days(self, n, service_duration_minutes=None):
        return self._days


def _fake_calendar(monkeypatch, days=None):
    monkeypatch.setattr(
        "app.routers.chat.get_calendar_service",
        lambda client: _StubCalendarService(days),
    )


async def _fetch_state(db_session, session_id) -> dict:
    result = await db_session.execute(
        select(ChatSession).where(ChatSession.session_id == session_id)
    )
    session = result.scalar_one()
    return get_booking_state(session.messages)


async def _make_session(db_session, client_id, state):
    session = ChatSession(
        session_id=ChatSession.generate_id(),
        client_id=client_id,
        messages=[{"role": "system_state", "content": json.dumps(state)}],
        expires_at=ChatSession.default_expiry(),
    )
    db_session.add(session)
    await db_session.commit()
    return session


def _collecting_state(awaiting_field="email", **overrides):
    state = {
        "phase": "collecting",
        "service": "Tuns bărbați",
        "name": "Ion Popescu",
        "email": None,
        "day": None, "day_name": None, "day_slots": [],
        "time": None, "proposed_time": None,
        "awaiting_field": awaiting_field,
        "awaiting_booking_confirm": False,
    }
    state.update(overrides)
    return state


def _fail_if_gpt_called(monkeypatch):
    async def _fail(*args, **kwargs):
        raise AssertionError("AIService.chat() was called — D5 violated")
    monkeypatch.setattr(AIService, "chat", _fail)


# ─── Defect 1: day resolution in the scheduling phase ─────────────────────────
# Same window/helpers as tests/test_t06d_day_outcomes_and_wording.py's own
# transcript replay (TODAY, WINDOW, SELECTED_SATURDAY) — Part A already proved
# resolve_day_outcome() itself resolves these inputs correctly; what's missing
# is chat.py's scheduling-phase *wiring*, which is what this class exercises
# end to end through the live /api/chat endpoint.

TODAY = date(2026, 8, 18)  # Tuesday — matches the live transcript's own date context


def _entry(d: date, slots=("09:00", "09:30", "10:00")):
    return {
        "date": d.strftime("%Y-%m-%d"),
        "day_name": _RO_DAY_NAMES_BY_WEEKDAY[d.weekday()],
        "day": d.day,
        "month": _RO_MONTH_NAMES[d.month],
        "slots": list(slots),
    }


# Tue 18 -> Sat 22 Aug 2026 — only one Saturday in the window, matching the
# live transcript exactly ("Vă rezerv plomba simpla sâmbătă, 22 august...").
WINDOW = [
    _entry(TODAY), _entry(TODAY + timedelta(days=1)), _entry(TODAY + timedelta(days=2)),
    _entry(TODAY + timedelta(days=3), slots=("10:00", "11:00", "13:00")),
    _entry(TODAY + timedelta(days=4), slots=("13:00", "13:30")),
]
SELECTED_SATURDAY = "2026-08-22"

SCHEDULE_ALL_OPEN = {d: {"start": 0, "end": 24} for d in (
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"
)}


def _freeze_today(monkeypatch, frozen=TODAY):
    class _FixedDate(date):
        @classmethod
        def today(cls):
            return frozen
    monkeypatch.setattr("app.services.ai_service.date", _FixedDate)


def _scheduling_state(day=SELECTED_SATURDAY, time="13:00", day_slots=("13:00", "13:30")):
    return {
        "phase": "scheduling",
        "service": "plomba simpla",
        "name": "Ion Popescu",
        "email": "ion@test.ro",
        "day": day,
        "day_name": "SÂMBĂTĂ 22 AUGUST",
        "day_slots": list(day_slots),
        "time": time,
        "proposed_time": None,
        "awaiting_field": None,
        "awaiting_booking_confirm": True,
    }


class TestDefect1DayResolutionInSchedulingPhase:
    @pytest.mark.api
    @pytest.mark.parametrize("live_input", ["cealalta sambata de fapt", "pe 30 august"])
    async def test_live_inputs_produce_a_day_outcome_not_a_repeated_confirmation(
        self, client, db_session, sample_client, monkeypatch, live_input
    ):
        _freeze_today(monkeypatch)
        sample_client.schedule = SCHEDULE_ALL_OPEN
        await db_session.commit()
        _fake_calendar(monkeypatch, WINDOW)
        session = await _make_session(db_session, sample_client.client_id, _scheduling_state())

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": live_input, "session_id": session.session_id},
        )
        assert response.status_code == 200
        data = response.json()

        # Not the stale, identical confirmation being repeated back.
        assert "vă rezerv" not in data["message"].lower()
        assert "confirm?" not in data["message"].lower()

        state = await _fetch_state(db_session, session.session_id)
        # Selection kept intact so the customer can still confirm it.
        assert state["day"] == SELECTED_SATURDAY
        assert state["time"] == "13:00"
        assert state["phase"] == "scheduling"

    @pytest.mark.api
    async def test_resolvable_different_day_updates_day_and_clears_time(
        self, client, db_session, sample_client, monkeypatch
    ):
        _freeze_today(monkeypatch)
        sample_client.schedule = SCHEDULE_ALL_OPEN
        await db_session.commit()
        _fake_calendar(monkeypatch, WINDOW)
        session = await _make_session(db_session, sample_client.client_id, _scheduling_state())

        # Thursday 20 Aug is a different, available day within the window.
        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "joi", "session_id": session.session_id},
        )
        assert response.status_code == 200
        data = response.json()
        assert "am schimbat ziua" in data["message"].lower()

        state = await _fetch_state(db_session, session.session_id)
        assert state["day"] == "2026-08-20"
        assert state["time"] is None
        assert state["phase"] == "collecting"
        assert state["awaiting_field"] == "time"


# ─── Defect 2: disambiguation-reply state ─────────────────────────────────────

def _svc_disambig_state(candidates=("plomba simpla", "plomba medie")):
    return _collecting_state(
        awaiting_field="service", service=None, name=None,
        pending_disambiguation=list(candidates),
    )


class TestDefect2DisambiguationReplyState:
    @pytest.mark.unit
    def test_distinguishing_word_selects_exact_candidate(self):
        assert match_disambiguation_reply(["plomba simpla", "plomba medie"], "simpla") == ["plomba simpla"]

    @pytest.mark.unit
    def test_no_match_returns_empty(self):
        assert match_disambiguation_reply(["plomba simpla", "plomba medie"], "coafat") == []

    @pytest.mark.unit
    def test_ambiguous_reply_narrows_to_remaining_candidates(self):
        # "plomba" is shared by two of the three candidates (not by all
        # three, so it's still part of their distinguishing sets) — it
        # should narrow to just those two, not resolve to one or drop to zero.
        result = match_disambiguation_reply(
            ["plomba simpla", "plomba medie", "detartraj"], "plomba"
        )
        assert set(result) == {"plomba simpla", "plomba medie"}

    @pytest.mark.api
    async def test_simpla_after_disambiguation_commits_plomba_simpla_zero_gpt(
        self, client, db_session, sample_client, monkeypatch
    ):
        sample_client.service_durations = {"plomba simpla": 30, "plomba medie": 45}
        await db_session.commit()
        _fake_calendar(monkeypatch)
        _fail_if_gpt_called(monkeypatch)
        session = await _make_session(db_session, sample_client.client_id, _svc_disambig_state())

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "simpla", "session_id": session.session_id},
        )
        assert response.status_code == 200
        data = response.json()
        assert "cum vă numiți" in data["message"].lower()

        state = await _fetch_state(db_session, session.session_id)
        assert state["service"] == "plomba simpla"
        assert state["pending_disambiguation"] is None
        assert state["awaiting_field"] == "name"

    @pytest.mark.api
    async def test_reply_matching_none_clears_pending_state_and_does_not_trap(
        self, client, db_session, sample_client, monkeypatch
    ):
        sample_client.service_durations = {"plomba simpla": 30, "plomba medie": 45}
        await db_session.commit()
        _fake_calendar(monkeypatch)
        session = await _make_session(db_session, sample_client.client_id, _svc_disambig_state())

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "vreau altceva complet diferit", "session_id": session.session_id},
        )
        assert response.status_code == 200

        state = await _fetch_state(db_session, session.session_id)
        assert state["pending_disambiguation"] is None


# ─── Defect 3: name and email validation ──────────────────────────────────────

class TestDefect3NameStructuralValidation:
    @pytest.mark.unit
    def test_plm_is_structurally_invalid(self):
        assert is_structurally_invalid_name("plm") is True

    @pytest.mark.unit
    @pytest.mark.parametrize("name", ["Ana", "Ion", "Aurel", "Xu"])
    def test_names_with_a_vowel_are_valid(self, name):
        assert is_structurally_invalid_name(name) is False

    @pytest.mark.unit
    def test_single_character_is_invalid(self):
        assert is_structurally_invalid_name("A") is True

    @pytest.mark.api
    async def test_plm_rejected_as_name_via_chat(
        self, client, db_session, sample_client, monkeypatch
    ):
        _fake_calendar(monkeypatch)
        session = await _make_session(
            db_session, sample_client.client_id,
            _collecting_state(awaiting_field="name", name=None),
        )
        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "plm", "session_id": session.session_id},
        )
        assert response.status_code == 200
        data = response.json()
        assert "nu am înțeles numele" in data["message"].lower()

        state = await _fetch_state(db_session, session.session_id)
        assert state["name"] is None
        assert state["name_reject_count"] == 1

    @pytest.mark.api
    async def test_legitimate_short_name_with_vowel_is_accepted(
        self, client, db_session, sample_client, monkeypatch
    ):
        _fake_calendar(monkeypatch)
        session = await _make_session(
            db_session, sample_client.client_id,
            _collecting_state(awaiting_field="name", name=None),
        )
        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "Ana", "session_id": session.session_id},
        )
        assert response.status_code == 200
        data = response.json()
        assert "nu am înțeles numele" not in data["message"].lower()

        state = await _fetch_state(db_session, session.session_id)
        assert state["name"] == "Ana"


class TestDefect3EmailPendingNonAddressRouting:
    @pytest.mark.api
    async def test_non_address_reply_while_email_pending_gets_invalid_email(
        self, client, db_session, sample_client, monkeypatch
    ):
        _fake_calendar(monkeypatch)
        session = await _make_session(
            db_session, sample_client.client_id,
            _collecting_state(awaiting_field="email"),
        )
        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "pula mea", "session_id": session.session_id},
        )
        assert response.status_code == 200
        data = response.json()
        assert "email invalid" in data["message"].lower()
        # Not the generic off-topic redirect this used to fall through to.
        assert "finalizăm programarea" not in data["message"].lower()

    @pytest.mark.api
    async def test_question_while_email_pending_still_reaches_classifier(
        self, client, db_session, sample_client, monkeypatch
    ):
        """Defect 3's fix must not widen D20's boundary beyond a non-address
        reply — a genuine question while email is pending still gets a real
        answer, not INVALID_EMAIL."""
        _fake_calendar(monkeypatch)
        session = await _make_session(
            db_session, sample_client.client_id,
            _collecting_state(awaiting_field="email"),
        )
        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "ce servicii oferiți?", "session_id": session.session_id},
        )
        assert response.status_code == 200
        data = response.json()
        assert "email invalid" not in data["message"].lower()


# ─── Defect 4: medical-advice guardrail ───────────────────────────────────────

class TestDefect4MedicalAdviceGuardrail:
    LIVE_SYMPTOM_MESSAGE = "daca imi curge putin sange si ma doare in gat ce sa fac"

    @pytest.mark.unit
    def test_exact_live_symptom_message_is_detected(self):
        assert is_medical_advice_request(self.LIVE_SYMPTOM_MESSAGE) is True

    @pytest.mark.unit
    @pytest.mark.parametrize("message", [
        "am dureri mari și îmi curge sânge",
        "mi-a apărut o umflătură și febră",
        "cred că am o infecție, ce fac?",
        "my tooth hurts and it's bleeding",
        "I have a fever and swelling, what should I do?",
        "is this normal, I think it's infected",
    ])
    def test_symptom_and_advice_phrasings_are_detected(self, message):
        assert is_medical_advice_request(message) is True

    @pytest.mark.unit
    @pytest.mark.parametrize("message", [
        "cât costă un tratament de canal",
        "how much does a root canal treatment cost",
        "vreau o programare pentru albire dentară",
        "ce servicii oferiți",
        "la ce oră sunteți deschiși sâmbătă",
    ])
    def test_plain_service_and_price_questions_are_not_deflected(self, message):
        assert is_medical_advice_request(message) is False

    @pytest.mark.api
    async def test_live_symptom_message_deflected_mid_booking_zero_gpt(
        self, client, db_session, sample_client, monkeypatch
    ):
        _fake_calendar(monkeypatch)
        _fail_if_gpt_called(monkeypatch)
        session = await _make_session(
            db_session, sample_client.client_id, _collecting_state(awaiting_field="email")
        )

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": self.LIVE_SYMPTOM_MESSAGE, "session_id": session.session_id},
        )
        assert response.status_code == 200
        data = response.json()
        assert "nu pot oferi sfaturi medicale" in data["message"].lower()
        assert "0700000000" in data["message"]
        # Pending field (email) must be re-asked so the customer stays in
        # the booking, not just handed the deflection alone.
        assert "email" in data["message"].lower()

        state = await _fetch_state(db_session, session.session_id)
        assert state["phase"] == "collecting"
        assert state["awaiting_field"] == "email"

    @pytest.mark.api
    async def test_price_question_naming_treatment_not_deflected(
        self, client, db_session, sample_client, monkeypatch
    ):
        _fake_calendar(monkeypatch)
        session = await _make_session(
            db_session, sample_client.client_id, _collecting_state(awaiting_field="email")
        )

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "cât costă un tratament de canal", "session_id": session.session_id},
        )
        assert response.status_code == 200
        data = response.json()
        assert "nu pot oferi sfaturi medicale" not in data["message"].lower()

    @pytest.mark.api
    async def test_symptom_question_on_starter_plan_general_path_deflected_zero_gpt(
        self, client, db_session, sample_starter_client, monkeypatch
    ):
        _fail_if_gpt_called(monkeypatch)
        response = await client.post(
            f"/api/chat/{sample_starter_client.client_id}",
            json={"message": self.LIVE_SYMPTOM_MESSAGE},
        )
        assert response.status_code == 200
        data = response.json()
        assert "nu pot oferi sfaturi medicale" in data["message"].lower()
        assert "0711111111" in data["message"]
