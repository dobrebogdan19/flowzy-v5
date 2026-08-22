"""
FlowzyAI v5.0 - T6 (D46): retry count and backoff for create_event()

The @retry decorator on CalendarService.create_event() existed before this
task but was dead code - the function's own try/except caught every
exception internally and returned None instead of re-raising, so tenacity
never saw a failure to retry (proved directly against the real service, not
assumed - see D46: a forced HttpError produced exactly 1 call, 0s elapsed).
create_event() now re-raises, and `retry=retry_if_exception(...)` only
retries what's actually retryable - a permanently-revoked token retried 3
times just delays the same failure. These tests are the only proof any of
that actually works.

CalendarFake.create_event_call_count counts every attempt, including ones
that raise, so "3 attempts" / "1 attempt" is asserted against the fake, not
inferred from timing alone. Timing is asserted too (loosely, to avoid
flakiness): 3 attempts with the real 1-5s exponential backoff take at least
~2.5s wall-clock; 1 attempt (no retry) takes under 1s.
"""
import time
from datetime import date

import pytest
from sqlalchemy import select

from app.models import Appointment
from tests.harness.conversation import Conversation

DAY_ENTRY = {
    "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
    "slots": ["10:00", "10:30", "11:00"],
}


async def _book_up_to_confirmation(convo, freeze_today, sample_client, db_session, calendar_fake):
    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[DAY_ENTRY])
    await convo.run([
        "vreau o programare", "Tuns bărbați", "Ion Popescu",
        "ion@test.ro", "marți",
    ])
    return await convo.send("10:00")


@pytest.mark.api
async def test_retryable_server_error_retries_three_times_with_backoff(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    convo = Conversation(client, sample_client.client_id)
    await _book_up_to_confirmation(convo, freeze_today, sample_client, db_session, calendar_fake)
    calendar_fake.set_server_error(500)

    t0 = time.monotonic()
    final = await convo.send("da")
    elapsed = time.monotonic() - t0

    assert final.data["appointment_created"] is True, convo
    assert calendar_fake.create_event_call_count == 3, convo
    # 3 attempts, exponential backoff (1s, then 2s) between them = ~3s min.
    assert elapsed >= 2.5, f"expected retries to actually wait, took {elapsed:.2f}s\n{convo}"

    apt_id = final.data["appointment_details"]["id"]
    result = await db_session.execute(select(Appointment).where(Appointment.appointment_id == apt_id))
    appt = result.scalar_one()
    assert appt.calendar_event_id is None, convo
    assert appt.calendar_sync_failed_at is not None, convo
    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_retryable_timeout_retries_three_times(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    convo = Conversation(client, sample_client.client_id)
    await _book_up_to_confirmation(convo, freeze_today, sample_client, db_session, calendar_fake)
    calendar_fake.set_timeout()

    final = await convo.send("da")

    assert final.data["appointment_created"] is True, convo
    assert calendar_fake.create_event_call_count == 3, convo
    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_non_retryable_auth_failure_attempted_exactly_once(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    """A revoked token (RefreshError, retryable=False) is not fixed by
    retrying - the same rejection happens on attempt 2 and 3 too. Attempted
    once, not three times, and without the multi-second backoff delay."""
    convo = Conversation(client, sample_client.client_id)
    await _book_up_to_confirmation(convo, freeze_today, sample_client, db_session, calendar_fake)
    calendar_fake.set_auth_failure()

    t0 = time.monotonic()
    final = await convo.send("da")
    elapsed = time.monotonic() - t0

    assert final.data["appointment_created"] is True, convo
    assert calendar_fake.create_event_call_count == 1, convo
    assert elapsed < 1.0, f"non-retryable failure should not pay the backoff delay, took {elapsed:.2f}s\n{convo}"
    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_non_retryable_http_403_attempted_exactly_once(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    """HttpError 403 (a valid-looking token Google still rejects) is the
    other non-retryable shape - same reasoning as 401, verified against the
    real HttpError.resp.status."""
    convo = Conversation(client, sample_client.client_id)
    await _book_up_to_confirmation(convo, freeze_today, sample_client, db_session, calendar_fake)
    calendar_fake.set_server_error(403)

    final = await convo.send("da")

    assert final.data["appointment_created"] is True, convo
    assert calendar_fake.create_event_call_count == 1, convo
    assert openai_fake.call_count == 0, convo
