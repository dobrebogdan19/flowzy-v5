"""
FlowzyAI v5.0 - Tests for T0.7's five confirmed live-booking-path defects.

Each class targets one defect from docs/BACKEND-PROMPTS.md's T0.7 spec:
  1. Field order: service must be asked before name on turn one.
  2. dateparser's permissive pass must not resolve "nu" (or other bare
     negation/short replies) to a date.
  3. An email sent during the scheduling phase must replace the stored one
     and the re-shown confirmation must carry the new address.
  4. A one-character typo of a common provider domain must be caught; a
     legitimate rare domain must not be rejected.
  5. The system prompt's tone block must instruct formal address.
"""
import json
from datetime import date

import pytest
from sqlalchemy import select

from app.messages import get_message
from app.models.session import ChatSession
from app.services.session_service import get_booking_state
from app.services.ai_service import (
    AIService, _resolve_relative_date, looks_like_email_typo,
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


def _freeze_today(monkeypatch, frozen: date):
    """T3d.5 (D38): appointment_service.create_appointment()'s own
    `if apt_date < date.today()` guard (appointment_service.py:44)
    re-validates against the REAL machine clock at booking time,
    independent of whatever date a test's own fixture data hardcodes -
    same mechanism and same reasoning as
    test_t06d_day_outcomes_and_wording.py's own `_freeze_today` helper
    (not imported from there - that module's is private to it, and
    duplicating four lines is cheaper than cross-file coupling for a
    same-shape but independent need)."""
    class _FixedDate(date):
        @classmethod
        def today(cls):
            return frozen
    monkeypatch.setattr("app.services.appointment_service.date", _FixedDate)


async def _fetch_state(db_session, session_id) -> dict:
    result = await db_session.execute(
        select(ChatSession).where(ChatSession.session_id == session_id)
    )
    session = result.scalar_one()
    return get_booking_state(session.messages)


# ─── Defect 1: service must be asked before name on turn one ─────────────────

class TestDefect1FieldOrder:
    @pytest.mark.api
    async def test_awaiting_field_is_service_not_name_on_turn_one(
        self, client, db_session, sample_client, monkeypatch
    ):
        _fake_calendar(monkeypatch)
        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "vreau o programare"},
        )
        assert response.status_code == 200
        data = response.json()

        state = await _fetch_state(db_session, data["session_id"])
        assert state["phase"] == "collecting"
        assert state["awaiting_field"] == "service"
        # The hardcoded "Cum te cheamă?" universal name re-ask must not fire
        # on turn one anymore — it only fires when awaiting_field == "name".
        assert "cum te cheamă" not in data["message"].lower()


# ─── Defect 2: "nu" (and other short replies) must not resolve to a date ─────

class TestDefect2DateparserGuard:
    TODAY = date(2026, 8, 18)

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "word", ["nu", "nope", "ba", "nicidecum", "negativ", "refuz"]
    )
    def test_negation_words_do_not_resolve_to_a_date(self, word):
        assert _resolve_relative_date(word, self.TODAY) is None

    @pytest.mark.unit
    @pytest.mark.parametrize("phrase", ["da", "ok", "poate", "nu stiu", "merge"])
    def test_common_short_replies_do_not_resolve_to_a_date(self, phrase):
        assert _resolve_relative_date(phrase, self.TODAY) is None

    @pytest.mark.unit
    def test_permissive_pass_is_not_removed_digit_bearing_phrase_still_resolves(self):
        """Guard only blocks signal-free input — a relative phrase with a
        digit (which the restricted RO pass alone can miss) must still
        resolve, proving the permissive pass itself wasn't deleted."""
        resolved = _resolve_relative_date("peste 2 zile", self.TODAY)
        assert resolved == date(2026, 8, 20)


# ─── Defect 3: email correction in the scheduling phase ──────────────────────

class TestDefect3EmailCorrectionInScheduling:
    def _scheduling_state(self, email="ion.gresit@test.ro"):
        return {
            "phase": "scheduling",
            "service": "Tuns bărbați",
            "name": "Ion Popescu",
            "email": email,
            "day": "2026-08-20",
            "day_name": "JOI 20 AUGUST",
            "day_slots": ["10:00", "10:30"],
            "time": "10:00",
            "proposed_time": None,
            "awaiting_field": None,
            "awaiting_booking_confirm": False,
        }

    async def _make_session(self, db_session, client_id, state):
        session = ChatSession(
            session_id=ChatSession.generate_id(),
            client_id=client_id,
            messages=[{"role": "system_state", "content": json.dumps(state)}],
            expires_at=ChatSession.default_expiry(),
        )
        db_session.add(session)
        await db_session.commit()
        return session

    @pytest.mark.api
    async def test_email_sent_in_scheduling_replaces_stored_email(
        self, client, db_session, sample_client, monkeypatch
    ):
        _fake_calendar(monkeypatch)
        session = await self._make_session(db_session, sample_client.client_id, self._scheduling_state())

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={
                "message": "am greșit, e ion.corect@test.ro",
                "session_id": session.session_id,
            },
        )
        assert response.status_code == 200
        data = response.json()

        # Acknowledgement + confirmation both present in the same reply.
        assert "ion.corect@test.ro" in data["message"]

        state = await _fetch_state(db_session, session.session_id)
        assert state["email"] == "ion.corect@test.ro"
        assert state["phase"] == "scheduling"

    @pytest.mark.api
    async def test_reshown_confirmation_carries_new_address(
        self, client, db_session, sample_client, monkeypatch
    ):
        _fake_calendar(monkeypatch)
        session = await self._make_session(db_session, sample_client.client_id, self._scheduling_state())

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={
                "message": "am gresit, e ion.corect@test.ro",
                "session_id": session.session_id,
            },
        )
        data = response.json()
        # The confirmation question itself (not just the ack line) must
        # show the corrected email, not the old one.
        assert "ion.gresit@test.ro" not in data["message"]
        assert "ion.corect@test.ro" in data["message"]


# ─── Defect 4: email typo detection ───────────────────────────────────────────

class TestDefect4EmailTypoDetection:
    @pytest.mark.unit
    @pytest.mark.parametrize(
        "email",
        [
            "dobrebogdan@gmail.cmm",
            "user@yahoo.con",
            "user@yaho.com",
            "user@outlook.con",
            "user@hotmail.con",
            "user@icloud.co",
        ],
    )
    def test_one_character_typo_of_common_provider_is_flagged(self, email):
        assert looks_like_email_typo(email) is True

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "email",
        [
            "user@gmail.com", "user@yahoo.com", "user@yahoo.ro",
            "user@outlook.com", "user@hotmail.com", "user@icloud.com",
        ],
    )
    def test_exact_common_domains_are_not_flagged(self, email):
        assert looks_like_email_typo(email) is False

    @pytest.mark.unit
    def test_legitimate_rare_domain_is_not_rejected(self):
        """An unfamiliar-but-valid TLD must never be flagged merely for
        being unfamiliar — only near-misses of a common provider."""
        assert looks_like_email_typo("contact@dermaclinic.ro") is False

    def _collecting_state(self):
        return {
            "phase": "collecting",
            "service": "Tuns bărbați",
            "name": "Ion Popescu",
            "email": None,
            "day": None, "day_name": None, "day_slots": [],
            "time": None, "proposed_time": None,
            "awaiting_field": "email",
            "awaiting_booking_confirm": False,
        }

    async def _make_session(self, db_session, client_id, state):
        session = ChatSession(
            session_id=ChatSession.generate_id(),
            client_id=client_id,
            messages=[{"role": "system_state", "content": json.dumps(state)}],
            expires_at=ChatSession.default_expiry(),
        )
        db_session.add(session)
        await db_session.commit()
        return session

    @pytest.mark.api
    async def test_typo_domain_is_not_saved_and_customer_is_asked_to_retype(
        self, client, db_session, sample_client, monkeypatch
    ):
        _fake_calendar(monkeypatch)
        session = await self._make_session(db_session, sample_client.client_id, self._collecting_state())

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "ion@gmail.cmm", "session_id": session.session_id},
        )
        data = response.json()
        assert "nu pare valid" in data["message"].lower()

        state = await _fetch_state(db_session, session.session_id)
        assert state["email"] is None

    @pytest.mark.api
    async def test_legitimate_rare_domain_is_accepted_and_saved(
        self, client, db_session, sample_client, monkeypatch
    ):
        _fake_calendar(monkeypatch)
        session = await self._make_session(db_session, sample_client.client_id, self._collecting_state())

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "ion@dermaclinic.ro", "session_id": session.session_id},
        )
        data = response.json()
        assert "nu pare valid" not in data["message"].lower()

        state = await _fetch_state(db_session, session.session_id)
        assert state["email"] == "ion@dermaclinic.ro"


# ─── Defect 5: tone block must instruct formal address ───────────────────────

class TestDefect5ToneBlockFormal:
    def _make_client(self, tone="friendly", language="ro"):
        from unittest.mock import MagicMock
        c = MagicMock()
        c.bot_name = "Ana"
        c.business_name = "DentPlus"
        c.knowledge_base = ""
        c.contact = {"phone": "0700", "email": "x@x.com"}
        c.features = ["calendar", "email"]
        c.widget_config = {"language": language, "tone": tone}
        c.token_limit = 500
        c.schedule = None
        return c

    @pytest.mark.unit
    def test_default_tone_instructs_dumneavoastra(self):
        """Per Dobre's decision (D5.T0.7): formal address everywhere, for
        every client — including the default/'friendly' tone, which
        previously forbade it outright."""
        ai = AIService()
        prompt = ai.build_system_prompt(self._make_client("friendly"))
        assert "dumneavoastră" in prompt
        assert "OBLIGATORIU" in prompt

    @pytest.mark.unit
    def test_default_tone_no_longer_forbids_dumneavoastra(self):
        ai = AIService()
        prompt = ai.build_system_prompt(self._make_client("friendly"))
        # The old rule's forbidden-word framing must not still ban the
        # approved wording table's own forms.
        forbidden_section = prompt[prompt.find("INTERZIS"):prompt.find("OBLIGATORIU")]
        assert "dumneavoastră" not in forbidden_section
        assert "doriți" not in forbidden_section

    @pytest.mark.unit
    def test_default_tone_examples_match_approved_wording(self):
        ai = AIService()
        prompt = ai.build_system_prompt(self._make_client("friendly"))
        assert "Cum vă numiți?" in prompt
        assert "Pentru ce serviciu doriți programare?" in prompt

    @pytest.mark.unit
    def test_final_reminder_also_instructs_formal(self):
        ai = AIService()
        prompt = ai.build_system_prompt(self._make_client("friendly"))
        reminder = prompt[prompt.find("REAMINTIRE"):]
        assert "dumneavoastră" in reminder
        assert 'NICIODATĂ „vrei"' in reminder or "NICIODATĂ „vrei”" in reminder


# ─── D5 (BACKEND-DECISIONS.md): a clean booking must still produce zero GPT
#     calls. Defect 3 added new logic to the scheduling-phase SC2 short-
#     circuit — verify it still never falls through to AIService.chat(). ───

class TestD5ZeroGptCallsPreserved:
    @pytest.mark.api
    async def test_full_clean_booking_and_a_mid_scheduling_email_correction_never_call_gpt(
        self, client, db_session, sample_client, monkeypatch
    ):
        # T3d.5 (D38): the "2026-08-25" below is hardcoded - freeze "today"
        # safely before it so create_appointment()'s real no-past-bookings
        # guard doesn't reject it once the actual calendar catches up.
        _freeze_today(monkeypatch, date(2026, 8, 24))
        sample_client.service_durations = {"Tuns bărbați": 30}
        await db_session.commit()

        days = [{
            "date": "2026-08-25", "day_name": "marți", "day": 25,
            "month": "august", "slots": ["10:00", "10:30", "11:00"],
        }]
        _fake_calendar(monkeypatch, days)

        async def _fail_if_called(*args, **kwargs):
            raise AssertionError("AIService.chat() was called — D5 violated")

        monkeypatch.setattr(AIService, "chat", _fail_if_called)

        session_id = None

        async def _turn(message):
            nonlocal session_id
            payload = {"message": message}
            if session_id:
                payload["session_id"] = session_id
            resp = await client.post(f"/api/chat/{sample_client.client_id}", json=payload)
            assert resp.status_code == 200
            data = resp.json()
            session_id = data["session_id"]
            return data

        await _turn("vreau o programare")
        service_turn_data = await _turn("Tuns bărbați")
        assert "cum vă numiți" in service_turn_data["message"].lower()
        await _turn("Ion Popescu")
        await _turn("ion.gresit@test.ro")
        await _turn("marți")
        confirm_data = await _turn("10:00")
        # T0.6d rewired this site (was "Perfect! Să confirm: ... Este totul
        # corect?") to the approved FINAL_CONFIRMATION wording ("Vă rezerv
        # ... Confirmați?") — updated pin, not a weakened assertion; the new
        # text is this session's own approved wording table, verbatim.
        # FIX-C (Session 55, D55): "Confirm?" → "Confirmați?", Dobre's
        # approved fix for the odd Romanian phrasing.
        assert "vă rezerv" in confirm_data["message"].lower()
        assert "confirmați?" in confirm_data["message"].lower()
        # Mid-scheduling email correction (Defect 3) — must also stay GPT-free.
        corrected_data = await _turn("am gresit, e ion.corect@test.ro")
        assert "ion.corect@test.ro" in corrected_data["message"]
        final_data = await _turn("da")
        # T6.5 (D49): this test's own _fake_calendar() only patches chat.py's
        # calendar binding (see its docstring/definition above) - it never
        # patched appointment_service.py's own get_calendar_service() call,
        # so the actual booking-time check has always hit a real,
        # credential-less CalendarService. Before T6.5, is_slot_available()
        # on that dead-token service returned True (a false positive -
        # "nothing booked" was indistinguishable from "couldn't check"),
        # so this assertion used to read `is True`: the booking silently
        # went through into a slot nobody actually verified, then failed at
        # create_event() too and got marked/notified by T6's own path (a
        # "harmless" side effect from T6's perspective — see Session 43's
        # log entry — but exactly the silent-double-booking risk T6.5 exists
        # to close). Now is_slot_available() correctly reports "unverifiable"
        # and the booking is refused instead of created. GPT call count is
        # unaffected either way — `AIService.chat` stays monkeypatched to
        # raise for the whole test, including this turn.
        assert final_data["appointment_created"] is False
        assert final_data["message"] == get_message("CALENDAR_CANNOT_VERIFY", "ro").format(
            phone=sample_client.contact["phone"]
        )

        state = await _fetch_state(db_session, session_id)
        assert state["phase"] == "scheduling"
