"""
FlowzyAI v5.0 - T3e.5 S27 (docs/SCENARII-COMPORTAMENT.md, SUPLIMENTAR)

Two concurrent requests for the same slot. postgres_only (D2) - SQLite
silently ignores the mechanism this proves.

CONCURRENCY IS GENUINE, NOT SEQUENTIAL: both "da" messages are fired via
a single `asyncio.gather()` call on two real `client.post()` coroutines,
which the harness's `client` fixture can now execute truly concurrently
(T3e.5, D41) - each request gets its own database session
(`tests/harness/conftest.py`'s `client` fixture), so neither request
blocks on or corrupts the other's transaction the way a shared session
would. Nothing in this test enforces or waits for ordering between the
two - whichever request's INSERT reaches Postgres first wins; this test
does not know or control which. Session 36 (T3e) proved the previous
harness could not even run this without corrupting its shared session,
and separately proved the previous `.with_for_update()` mechanism did
not prevent the race even when genuinely concurrent - this test is what
that investigation was building toward.

The actual guard is migration 008's partial unique index on
(client_id, appointment_date, appointment_time) WHERE status != 'cancelled'
(D41) - not an application-level lock. The loser's INSERT is rejected by
the database itself; appointment_service.py catches the resulting
IntegrityError and returns TIME_REQUESTED_TAKEN, not a 500.
"""
import asyncio
from datetime import date, time as dtime

import pytest
from sqlalchemy import select

from app.messages import get_message
from app.models import Appointment
from tests.harness.conversation import Conversation


@pytest.mark.postgres_only
@pytest.mark.api
async def test_s27_two_concurrent_requests_only_one_appointment_created(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today,
    monkeypatch,
):
    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    days = [{
        "date": "2026-08-25", "day_name": "marți", "day": 25,
        "month": "august", "slots": ["10:00", "10:30", "11:00"],
    }]
    calendar_fake.set_slots_available(days=days)

    # usage_service.py's own rate-limit/usage counters (RateLimit.request_
    # count, Usage.messages_count) are updated with the same non-atomic
    # get-or-create-then-increment shape appointment_service.py used to
    # have - already flagged, not fixed, as a narrow race in Session 4's
    # own Findings. Both conversations share one client_id, so both
    # concurrent "da" requests update the SAME counter rows; Postgres's
    # row-level locking on that shared row fully serializes the two
    # requests end to end (confirmed directly: without this bypass, one
    # request's entire turn - including its own appointment creation -
    # completes before the other's even starts, so the appointment race
    # this test exists to prove never has a chance to happen). Bypassed
    # here, for this test only, so the earlier, unrelated, already-known
    # bottleneck doesn't mask the one this test is actually about - not a
    # fix to that separate issue, which stays open (see D41's "Revisit
    # if" and the Finding this session files for it).
    from app.services.usage_service import UsageService
    async def _noop_increment(self, client_id, count=1):
        return None
    async def _noop_rate_limit(self, client_id, *a, **kw):
        return (True, "OK")
    monkeypatch.setattr(UsageService, "increment_messages", _noop_increment)
    monkeypatch.setattr(UsageService, "check_rate_limit", _noop_rate_limit)

    # Force the appointment-level interleaving deterministically rather
    # than hoping real network timing happens to hit the tight window: a
    # small delay in the calendar-availability check appointment_service.
    # py already makes between its own pre-check SELECT and the INSERT
    # (only when 'calendar' is in the client's features, true for
    # professional plan) - test-side only, on the fake, not on any
    # application code - so BOTH concurrent requests reliably pass the
    # pre-check and reach the INSERT stage before either commits,
    # guaranteeing the database constraint (not the pre-check) is what
    # decides the loser every run.
    _orig_is_slot_available = calendar_fake.is_slot_available
    async def _delayed_is_slot_available(*a, **kw):
        await asyncio.sleep(0.2)
        return await _orig_is_slot_available(*a, **kw)
    calendar_fake.is_slot_available = _delayed_is_slot_available

    # Two independent customers, both reaching FINAL_CONFIRMATION for the
    # exact same slot, in two separate conversations (separate sessions -
    # this is two different browser tabs, not one customer double-clicking).
    convo_a = Conversation(client, sample_client.client_id)
    await convo_a.run([
        "vreau o programare", "Tuns bărbați", "Ion Popescu",
        "ion@test.ro", "marți", "10:00",
    ])
    convo_b = Conversation(client, sample_client.client_id)
    await convo_b.run([
        "vreau o programare", "Tuns bărbați", "Maria Popa",
        "maria@test.ro", "marți", "10:00",
    ])

    # The genuine concurrency: one asyncio.gather() call, two coroutines,
    # no ordering between them.
    result_a, result_b = await asyncio.gather(
        convo_a.send("da"), convo_b.send("da"),
    )

    created = [r for r in (result_a, result_b) if r.data.get("appointment_created")]
    rejected = [r for r in (result_a, result_b) if not r.data.get("appointment_created")]
    assert len(created) == 1, (result_a, result_b)
    assert len(rejected) == 1, (result_a, result_b)

    # The loser gets TIME_REQUESTED_TAKEN, not a 500 or a raw error.
    loser = rejected[0]
    assert loser.message == get_message("TIME_REQUESTED_TAKEN", "ro").format(
        time="10:00", nearest="10:30",
    ), loser

    # Exactly one row in the database for this slot - not two.
    result = await db_session.execute(
        select(Appointment).where(
            Appointment.client_id == sample_client.client_id,
            Appointment.appointment_date == date(2026, 8, 25),
            Appointment.appointment_time == dtime(10, 0),
        )
    )
    rows = result.scalars().all()
    assert len(rows) == 1, rows

    assert openai_fake.call_count == 0, (result_a, result_b)
