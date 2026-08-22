"""
FlowzyAI v5.0 - T7 (D47): retention deletion job for ChatSession and Appointment

Two properties, proven separately (same posture as T5's atomicity fix,
S27's concurrency proof - see those files' own docstrings):

1. CORRECTNESS - a row past the cutoff is deleted, a row inside the cutoff
   is not, for both ChatSession (30 days from created_at, D13) and
   Appointment (24 months from appointment_date, D47). Verified per-tenant:
   one tenant's expired row is deleted while another tenant's non-expired
   row is untouched.

2. CONCURRENCY SAFETY - the deletion job runs hourly inside each of 4
   gunicorn worker processes (main.py has no scheduler - T7.5 owns that;
   this reuses the pre-existing per-worker asyncio.create_task() hourly
   loop, chat.py's cleanup_expired_sessions()). Running
   SessionService.cleanup_expired() / AppointmentService.
   delete_old_appointments() four times concurrently against the same
   database must not error, double-delete, or race. Unlike T5's counter
   increment (a read-then-write lost-update hazard), a conditional DELETE
   has no read-modify-write step: each run only removes rows still past
   the cutoff at execution time, so overlapping runs are naturally
   idempotent - proven, not assumed, by asserting the summed rowcount
   across all concurrent runs equals exactly the number of expired rows,
   with no exceptions raised. postgres_only (D2) - same class of proof
   S27/T5 restrict to Postgres; SQLite's single-writer lock would hide a
   real multi-writer bug even if one existed.
"""
import asyncio
from datetime import date, datetime, time as dtime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Appointment, Client
from app.models.session import ChatSession
from app.services.appointment_service import AppointmentService, APPOINTMENT_RETENTION_DAYS
from app.services.session_service import SessionService, SESSION_RETENTION_DAYS

N_WORKERS = 4


def _make_client(client_id: str) -> Client:
    return Client(
        client_id=client_id,
        business_name="T7 Retention Salon",
        plan="professional",
        active=True,
        contact={"phone": "0700000000", "email": f"owner@{client_id}.ro"},
    )


def _make_appointment(client_id: str, apt_id: str, apt_date: date, apt_time: dtime = dtime(10, 0)) -> Appointment:
    return Appointment(
        appointment_id=apt_id,
        client_id=client_id,
        customer_name="Ion Popescu",
        customer_email="ion@test.ro",
        service="Tuns",
        appointment_date=apt_date,
        appointment_time=apt_time,
        status="confirmed",
    )


# ─── ChatSession: correctness + per-tenant safety ─────────────────────────

@pytest.mark.api
async def test_chat_session_past_cutoff_deleted_within_cutoff_kept(db_session):
    old = ChatSession(
        session_id="t7-old", client_id="t7_client_a", messages=[],
        expires_at=datetime(2000, 1, 1),
        created_at=datetime.utcnow() - timedelta(days=SESSION_RETENTION_DAYS + 1),
    )
    recent = ChatSession(
        session_id="t7-recent", client_id="t7_client_a", messages=[],
        expires_at=datetime(2000, 1, 1),
        created_at=datetime.utcnow() - timedelta(days=SESSION_RETENTION_DAYS - 1),
    )
    db_session.add_all([old, recent])
    await db_session.commit()

    deleted = await SessionService(db_session).cleanup_expired()
    assert deleted == 1

    result = await db_session.execute(select(ChatSession).where(ChatSession.session_id == "t7-old"))
    assert result.scalar_one_or_none() is None
    result = await db_session.execute(select(ChatSession).where(ChatSession.session_id == "t7-recent"))
    assert result.scalar_one_or_none() is not None


@pytest.mark.api
async def test_chat_session_deletion_is_per_tenant_safe(db_session):
    expired_a = ChatSession(
        session_id="t7-tenant-a-old", client_id="t7_tenant_a", messages=[],
        expires_at=datetime(2000, 1, 1),
        created_at=datetime.utcnow() - timedelta(days=SESSION_RETENTION_DAYS + 5),
    )
    fresh_b = ChatSession(
        session_id="t7-tenant-b-fresh", client_id="t7_tenant_b", messages=[],
        expires_at=datetime(2000, 1, 1),
        created_at=datetime.utcnow() - timedelta(days=1),
    )
    db_session.add_all([expired_a, fresh_b])
    await db_session.commit()

    deleted = await SessionService(db_session).cleanup_expired()
    assert deleted == 1

    result = await db_session.execute(select(ChatSession).where(ChatSession.session_id == "t7-tenant-a-old"))
    assert result.scalar_one_or_none() is None
    result = await db_session.execute(select(ChatSession).where(ChatSession.session_id == "t7-tenant-b-fresh"))
    row = result.scalar_one()
    assert row.client_id == "t7_tenant_b"


# ─── Appointment: correctness + per-tenant safety ─────────────────────────

@pytest.mark.api
async def test_appointment_past_cutoff_deleted_within_cutoff_kept(db_session):
    db_session.add(_make_client("t7_apt_client"))
    await db_session.commit()

    old_date = date.today() - timedelta(days=APPOINTMENT_RETENTION_DAYS + 10)
    recent_date = date.today() - timedelta(days=APPOINTMENT_RETENTION_DAYS - 10)
    db_session.add_all([
        _make_appointment("t7_apt_client", "APT-T7OLD001", old_date),
        _make_appointment("t7_apt_client", "APT-T7REC001", recent_date),
    ])
    await db_session.commit()

    deleted = await AppointmentService(db_session).delete_old_appointments()
    assert deleted == 1

    result = await db_session.execute(select(Appointment).where(Appointment.appointment_id == "APT-T7OLD001"))
    assert result.scalar_one_or_none() is None
    result = await db_session.execute(select(Appointment).where(Appointment.appointment_id == "APT-T7REC001"))
    assert result.scalar_one_or_none() is not None


@pytest.mark.api
async def test_appointment_deletion_is_per_tenant_safe(db_session):
    db_session.add_all([_make_client("t7_apt_tenant_a"), _make_client("t7_apt_tenant_b")])
    await db_session.commit()

    old_date = date.today() - timedelta(days=APPOINTMENT_RETENTION_DAYS + 10)
    recent_date = date.today() - timedelta(days=5)
    db_session.add_all([
        _make_appointment("t7_apt_tenant_a", "APT-T7TA0001", old_date),
        _make_appointment("t7_apt_tenant_b", "APT-T7TB0001", recent_date),
    ])
    await db_session.commit()

    deleted = await AppointmentService(db_session).delete_old_appointments()
    assert deleted == 1

    result = await db_session.execute(select(Appointment).where(Appointment.appointment_id == "APT-T7TA0001"))
    assert result.scalar_one_or_none() is None
    result = await db_session.execute(select(Appointment).where(Appointment.appointment_id == "APT-T7TB0001"))
    row = result.scalar_one()
    assert row.client_id == "t7_apt_tenant_b"


# ─── Concurrency: 4 workers, same DB, no scheduler ────────────────────────

@pytest.mark.postgres_only
@pytest.mark.api
async def test_concurrent_session_retention_cleanup_is_safe(db_engine, db_session):
    cutoff_old = datetime.utcnow() - timedelta(days=SESSION_RETENTION_DAYS + 1)
    keep_recent = datetime.utcnow() - timedelta(days=1)
    expired_rows = [
        ChatSession(
            session_id=f"t7-concurrent-old-{i}", client_id="t7_concurrent",
            messages=[], expires_at=datetime(2000, 1, 1), created_at=cutoff_old,
        )
        for i in range(10)
    ]
    kept_row = ChatSession(
        session_id="t7-concurrent-keep", client_id="t7_concurrent",
        messages=[], expires_at=datetime(2000, 1, 1), created_at=keep_recent,
    )
    db_session.add_all(expired_rows + [kept_row])
    await db_session.commit()

    sessionmaker = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)

    async def _one_cleanup_run():
        async with sessionmaker() as session:
            return await SessionService(session).cleanup_expired()

    results = await asyncio.gather(
        *[_one_cleanup_run() for _ in range(N_WORKERS)], return_exceptions=True
    )

    for r in results:
        assert not isinstance(r, Exception), f"concurrent cleanup run raised: {r!r}"
    assert sum(results) == 10, (
        f"expected exactly 10 rows deleted total across {N_WORKERS} concurrent "
        f"runs (no double-count, no lost run) - got {results}"
    )

    result = await db_session.execute(
        select(ChatSession).where(ChatSession.client_id == "t7_concurrent")
    )
    remaining = result.scalars().all()
    assert len(remaining) == 1
    assert remaining[0].session_id == "t7-concurrent-keep"


@pytest.mark.postgres_only
@pytest.mark.api
async def test_concurrent_appointment_retention_cleanup_is_safe(db_engine, db_session):
    db_session.add(_make_client("t7_concurrent_apt"))
    await db_session.commit()

    old_date = date.today() - timedelta(days=APPOINTMENT_RETENTION_DAYS + 30)
    keep_date = date.today() - timedelta(days=10)
    expired_rows = [
        _make_appointment("t7_concurrent_apt", f"APT-T7CC{i:04d}", old_date, dtime(9, i))
        for i in range(10)
    ]
    kept_row = _make_appointment("t7_concurrent_apt", "APT-T7CCKEEP", keep_date)
    db_session.add_all(expired_rows + [kept_row])
    await db_session.commit()

    sessionmaker = async_sessionmaker(db_engine, class_=AsyncSession, expire_on_commit=False)

    async def _one_cleanup_run():
        async with sessionmaker() as session:
            return await AppointmentService(session).delete_old_appointments()

    results = await asyncio.gather(
        *[_one_cleanup_run() for _ in range(N_WORKERS)], return_exceptions=True
    )

    for r in results:
        assert not isinstance(r, Exception), f"concurrent cleanup run raised: {r!r}"
    assert sum(results) == 10, (
        f"expected exactly 10 rows deleted total across {N_WORKERS} concurrent "
        f"runs (no double-count, no lost run) - got {results}"
    )

    result = await db_session.execute(
        select(Appointment).where(Appointment.client_id == "t7_concurrent_apt")
    )
    remaining = result.scalars().all()
    assert len(remaining) == 1
    assert remaining[0].appointment_id == "APT-T7CCKEEP"
