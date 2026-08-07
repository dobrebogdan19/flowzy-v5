"""Add chat_sessions table

Revision ID: 003_add_chat_sessions
Revises: 002_add_customer_notes
Create Date: 2026-01-20

chat_sessions was created by init_db() but was missing from the Alembic migration
chain. This migration adds it so that `alembic upgrade head` alone produces a
complete, correct schema without relying on create_all().
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '003_add_chat_sessions'
down_revision: Union[str, None] = '002_add_customer_notes'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'chat_sessions',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('session_id', sa.String(36), nullable=False),
        sa.Column('client_id', sa.String(100), nullable=False),
        sa.Column('messages', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_chat_sessions_session_id', 'chat_sessions', ['session_id'], unique=True)
    op.create_index('ix_chat_sessions_client_id', 'chat_sessions', ['client_id'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_chat_sessions_client_id', table_name='chat_sessions')
    op.drop_index('ix_chat_sessions_session_id', table_name='chat_sessions')
    op.drop_table('chat_sessions')
