"""Add customer_email to chat_sessions for GDPR erasure

Revision ID: 004_add_session_customer_email
Revises: 003_add_chat_sessions
Create Date: 2026-01-20

Adds customer_email to chat_sessions so that the GDPR right-to-erasure endpoint
can delete all sessions belonging to a given customer without a JOIN.
The column is populated when an appointment is confirmed.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '004_add_session_customer_email'
down_revision: Union[str, None] = '003_add_chat_sessions'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'chat_sessions',
        sa.Column('customer_email', sa.String(255), nullable=True)
    )
    op.create_index(
        'ix_chat_sessions_customer_email',
        'chat_sessions',
        ['customer_email'],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index('ix_chat_sessions_customer_email', table_name='chat_sessions')
    op.drop_column('chat_sessions', 'customer_email')
