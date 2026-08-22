"""
FlowzyAI v5.0 - T5 S6 (D45)

Dobre's decision 5: a booking already in progress when the quota runs out
completes rather than being cut off - "in progress" reads as
phase in ("collecting", "scheduling"). The quota gate (app/routers/chat.py)
peeks at the existing session's phase via SessionService.peek_active_session()
before deciding whether to block. A brand-new conversation from the SAME
over-quota client, with no session yet, is still blocked normally - the
exception is for a booking already under way, not a blanket pass for every
turn from that client once one booking is in progress.
"""
from datetime import date

import pytest
from sqlalchemy import select

from app.messages import get_message
from app.models import Appointment, Usage
from app.services.ai_service import _format_times, _day_phrase_from_entry
from tests.harness.conversation import Conversation

DAY_ENTRY = {
    "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
    "slots": ["10:00", "10:30", "11:00"],
}


@pytest.mark.api
async def test_booking_in_progress_completes_past_the_quota_boundary(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[DAY_ENTRY])

    convo = Conversation(client, sample_client.client_id)

    # Get to "collecting" (phase != idle) with a couple of ordinary turns,
    # under quota.
    await convo.send("vreau o programare")
    await convo.send("Tuns bărbați")
    state = await convo.booking_state(db_session)
    assert state["phase"] == "collecting", convo

    # Now push this client's usage to (and past) its limit mid-flow - the
    # exact moment decision 5 is about.
    result = await db_session.execute(
        select(Usage).where(
            Usage.client_id == sample_client.client_id,
            Usage.period == Usage.current_period(),
        )
    )
    usage = result.scalar_one()
    usage.messages_count = sample_client.message_limit + 5
    await db_session.commit()

    # The rest of the SAME booking must complete normally - no quota
    # message, no truncation.
    t_name = await convo.send("Ion Popescu")
    assert t_name.message == get_message("ASK_EMAIL", "ro"), convo
    t_email = await convo.send("ion@test.ro")
    assert "MESSAGE_LIMIT_EXCEEDED" not in t_email.message, convo
    t_day = await convo.send("marți")
    t_time = await convo.send("10:00")
    expected_day_lower = _day_phrase_from_entry(DAY_ENTRY, is_english=False, capitalize=False)
    expected_confirmation = (
        get_message("FINAL_CONFIRMATION", "ro").format(
            service="Tuns bărbați", day=expected_day_lower, time="10:00", name="Ion Popescu",
        ) + " " + get_message("FINAL_CONFIRMATION_EMAIL_LINE", "ro").format(email="ion@test.ro")
    )
    assert t_time.message == expected_confirmation, convo

    t_confirm = await convo.send("da")
    assert t_confirm.data["appointment_created"] is True, convo

    result = await db_session.execute(
        select(Appointment).where(Appointment.client_id == sample_client.client_id)
    )
    appts = result.scalars().all()
    assert len(appts) == 1, convo

    # Two emails total: the customer's own booking confirmation (D45
    # doesn't touch this - the booking completed normally) plus exactly
    # one owner quota alert (this test's usage jump crossed both 80% and
    # 100% in a single call, which D45's flag logic treats as one
    # "limit_reached" notification, not two).
    assert len(sent_emails) == 2, convo
    owner_email = (sample_client.contact or {}).get("email")
    owner_emails = [e for e in sent_emails if e["to"] == owner_email]
    assert len(owner_emails) == 1, sent_emails

    # D5: the quota gate and the notification check both sit on this path
    # (increment_messages() -> _maybe_flip_notification_flag()) - neither
    # may turn a clean, structured booking into one that calls GPT.
    assert openai_fake.call_count == 0, convo

    # A BRAND NEW conversation from the same, still-over-quota client is
    # blocked normally - the exception was for the booking already in
    # flight, not a free pass for every future turn.
    convo2 = Conversation(client, sample_client.client_id)
    t_new = await convo2.send("salut")
    assert t_new.data["success"] is False, convo2
    phone = (sample_client.contact or {}).get("phone", "")
    assert t_new.message == get_message("MESSAGE_LIMIT_EXCEEDED", "ro").format(phone=phone), convo2
