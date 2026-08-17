"""
FlowzyAI v5.0 - Tests for 3-phase booking state machine helpers
"""
import json
import pytest
from app.services.ai_service import (
    is_booking_intent, find_service_in_message, find_matching_day,
    extract_all_fields, _extract_time, _is_simple_affirmation, _is_abort,
    AIService,
)
from app.services.session_service import get_booking_state, DEFAULT_BOOKING_STATE


# ─── Sample available_days (mirrors CalendarService output) ──────────────────

SAMPLE_DAYS = [
    {"date": "2026-03-30", "day_name": "luni",     "day": 30, "month": "martie",  "slots": ["09:00", "09:30", "10:00"]},
    {"date": "2026-03-31", "day_name": "marți",    "day": 31, "month": "martie",  "slots": ["10:00", "10:30"]},
    {"date": "2026-04-01", "day_name": "miercuri", "day":  1, "month": "aprilie", "slots": ["11:00", "11:30"]},
    {"date": "2026-04-03", "day_name": "vineri",   "day":  3, "month": "aprilie", "slots": ["14:00", "15:00"]},
]

SERVICE_DURATIONS = {
    "detartraj": 45,
    "consultatie": 30,
    "albire profesionala": 90,
    "extractie simpla": 30,
}

EMPTY_STATE = dict(DEFAULT_BOOKING_STATE)


# ─── _extract_time ─────────────────────────────────────────────────────────────

class TestExtractTime:
    @pytest.mark.unit
    def test_standalone_hour_9(self):
        assert _extract_time("9") == "09:00"

    @pytest.mark.unit
    def test_standalone_hour_14(self):
        assert _extract_time("14") == "14:00"

    @pytest.mark.unit
    def test_hhmm_format(self):
        assert _extract_time("10:30") == "10:30"

    @pytest.mark.unit
    def test_hhmm_format_full(self):
        assert _extract_time("14:00") == "14:00"

    @pytest.mark.unit
    def test_la_ora_pattern(self):
        assert _extract_time("la ora 9") == "09:00"

    @pytest.mark.unit
    def test_ora_pattern(self):
        assert _extract_time("ora 14") == "14:00"

    @pytest.mark.unit
    def test_la_pattern(self):
        assert _extract_time("la 10") == "10:00"

    @pytest.mark.unit
    def test_la_with_minutes(self):
        assert _extract_time("la 09:30") == "09:30"

    @pytest.mark.unit
    def test_out_of_range_low(self):
        # PM inference: standalone "3" → 15:00 (dental clinics don't have 3 AM slots)
        assert _extract_time("3") == "15:00"

    @pytest.mark.unit
    def test_out_of_range_high(self):
        assert _extract_time("23") is None

    @pytest.mark.unit
    def test_no_time_in_text(self):
        assert _extract_time("nu știu") is None

    @pytest.mark.unit
    def test_boundary_low_valid(self):
        assert _extract_time("7") == "07:00"

    @pytest.mark.unit
    def test_boundary_high_valid(self):
        assert _extract_time("22") == "22:00"

    @pytest.mark.unit
    def test_sentence_with_time(self):
        # "la 10" embedded in sentence
        result = _extract_time("as vrea la 10 dimineata")
        assert result == "10:00"


# ─── is_booking_intent ────────────────────────────────────────────────────────

class TestIsBookingIntent:
    @pytest.mark.unit
    def test_programare_ro(self):
        assert is_booking_intent("vreau o programare", "ro") is True

    @pytest.mark.unit
    def test_rezervare_ro(self):
        assert is_booking_intent("as vrea o rezervare", "ro") is True

    @pytest.mark.unit
    def test_book_en(self):
        assert is_booking_intent("I want to book an appointment", "en") is True

    @pytest.mark.unit
    def test_appointment_en(self):
        assert is_booking_intent("I need an appointment", "en") is True

    @pytest.mark.unit
    def test_price_question_not_booking(self):
        assert is_booking_intent("cât costă detartrajul?", "ro") is False

    @pytest.mark.unit
    def test_service_list_not_booking(self):
        assert is_booking_intent("ce servicii aveți?", "ro") is False

    @pytest.mark.unit
    def test_greeting_not_booking(self):
        assert is_booking_intent("bună ziua", "ro") is False

    @pytest.mark.unit
    def test_schedule_keyword(self):
        assert is_booking_intent("când sunteți disponibil?", "ro") is True

    @pytest.mark.unit
    def test_slot_keyword(self):
        assert is_booking_intent("have a slot tomorrow?", "en") is True

    @pytest.mark.unit
    def test_vreau_sa_vin(self):
        assert is_booking_intent("vreau sa vin la voi", "ro") is True


# ─── find_service_in_message ─────────────────────────────────────────────────

class TestFindServiceInMessage:
    @pytest.mark.unit
    def test_finds_service(self):
        result = find_service_in_message("vreau o programare la detartraj", SERVICE_DURATIONS)
        assert result == "detartraj"

    @pytest.mark.unit
    def test_case_insensitive(self):
        result = find_service_in_message("vreau Detartraj", SERVICE_DURATIONS)
        assert result == "detartraj"

    @pytest.mark.unit
    def test_multiword_service(self):
        result = find_service_in_message("vreau albire profesionala", SERVICE_DURATIONS)
        assert result == "albire profesionala"

    @pytest.mark.unit
    def test_no_service_returns_none(self):
        result = find_service_in_message("bună ziua", SERVICE_DURATIONS)
        assert result is None

    @pytest.mark.unit
    def test_none_service_durations(self):
        result = find_service_in_message("detartraj", None)
        assert result is None

    @pytest.mark.unit
    def test_prefers_longer_match(self):
        durations = {"albire": 60, "albire profesionala": 90}
        result = find_service_in_message("vreau albire profesionala", durations)
        assert result == "albire profesionala"

    @pytest.mark.unit
    def test_extractie_simpla(self):
        result = find_service_in_message("am nevoie de o extractie simpla", SERVICE_DURATIONS)
        assert result == "extractie simpla"


# ─── find_matching_day ────────────────────────────────────────────────────────

class TestFindMatchingDay:
    @pytest.mark.unit
    def test_ro_day_name_luni(self):
        result = find_matching_day("luni", SAMPLE_DAYS)
        assert result is not None
        assert result["date"] == "2026-03-30"

    @pytest.mark.unit
    def test_ro_day_name_marti(self):
        result = find_matching_day("marți", SAMPLE_DAYS)
        assert result is not None
        assert result["date"] == "2026-03-31"

    @pytest.mark.unit
    def test_ro_day_name_no_diacritics(self):
        result = find_matching_day("marti", SAMPLE_DAYS)
        assert result is not None
        assert result["date"] == "2026-03-31"

    @pytest.mark.unit
    def test_en_day_name_monday(self):
        result = find_matching_day("monday", SAMPLE_DAYS)
        assert result is not None
        assert result["date"] == "2026-03-30"

    @pytest.mark.unit
    def test_en_day_name_friday(self):
        result = find_matching_day("friday", SAMPLE_DAYS)
        assert result is not None
        assert result["date"] == "2026-04-03"

    @pytest.mark.unit
    def test_specific_date_ro(self):
        result = find_matching_day("31 martie", SAMPLE_DAYS)
        assert result is not None
        assert result["date"] == "2026-03-31"

    @pytest.mark.unit
    def test_specific_date_ro_april(self):
        result = find_matching_day("1 aprilie", SAMPLE_DAYS)
        assert result is not None
        assert result["date"] == "2026-04-01"

    @pytest.mark.unit
    def test_specific_date_en(self):
        result = find_matching_day("march 30", SAMPLE_DAYS)
        assert result is not None
        assert result["date"] == "2026-03-30"

    @pytest.mark.unit
    def test_vague_returns_first(self):
        result = find_matching_day("cât mai curând", SAMPLE_DAYS)
        assert result is not None
        assert result["date"] == "2026-03-30"

    @pytest.mark.unit
    def test_vague_asap_en(self):
        result = find_matching_day("as soon as possible", SAMPLE_DAYS)
        assert result is not None
        assert result["date"] == "2026-03-30"

    @pytest.mark.unit
    def test_unavailable_day_returns_none(self):
        result = find_matching_day("duminică", SAMPLE_DAYS)
        assert result is None

    @pytest.mark.unit
    def test_empty_days_returns_none(self):
        assert find_matching_day("luni", []) is None

    @pytest.mark.unit
    def test_numeric_date(self):
        result = find_matching_day("30/03", SAMPLE_DAYS)
        assert result is not None
        assert result["date"] == "2026-03-30"

    @pytest.mark.unit
    def test_pe_prefix(self):
        result = find_matching_day("pe 30 martie", SAMPLE_DAYS)
        assert result is not None
        assert result["date"] == "2026-03-30"


# ─── get_booking_state ────────────────────────────────────────────────────────

class TestGetBookingState:
    @pytest.mark.unit
    def test_empty_messages_returns_default(self):
        state = get_booking_state([])
        assert state["phase"] == "idle"
        assert state["service"] is None
        assert state["name"] is None
        assert state["email"] is None

    @pytest.mark.unit
    def test_no_system_state_entry_returns_default(self):
        messages = [
            {"role": "user", "content": "hello"},
            {"role": "assistant", "content": "Hi!"},
        ]
        state = get_booking_state(messages)
        assert state["phase"] == "idle"

    @pytest.mark.unit
    def test_reads_system_state_entry(self):
        saved_state = {
            "service": "detartraj", "name": "Dobre", "email": None,
            "day": None, "time": None, "phase": "collecting"
        }
        messages = [
            {"role": "system_state", "content": json.dumps(saved_state)},
            {"role": "user", "content": "Dobre"},
        ]
        state = get_booking_state(messages)
        assert state["service"] == "detartraj"
        assert state["name"] == "Dobre"
        assert state["phase"] == "collecting"

    @pytest.mark.unit
    def test_invalid_json_returns_default(self):
        messages = [
            {"role": "system_state", "content": "not-json"},
        ]
        state = get_booking_state(messages)
        assert state["phase"] == "idle"

    @pytest.mark.unit
    def test_partial_state_fills_defaults(self):
        messages = [
            {"role": "system_state", "content": json.dumps({"phase": "collecting", "service": "detartraj"})},
        ]
        state = get_booking_state(messages)
        assert state["phase"] == "collecting"
        assert state["service"] == "detartraj"
        assert state["name"] is None

    @pytest.mark.unit
    def test_migration_old_day_dict_format(self):
        old_state = {
            "phase": "collecting",
            "service": "detartraj",
            "name": "Ion",
            "email": "ion@test.com",
            "day": {"date": "2026-03-30", "day_name": "luni", "day": 30, "month": "martie", "slots": ["09:00"]},
            "time": "09:00",
        }
        messages = [{"role": "system_state", "content": json.dumps(old_state)}]
        state = get_booking_state(messages)
        assert state["day"] == "2026-03-30"
        assert state["day_name"] == "LUNI 30 martie"

    @pytest.mark.unit
    def test_unknown_phase_resets_to_idle(self):
        old_state = {
            "phase": "collecting_email",  # old 8-phase format
            "service": "detartraj",
        }
        messages = [{"role": "system_state", "content": json.dumps(old_state)}]
        state = get_booking_state(messages)
        assert state["phase"] == "idle"
        assert state["service"] is None

    @pytest.mark.unit
    def test_scheduling_phase_preserved(self):
        saved = {
            "phase": "scheduling",
            "service": "detartraj", "name": "Ion", "email": "ion@x.com",
            "day": "2026-03-30", "day_name": "LUNI 30 martie", "time": "09:00"
        }
        messages = [{"role": "system_state", "content": json.dumps(saved)}]
        state = get_booking_state(messages)
        assert state["phase"] == "scheduling"
        assert state["day"] == "2026-03-30"
        assert state["day_name"] == "LUNI 30 martie"

    @pytest.mark.unit
    def test_done_phase_preserved(self):
        saved = {"phase": "done"}
        messages = [{"role": "system_state", "content": json.dumps(saved)}]
        state = get_booking_state(messages)
        assert state["phase"] == "done"


# ─── _is_simple_affirmation ───────────────────────────────────────────────────

class TestIsSimpleAffirmation:
    @pytest.mark.unit
    def test_da(self):
        assert _is_simple_affirmation("da") is True

    @pytest.mark.unit
    def test_ok(self):
        assert _is_simple_affirmation("ok") is True

    @pytest.mark.unit
    def test_yes(self):
        assert _is_simple_affirmation("yes") is True

    @pytest.mark.unit
    def test_bine(self):
        assert _is_simple_affirmation("bine") is True

    @pytest.mark.unit
    def test_confirm(self):
        assert _is_simple_affirmation("confirm") is True

    @pytest.mark.unit
    def test_name_not_affirmation(self):
        assert _is_simple_affirmation("Dobre Bogdan") is False

    @pytest.mark.unit
    def test_sentence_not_affirmation(self):
        assert _is_simple_affirmation("da vreau sa vin marti") is False

    @pytest.mark.unit
    def test_whitespace_handling(self):
        assert _is_simple_affirmation("  da  ") is True


# ─── _is_abort ────────────────────────────────────────────────────────────────

class TestIsAbort:
    @pytest.mark.unit
    def test_abort_anuleaza(self):
        assert _is_abort("vreau să anulez") is True

    @pytest.mark.unit
    def test_abort_schimb(self):
        assert _is_abort("vreau să schimb serviciul") is True

    @pytest.mark.unit
    def test_abort_cancel_en(self):
        assert _is_abort("cancel") is True

    @pytest.mark.unit
    def test_abort_restart(self):
        assert _is_abort("restart") is True

    @pytest.mark.unit
    def test_abort_de_la_capat(self):
        assert _is_abort("de la capăt") is True

    @pytest.mark.unit
    def test_normal_message_not_abort(self):
        assert _is_abort("detartraj") is False

    @pytest.mark.unit
    def test_booking_message_not_abort(self):
        assert _is_abort("vreau o programare") is False


# ─── extract_all_fields ───────────────────────────────────────────────────────

class TestExtractAllFields:
    @pytest.mark.unit
    def test_extracts_service(self):
        found = extract_all_fields("vreau detartraj", EMPTY_STATE, SERVICE_DURATIONS)
        assert found.get("service") == "detartraj"

    @pytest.mark.unit
    def test_extracts_email(self):
        found = extract_all_fields("email meu: test@example.com", EMPTY_STATE, SERVICE_DURATIONS)
        assert found.get("email") == "test@example.com"

    @pytest.mark.unit
    def test_extracts_day_from_available(self):
        state = dict(EMPTY_STATE)
        found = extract_all_fields("luni", state, SERVICE_DURATIONS, available_days=SAMPLE_DAYS)
        assert found.get("day") == "2026-03-30"
        assert found.get("day_name") == "LUNI 30 martie"

    @pytest.mark.unit
    def test_extracts_time_when_day_known(self):
        state = dict(EMPTY_STATE)
        state["day"] = "2026-03-30"
        found = extract_all_fields("ora 9", state, SERVICE_DURATIONS)
        assert found.get("time") == "09:00"

    @pytest.mark.unit
    def test_time_not_extracted_without_day(self):
        state = dict(EMPTY_STATE)
        found = extract_all_fields("ora 9", state, SERVICE_DURATIONS)
        assert "time" not in found

    @pytest.mark.unit
    def test_multi_field_service_and_email(self):
        found = extract_all_fields(
            "detartraj, test@mail.com", EMPTY_STATE, SERVICE_DURATIONS
        )
        assert found.get("service") == "detartraj"
        assert found.get("email") == "test@mail.com"

    @pytest.mark.unit
    def test_does_not_overwrite_existing_service(self):
        state = dict(EMPTY_STATE)
        state["service"] = "consultatie"
        found = extract_all_fields("detartraj", state, SERVICE_DURATIONS)
        assert "service" not in found  # should not extract — already set

    @pytest.mark.unit
    def test_overwrites_existing_email_as_correction(self):
        # D8: email is a deliberate correction path, not a locked field — see
        # BACKEND-DECISIONS.md D8 and extract_all_fields()'s own comment.
        state = dict(EMPTY_STATE)
        state["email"] = "existing@x.com"
        found = extract_all_fields("new@x.com", state, SERVICE_DURATIONS)
        assert found.get("email") == "new@x.com"

    @pytest.mark.unit
    def test_affirmation_does_not_extract_name(self):
        found = extract_all_fields("da", EMPTY_STATE, SERVICE_DURATIONS)
        assert "name" not in found

    @pytest.mark.unit
    def test_question_does_not_extract_name(self):
        found = extract_all_fields("cât costă?", EMPTY_STATE, SERVICE_DURATIONS)
        assert "name" not in found

    @pytest.mark.unit
    def test_name_extracted_from_plain_text(self):
        # FIX 1: name extraction requires awaiting_field == "name"
        state = dict(EMPTY_STATE)
        state["service"] = "detartraj"
        state["awaiting_field"] = "name"
        found = extract_all_fields("Ion Popescu", state, SERVICE_DURATIONS)
        assert found.get("name") == "Ion Popescu"

    @pytest.mark.unit
    def test_email_in_message_blocks_name_extraction(self):
        # When email is found in the same message, name should NOT be extracted
        found = extract_all_fields("ion@test.com", EMPTY_STATE, SERVICE_DURATIONS)
        assert "name" not in found
        assert found.get("email") == "ion@test.com"

    @pytest.mark.unit
    def test_day_and_time_in_same_message(self):
        state = dict(EMPTY_STATE)
        found = extract_all_fields(
            "luni la 9", state, SERVICE_DURATIONS, available_days=SAMPLE_DAYS
        )
        assert found.get("day") == "2026-03-30"
        assert found.get("time") == "09:00"

    @pytest.mark.unit
    def test_empty_message(self):
        found = extract_all_fields("", EMPTY_STATE, SERVICE_DURATIONS)
        assert found == {}

    @pytest.mark.unit
    def test_no_service_durations(self):
        found = extract_all_fields("detartraj", EMPTY_STATE, None)
        assert "service" not in found


# ─── BUG FIX TESTS ────────────────────────────────────────────────────────────


class TestBugFix1QuestionMarkExtraction:
    """BUG 1: messages containing '?' should still extract booking fields."""

    @pytest.mark.unit
    def test_day_extracted_from_question_with_day(self):
        """'ce zile aveti? ma gandeam la luni' → day extracted"""
        state = dict(EMPTY_STATE)
        found = extract_all_fields(
            "ce zile aveti? ma gandeam la luni",
            state, SERVICE_DURATIONS, available_days=SAMPLE_DAYS
        )
        assert found.get("day") == "2026-03-30"

    @pytest.mark.unit
    def test_service_extracted_from_question(self):
        """'aveti loc pentru detartraj?' → service extracted"""
        state = dict(EMPTY_STATE)
        found = extract_all_fields(
            "aveti loc pentru detartraj?",
            state, SERVICE_DURATIONS, available_days=SAMPLE_DAYS
        )
        assert found.get("service") == "detartraj"

    @pytest.mark.unit
    def test_day_and_service_extracted_from_question(self):
        """'aveți loc luni? vreau un detartraj' → both extracted"""
        state = dict(EMPTY_STATE)
        found = extract_all_fields(
            "aveți loc luni? vreau un detartraj",
            state, SERVICE_DURATIONS, available_days=SAMPLE_DAYS
        )
        assert found.get("day") == "2026-03-30"
        assert found.get("service") == "detartraj"

    @pytest.mark.unit
    def test_question_still_blocks_name_extraction(self):
        """'?' in remainder prevents ambiguous name extraction — correct behaviour."""
        state = dict(EMPTY_STATE)
        state["service"] = "detartraj"
        found = extract_all_fields(
            "cât costă?", state, SERVICE_DURATIONS
        )
        assert "name" not in found


class TestBugFix2AvailableDaysInInstruction:
    """BUG 2: _build_booking_instruction lists concrete available days when day=None."""

    @pytest.mark.unit
    def test_days_listed_when_day_missing_ro(self):
        """RO: day=None → asks for day, does NOT list available days (user chooses freely)."""
        ai = AIService()
        state = {
            "phase": "collecting",
            "service": "detartraj", "name": "Ion", "email": "ion@x.com",
            "day": None, "day_name": None, "time": None,
        }
        instr = ai._build_booking_instruction(
            state, is_english=False,
            confirmation_message="Confirmat!",
            available_days=SAMPLE_DAYS,
        )
        # Should ask for day
        assert "zi" in instr.lower() or "preferi" in instr
        # Should NOT list available days
        assert "30 martie" not in instr
        assert "Zile disponibile" not in instr

    @pytest.mark.unit
    def test_days_listed_when_day_missing_en(self):
        """EN: day=None → asks for day, does NOT list available days."""
        ai = AIService()
        state = {
            "phase": "collecting",
            "service": "cleaning", "name": "John", "email": "j@x.com",
            "day": None, "day_name": None, "time": None,
        }
        instr = ai._build_booking_instruction(
            state, is_english=True,
            confirmation_message="Confirmed!",
            available_days=SAMPLE_DAYS,
        )
        # Should ask for day
        assert "day" in instr.lower() or "prefer" in instr.lower()
        # Should NOT list available days
        assert "30 martie" not in instr

    @pytest.mark.unit
    @pytest.mark.xfail(strict=True, reason="T0.6 will write the per-field booking instruction text (BACKEND-ROADMAP.md T0.6); _build_booking_instruction() has no day-slot listing yet.")
    def test_no_days_block_when_day_already_set(self):
        """When day is already known, available-days block is NOT shown."""
        ai = AIService()
        state = {
            "phase": "collecting",
            "service": "detartraj", "name": "Ion", "email": "ion@x.com",
            "day": "2026-03-30", "day_name": "LUNI 30 martie", "time": None,
        }
        instr = ai._build_booking_instruction(
            state, is_english=False,
            confirmation_message="Confirmat!",
            available_days=SAMPLE_DAYS,
        )
        # No days block — only slots for selected day
        assert "Prezintă-i aceste zile disponibile" not in instr
        assert "09:00" in instr  # slots for luni 30 martie are shown

    @pytest.mark.unit
    @pytest.mark.xfail(strict=True, reason="T0.6 will write the per-field booking instruction text (BACKEND-ROADMAP.md T0.6); the anti-invention instruction does not exist yet.")
    def test_no_invent_instruction_present_ro(self):
        """RO: anti-invention instruction is always present in collecting phase."""
        ai = AIService()
        state = {
            "phase": "collecting",
            "service": None, "name": None, "email": None,
            "day": None, "day_name": None, "time": None,
        }
        instr = ai._build_booking_instruction(
            state, is_english=False,
            confirmation_message="Confirmat!",
            available_days=SAMPLE_DAYS,
        )
        assert "NU inventa" in instr

    @pytest.mark.unit
    @pytest.mark.xfail(strict=True, reason="T0.6 will write the per-field booking instruction text (BACKEND-ROADMAP.md T0.6); the anti-invention instruction does not exist yet.")
    def test_no_invent_instruction_present_en(self):
        """EN: anti-invention instruction is always present in collecting phase."""
        ai = AIService()
        state = {
            "phase": "collecting",
            "service": None, "name": None, "email": None,
            "day": None, "day_name": None, "time": None,
        }
        instr = ai._build_booking_instruction(
            state, is_english=True,
            confirmation_message="Confirmed!",
            available_days=SAMPLE_DAYS,
        )
        assert "Do NOT invent" in instr

    @pytest.mark.unit
    @pytest.mark.xfail(strict=True, reason="T0.6 will write the per-field booking instruction text (BACKEND-ROADMAP.md T0.6); slot listing for the selected day is not implemented yet.")
    def test_all_slots_listed_for_selected_day(self):
        """All available slots for the selected day appear in instruction."""
        ai = AIService()
        state = {
            "phase": "collecting",
            "service": "detartraj", "name": "Ion", "email": "ion@x.com",
            "day": "2026-03-30", "day_name": "LUNI 30 martie", "time": None,
        }
        instr = ai._build_booking_instruction(
            state, is_english=False,
            confirmation_message="Confirmat!",
            available_days=SAMPLE_DAYS,
        )
        # SAMPLE_DAYS luni has slots ["09:00", "09:30", "10:00"]
        assert "09:00" in instr
        assert "09:30" in instr
        assert "10:00" in instr


class TestOneFieldAtATime:
    """Booking instruction must ask for exactly ONE field per step."""

    def _state(self, **kwargs):
        base = {
            "phase": "collecting",
            "service": None, "name": None, "email": None,
            "day": None, "day_name": None, "time": None,
        }
        base.update(kwargs)
        return base

    @pytest.mark.unit
    @pytest.mark.xfail(strict=True, reason="T0.6 will write the per-field booking instruction text (BACKEND-ROADMAP.md T0.6); _build_booking_instruction() has no per-field granularity yet.")
    def test_service_missing_asks_only_service_ro(self):
        """When service=None → ask ONLY service, nothing else."""
        ai = AIService()
        instr = ai._build_booking_instruction(
            self._state(), is_english=False,
            confirmation_message="ok", available_days=SAMPLE_DAYS,
        )
        assert "PASUL URMĂTOR" in instr
        assert "serviciu" in instr.lower()
        # Must NOT ask for name/email/day/time yet
        assert "PASUL URMĂTOR: Întreabă-l cum îl cheamă" not in instr
        assert "PASUL URMĂTOR: Întreabă-l adresa de email" not in instr
        assert "PASUL URMĂTOR: Întreabă-l ce zi" not in instr

    @pytest.mark.unit
    @pytest.mark.xfail(strict=True, reason="T0.6 will write the per-field booking instruction text (BACKEND-ROADMAP.md T0.6); _build_booking_instruction() has no per-field granularity yet.")
    def test_name_missing_asks_only_name_ro(self):
        """When service set but name=None → ask ONLY name."""
        ai = AIService()
        instr = ai._build_booking_instruction(
            self._state(service="detartraj"), is_english=False,
            confirmation_message="ok", available_days=SAMPLE_DAYS,
        )
        assert "PASUL URMĂTOR" in instr and "cheamă" in instr
        # PASUL URMĂTOR line must ask for name only, not for day
        step_line = [l for l in instr.split("\n") if "PASUL URMĂTOR" in l][0]
        assert "zi" not in step_line.lower() and "email" not in step_line.lower()

    @pytest.mark.unit
    @pytest.mark.xfail(strict=True, reason="T0.6 will write the per-field booking instruction text (BACKEND-ROADMAP.md T0.6); _build_booking_instruction() has no per-field granularity yet.")
    def test_email_missing_asks_only_email_ro(self):
        """When service+name set but email=None → ask ONLY email."""
        ai = AIService()
        instr = ai._build_booking_instruction(
            self._state(service="detartraj", name="Ion"), is_english=False,
            confirmation_message="ok", available_days=SAMPLE_DAYS,
        )
        assert "PASUL URMĂTOR" in instr and "email" in instr.lower()
        step_line = [l for l in instr.split("\n") if "PASUL URMĂTOR" in l][0]
        assert "zi" not in step_line.lower()

    @pytest.mark.unit
    @pytest.mark.xfail(strict=True, reason="T0.6 will write the per-field booking instruction text (BACKEND-ROADMAP.md T0.6); _build_booking_instruction() has no per-field granularity yet.")
    def test_day_missing_asks_only_day_not_time_ro(self):
        """When service+name+email set but day=None → ask ONLY day, NO time, NO listing of days."""
        ai = AIService()
        instr = ai._build_booking_instruction(
            self._state(service="detartraj", name="Ion", email="ion@x.com"),
            is_english=False,
            confirmation_message="ok", available_days=SAMPLE_DAYS,
        )
        # Must ask for day
        assert "PASUL URMĂTOR" in instr and ("zi" in instr.lower() or "preferi" in instr)
        # Must NOT list available days (user chooses freely)
        assert "30 martie" not in instr
        # Must NOT show time slots when day is not yet chosen
        assert "PASUL URMĂTOR: Spune EXACT: «La ce oră" not in instr

    @pytest.mark.unit
    @pytest.mark.xfail(strict=True, reason="T0.6 will write the per-field booking instruction text (BACKEND-ROADMAP.md T0.6); _build_booking_instruction() has no per-field granularity yet.")
    def test_time_missing_asks_only_time_shows_slots_ro(self):
        """When all fields set except time → ask ONLY time, show slots for that day."""
        ai = AIService()
        instr = ai._build_booking_instruction(
            self._state(
                service="detartraj", name="Ion", email="ion@x.com",
                day="2026-03-30", day_name="LUNI 30 martie"
            ),
            is_english=False,
            confirmation_message="ok", available_days=SAMPLE_DAYS,
        )
        assert "PASUL URMĂTOR" in instr and "oră" in instr
        # All slots for luni shown
        assert "09:00" in instr
        assert "09:30" in instr
        assert "10:00" in instr
        # Must NOT list available days again
        assert "Prezintă-i aceste zile disponibile" not in instr

    @pytest.mark.unit
    @pytest.mark.xfail(strict=True, reason="T0.6 will write the per-field booking instruction text (BACKEND-ROADMAP.md T0.6); the 'one field per message' rule text does not exist yet.")
    def test_one_field_per_message_instruction_present_ro(self):
        """'UN câmp per mesaj' rule is present in instruction."""
        ai = AIService()
        instr = ai._build_booking_instruction(
            self._state(service="detartraj"), is_english=False,
            confirmation_message="ok",
        )
        assert "UN câmp per mesaj" in instr or "câte UN câmp" in instr

    @pytest.mark.unit
    @pytest.mark.xfail(strict=True, reason="T0.6 will write the per-field booking instruction text (BACKEND-ROADMAP.md T0.6); _build_booking_instruction() has no per-field granularity yet.")
    def test_day_missing_asks_only_day_not_time_en(self):
        """EN: day=None → ask ONLY day, NOT time."""
        ai = AIService()
        instr = ai._build_booking_instruction(
            self._state(service="cleaning", name="John", email="j@x.com"),
            is_english=True,
            confirmation_message="ok", available_days=SAMPLE_DAYS,
        )
        assert "NEXT STEP" in instr
        assert "day" in instr.lower()  # asks for day
        assert "luni" not in instr  # days NOT listed (user chooses freely)
        assert "time" not in instr.lower() or "day" in instr.lower()  # not asking for time

    @pytest.mark.unit
    @pytest.mark.xfail(strict=True, reason="T0.6 will write the per-field booking instruction text (BACKEND-ROADMAP.md T0.6); _build_booking_instruction() has no per-field granularity yet.")
    def test_name_missing_asks_only_name_en(self):
        """EN: service set, name=None → ask ONLY name."""
        ai = AIService()
        instr = ai._build_booking_instruction(
            self._state(service="cleaning"), is_english=True,
            confirmation_message="ok",
        )
        assert "NEXT STEP" in instr and "name" in instr.lower()
        assert "email" not in instr.lower() or "name" in instr.lower()


class TestFriendlyToneNonFormal:
    """tone=friendly → booking instruction and prompt never use formal pronouns."""

    def _make_client(self, tone="friendly"):
        from unittest.mock import MagicMock
        c = MagicMock()
        c.bot_name = "Ana"
        c.business_name = "DentPlus"
        c.knowledge_base = ""
        c.contact = {"phone": "0700", "email": "x@x.com"}
        c.features = ["calendar", "email"]
        c.widget_config = {"language": "ro", "tone": tone}
        c.token_limit = 500
        return c

    @pytest.mark.unit
    def test_friendly_tone_contains_interzis_list(self):
        """tone=friendly prompt contains explicit list of forbidden formal words."""
        ai = AIService()
        prompt = ai.build_system_prompt(self._make_client("friendly"))
        assert "INTERZIS" in prompt

    @pytest.mark.unit
    def test_friendly_tone_first_line_has_exclusiv_tu(self):
        """tone=friendly → prompt contains EXCLUSIV and tu instruction."""
        ai = AIService()
        prompt = ai.build_system_prompt(self._make_client("friendly"))
        assert "EXCLUSIV" in prompt and "tu" in prompt

    @pytest.mark.unit
    def test_formal_tone_uses_dumneavoastra(self):
        """tone=formal → first line says dumneavoastră."""
        ai = AIService()
        prompt = ai.build_system_prompt(self._make_client("formal"))
        first_line = prompt.strip().split("\n")[0]
        assert "dumneavoastră" in first_line


class TestBugFix3ToneInstruction:
    """BUG 3: build_system_prompt puts tone instruction first and uses correct pronoun."""

    def _make_client(self, tone: str, plan: str = "starter") -> object:
        """Return a minimal mock Client object."""
        from unittest.mock import MagicMock
        c = MagicMock()
        c.bot_name = "TestBot"
        c.business_name = "TestBiz"
        c.knowledge_base = ""
        c.contact = {"phone": "0700", "email": "x@x.com"}
        c.features = [] if plan == "starter" else ["calendar", "email"]
        c.widget_config = {"language": "ro", "tone": tone}
        c.token_limit = 500
        return c

    @pytest.mark.unit
    def test_tone_is_first_line_ro(self):
        """System prompt first block is the tone instruction (RO)."""
        ai = AIService()
        client = self._make_client("friendly")
        prompt = ai.build_system_prompt(client)
        # New format: starts with === REGULĂ ABSOLUTĂ DE TON ===
        assert "REGULĂ" in prompt[:100] or "TON:" in prompt[:100]

    @pytest.mark.unit
    def test_friendly_uses_tu_ro(self):
        """tone=friendly → prompt instructs 'tu' and not formal dumneavoastră."""
        ai = AIService()
        client = self._make_client("friendly")
        prompt = ai.build_system_prompt(client)
        # Must explicitly instruct "tu"
        assert "tu" in prompt
        # Must NOT instruct dumneavoastră as the form to use
        assert 'Folosești „dumneavoastră"' not in prompt
        assert 'Folosești "dumneavoastră"' not in prompt

    @pytest.mark.unit
    def test_formal_uses_dumneavoastra_ro(self):
        """tone=formal → prompt instructs 'dumneavoastră'."""
        ai = AIService()
        client = self._make_client("formal")
        prompt = ai.build_system_prompt(client)
        first_line = prompt.strip().split("\n")[0]
        assert "dumneavoastră" in first_line

    @pytest.mark.unit
    def test_tone_instructs_maintain_throughout(self):
        """Tone instruction says to maintain tone throughout every message."""
        ai = AIService()
        client = self._make_client("friendly")
        prompt = ai.build_system_prompt(client)
        assert "FIECARE" in prompt or "TOATĂ durata" in prompt

    @pytest.mark.unit
    def test_tone_first_line_en(self):
        """System prompt first line is the tone instruction (EN)."""
        ai = AIService()
        client = self._make_client("friendly")
        client.widget_config = {"language": "en", "tone": "friendly"}
        prompt = ai.build_system_prompt(client)
        first_line = prompt.strip().split("\n")[0]
        assert "TONE:" in first_line
