"""
FlowzyAI v5.0 - Tests for T0.6d (day-resolution outcomes + text unification).

Part A: five distinct day-request outcomes (resolve_day_outcome() /
build_day_outcome_message(), app/services/ai_service.py), wired into
app/routers/chat.py's collecting-phase flow so a day request that cannot be
honoured never silently reuses the previously selected day.

Part B: four divergent-wording sites unified to app/messages.py's approved
text, with day-phrase rendering and _format_times() for every slot list.

Part C: AFTER_BOOKING phone (D10), SC-CONFIRM's email-correction gap, and
routing a question asked while awaiting the name through D20's classifier.
"""
import json
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.models.session import ChatSession
from app.services.session_service import get_booking_state
from app.services.ai_service import (
    resolve_day_outcome, build_day_outcome_message,
    DAY_OUTCOME_MATCHED, DAY_OUTCOME_NOT_UNDERSTOOD, DAY_OUTCOME_PAST,
    DAY_OUTCOME_CLOSED_WEEKDAY, DAY_OUTCOME_FULL, DAY_OUTCOME_BEYOND_WINDOW,
    _RO_DAY_NAMES_BY_WEEKDAY, _RO_MONTH_NAMES,
)
from app.messages import get_message


# ─── Shared fixtures ───────────────────────────────────────────────────────

TODAY = date(2026, 8, 18)  # Tuesday — matches the live transcript's own date context


def _entry(d: date, slots=("09:00", "09:30", "10:00")):
    return {
        "date": d.strftime("%Y-%m-%d"),
        "day_name": _RO_DAY_NAMES_BY_WEEKDAY[d.weekday()],
        "day": d.day,
        "month": _RO_MONTH_NAMES[d.month],
        "slots": list(slots),
    }


SCHEDULE_SAT_OPEN = {
    "monday": {"start": 9, "end": 18}, "tuesday": {"start": 9, "end": 18},
    "wednesday": {"start": 9, "end": 18}, "thursday": {"start": 9, "end": 18},
    "friday": {"start": 9, "end": 18}, "saturday": {"start": 10, "end": 14},
    "sunday": None,
}

# Every day open — isolates the beyond-window/full checks from the separate
# closed_weekday check (30 Aug 2026, the transcript's own "pe 30"/"30 august"
# target, happens to land on a Sunday; SCHEDULE_SAT_OPEN's Sunday=closed would
# make that a closed_weekday result instead, which is a different, also-real
# outcome this suite tests separately — not what these tests are isolating).
SCHEDULE_ALL_OPEN = {d: {"start": 0, "end": 24} for d in (
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"
)}

# Tue 18 -> Sat 22 Aug 2026, matching the live transcript's window exactly.
WINDOW = [
    _entry(TODAY), _entry(TODAY + timedelta(days=1)), _entry(TODAY + timedelta(days=2)),
    _entry(TODAY + timedelta(days=3)), _entry(TODAY + timedelta(days=4), slots=("10:00", "11:00", "13:00")),
]
SELECTED_SATURDAY = "2026-08-22"


class _StubCalendarService:
    def __init__(self, days=None):
        self._days = days or []

    async def get_next_available_days(self, n, service_duration_minutes=None):
        return self._days

    async def is_slot_available(self, date_str, time_str, service_duration_minutes=None):
        return True

    async def create_event(self, appointment_data):
        return None


def _fake_calendar(monkeypatch, days=None):
    """Patches both chat.py's and appointment_service.py's own
    get_calendar_service reference. appointment_service.py imports it
    independently and re-validates the slot at booking time via the
    module-level _calendar_cache (calendar_service.py) — across tests that
    reuse the same fixture client_id, that cache can hand back a Client
    instance bound to an already-closed prior test's session, so both call
    sites need the stub, not just the one chat.py's own available-days fetch
    uses."""
    stub = _StubCalendarService(days)
    monkeypatch.setattr("app.routers.chat.get_calendar_service", lambda client: stub)
    monkeypatch.setattr("app.services.appointment_service.get_calendar_service", lambda client: stub)


def _freeze_today(monkeypatch, frozen=TODAY):
    """resolve_day_outcome()'s default `today` (and, through it, dateparser's
    RELATIVE_BASE) comes from date.today() when chat.py doesn't pass one —
    it can't, chat.py has no fixed 'today' of its own to inject. Freezing
    ai_service's date.today() is what lets the API-level tests use the same
    fixed 2026-08-18 window as the unit-level ones, so "20/30 august" resolve
    exactly as they did against the real transcript regardless of the actual
    machine clock the suite runs on.

    T3d.5 (D38): also freezes appointment_service's own date.today() —
    appointment_service.create_appointment() (appointment_service.py:44,
    `if apt_date < date.today()`) independently imports `date` from
    `datetime` and re-validates the requested date isn't in the past at
    booking time. A test that books a hardcoded date without freezing this
    too stays green only until the real calendar catches up to that date -
    exactly what broke TestAfterBookingPhone (Session 34, filed as a
    Finding; fixed here rather than patched around, see D38). Both classes
    share one `_FixedDate`, so `isinstance(x, date)` and any date-to-date
    comparison between the two modules keeps working - they're the same
    subclass of the real date, not two unrelated fakes."""
    class _FixedDate(date):
        @classmethod
        def today(cls):
            return frozen
    monkeypatch.setattr("app.services.ai_service.date", _FixedDate)
    monkeypatch.setattr("app.services.appointment_service.date", _FixedDate)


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


def _scheduling_time_state(day=SELECTED_SATURDAY, day_slots=("10:00", "11:00", "13:00")):
    return {
        "phase": "collecting",
        "service": "detartraj",
        "name": "Ion Popescu",
        "email": "ion@test.ro",
        "day": day,
        "day_name": "SÂMBĂTĂ 22 AUGUST",
        "day_slots": list(day_slots),
        "time": None,
        "proposed_time": None,
        "awaiting_field": "time",
        "awaiting_booking_confirm": False,
    }


# ─── Part A: resolve_day_outcome() decision order, unit-level ────────────────

class TestResolveDayOutcomeDecisionOrder:
    @pytest.mark.unit
    def test_not_understood_when_no_date_signal_at_all(self):
        matched, outcome, candidate = resolve_day_outcome(
            "zambet", WINDOW, SCHEDULE_SAT_OPEN, booking_state_day=SELECTED_SATURDAY,
            awaiting_field="time", today=TODAY,
        )
        assert matched is None and outcome == DAY_OUTCOME_NOT_UNDERSTOOD and candidate is None

    @pytest.mark.unit
    def test_past_date_is_distinguished_from_not_understood(self):
        matched, outcome, candidate = resolve_day_outcome(
            "10 august", WINDOW, SCHEDULE_SAT_OPEN, booking_state_day=SELECTED_SATURDAY,
            awaiting_field="time", today=TODAY,
        )
        assert matched is None and outcome == DAY_OUTCOME_PAST
        assert candidate == date(2026, 8, 10)

    @pytest.mark.unit
    def test_closed_weekday(self):
        matched, outcome, candidate = resolve_day_outcome(
            "duminica", WINDOW, SCHEDULE_SAT_OPEN, booking_state_day=SELECTED_SATURDAY,
            awaiting_field="time", today=TODAY,
        )
        assert matched is None and outcome == DAY_OUTCOME_CLOSED_WEEKDAY
        assert candidate is not None and candidate.weekday() == 6

    @pytest.mark.unit
    def test_full_working_day_inside_range_but_absent_from_available_days(self):
        # Thursday 20 Aug is a working day and inside the scanned range (the
        # window covers through Sat 22 Aug), but deliberately not one of the
        # entries returned — get_next_available_days() never returns a full
        # day, so this is the only way FULL is reachable: check the requested
        # date's weekday against client.schedule independently of the list.
        window_missing_thursday = [d for d in WINDOW if d["date"] != "2026-08-20"]
        matched, outcome, candidate = resolve_day_outcome(
            "20 august", window_missing_thursday, SCHEDULE_SAT_OPEN,
            booking_state_day=SELECTED_SATURDAY, awaiting_field="time", today=TODAY,
        )
        assert matched is None and outcome == DAY_OUTCOME_FULL
        assert candidate == date(2026, 8, 20)

    @pytest.mark.unit
    def test_matched_when_day_genuinely_changes(self):
        matched, outcome, candidate = resolve_day_outcome(
            "joi", WINDOW, SCHEDULE_SAT_OPEN, booking_state_day=SELECTED_SATURDAY,
            awaiting_field="time", today=TODAY,
        )
        assert outcome == DAY_OUTCOME_MATCHED and candidate is None
        assert matched["date"] == "2026-08-20"

    @pytest.mark.unit
    def test_weekday_self_match_with_another_signal_is_beyond_window_not_a_silent_noop(self):
        """The 'cealaltă sâmbătă' mechanism in isolation: only one Saturday
        exists in the window, it IS the currently-selected day, and the
        message explicitly asks for a different one."""
        matched, outcome, candidate = resolve_day_outcome(
            "cealaltă sâmbătă", WINDOW, SCHEDULE_SAT_OPEN, booking_state_day=SELECTED_SATURDAY,
            awaiting_field="time", today=TODAY,
        )
        assert matched is None and outcome == DAY_OUTCOME_BEYOND_WINDOW

    @pytest.mark.unit
    def test_weekday_self_match_without_another_signal_stays_a_harmless_noop(self):
        """Same resolved day, no 'another/different' signal — approved as
        harmless: today's re-render-the-current-question behaviour, not a
        new outcome."""
        matched, outcome, candidate = resolve_day_outcome(
            "sâmbătă", WINDOW, SCHEDULE_SAT_OPEN, booking_state_day=SELECTED_SATURDAY,
            awaiting_field="time", today=TODAY,
        )
        assert outcome == DAY_OUTCOME_MATCHED
        assert matched["date"] == SELECTED_SATURDAY


# ─── Part A: the exact three transcript inputs, all beyond-window ────────────

class TestBeyondWindowTranscriptReplay:
    """'cealalta sambata', 'pe 30', '30 august' — the three increasingly
    explicit requests the live dentplus transcript showed getting silently
    ignored (the bot repeated the already-selected Saturday as if nothing
    had been asked). All three must produce a real, non-silent outcome."""

    @pytest.mark.unit
    @pytest.mark.parametrize("user_input", ["cealalta sambata", "pe 30", "30 august"])
    def test_never_silently_reuses_the_selected_day(self, user_input):
        # SCHEDULE_ALL_OPEN, not SCHEDULE_SAT_OPEN — 30 Aug 2026 (the target
        # of "pe 30"/"30 august") happens to be a Sunday, which would trip
        # the separate closed_weekday outcome instead. That's real, correct
        # behaviour (tested on its own above) but not what this transcript
        # replay is isolating: all three inputs here are asking for a day
        # further out than the window has, not a day the business is closed.
        matched, outcome, candidate = resolve_day_outcome(
            user_input, WINDOW, SCHEDULE_ALL_OPEN, booking_state_day=SELECTED_SATURDAY,
            awaiting_field="time", today=TODAY,
        )
        assert outcome != DAY_OUTCOME_MATCHED
        assert outcome == DAY_OUTCOME_BEYOND_WINDOW

    @pytest.mark.unit
    @pytest.mark.parametrize("user_input", ["cealalta sambata", "pe 30", "30 august"])
    def test_rendered_message_explains_the_window_and_gives_the_phone(self, user_input):
        _, outcome, candidate = resolve_day_outcome(
            user_input, WINDOW, SCHEDULE_ALL_OPEN, booking_state_day=SELECTED_SATURDAY,
            awaiting_field="time", today=TODAY,
        )
        msg = build_day_outcome_message(outcome, "ro", WINDOW, requested_date=candidate, phone="0712345678")
        assert "Momentan pot face programări doar până pe" in msg
        assert "0712345678" in msg
        # never repeats the stale ASK_TIME_WITH_SLOTS re-ask for the old day
        assert "La ce oră vă așteptăm" not in msg


# ─── Part A: build_day_outcome_message() renders every outcome from messages.py ──

class TestBuildDayOutcomeMessage:
    @pytest.mark.unit
    def test_not_understood_ro_en(self):
        assert build_day_outcome_message(DAY_OUTCOME_NOT_UNDERSTOOD, "ro") == get_message("DAY_NOT_UNDERSTOOD", "ro")
        assert build_day_outcome_message(DAY_OUTCOME_NOT_UNDERSTOOD, "en") == get_message("DAY_NOT_UNDERSTOOD", "en")

    @pytest.mark.unit
    def test_past_uses_first_available_day(self):
        msg = build_day_outcome_message(DAY_OUTCOME_PAST, "ro", WINDOW)
        assert "trecut deja" in msg
        assert "marți, 18 august" in msg  # WINDOW[0] == TODAY == Tue 18 Aug

    @pytest.mark.unit
    def test_closed_weekday_names_the_requested_day_and_the_first_open_day(self):
        candidate = date(2026, 8, 23)  # Sunday
        msg = build_day_outcome_message(DAY_OUTCOME_CLOSED_WEEKDAY, "ro", WINDOW, requested_date=candidate)
        # D-Manual-1 #6: {day} opens this sentence ("Duminică nu lucrăm..."),
        # capitalized - unlike {next_day} below, which stays mid-sentence.
        assert "Duminică, 23 august" in msg
        assert "nu lucrăm" in msg
        assert "marți, 18 august" in msg

    @pytest.mark.unit
    def test_full_names_the_requested_day_the_next_free_day_and_its_first_slot(self):
        window_missing_thursday = [d for d in WINDOW if d["date"] != "2026-08-20"]
        candidate = date(2026, 8, 20)
        msg = build_day_outcome_message(DAY_OUTCOME_FULL, "ro", window_missing_thursday, requested_date=candidate)
        # D-Manual-1 #6: {day} opens this sentence ("Joi este ocupat..."),
        # capitalized - same reasoning as closed_weekday above.
        assert "Joi, 20 august" in msg
        assert "este ocupat" in msg
        # next entry after the 20th in this fixture is the 21st
        assert "vineri, 21 august" in msg

    @pytest.mark.unit
    def test_beyond_window_uses_last_available_day_and_phone(self):
        msg = build_day_outcome_message(DAY_OUTCOME_BEYOND_WINDOW, "en", WINDOW, phone="0712345678")
        assert "Saturday 22 August" in msg
        assert "0712345678" in msg


# ─── Part A: DAY_NOT_UNDERSTOOD must not fire on negation/affirmation/abort ──

class TestDayOutcomeDoesNotRegressD20Classification:
    """Guard against Defect 2's regression (T0.7's _has_date_signal fix): a
    bare 'nu' must not resolve to a date, and none of negation/affirmation/
    abort — already classified upstream by D20 — should ever reach
    DAY_NOT_UNDERSTOOD."""

    @pytest.mark.api
    async def test_negation_while_awaiting_time_does_not_say_day_not_understood(
        self, client, db_session, sample_client, monkeypatch
    ):
        _fake_calendar(monkeypatch, WINDOW)
        session = await _make_session(db_session, sample_client.client_id, _scheduling_time_state())
        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "nu", "session_id": session.session_id},
        )
        assert response.status_code == 200
        assert "Nu am înțeles ziua" not in response.json()["message"]

    @pytest.mark.api
    async def test_affirmation_while_awaiting_time_does_not_say_day_not_understood(
        self, client, db_session, sample_client, monkeypatch
    ):
        _fake_calendar(monkeypatch, WINDOW)
        session = await _make_session(db_session, sample_client.client_id, _scheduling_time_state())
        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "da", "session_id": session.session_id},
        )
        assert response.status_code == 200
        assert "Nu am înțeles ziua" not in response.json()["message"]

    @pytest.mark.api
    async def test_abort_while_awaiting_time_does_not_say_day_not_understood(
        self, client, db_session, sample_client, monkeypatch
    ):
        _fake_calendar(monkeypatch, WINDOW)
        session = await _make_session(db_session, sample_client.client_id, _scheduling_time_state())
        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "anulez", "session_id": session.session_id},
        )
        assert response.status_code == 200
        assert "Nu am înțeles ziua" not in response.json()["message"]
        state = await _fetch_state(db_session, session.session_id)
        assert state["phase"] == "idle"


# ─── Part A: end-to-end wiring through the real /api/chat endpoint ───────────

class TestDayOutcomeWiredIntoChat:
    @pytest.mark.api
    async def test_beyond_window_request_through_the_live_endpoint(
        self, client, db_session, sample_client, monkeypatch
    ):
        sample_client.schedule = dict(SCHEDULE_ALL_OPEN)  # 30 Aug 2026 is a Sunday
        sample_client.contact = {**sample_client.contact, "phone": "0722334455"}
        await db_session.commit()
        _fake_calendar(monkeypatch, WINDOW)
        _freeze_today(monkeypatch)
        session = await _make_session(db_session, sample_client.client_id, _scheduling_time_state())

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "30 august", "session_id": session.session_id},
        )
        assert response.status_code == 200
        data = response.json()
        assert "Momentan pot face programări doar până pe" in data["message"]
        assert "0722334455" in data["message"]
        # the stale-repeat defect: the old day/time question must not just
        # come back unchanged with no explanation
        assert "La ce oră vă așteptăm" not in data["message"]

    @pytest.mark.api
    async def test_day_full_request_through_the_live_endpoint(
        self, client, db_session, sample_client, monkeypatch
    ):
        sample_client.schedule = dict(SCHEDULE_SAT_OPEN)
        await db_session.commit()
        window_missing_thursday = [d for d in WINDOW if d["date"] != "2026-08-20"]
        _fake_calendar(monkeypatch, window_missing_thursday)
        _freeze_today(monkeypatch)
        session = await _make_session(db_session, sample_client.client_id, _scheduling_time_state())

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "20 august", "session_id": session.session_id},
        )
        assert response.status_code == 200
        data = response.json()
        assert "este ocupat" in data["message"]


# ─── Part B site 1: nearest-slot proposed -> TIME_REQUESTED_TAKEN ────────────

class TestSite1NearestSlotProposed:
    @pytest.mark.api
    async def test_approved_wording_names_requested_and_nearest_time(
        self, client, db_session, sample_client, monkeypatch
    ):
        window = [_entry(TODAY, slots=("09:00", "09:30", "10:00"))]
        _fake_calendar(monkeypatch, window)
        state = _scheduling_time_state(day=TODAY.strftime("%Y-%m-%d"), day_slots=("09:00", "09:30", "10:00"))
        session = await _make_session(db_session, sample_client.client_id, state)

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "09:15", "session_id": session.session_id},
        )
        assert response.status_code == 200
        msg = response.json()["message"]
        assert msg == get_message("TIME_REQUESTED_TAKEN", "ro").format(time="09:15", nearest="09:00")


# ─── Part B site 2: day-change short-circuit -> DAY_CHANGED_ACK + ASK_TIME_WITH_SLOTS ──

class TestSite2DayChangeShortCircuit:
    @pytest.mark.api
    async def test_formal_ack_with_rendered_day_phrase_and_formatted_times(
        self, client, db_session, sample_client, monkeypatch
    ):
        thursday = TODAY + timedelta(days=2)  # Thu 20 Aug 2026
        window = [_entry(TODAY), _entry(TODAY + timedelta(days=1)), _entry(thursday, slots=("14:00", "14:30"))]
        _fake_calendar(monkeypatch, window)
        state = _scheduling_time_state(day=TODAY.strftime("%Y-%m-%d"), day_slots=("09:00", "09:30", "10:00"))
        session = await _make_session(db_session, sample_client.client_id, state)

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "joi", "session_id": session.session_id},
        )
        assert response.status_code == 200
        msg = response.json()["message"]
        assert msg.startswith(get_message("DAY_CHANGED_ACK", "ro"))
        # D-Manual-1 #6: ASK_TIME_WITH_SLOTS opens a new sentence right after
        # DAY_CHANGED_ACK's period, so the day phrase is capitalized.
        assert "Joi, 20 august" in msg  # day-phrase, not raw "JOI 20 AUGUST"
        assert "JOI" not in msg
        assert "la 14:00" in msg and "14:30" in msg  # through _format_times()
        assert "Ore disponibile:" not in msg  # old hand-rolled label is gone


# ─── Part B site 3: rejected-time short-circuit ──────────────────────────────

class TestSite3RejectedTime:
    @pytest.mark.api
    async def test_taken_acknowledgement_followed_by_full_time_list(
        self, client, db_session, sample_client, monkeypatch
    ):
        window = [_entry(TODAY, slots=("09:00", "09:30", "10:00"))]
        _fake_calendar(monkeypatch, window)
        state = _scheduling_time_state(day=TODAY.strftime("%Y-%m-%d"), day_slots=("09:00", "09:30", "10:00"))
        session = await _make_session(db_session, sample_client.client_id, state)

        # >3h from every slot -> _nearest_slot() returns None -> _rejected_time path
        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "20:00", "session_id": session.session_id},
        )
        assert response.status_code == 200
        msg = response.json()["message"]
        assert "20:00 este ocupat" in msg
        # D-Manual-1 #6: ASK_TIME_WITH_SLOTS opens a new sentence after
        # TIME_REQUESTED_TAKEN's own question mark, so the day is capitalized.
        assert "Marți, 18 august am liber" in msg
        assert "La ce oră vă așteptăm?" in msg


# ─── Part B site 4 + its SC3 duplicate: FINAL_CONFIRMATION ───────────────────

def _full_scheduling_state(day="2026-08-20", day_name="JOI 20 AUGUST", time="09:00", email="ion@test.ro"):
    return {
        "phase": "scheduling",
        "service": "detartraj",
        "name": "Ion Popescu",
        "email": email,
        "day": day,
        "day_name": day_name,
        "day_slots": ["09:00", "09:30", "10:00"],
        "time": time,
        "proposed_time": None,
        "awaiting_field": None,
        "awaiting_booking_confirm": False,
    }


class TestSite4FinalConfirmation:
    @pytest.mark.api
    async def test_approved_wording_with_day_phrase_and_email_line(
        self, client, db_session, sample_client, monkeypatch
    ):
        window = [_entry(date(2026, 8, 20), slots=("09:00", "09:30", "10:00"))]
        _fake_calendar(monkeypatch, window)
        session = await _make_session(db_session, sample_client.client_id, _full_scheduling_state())

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "salut", "session_id": session.session_id},
        )
        assert response.status_code == 200
        msg = response.json()["message"]
        expected = get_message("FINAL_CONFIRMATION", "ro").format(
            service="detartraj", day="joi, 20 august", time="09:00", name="Ion Popescu",
        ) + " " + get_message("FINAL_CONFIRMATION_EMAIL_LINE", "ro").format(email="ion@test.ro")
        assert msg == expected
        assert "JOI 20 AUGUST" not in msg


# ─── Part C.1: AFTER_BOOKING includes the business phone (D10) ───────────────

class TestAfterBookingPhone:
    @pytest.mark.api
    async def test_default_confirmation_includes_business_phone(
        self, client, db_session, sample_client, monkeypatch
    ):
        _freeze_today(monkeypatch)
        window = [_entry(date(2026, 8, 20), slots=("09:00", "09:30", "10:00"))]
        _fake_calendar(monkeypatch, window)
        session = await _make_session(db_session, sample_client.client_id, _full_scheduling_state())

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "da", "session_id": session.session_id},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["appointment_created"] is True
        assert sample_client.contact["phone"] in data["message"]

    @pytest.mark.api
    async def test_clients_own_template_without_phone_placeholder_still_gets_the_phone(
        self, client, db_session, sample_client, monkeypatch
    ):
        _freeze_today(monkeypatch)
        sample_client.widget_config = {
            **sample_client.widget_config,
            "confirmation_message": "Gata, {name}! Te așteptăm pe {date} la {time}.",
        }
        await db_session.commit()
        window = [_entry(date(2026, 8, 20), slots=("09:00", "09:30", "10:00"))]
        _fake_calendar(monkeypatch, window)
        session = await _make_session(db_session, sample_client.client_id, _full_scheduling_state())

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "da", "session_id": session.session_id},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["appointment_created"] is True
        assert sample_client.contact["phone"] in data["message"]


# ─── Part C.2: SC-CONFIRM's own email-correction gap (Session 12 finding) ────

class TestSCConfirmEmailCorrectionGap:
    @pytest.mark.api
    async def test_affirmation_carrying_a_corrected_email_updates_it_instead_of_booking(
        self, client, db_session, sample_client, monkeypatch
    ):
        window = [_entry(date(2026, 8, 20), slots=("09:00", "09:30", "10:00"))]
        _fake_calendar(monkeypatch, window)
        session = await _make_session(
            db_session, sample_client.client_id,
            _full_scheduling_state(email="ion.gresit@test.ro"),
        )

        # "corect" is an affirmation-first-word, so this message reads as a
        # simple affirmation AND carries a different email in the same turn —
        # exactly the combined-intent case SC-CONFIRM used to miss (it fires
        # before SC2, and only SC2 had T0.7's email check).
        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "corect e ion.corect@test.ro", "session_id": session.session_id},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["appointment_created"] is False
        assert "ion.corect@test.ro" in data["message"]
        assert "ion.gresit@test.ro" not in data["message"]

        state = await _fetch_state(db_session, session.session_id)
        assert state["email"] == "ion.corect@test.ro"
        assert state["phase"] == "scheduling"


# ─── Part C.3: a question asked while awaiting the name reaches the classifier ──

class TestNameFieldQuestionReachesClassifier:
    @pytest.mark.api
    async def test_price_question_while_awaiting_name_escalates_instead_of_generic_reask(
        self, client, db_session, sample_client, monkeypatch
    ):
        from app.services.ai_service import AIService

        async def _fake_chat(self, messages, max_tokens=500, temperature=0.7, client_id=None, language='ro'):
            return ("Detartrajul costă 150 RON.", {"model": "stub"})
        monkeypatch.setattr(AIService, "chat", _fake_chat)

        sample_client.service_durations = {"detartraj": 30}
        await db_session.commit()
        _fake_calendar(monkeypatch, [])
        state = {
            "phase": "collecting", "service": "detartraj", "name": None, "email": None,
            "day": None, "day_name": None, "day_slots": [], "time": None,
            "proposed_time": None, "awaiting_field": "name", "awaiting_booking_confirm": False,
        }
        session = await _make_session(db_session, sample_client.client_id, state)

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "cât costă?", "session_id": session.session_id},
        )
        assert response.status_code == 200
        msg = response.json()["message"]
        assert "cum vă numiți" in msg.lower() or "cum te cheamă" not in msg.lower()
        assert "150 RON" in msg
