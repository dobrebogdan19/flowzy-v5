"""Add api_key to clients

Revision ID: 007_add_api_key_to_clients
Revises: 006_add_service_durations_to_clients
Create Date: 2026-08-07

Adds a unique, non-null per-client api_key column used by verify_client_key
to authenticate the appointment read endpoints (GET /api/appointments/*).
Every existing row is backfilled with a freshly generated, unique token
before the NOT NULL + unique index are applied.
"""
import secrets
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import table, column


revision: str = '007_add_api_key_to_clients'
down_revision: Union[str, None] = '006_add_service_durations_to_clients'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Add as nullable first — a shared server_default would violate the
    #    uniqueness every existing row needs.
    op.add_column('clients', sa.Column('api_key', sa.String(length=64), nullable=True))

    # 2. Backfill a unique key for every existing row.
    connection = op.get_bind()
    clients_table = table('clients', column('id', sa.Integer), column('api_key', sa.String))
    existing_ids = [row[0] for row in connection.execute(sa.select(clients_table.c.id))]
    for client_id in existing_ids:
        connection.execute(
            clients_table.update()
            .where(clients_table.c.id == client_id)
            .values(api_key=secrets.token_urlsafe(32))
        )

    # 3. Now that every row has a value, enforce NOT NULL + unique index.
    #    batch_alter_table so this also works on SQLite (no native ALTER COLUMN).
    with op.batch_alter_table('clients') as batch_op:
        batch_op.alter_column('api_key', existing_type=sa.String(length=64), nullable=False)
        batch_op.create_index('ix_clients_api_key', ['api_key'], unique=True)


def downgrade() -> None:
    with op.batch_alter_table('clients') as batch_op:
        batch_op.drop_index('ix_clients_api_key')
        batch_op.drop_column('api_key')
