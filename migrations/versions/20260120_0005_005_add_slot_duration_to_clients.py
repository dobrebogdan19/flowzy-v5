"""Add slot_duration_minutes to clients

Revision ID: 005_add_slot_duration_to_clients
Revises: 004_add_session_customer_email
Create Date: 2026-01-20

Adds slot_duration_minutes to the clients table so each client can configure
their appointment slot length independently (15, 30, 45, 60, 90, or 120 minutes).
Defaults to 60 for backward compatibility.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '005_add_slot_duration_to_clients'
down_revision: Union[str, None] = '004_add_session_customer_email'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'clients',
        sa.Column('slot_duration_minutes', sa.Integer(), nullable=False, server_default='60')
    )


def downgrade() -> None:
    op.drop_column('clients', 'slot_duration_minutes')
