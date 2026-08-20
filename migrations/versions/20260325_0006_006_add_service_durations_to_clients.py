"""Add service_durations to clients

Revision ID: 006_add_service_durations
Revises: 005_add_slot_duration_to_clients
Create Date: 2026-03-25

Adds service_durations JSON column to clients table, enabling per-service
calendar event duration overrides (e.g. detartraj=45min, albire=90min)
independent of the global slot_duration_minutes.

Revision id shortened from '006_add_service_durations_to_clients' (36 chars)
to fit Alembic's version_num VARCHAR(32) column — see T0.8, BACKEND-DECISIONS.md.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '006_add_service_durations'
down_revision: Union[str, None] = '005_add_slot_duration_to_clients'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'clients',
        sa.Column('service_durations', sa.JSON(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column('clients', 'service_durations')
