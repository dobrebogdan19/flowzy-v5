"""Add unique constraint on (client_id, appointment_date, appointment_time)

Revision ID: 008_add_appt_slot_unique
Revises: 007_add_api_key_to_clients
Create Date: 2026-08-21

T3e.5 (D41): the double-booking guard was never a guard. Two problems,
proved directly against real Postgres (T3e, Session 36): (a)
appointment_service.py's dialect check read settings.DATABASE_URL (a
global app-config string tests/conftest.py hardcodes to sqlite
regardless of backend) instead of the live session, so
`.with_for_update()` never executed in any test; (b) even applied,
`SELECT ... FOR UPDATE` cannot lock a row that does not exist yet, and
the double-booking case is exactly two requests both trying to CREATE —
there is nothing to lock. Dobre's decision: one slot, one appointment,
enforced by the database, not by an application-level lock that cannot
lock the case it exists for.

Partial (WHERE status != 'cancelled') so a cancelled appointment does not
permanently block its slot from being rebooked — the exact exclusion
appointment_service.py's own pre-existing existence-check query already
applies (`Appointment.status != AppointmentStatus.CANCELLED.value`), not
a new rule invented here.

Scoped to (client_id, date, time) deliberately, not (date, time) alone —
correct for today's single-resource-per-client model (one shared
calendar per business). Multi-resource scheduling (two dentists, two
chairs sharing one client_id) is a Business-tier feature requiring its
own schema (a resource/staff column) — when it arrives, this constraint
moves to (client_id, resource, date, time), not just widens. Not
something to design for speculatively now.

Local dev SQLite (data/flowzy.db, 146 existing appointments) was checked
directly before writing this: zero rows currently violate this
constraint (grouped by client_id/date/time, filtered to
status != 'cancelled', zero groups with count > 1). No backfill/dedup
step is needed as a result, but upgrade() still checks first and raises
a clear, actionable error instead of a bare IntegrityError if a future
database (differently seeded) does have a violation — per this task's
own "must handle them explicitly rather than failing halfway"
instruction, even though there is nothing to handle today.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '008_add_appt_slot_unique'
down_revision: Union[str, None] = '007_add_api_key_to_clients'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

INDEX_NAME = 'uq_apt_active_slot'


def upgrade() -> None:
    connection = op.get_bind()
    duplicates = connection.execute(sa.text(
        "SELECT client_id, appointment_date, appointment_time, COUNT(*) AS cnt "
        "FROM appointments WHERE status != 'cancelled' "
        "GROUP BY client_id, appointment_date, appointment_time "
        "HAVING COUNT(*) > 1"
    )).fetchall()
    if duplicates:
        raise RuntimeError(
            f"008_add_appt_slot_unique: {len(duplicates)} existing "
            f"(client_id, date, time) slot(s) already have more than one "
            f"non-cancelled appointment — the unique index cannot be "
            f"created until these are resolved by hand (cancel or "
            f"reschedule all but one row per slot). Rows: {duplicates}"
        )

    op.create_index(
        INDEX_NAME,
        'appointments',
        ['client_id', 'appointment_date', 'appointment_time'],
        unique=True,
        postgresql_where=sa.text("status != 'cancelled'"),
        sqlite_where=sa.text("status != 'cancelled'"),
    )


def downgrade() -> None:
    op.drop_index(INDEX_NAME, table_name='appointments')
