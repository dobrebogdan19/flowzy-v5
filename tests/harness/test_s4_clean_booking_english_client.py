"""
FlowzyAI v5.0 - T2 S4 (docs/SCENARII-COMPORTAMENT.md, Grupa 1)

Same clean five-field flow as S1, run against an English-configured client
(`clients/demo_professional_en/config.json`, `widget_config.language ==
"en"` - the one English-configured, professional-plan folder of the 8
`clients/` folders, checked directly). Loaded through the
`demo_professional_en_client` fixture (tests/harness/conftest.py), which
reuses T1's `_load_client_from_folder()` helper - the same mechanism
`two_tenant_clients` uses for `demo_professional`/`demo_starter`, one more
call site, not a new loading path.

"No Romanian word in any reply" is checked concretely: every RO string this
scenario's message keys can render (ASK_SERVICE/ASK_NAME/ASK_EMAIL/
ASK_DAY_WITH_SCHEDULE/ASK_TIME_WITH_SLOTS/FINAL_CONFIRMATION/
FINAL_CONFIRMATION_EMAIL_LINE/AFTER_BOOKING_DEFAULT, app/messages.py)
contains at least one Romanian diacritic (ă/â/î/ș/ț) - "Vă", "Mulțumesc",
"cum vă numiți", "Lucrăm", "vă așteptăm", "sunteți programat" all do. None
of the EN variants of those same keys contain any. So scanning every bot
reply this test receives for that six-character set is a real, mechanical
regression detector for "the RO branch leaked", not a loose heuristic -
false positives are impossible (no EN template uses those characters) and a
false negative would require the leak to somehow avoid every diacritic in
an otherwise-Romanian sentence, which none of this scenario's RO templates
do. The `demo_professional_en_client` fixture only makes the client
English-*configured* (`language: "en"` in its `widget_config`) - it does
not, by itself, prove every reply actually renders in English; this
character-set scan is what does that proving, applied independently after
every turn below.
"""
from datetime import date

import pytest
from sqlalchemy import select

from app.messages import get_message
from app.models import Appointment
from app.services.ai_service import _format_times, _build_schedule_summary, _day_phrase_from_entry
from tests.harness.conversation import Conversation

# The calendar always reports day_name in Romanian regardless of client
# language (app/services/ai_service.py's own module comment on
# RO_NAME_TO_WEEKDAY) - the day-matching logic keys off this field, so it
# stays Romanian here exactly as a real Google Calendar response would.
DAY_ENTRY = {
    "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
    "slots": ["10:00", "10:30", "11:00"],
}

_RO_DIACRITICS = set("ăâîșțĂÂÎȘȚ")


def _assert_no_romanian(text: str, convo) -> None:
    hits = _RO_DIACRITICS & set(text)
    assert not hits, f"Romanian diacritic(s) {hits} found in reply {text!r}\n{convo}"


@pytest.mark.api
async def test_s4_clean_five_field_booking_english_client(
    client, db_session, demo_professional_en_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    # T3d.5 (D38): see test_s1's own comment - same hardcoded DAY_ENTRY date.
    freeze_today(date(2026, 8, 24))
    calendar_fake.set_slots_available(days=[DAY_ENTRY])
    convo = Conversation(client, demo_professional_en_client.client_id)

    # ── Turn 1: booking intent -> ASK_SERVICE ──
    t1 = await convo.send("I'd like an appointment")
    # FIX-C (Session 55, D55): ASK_SERVICE used to truncate to the first six
    # services (`service_list[:6]` in ai_service.py) - fixed to show all of
    # them (a real transcript had a customer ask for a service outside the
    # first six, five times, and never get it because the bot's own list
    # never offered it). No `[:6]` here anymore, to match.
    services = list(demo_professional_en_client.service_durations.keys())
    assert t1.message == get_message("ASK_SERVICE", "en").format(services=", ".join(services)), convo
    _assert_no_romanian(t1.message, convo)
    state = await convo.booking_state(db_session)
    assert state["phase"] == "collecting", convo
    assert state["awaiting_field"] == "service", convo

    # ── Turn 2: service -> ASK_NAME ──
    t2 = await convo.send("dental cleaning")
    assert t2.message == get_message("ASK_NAME", "en").format(service="dental cleaning"), convo
    _assert_no_romanian(t2.message, convo)
    state = await convo.booking_state(db_session)
    assert state["phase"] == "collecting", convo
    assert state["awaiting_field"] == "name", convo
    assert state["service"] == "dental cleaning", convo

    # ── Turn 3: name -> ASK_EMAIL ──
    t3 = await convo.send("John Smith")
    assert t3.message == get_message("ASK_EMAIL", "en"), convo
    _assert_no_romanian(t3.message, convo)
    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "email", convo
    assert state["name"] == "John Smith", convo

    # ── Turn 4: email -> ASK_DAY_WITH_SCHEDULE ──
    t4 = await convo.send("john@example.com")
    expected_schedule = _build_schedule_summary(demo_professional_en_client.schedule, is_english=True)
    assert t4.message == get_message("ASK_DAY_WITH_SCHEDULE", "en").format(schedule_summary=expected_schedule), convo
    _assert_no_romanian(t4.message, convo)
    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "day", convo
    assert state["email"] == "john@example.com", convo

    # ── Turn 5: day -> ASK_TIME_WITH_SLOTS ──
    t5 = await convo.send("Tuesday")
    expected_day_cap = _day_phrase_from_entry(DAY_ENTRY, is_english=True)
    expected_times = _format_times(DAY_ENTRY["slots"], is_english=True)
    assert t5.message == get_message("ASK_TIME_WITH_SLOTS", "en").format(day=expected_day_cap, times=expected_times), convo
    _assert_no_romanian(t5.message, convo)
    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "time", convo
    assert state["day"] == "2026-08-25", convo

    # ── Turn 6: time -> FINAL_CONFIRMATION ──
    t6 = await convo.send("10:00")
    expected_day = _day_phrase_from_entry(DAY_ENTRY, is_english=True)
    expected_confirmation = (
        get_message("FINAL_CONFIRMATION", "en").format(
            service="dental cleaning", day=expected_day, time="10:00", name="John Smith",
        ) + " " + get_message("FINAL_CONFIRMATION_EMAIL_LINE", "en").format(email="john@example.com")
    )
    assert t6.message == expected_confirmation, convo
    _assert_no_romanian(t6.message, convo)
    state = await convo.booking_state(db_session)
    assert state["phase"] == "scheduling", convo
    assert state["time"] == "10:00", convo

    # ── Turn 7: "yes" -> Python creates the appointment, no GPT ──
    t7 = await convo.send("yes")
    assert t7.data["appointment_created"] is True, convo
    apt_id = t7.data["appointment_details"]["id"]
    expected_after_booking = get_message("AFTER_BOOKING_DEFAULT", "en").format(
        business_name=demo_professional_en_client.business_name, service="dental cleaning",
        day=expected_day, time="10:00", email="john@example.com",
        phone=(demo_professional_en_client.contact or {}).get("phone", ""),
    )
    assert t7.message == expected_after_booking, convo
    _assert_no_romanian(t7.message, convo)
    state = await convo.booking_state(db_session)
    assert state["phase"] == "done", convo

    result = await db_session.execute(
        select(Appointment).where(Appointment.appointment_id == apt_id)
    )
    appt = result.scalar_one()
    assert appt.client_id == demo_professional_en_client.client_id, convo
    assert appt.customer_name == "John Smith", convo
    assert appt.customer_email == "john@example.com", convo
    assert appt.service == "dental cleaning", convo
    assert appt.appointment_date.isoformat() == "2026-08-25", convo
    assert appt.appointment_time.strftime("%H:%M") == "10:00", convo
    assert appt.session_id == convo.session_id, convo

    assert calendar_fake.events_created_count == 1, convo
    assert len(sent_emails) == 1, convo
    assert sent_emails[0]["to"] == "john@example.com", convo

    # ── D5: zero GPT calls across the entire clean booking ──
    assert openai_fake.call_count == 0, convo
