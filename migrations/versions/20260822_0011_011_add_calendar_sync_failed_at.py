"""Add calendar_sync_failed_at to appointments

Revision ID: 011_add_calendar_sync_failed_at
Revises: 010_add_usage_notification_flags
Create Date: 2026-08-22

T6 (D46): the failed-state marker for a booking whose row was created but
whose Google Calendar write did not succeed (revoked/expired token, timeout,
generic error, or a token refresh failure). Nullable, no default — mirrors
the existing confirmation_email_sent/reminder_email_sent pattern (a nullable
DateTime that is either unset or records when something happened), not a
boolean or a status enum: a future reconciliation job needs to know *when*
sync failed, not just that it did, and this is a binary condition (synced or
not), not a multi-state workflow.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '011_add_calendar_sync_failed_at'
down_revision: Union[str, None] = '010_add_usage_notification_flags'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'appointments',
        sa.Column('calendar_sync_failed_at', sa.DateTime(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column('appointments', 'calendar_sync_failed_at')
