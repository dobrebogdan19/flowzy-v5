"""
FlowzyAI v5.0 - T6.5 (D49): a dead/missing calendar token must not make
every working hour compute as free.

T6 (D46) fixed create_event()'s Shape A (a token dead before any call is
attempted) but left the AVAILABILITY side open as a Finding:
get_busy_slots() returned [] both when it genuinely found nothing booked
and when self.service was None - get_available_slots() read both cases
identically as "nothing is booked" and offered every working hour as free.

Dobre's decision: when availability genuinely cannot be determined, say so
and give the business phone number - never invent a slot list. These tests
prove the new CALENDAR_CANNOT_VERIFY message fires exactly at the two
points that need calendar data (the day ask, the time ask) and nowhere
else, that it never fires for a genuinely fully-booked day (the "no slots"
wording stays unchanged - the assertion that proves the two cases stayed
separate), and that a booking cannot be silently created into a slot that
was never verified.
"""
from datetime import date

import pytest
from sqlalchemy import select

from app.messages import get_message
from app.models import Appointment
from app.services.ai_service import _day_phrase_from_entry
from tests.harness.conversation import Conversation

DAY_ENTRY = {
    "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
    "slots": ["10:00", "10:30", "11:00"],
}
DAY_ENTRY_NO_SLOTS = {
    "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
    "slots": [],
}


def _expected_cannot_verify(sample_client, lang="ro"):
    return get_message("CALENDAR_CANNOT_VERIFY", lang).format(
        phone=(sample_client.contact or {}).get("phone", "")
    )


@pytest.mark.api
async def test_calendar_unavailable_at_day_ask_gives_phone_not_a_slot_list(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    calendar_fake.set_availability_no_token()

    convo = Conversation(client, sample_client.client_id)
    # service/name/email don't need calendar data - unaffected by the dead
    # token, exactly as before this fix.
    await convo.run(["vreau o programare", "Tuns bărbați", "Ion Popescu", "ion@test.ro"])
    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "day", convo

    # The day ask itself (ASK_DAY_WITH_SCHEDULE) doesn't consult the
    # calendar, so it already rendered normally above. The failure surfaces
    # the moment the customer's ANSWER needs calendar data to resolve.
    t = await convo.send("marți")
    assert t.message == _expected_cannot_verify(sample_client), convo
    assert (sample_client.contact or {}).get("phone", "") in t.message, convo
    assert "10:" not in t.message and "11:" not in t.message, (
        f"expected no fabricated slot list, got:\n{t.message}"
    )

    # Neither day nor time advanced - nothing was silently accepted.
    state = await convo.booking_state(db_session)
    assert state["day"] is None, convo
    assert state["awaiting_field"] == "day", convo
    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_calendar_unavailable_at_time_ask_gives_phone_not_a_slot_list(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[DAY_ENTRY])

    convo = Conversation(client, sample_client.client_id)
    await convo.run(["vreau o programare", "Tuns bărbați", "Ion Popescu", "ion@test.ro"])
    t_day = await convo.send("marți")
    # Calendar was reachable for the day pick - resolved normally.
    assert "10:00" in t_day.message, convo
    state = await convo.booking_state(db_session)
    assert state["day"] == "2026-08-25", convo
    assert state["awaiting_field"] == "time", convo

    # Token dies between the day pick and the time answer.
    calendar_fake.set_availability_no_token()
    t = await convo.send("10:00")
    assert t.message == _expected_cannot_verify(sample_client), convo
    assert (sample_client.contact or {}).get("phone", "") in t.message, convo

    state = await convo.booking_state(db_session)
    assert state["time"] is None, convo
    assert state["day"] == "2026-08-25", convo  # already-picked day survives
    assert state["awaiting_field"] == "time", convo
    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_genuinely_no_slots_stays_distinct_from_unavailable(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    """The negative control: a day that was genuinely, successfully checked
    and found to have zero free slots must still get the existing
    ASK_TIME_NO_SLOTS wording, never CALENDAR_CANNOT_VERIFY. Same call site
    as the test above (the time ask right after a day pick) - the only
    thing that differs is whether the calendar returned data or None."""
    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[DAY_ENTRY_NO_SLOTS])

    convo = Conversation(client, sample_client.client_id)
    await convo.run(["vreau o programare", "Tuns bărbați", "Ion Popescu", "ion@test.ro"])
    t = await convo.send("marți")

    expected_day = _day_phrase_from_entry(DAY_ENTRY_NO_SLOTS, is_english=False, capitalize=True)
    expected = get_message("ASK_TIME_NO_SLOTS", "ro").format(day=expected_day)
    assert t.message == expected, convo
    assert t.message != _expected_cannot_verify(sample_client), convo
    assert (sample_client.contact or {}).get("phone", "") not in t.message, convo
    # FIX-C (Session 55, D55): Dobre's approved ASK_TIME_NO_SLOTS rewrite no
    # longer asks "what time" at all - it apologizes for the day being full
    # and offers to suggest another one instead. The old "La ce oră"/"What
    # time" substring check is stale under the new wording; the exact-match
    # assertion above (byte-identical to get_message()) already proves this
    # is genuinely ASK_TIME_NO_SLOTS, so this line now checks the new
    # wording's own distinguishing content instead of re-deriving the same
    # proof a second way.
    assert "nu mai am ore libere" in t.message or "don't have any free times" in t.message, convo

    state = await convo.booking_state(db_session)
    assert state["day"] == "2026-08-25", convo
    assert state["awaiting_field"] == "time", convo
    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_booking_not_created_into_unverified_slot_and_owner_notified(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    """A customer who reaches the final 'da' while the calendar is dead must
    not get a silently-created booking into a slot nobody actually checked
    - that's the exact double-booking risk Dobre's decision exists to
    prevent. No row is created; the customer is told to call; the owner is
    notified (T6's mark-and-notify path has no row to mark here, so this is
    a direct alert instead)."""
    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[DAY_ENTRY])

    convo = Conversation(client, sample_client.client_id)
    await convo.run([
        "vreau o programare", "Tuns bărbați", "Ion Popescu", "ion@test.ro", "marți", "10:00",
    ])
    state = await convo.booking_state(db_session)
    assert state["phase"] == "scheduling", convo

    # Calendar dies between the confirmation ask and the customer's "da".
    calendar_fake.set_availability_no_token()
    final = await convo.send("da")

    assert final.data.get("appointment_created") is not True, convo
    assert final.message == _expected_cannot_verify(sample_client), convo

    result = await db_session.execute(
        select(Appointment).where(Appointment.client_id == sample_client.client_id)
    )
    assert result.scalars().all() == [], "no appointment row should exist for an unverified slot"

    assert len(sent_emails) == 1, convo
    owner_email = sent_emails[0]
    assert owner_email["to"] == sample_client.contact["email"], convo
    assert sample_client.business_name in owner_email["subject"], convo
    assert "Ion Popescu" in owner_email["body"], convo
    assert "ion@test.ro" in owner_email["body"], convo
    assert "Tuns bărbați" in owner_email["body"], convo
    assert "2026-08-25" in owner_email["body"], convo
    assert "10:00" in owner_email["body"], convo
    assert (sample_client.contact or {}).get("phone", "") in owner_email["body"], convo

    assert openai_fake.call_count == 0, convo
