"""Add usage notification flags

Revision ID: 010_add_usage_notification_flags
Revises: 009_add_vertical_to_clients
Create Date: 2026-08-21

T5 (D45): once-per-period owner notification tracking. `warned_80_sent` and
`limit_reached_sent` are flipped inside the same atomic transaction as the
message-count increment, via a conditional UPDATE, so the 80%/100%
owner-alert emails send exactly once per billing period even under
concurrent requests. Not nullable, default False — every existing Usage
row (and every new one, mid-period) starts as "not yet notified", which is
the correct starting point regardless of when this migration runs.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '010_add_usage_notification_flags'
down_revision: Union[str, None] = '009_add_vertical_to_clients'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'usages',
        sa.Column('warned_80_sent', sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.add_column(
        'usages',
        sa.Column('limit_reached_sent', sa.Boolean(), nullable=False, server_default=sa.false())
    )


def downgrade() -> None:
    op.drop_column('usages', 'limit_reached_sent')
    op.drop_column('usages', 'warned_80_sent')
