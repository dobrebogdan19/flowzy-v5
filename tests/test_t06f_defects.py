"""
FlowzyAI v5.0 - Tests for T0.6f: wording corrections and two classification
defects observed live after T0.6e landed.

  Defect 1: a question in the scheduling phase (or during collecting-phase
            day/time gathering) must not be read as a day-change request.
  Defect 2: the name-rejection loop's third attempt explains before the
            fourth accepts — reject, reject, explain, accept.
  Wording 1: the widget-config endpoint prefers greeting_template over
             welcome_message.
  Wording 2: a repeated greeting mid-conversation uses a varied form.
  Wording 3: a services question's follow-up drops the redundant "Avem:"
             clause.
  Wording 4: the confirmation's email line wording.

Each class targets one item from docs/BACKEND-PROMPTS.md's T0.6f spec.
"""
import json
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.models.session import ChatSession
from app.services.session_service import get_booking_state
from app.services.ai_service import (
    AIService, is_greeting_message,
    _RO_DAY_NAMES_BY_WEEKDAY, _RO_MONTH_NAMES,
)
from app.messages import get_message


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


def _fail_gpt(monkeypatch):
    """D5-style guard: fail the test loudly if GPT is ever called."""
    async def _fail_if_called(self, *args, **kwargs):
        raise AssertionError("AIService.chat() was called — expected zero GPT calls")
    monkeypatch.setattr(AIService, "chat", _fail_if_called)


def _stub_gpt(monkeypatch, answer="Da, e sâmbăta viitoare."):
    """Stub GPT to succeed once, recording every call's messages."""
    calls = []

    async def _fake_chat(self, messages, max_tokens=500, temperature=0.7, client_id=None, language='ro'):
        calls.append(messages)
        return (answer, {"model": "stub"})

    monkeypatch.setattr(AIService, "chat", _fake_chat)
    return calls


async def _fetch_state(db_session, session_id) -> dict:
    result = await db_session.execute(
        select(ChatSession).where(ChatSession.session_id == session_id)
    )
    session = result.scalar_one()
    return get_booking_state(session.messages)


async def _make_session(db_session, client_id, state, prior_turns=None):
    """prior_turns: optional list of (user_msg, bot_msg) tuples placed BEFORE
    the system_state entry, so chat_history is non-empty (simulates a turn
    that isn't the first one of the conversation)."""
    messages = []
    for user_msg, bot_msg in (prior_turns or []):
        messages.append({"role": "user", "content": user_msg})
        messages.append({"role": "assistant", "content": bot_msg})
    messages.append({"role": "system_state", "content": json.dumps(state)})
    session = ChatSession(
        session_id=ChatSession.generate_id(),
        client_id=client_id,
        messages=messages,
        expires_at=ChatSession.default_expiry(),
    )
    db_session.add(session)
    await db_session.commit()
    return session


def _entry(d: date, slots=("09:00", "09:30", "10:00", "13:30")):
    return {
        "date": d.strftime("%Y-%m-%d"),
        "day_name": _RO_DAY_NAMES_BY_WEEKDAY[d.weekday()],
        "day": d.day,
        "month": _RO_MONTH_NAMES[d.month],
        "slots": list(slots),
    }


def _freeze_today(monkeypatch, frozen):
    class _FixedDate(date):
        @classmethod
        def today(cls):
            return frozen
    monkeypatch.setattr("app.services.ai_service.date", _FixedDate)


SCHEDULE_ALL_OPEN = {d: {"start": 0, "end": 24} for d in (
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"
)}


# ─── Defect 1: a question is not a day-change request ─────────────────────────
# TODAY is a Saturday, matching the live transcript's own "Am schimbat ziua...
# sâmbătă, 29 august..." — the customer had just been moved to the NEXT
# Saturday (29 Aug) when asking "pai asta e sambata viitoare nu?" against a
# window whose first (nearer) Saturday is 22 Aug — exactly what silently
# re-resolved the day backwards in the live defect.
TODAY = date(2026, 8, 18)  # Tuesday, same context as T0.6e's own live dates
WINDOW = [
    _entry(TODAY + timedelta(days=i))
    for i in range(0, 14)
]
SAT_22 = "2026-08-22"
SAT_29 = "2026-08-29"


def _collecting_awaiting_time_state(day=SAT_29, day_name="SÂMBĂTĂ 29 AUGUST"):
    return {
        "phase": "collecting",
        "service": "detartraj",
        "name": "Ion Popescu",
        "email": "ion@test.ro",
        "day": day, "day_name": day_name, "day_slots": ["10:00", "13:30"],
        "time": None, "proposed_time": None,
        "awaiting_field": "time",
        "awaiting_booking_confirm": False,
    }


def _scheduling_state(day=SAT_29, day_name="SÂMBĂTĂ 29 AUGUST", time="10:00"):
    return {
        "phase": "scheduling",
        "service": "detartraj",
        "name": "Ion Popescu",
        "email": "ion@test.ro",
        "day": day, "day_name": day_name, "day_slots": ["10:00", "13:30"],
        "time": time, "proposed_time": None,
        "awaiting_field": None,
        "awaiting_booking_confirm": True,
    }


class TestDefect1QuestionNotReadAsDayChange:
    @pytest.mark.api
    async def test_exact_live_input_leaves_day_unchanged_collecting_phase(
        self, client, db_session, sample_client, monkeypatch
    ):
        _freeze_today(monkeypatch, TODAY)
        sample_client.schedule = SCHEDULE_ALL_OPEN
        await db_session.commit()
        _fake_calendar(monkeypatch, WINDOW)
        _stub_gpt(monkeypatch)  # "other"-topic question escalates once — allowed here
        session = await _make_session(
            db_session, sample_client.client_id, _collecting_awaiting_time_state(),
            prior_turns=[("vreau o programare", "Cu ce vă pot ajuta?")],
        )

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "pai asta e sambata viitoare nu?", "session_id": session.session_id},
        )
        assert response.status_code == 200

        state = await _fetch_state(db_session, session.session_id)
        assert state["day"] == SAT_29
        assert state["awaiting_field"] == "time"

    @pytest.mark.api
    async def test_genuine_day_change_in_collecting_still_works(
        self, client, db_session, sample_client, monkeypatch
    ):
        _freeze_today(monkeypatch, TODAY)
        sample_client.schedule = SCHEDULE_ALL_OPEN
        await db_session.commit()
        _fake_calendar(monkeypatch, WINDOW)
        _fail_gpt(monkeypatch)
        session = await _make_session(
            db_session, sample_client.client_id, _collecting_awaiting_time_state(),
        )

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "sambata", "session_id": session.session_id},
        )
        assert response.status_code == 200
        data = response.json()
        assert "am schimbat ziua" in data["message"].lower()

        state = await _fetch_state(db_session, session.session_id)
        assert state["day"] == SAT_22
        assert state["awaiting_field"] == "time"

    @pytest.mark.api
    async def test_schedule_question_in_scheduling_answered_in_python_zero_gpt(
        self, client, db_session, sample_client, monkeypatch
    ):
        _freeze_today(monkeypatch, TODAY)
        sample_client.schedule = SCHEDULE_ALL_OPEN
        await db_session.commit()
        _fake_calendar(monkeypatch, WINDOW)
        _fail_gpt(monkeypatch)
        session = await _make_session(db_session, sample_client.client_id, _scheduling_state())

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "sunteți deschiși și sâmbăta?", "session_id": session.session_id},
        )
        assert response.status_code == 200
        data = response.json()
        # Answered (schedule data), then the confirmation re-shown, selection intact.
        # FIX-C (Session 55, D55): FINAL_CONFIRMATION's RO "Confirm?" was
        # replaced with the approved "Confirmați?" — supplied copy, not a
        # stale-test judgment call.
        assert "confirmați?" in data["message"].lower()

        state = await _fetch_state(db_session, session.session_id)
        assert state["day"] == SAT_29
        assert state["time"] == "10:00"
        assert state["phase"] == "scheduling"

    @pytest.mark.api
    async def test_genuine_day_change_in_scheduling_still_works(
        self, client, db_session, sample_client, monkeypatch
    ):
        _freeze_today(monkeypatch, TODAY)
        sample_client.schedule = SCHEDULE_ALL_OPEN
        await db_session.commit()
        _fake_calendar(monkeypatch, WINDOW)
        _fail_gpt(monkeypatch)
        session = await _make_session(db_session, sample_client.client_id, _scheduling_state())

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "vineri", "session_id": session.session_id},
        )
        assert response.status_code == 200
        data = response.json()
        assert "am schimbat ziua" in data["message"].lower()

        state = await _fetch_state(db_session, session.session_id)
        assert state["day"] != SAT_29
        assert state["phase"] == "collecting"
        assert state["awaiting_field"] == "time"


# ─── Defect 2: reject, reject, explain, accept ────────────────────────────────
# The reject-count sequence itself is exercised end to end in
# tests/test_t10_classification.py::TestInvalidNameObscenity — updated there
# (per D25) rather than duplicated here, since that's where T0.10 first
# introduced the rejection-loop tests this session extends.

class TestDefect2NameExplanationWording:
    @pytest.mark.unit
    def test_name_required_explanation_message_exists(self):
        assert get_message("NAME_REQUIRED_EXPLANATION", "ro") == (
            "Am nevoie de numele dumneavoastră complet pentru programare. Îl puteți scrie?"
        )
        assert get_message("NAME_REQUIRED_EXPLANATION", "en") == (
            "I need your full name for the booking. Could you write it?"
        )


# ─── Wording 1: widget-config prefers greeting_template ───────────────────────

class TestWording1WidgetConfigGreetingTemplate:
    @pytest.mark.api
    async def test_greeting_template_preferred_and_substituted(
        self, client, db_session, sample_client
    ):
        sample_client.widget_config = {
            **(sample_client.widget_config or {}),
            "welcome_message": "Bună! Sunt TestBot, asistent DIFERIT. Cu ce te pot ajuta?",
            "greeting_template": "Bună! Sunt {bot_name} de la {business_name}. Cu ce vă pot ajuta azi?",
        }
        await db_session.commit()

        response = await client.get(f"/api/widget-config/{sample_client.client_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["welcome_message"] == (
            "Bună! Sunt TestBot de la Test Salon. Cu ce vă pot ajuta azi?"
        )

    @pytest.mark.api
    async def test_falls_back_to_welcome_message_when_no_greeting_template(
        self, client, db_session, sample_client
    ):
        sample_client.widget_config = {
            **(sample_client.widget_config or {}),
            "welcome_message": "Bună! Sunt TestBot. Cu ce te pot ajuta?",
        }
        sample_client.widget_config.pop("greeting_template", None)
        await db_session.commit()

        response = await client.get(f"/api/widget-config/{sample_client.client_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["welcome_message"] == "Bună! Sunt TestBot. Cu ce te pot ajuta?"


# ─── Wording 2: repeated greeting uses a varied form ───────────────────────────

class TestWording2RepeatedGreeting:
    @pytest.mark.unit
    def test_is_greeting_message_matches_pure_greetings(self):
        assert is_greeting_message("salut") is True
        assert is_greeting_message("Bună!") is True
        assert is_greeting_message("Bună ziua") is True
        assert is_greeting_message("hello") is True

    @pytest.mark.unit
    def test_is_greeting_message_excludes_greeting_plus_content(self):
        assert is_greeting_message("Bună, vreau o programare") is False
        assert is_greeting_message("Salut, ce mai faci?") is False

    @pytest.mark.api
    async def test_repeated_greeting_mid_conversation_uses_varied_form(
        self, client, db_session, sample_client, monkeypatch
    ):
        _fake_calendar(monkeypatch)
        _fail_gpt(monkeypatch)
        state = {
            "phase": "idle", "service": None, "name": None, "email": None,
            "day": None, "day_name": None, "day_slots": [],
            "time": None, "proposed_time": None,
            "awaiting_field": None, "awaiting_booking_confirm": False,
        }
        session = await _make_session(
            db_session, sample_client.client_id, state,
            prior_turns=[("cât costă un tuns?", "80 RON.")],
        )

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "salut", "session_id": session.session_id},
        )
        assert response.status_code == 200
        assert response.json()["message"] == "Spuneți-mi cu ce vă pot ajuta."

    @pytest.mark.api
    async def test_first_greeting_of_conversation_still_reaches_gpt(
        self, client, db_session, sample_client, monkeypatch
    ):
        _fake_calendar(monkeypatch)
        calls = _stub_gpt(monkeypatch, answer="Bună! Cu ce te pot ajuta?")

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "salut"},
        )
        assert response.status_code == 200
        assert len(calls) == 1

    @pytest.mark.api
    async def test_greeting_mid_booking_does_not_interrupt_it(
        self, client, db_session, sample_client, monkeypatch
    ):
        sample_client.service_durations = {"detartraj": 30}
        await db_session.commit()
        _fake_calendar(monkeypatch)
        _fail_gpt(monkeypatch)
        state = {
            "phase": "collecting", "service": "detartraj", "name": None, "email": None,
            "day": None, "day_name": None, "day_slots": [],
            "time": None, "proposed_time": None,
            "awaiting_field": "name", "awaiting_booking_confirm": False,
        }
        session = await _make_session(
            db_session, sample_client.client_id, state,
            prior_turns=[("vreau detartraj", "Cum vă numiți?")],
        )

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "salut", "session_id": session.session_id},
        )
        assert response.status_code == 200
        assert response.json()["message"] != "Spuneți-mi cu ce vă pot ajuta."

        state_after = await _fetch_state(db_session, session.session_id)
        assert state_after["phase"] == "collecting"
        assert state_after["service"] == "detartraj"


# ─── Wording 3: services question drops the redundant "Avem:" clause ──────────

class TestWording3ServicesQuestionNoAvemClause:
    @pytest.mark.api
    async def test_services_question_before_service_chosen_has_no_avem_clause(
        self, client, db_session, sample_client, monkeypatch
    ):
        sample_client.service_durations = {"detartraj": 30, "albire": 60}
        await db_session.commit()
        _fake_calendar(monkeypatch)
        _fail_gpt(monkeypatch)

        r1 = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "vreau o programare"},
        )
        session_id = r1.json()["session_id"]

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "ce servicii aveți?", "session_id": session_id},
        )
        assert response.status_code == 200
        msg = response.json()["message"]
        assert "detartraj" in msg.lower() and "albire" in msg.lower()
        assert "avem:" not in msg.lower()
        assert get_message("ASK_SERVICE_NO_LIST", "ro") in msg


# ─── Wording 4: confirmation email line ────────────────────────────────────────

class TestWording4ConfirmationEmailLine:
    @pytest.mark.unit
    def test_final_confirmation_email_line_new_wording(self):
        assert get_message("FINAL_CONFIRMATION_EMAIL_LINE", "ro").format(email="x@y.ro") == (
            "Confirmarea va fi trimisă pe x@y.ro."
        )
