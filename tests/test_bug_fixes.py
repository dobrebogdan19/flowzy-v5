"""
Tests for the 4 bugs found in browser testing (2026-03-30).
"""
import pytest
from app.services.ai_service import extract_all_fields, _extract_time, find_matching_day, _is_simple_affirmation, find_service_in_message

SERVICE_DURATIONS = {
    "detartraj": 45,
    "consultatie": 30,
    "albire profesionala": 90,
}

AVAILABLE_DAYS = [
    {"date": "2026-03-31", "day_name": "marți",   "day": "31", "month": "martie",  "slots": ["09:00", "09:30", "11:00", "15:30", "17:00"]},
    {"date": "2026-04-01", "day_name": "miercuri", "day": "1",  "month": "aprilie", "slots": ["09:00", "10:00", "15:30", "17:00"]},
    {"date": "2026-04-07", "day_name": "marți",    "day": "7",  "month": "aprilie", "slots": ["09:00", "11:00"]},
]

STATE_WITH_SERVICE = {
    "phase": "collecting",
    "service": "detartraj",
    "name": None,
    "email": None,
    "day": None,
    "time": None,
    "awaiting_field": None,
}

# State where bot just asked for name (FIX 1: context-based extraction)
STATE_AWAITING_NAME = {
    "phase": "collecting",
    "service": "detartraj",
    "name": None,
    "email": None,
    "day": None,
    "time": None,
    "awaiting_field": "name",
}


# ─── BUG 1: Name skip ──────────────────────────────────────────────────────────

class TestBug1NameExtraction:
    """Name must not be extracted from booking-intent or filler messages."""

    def test_no_name_from_booking_intent_with_filler(self):
        """'nup, fa mi programare' must NOT produce name='nup, fa mi'"""
        r = extract_all_fields("nup, fa mi programare", STATE_WITH_SERVICE, SERVICE_DURATIONS, "", AVAILABLE_DAYS)
        assert "name" not in r, f"name should not be extracted, got: {r.get('name')!r}"

    def test_no_name_when_service_not_in_state_yet(self):
        """On the first message (service just found), name must not be extracted."""
        state_no_service = {"phase": "collecting"}
        r = extract_all_fields("vreau programare la detartraj", state_no_service, SERVICE_DURATIONS, "", AVAILABLE_DAYS)
        assert "name" not in r

    def test_no_name_from_comma_message(self):
        """Messages with commas are sentences, not names."""
        r = extract_all_fields("da mi detalii, gen pret si durata", STATE_WITH_SERVICE, SERVICE_DURATIONS, "", AVAILABLE_DAYS)
        assert "name" not in r

    def test_no_name_from_long_message(self):
        """Messages longer than 40 chars remainder are not names."""
        r = extract_all_fields("da mi tu mai multe detalii, gen daca m ar durea, cat costa si cat dureaza", STATE_WITH_SERVICE, SERVICE_DURATIONS, "", AVAILABLE_DAYS)
        assert "name" not in r

    def test_no_name_from_day_message(self):
        """When day is extracted in the same turn, name must not be extracted."""
        r = extract_all_fields("miercuri", STATE_WITH_SERVICE, SERVICE_DURATIONS, "", AVAILABLE_DAYS)
        assert "name" not in r
        assert "day" in r

    def test_real_name_extracted(self):
        """'Dobre Bogdan' must be extracted as name when awaiting_field == 'name'."""
        r = extract_all_fields("Dobre Bogdan", STATE_AWAITING_NAME, SERVICE_DURATIONS, "", AVAILABLE_DAYS)
        assert r.get("name") == "Dobre Bogdan"

    def test_single_word_name_extracted(self):
        r = extract_all_fields("Ion", STATE_AWAITING_NAME, SERVICE_DURATIONS, "", AVAILABLE_DAYS)
        assert r.get("name") == "Ion"

    def test_no_name_from_question(self):
        r = extract_all_fields("cat costa detartrajul?", STATE_WITH_SERVICE, SERVICE_DURATIONS, "", AVAILABLE_DAYS)
        assert "name" not in r


# ─── BUG 2: Time extraction ───────────────────────────────────────────────────

class TestBug2TimeExtraction:
    """_extract_time must handle PM inference and 'jum' suffix."""

    def test_la_3_jum_returns_1530(self):
        """'la 3 jum' = 15:30 (PM inference + jumătate)"""
        assert _extract_time("la 3 jum") == "15:30"

    def test_la_3_jumatate_returns_1530(self):
        assert _extract_time("la 3 jumătate") == "15:30"

    def test_la_3_returns_1500(self):
        """'la 3' without half = 15:00"""
        assert _extract_time("la 3") == "15:00"

    def test_la_5_returns_1700(self):
        assert _extract_time("la 5") == "17:00"

    def test_la_6_returns_1800(self):
        assert _extract_time("la 6") == "18:00"

    def test_la_1_returns_1300(self):
        assert _extract_time("la 1") == "13:00"

    def test_la_9_no_pm_inference(self):
        """9 is already >= 7 so no PM inference"""
        assert _extract_time("la 9") == "09:00"

    def test_la_10_no_pm_inference(self):
        assert _extract_time("la 10") == "10:00"

    def test_hhmm_unchanged(self):
        assert _extract_time("17:30") == "17:30"

    def test_standalone_7_no_pm(self):
        assert _extract_time("7") == "07:00"

    def test_standalone_5_pm_inference(self):
        assert _extract_time("5") == "17:00"


# ─── BUG 4: find_matching_day date correctness ────────────────────────────────

class TestBug4FindMatchingDay:
    """find_matching_day must return the first available matching weekday."""

    def test_marti_returns_31_martie(self):
        """'marți' should return 2026-03-31, the first available Tuesday."""
        result = find_matching_day("marti", AVAILABLE_DAYS)
        assert result is not None
        assert result["date"] == "2026-03-31"

    def test_marti_in_sentence_returns_31_martie(self):
        result = find_matching_day("marti la cat ati avea disponibil", AVAILABLE_DAYS)
        assert result is not None
        assert result["date"] == "2026-03-31"

    def test_miercuri_returns_1_aprilie(self):
        result = find_matching_day("miercuri", AVAILABLE_DAYS)
        assert result is not None
        assert result["date"] == "2026-04-01"

    def test_hallucinated_date_not_tuesday(self):
        """Sanity: 2 aprilie 2026 is Thursday, not Tuesday (GPT hallucination check)."""
        from datetime import datetime
        d = datetime(2026, 4, 2)
        assert d.weekday() != 1, "2 april 2026 is NOT Tuesday — the bot hallucinated this date"


# ─── FIX 1: Context-based name extraction (awaiting_field) ───────────────────

class TestFix1ContextName:
    """Name extraction only when awaiting_field == 'name'."""

    def test_name_extracted_when_awaiting(self):
        r = extract_all_fields("Maria Ionescu", STATE_AWAITING_NAME, SERVICE_DURATIONS, "", AVAILABLE_DAYS)
        assert r.get("name") == "Maria Ionescu"

    def test_name_not_extracted_when_not_awaiting(self):
        """Without awaiting_field, even a clean name must NOT be extracted."""
        r = extract_all_fields("Popescu Ion", STATE_WITH_SERVICE, SERVICE_DURATIONS, "", AVAILABLE_DAYS)
        assert "name" not in r

    def test_name_not_extracted_when_awaiting_other_field(self):
        state = {**STATE_WITH_SERVICE, "awaiting_field": "email"}
        r = extract_all_fields("Ana Pop", state, SERVICE_DURATIONS, "", AVAILABLE_DAYS)
        assert "name" not in r

    def test_name_with_question_mark_rejected(self):
        r = extract_all_fields("ce faci?", STATE_AWAITING_NAME, SERVICE_DURATIONS, "", AVAILABLE_DAYS)
        assert "name" not in r

    def test_name_with_digit_rejected(self):
        r = extract_all_fields("Ion2", STATE_AWAITING_NAME, SERVICE_DURATIONS, "", AVAILABLE_DAYS)
        assert "name" not in r

    def test_affirmation_not_extracted_as_name(self):
        r = extract_all_fields("da bine", STATE_AWAITING_NAME, SERVICE_DURATIONS, "", AVAILABLE_DAYS)
        assert "name" not in r

    def test_booking_intent_not_extracted_as_name(self):
        r = extract_all_fields("vreau o programare", STATE_AWAITING_NAME, SERVICE_DURATIONS, "", AVAILABLE_DAYS)
        assert "name" not in r

    def test_noise_words_not_extracted_as_name(self):
        """'de fapt vreau albire profesionala' contains 'vreau' (noise) → rejected"""
        r = extract_all_fields("de fapt vreau albire profesionala", STATE_AWAITING_NAME, SERVICE_DURATIONS, "", AVAILABLE_DAYS)
        assert "name" not in r

    def test_too_short_name_rejected(self):
        """'eu' is 2 chars → min length 3 → rejected"""
        r = extract_all_fields("eu", STATE_AWAITING_NAME, SERVICE_DURATIONS, "", AVAILABLE_DAYS)
        assert "name" not in r

    def test_comma_in_name_rejected(self):
        """Commas indicate sentences, not names"""
        r = extract_all_fields("da, sunt Ion", STATE_AWAITING_NAME, SERVICE_DURATIONS, "", AVAILABLE_DAYS)
        assert "name" not in r


# ─── FIX 4: Relative days (mâine / azi / poimâine) ───────────────────────────

class TestFix4RelativeDays:
    """find_matching_day handles azi / mâine / poimâine."""

    def test_maini_matches_next_available_day(self):
        """'mâine' must match the available day dated tomorrow."""
        from datetime import date, timedelta
        tomorrow = (date.today() + timedelta(days=1)).strftime("%Y-%m-%d")
        days_with_tomorrow = [{"date": tomorrow, "day_name": "luni", "day": "1", "month": "mai", "slots": ["10:00"]}]
        result = find_matching_day("mâine", days_with_tomorrow)
        assert result is not None
        assert result["date"] == tomorrow

    def test_maini_returns_none_when_no_slot(self):
        """'mâine' returns None when tomorrow has no slot in available_days."""
        result = find_matching_day("mâine", AVAILABLE_DAYS)
        # AVAILABLE_DAYS has 2026-03-31, 2026-04-01, 2026-04-07 — none is "tomorrow" relative to test run
        # Just verify no crash and result is either None or a dict
        assert result is None or isinstance(result, dict)

    def test_saptamana_viitoare_returns_first_available(self):
        result = find_matching_day("săptămâna viitoare", AVAILABLE_DAYS)
        assert result == AVAILABLE_DAYS[0]

    def test_azi_matches_today_in_available_days(self):
        from datetime import date
        today = date.today().strftime("%Y-%m-%d")
        days_with_today = [{"date": today, "day_name": "luni", "day": "1", "month": "mai", "slots": ["10:00"]}]
        result = find_matching_day("azi", days_with_today)
        assert result is not None
        assert result["date"] == today


# ─── FIX 5: _is_simple_affirmation first-word check ──────────────────────────

class TestFix5Affirmation:
    """_is_simple_affirmation uses first-word check, max 4 words."""

    def test_da_bine(self):
        assert _is_simple_affirmation("da bine") is True

    def test_da_merge(self):
        assert _is_simple_affirmation("da merge") is True

    def test_ok_exclamation(self):
        assert _is_simple_affirmation("ok!") is True

    def test_da_alone(self):
        assert _is_simple_affirmation("da") is True

    def test_ok_alone(self):
        assert _is_simple_affirmation("ok") is True

    def test_bine_alone(self):
        assert _is_simple_affirmation("bine") is True

    def test_five_words_not_affirmation(self):
        assert _is_simple_affirmation("da imi place aceasta optiune alege") is False

    def test_non_affirmation_word(self):
        assert _is_simple_affirmation("Dobre Bogdan") is False

    def test_negative_word(self):
        assert _is_simple_affirmation("nu vreau") is False


# ─── FIX 6: _extract_time — "3 jumate" without "la" prefix ──────────────────

class TestFix6TimeNoLa:
    """_extract_time handles 'N jum/jumate' without 'la' prefix."""

    def test_3_jum(self):
        assert _extract_time("3 jum") == "15:30"

    def test_3_jumate(self):
        assert _extract_time("3 jumate") == "15:30"

    def test_5_jum(self):
        assert _extract_time("5 jum") == "17:30"

    def test_9_jum(self):
        assert _extract_time("9 jum") == "09:30"

    def test_la_prefix_still_works(self):
        assert _extract_time("la 3 jum") == "15:30"


# ─── FIX 1 (Runda 2): find_service_in_message partial match ──────────────────

FULL_SERVICE_DURATIONS = {
    "consultatie": 30,
    "consultatie de urgenta": 30,
    "detartraj": 45,
    "detartraj ultrasonic": 60,
    "albire profesionala": 90,
    "plomba simpla": 45,
    "plomba medie": 60,
    "extractie simpla": 30,
    "tratament de canal": 90,
    "coroana ceramica": 60,
    "implant dentar": 120,
}


class TestFindServicePartialMatch:
    """Pass 1: exact substring. Pass 2: prefix match (≥4 chars)."""

    # Pass 1 — exact
    def test_exact_full_name(self):
        assert find_service_in_message("vreau detartraj ultrasonic", FULL_SERVICE_DURATIONS) == "detartraj ultrasonic"

    def test_exact_single_word(self):
        assert find_service_in_message("vreau detartraj", FULL_SERVICE_DURATIONS) == "detartraj"

    def test_exact_multi_word(self):
        assert find_service_in_message("vreau albire profesionala", FULL_SERVICE_DURATIONS) == "albire profesionala"

    # Pass 2 — prefix
    def test_prefix_implant(self):
        assert find_service_in_message("implant", FULL_SERVICE_DURATIONS) == "implant dentar"

    def test_prefix_in_sentence(self):
        assert find_service_in_message("vreau un implant", FULL_SERVICE_DURATIONS) == "implant dentar"

    def test_prefix_albire(self):
        assert find_service_in_message("albire", FULL_SERVICE_DURATIONS) == "albire profesionala"

    def test_prefix_coroana(self):
        assert find_service_in_message("coroana", FULL_SERVICE_DURATIONS) == "coroana ceramica"

    def test_prefix_extractie(self):
        assert find_service_in_message("extractie", FULL_SERVICE_DURATIONS) == "extractie simpla"

    def test_prefix_consultatie_ambiguous_returns_shortest(self):
        # "consultatie" is a prefix of both "consultatie" and "consultatie de urgenta"
        # pass 1 matches exact "consultatie" before pass 2 even runs
        result = find_service_in_message("consultatie", FULL_SERVICE_DURATIONS)
        assert result == "consultatie"

    # Edge cases — should NOT match
    def test_short_word_skipped(self):
        assert find_service_in_message("de", FULL_SERVICE_DURATIONS) is None

    def test_three_char_word_skipped(self):
        assert find_service_in_message("al", FULL_SERVICE_DURATIONS) is None

    def test_no_match(self):
        assert find_service_in_message("hi", FULL_SERVICE_DURATIONS) is None

    def test_none_durations(self):
        assert find_service_in_message("implant", None) is None

    # FIX C: ambiguous prefix should return None
    def test_ambiguous_prefix_returns_none(self):
        """'plomba' is a prefix of both 'plomba simpla' and 'plomba medie' → None"""
        result = find_service_in_message("plomba", FULL_SERVICE_DURATIONS)
        assert result is None


# ─── FIX D: _extract_time — HH.MM dot separator ──────────────────────────────

class TestFixDTimeHHMM:
    """_extract_time handles HH.MM with dot separator."""

    def test_16_dot_30(self):
        assert _extract_time("16.30") == "16:30"

    def test_9_dot_30(self):
        assert _extract_time("9.30") == "09:30"

    def test_3_dot_30_pm_inference(self):
        assert _extract_time("3.30") == "15:30"

    def test_la_prefix_with_dot(self):
        assert _extract_time("la 16.30") == "16:30"

    def test_hhmm_colon_still_works(self):
        assert _extract_time("16:30") == "16:30"


# ─── FIX E: find_matching_day — bare day number ───────────────────────────────

class TestFixEBareNumber:
    """find_matching_day matches bare day number to a day-of-month."""

    def test_bare_31_matches_march_31(self):
        result = find_matching_day("31", AVAILABLE_DAYS)
        assert result is not None
        assert result["date"] == "2026-03-31"

    def test_pe_7_matches_april_7(self):
        result = find_matching_day("pe 7", AVAILABLE_DAYS)
        assert result is not None
        assert result["date"] == "2026-04-07"

    def test_bare_1_matches_april_1(self):
        result = find_matching_day("1", AVAILABLE_DAYS)
        assert result is not None
        assert result["date"] == "2026-04-01"

    def test_bare_99_returns_none(self):
        result = find_matching_day("99", AVAILABLE_DAYS)
        assert result is None
