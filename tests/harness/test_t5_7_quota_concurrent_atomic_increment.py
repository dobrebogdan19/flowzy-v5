"""
FlowzyAI v5.0 - T5 S7 (D45)

postgres_only (D2) - SQLite silently ignores the row-locking behaviour
this proves, same reasoning as S27 (test_s27_concurrent_double_booking.py).

Session 4 documented increment_messages() as a non-atomic check-then-
increment; Session 37 (the Finding T5 was asked to act on) found it worse
than described: because the old version's row lock lived as long as the
CALLER's entire request transaction (chat.py's get_db() commits once, at
the very end), two concurrent requests incrementing the SAME client's
counter fully serialized end to end - not just raced on the counter
itself, but blocked on each other's ENTIRE downstream work (GPT calls,
calendar lookups, email sends).

D45's fix: a single INSERT ... ON CONFLICT DO UPDATE ... RETURNING,
committed immediately on the SAME session UsageService was constructed
with (see usage_service.py's own docstring for why a separate connection
was tried and rejected, and why the `.returning()` clause matters, not
just as an optimization).

Two properties, proven separately:

1. CORRECTNESS - many genuinely concurrent increments to the SAME row
   produce an exact final count. A lost-update race would under-count.

2. NON-SERIALIZATION WITH A SLOW NEIGHBOR - this is the property Session
   37 actually found broken, and a same-row throughput comparison (N
   concurrent vs. N times a single call) is the wrong tool to prove it
   with: writes to the SAME row are inherently queued at the database
   level regardless of implementation - that queuing is correct behaviour,
   not a defect, and comparing against "no slowdown at all" would be
   testing something structurally impossible to satisfy, on every
   database. What actually distinguishes the old behaviour from the new
   one is WHAT is serialized - the shared row's own brief update (fine),
   or the caller's entire subsequent request (the bug). This test
   reproduces that directly: one request increments and then does slow
   unrelated work (standing in for a GPT call/calendar lookup/email send);
   a concurrent second request for the SAME client must still get its own
   increment answered quickly - it must not wait for the first request's
   slow downstream work to finish.
"""
import asyncio
import time

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Client, Usage
from app.services.usage_service import UsageService

N = 20
SLOW_NEIGHBOR_DELAY_SECONDS = 0.5


@pytest.mark.postgres_only
@pytest.mark.api
async def test_concurrent_increments_are_exact(db_engine, db_session):
    """CORRECTNESS: N genuinely concurrent increments to the same
    client_id/period, one session each (mirroring one session per HTTP
    request, D41 point 7), produce an exact final count."""
    client_row = Client(
        client_id="t5_concurrency_correctness",
        business_name="T5 Concurrency Salon",
        plan="professional",
        active=True,
        contact={"phone": "0700000000", "email": "owner@t5salon.ro"},
    )
    db_session.add(client_row)
    await db_session.commit()

    sessionmaker = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)

    async def _one_increment():
        async with sessionmaker() as session:
            svc = UsageService(session)
            await svc.increment_messages("t5_concurrency_correctness")

    await asyncio.gather(*[_one_increment() for _ in range(N)])

    result = await db_session.execute(
        select(Usage).where(Usage.client_id == "t5_concurrency_correctness")
    )
    row = result.scalar_one()
    assert row.messages_count == N, (
        f"expected {N} after {N} concurrent increments, got {row.messages_count} "
        "- a lost-update race would under-count this"
    )


@pytest.mark.postgres_only
@pytest.mark.api
async def test_a_slow_neighbor_does_not_block_a_concurrent_increment(db_engine, db_session):
    """NON-SERIALIZATION: request A increments its counter, then spends
    SLOW_NEIGHBOR_DELAY_SECONDS on unrelated work (standing in for a GPT
    call/calendar lookup/email send downstream of the increment in a real
    /chat turn). Request B, for the SAME client_id, increments concurrently
    and must complete quickly - it must not be blocked waiting for A's
    slow downstream work. Under the OLD behaviour (row lock held for the
    caller's whole transaction, commit deferred to request end), B would
    have had to wait for the full SLOW_NEIGHBOR_DELAY_SECONDS."""
    client_row = Client(
        client_id="t5_concurrency_neighbor",
        business_name="T5 Concurrency Salon",
        plan="professional",
        active=True,
        contact={"phone": "0700000000", "email": "owner@t5salon.ro"},
    )
    db_session.add(client_row)
    await db_session.commit()

    sessionmaker = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)

    async def request_a_slow():
        async with sessionmaker() as session:
            svc = UsageService(session)
            await svc.increment_messages("t5_concurrency_neighbor")
            # Unrelated slow downstream work, AFTER the increment has
            # already committed - this is exactly what the old behaviour
            # got wrong: a GPT call/calendar lookup here used to hold the
            # Usage row's lock the whole time, because the increment
            # itself hadn't committed yet.
            await asyncio.sleep(SLOW_NEIGHBOR_DELAY_SECONDS)

    async def request_b_fast():
        start = time.monotonic()
        async with sessionmaker() as session:
            svc = UsageService(session)
            await svc.increment_messages("t5_concurrency_neighbor")
        return time.monotonic() - start

    # Warm the pool first so connection setup isn't part of what's timed
    # (confirmed directly, elsewhere in this task, that a cold pool alone
    # can produce a 9x "concurrent vs single" ratio on a lock-free no-op
    # query - noise this test doesn't want).
    await request_b_fast()

    _, b_elapsed = await asyncio.gather(request_a_slow(), request_b_fast())

    assert b_elapsed < SLOW_NEIGHBOR_DELAY_SECONDS / 2, (
        f"request B's increment took {b_elapsed:.3f}s while a concurrent "
        f"neighbor was mid-way through a {SLOW_NEIGHBOR_DELAY_SECONDS}s "
        "unrelated operation - it should not have had to wait for that "
        "neighbor at all (old behaviour: Session 37 Finding)"
    )

    result = await db_session.execute(
        select(Usage).where(Usage.client_id == "t5_concurrency_neighbor")
    )
    row = result.scalar_one()
    assert row.messages_count == 3  # warm-up + A + B
