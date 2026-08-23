"""Encrypt client credentials at rest

Revision ID: 012_encrypt_client_credentials
Revises: 011_add_calendar_sync_failed_at
Create Date: 2026-08-23

T8 (D50): encrypts every existing plaintext clients.google_token and
clients.email_config value in place, using app.utils.crypto.encrypt_value()
(CREDENTIAL_ENCRYPTION_KEY) - the same function every future ORM write goes
through (app.models.client's EncryptedText/EncryptedJSON column types), so
there is exactly one place that knows how to encrypt a credential.

No schema change - no ALTER COLUMN, no new column. Both columns keep their
existing declared type (Text, JSON); only the VALUE's shape changes, and
that shape is self-describing:
  - google_token: an "enc:v1:" prefix marks an already-encrypted value.
  - email_config: a JSON *string* marks an already-encrypted value (the
    whole dict, json.dumps'd then encrypted, so the JSON column now holds a
    string instead of an object); a JSON *object* (dict) is still legacy
    plaintext.
That means this migration is idempotent by construction - re-running it
finds every value already in its encrypted shape and does nothing - and it
correctly skips a row already encrypted by a previous partial run instead
of double-encrypting it.

NULL/empty values are left untouched (nothing to protect, and encrypt_value
itself passes them through unchanged).

Refuses outright, before touching any row, if CREDENTIAL_ENCRYPTION_KEY is
not set or is malformed - importing app.utils.crypto imports app.config,
whose Settings() construction already validates the key (see
app/config.py's validate_credential_encryption_key) and raises before
upgrade() can even begin its loop.

Pure Python-level data rewrite via SQLAlchemy Core (no dialect-specific
SQL), so it runs identically on SQLite and PostgreSQL.
"""
import json
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import table, column

from app.utils.crypto import encrypt_value, decrypt_value, ENC_PREFIX, get_encryption_key


revision: str = '012_encrypt_client_credentials'
down_revision: Union[str, None] = '011_add_calendar_sync_failed_at'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


clients_table = table(
    'clients',
    column('id', sa.Integer),
    column('google_token', sa.Text),
    column('email_config', sa.JSON),
)


def upgrade() -> None:
    # Refuse loudly before touching a single row if the key is missing or
    # malformed - Settings() already validated this at import time above,
    # this is a second, explicit check specific to this migration's own
    # error message.
    get_encryption_key()

    connection = op.get_bind()
    rows = connection.execute(
        sa.select(clients_table.c.id, clients_table.c.google_token, clients_table.c.email_config)
    ).fetchall()

    for row in rows:
        values = {}

        token = row.google_token
        if token and not token.startswith(ENC_PREFIX):
            values['google_token'] = encrypt_value(token)

        econf = row.email_config
        if isinstance(econf, dict) and econf:
            values['email_config'] = encrypt_value(json.dumps(econf))
        # else: None, {}, or already a str (encrypted shape) - nothing to do.

        if values:
            connection.execute(
                clients_table.update().where(clients_table.c.id == row.id).values(**values)
            )


def downgrade() -> None:
    get_encryption_key()

    connection = op.get_bind()
    rows = connection.execute(
        sa.select(clients_table.c.id, clients_table.c.google_token, clients_table.c.email_config)
    ).fetchall()

    for row in rows:
        values = {}

        token = row.google_token
        if token and token.startswith(ENC_PREFIX):
            values['google_token'] = decrypt_value(token)

        econf = row.email_config
        if isinstance(econf, str) and econf:
            values['email_config'] = json.loads(decrypt_value(econf))

        if values:
            connection.execute(
                clients_table.update().where(clients_table.c.id == row.id).values(**values)
            )
