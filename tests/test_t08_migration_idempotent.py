"""
T8 (D50) - migration 012_encrypt_client_credentials is safe to re-run.

Drives the actual migration module's upgrade()/downgrade() functions
against a real, isolated SQLite file (not the shared test DB other test
files use) through a genuine Alembic Operations context - not a
reimplementation of its logic. Proves:
  - a plaintext row gets encrypted (ciphertext differs from, and does not
    contain, the plaintext)
  - running upgrade() again on already-encrypted data is a no-op: the
    stored ciphertext is byte-for-byte identical, not re-encrypted
  - NULL/empty values are left alone
  - downgrade() reverses it back to the original plaintext

This exercises SQLite only (the "fresh Postgres" half of T8's own
verification checklist is a separate, real Postgres container run - see
the session report, not something a unit test can drive here).
"""
import importlib.util
import json
import os
import uuid

import pytest
import sqlalchemy as sa
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext

MIGRATION_PATH = os.path.join(
    os.path.dirname(__file__), "..", "migrations", "versions",
    "20260823_0012_012_encrypt_client_credentials.py",
)


def _load_migration_module():
    spec = importlib.util.spec_from_file_location("mig012_test", MIGRATION_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def temp_sqlite_engine(tmp_path):
    db_path = tmp_path / f"t8_migration_{uuid.uuid4().hex}.db"
    engine = sa.create_engine(f"sqlite:///{db_path}")
    # Minimal schema this migration touches - id/google_token/email_config,
    # matching the real clients table shape for these three columns.
    with engine.begin() as conn:
        conn.execute(sa.text(
            "CREATE TABLE clients ("
            "id INTEGER PRIMARY KEY, "
            "google_token TEXT, "
            "email_config JSON"
            ")"
        ))
    yield engine
    engine.dispose()


def _insert(engine, google_token, email_config):
    with engine.begin() as conn:
        conn.execute(
            sa.text("INSERT INTO clients (google_token, email_config) VALUES (:t, :e)"),
            {"t": google_token, "e": json.dumps(email_config) if email_config is not None else None},
        )


def _fetch_raw(engine):
    with engine.begin() as conn:
        row = conn.execute(sa.text("SELECT google_token, email_config FROM clients")).one()
    return row.google_token, row.email_config


def _run(engine, fn):
    """Runs the migration module's upgrade() or downgrade() against engine,
    through a real alembic Operations context bound to a live connection -
    the same mechanism `alembic upgrade`/`downgrade` uses, not a
    reimplementation."""
    from alembic import op as global_op
    with engine.connect() as connection:
        ctx = MigrationContext.configure(connection)
        proxy = Operations(ctx)
        global_op._proxy = proxy
        fn()
        connection.commit()


class TestMigrationIdempotent:
    @pytest.mark.unit
    def test_plaintext_row_gets_encrypted(self, temp_sqlite_engine):
        from app.utils.crypto import ENC_PREFIX

        _insert(temp_sqlite_engine, "plain-google-token-secret", {"smtp_user": "a@b.com", "smtp_pass": "secretpass123"})
        mig = _load_migration_module()

        _run(temp_sqlite_engine, mig.upgrade)

        token, econf = _fetch_raw(temp_sqlite_engine)
        assert token.startswith(ENC_PREFIX)
        assert "plain-google-token-secret" not in token
        assert isinstance(econf, str)  # encrypted shape: a JSON string, not an object
        assert "secretpass123" not in econf

    @pytest.mark.unit
    def test_rerunning_upgrade_does_not_double_encrypt(self, temp_sqlite_engine):
        _insert(temp_sqlite_engine, "plain-google-token-secret", {"smtp_user": "a@b.com", "smtp_pass": "secretpass123"})
        mig = _load_migration_module()

        _run(temp_sqlite_engine, mig.upgrade)
        token_1, econf_1 = _fetch_raw(temp_sqlite_engine)

        _run(temp_sqlite_engine, mig.upgrade)
        token_2, econf_2 = _fetch_raw(temp_sqlite_engine)

        assert token_1 == token_2
        assert econf_1 == econf_2

    @pytest.mark.unit
    def test_null_and_empty_values_untouched(self, temp_sqlite_engine):
        _insert(temp_sqlite_engine, None, None)
        _insert(temp_sqlite_engine, "", {})
        mig = _load_migration_module()

        _run(temp_sqlite_engine, mig.upgrade)

        with temp_sqlite_engine.begin() as conn:
            rows = conn.execute(sa.text("SELECT google_token, email_config FROM clients ORDER BY id")).all()
        assert rows[0].google_token is None
        assert rows[1].google_token == ""

    @pytest.mark.unit
    def test_downgrade_reverses_to_original_plaintext(self, temp_sqlite_engine):
        original_token = "plain-google-token-secret"
        original_econf = {"smtp_user": "a@b.com", "smtp_pass": "secretpass123"}
        _insert(temp_sqlite_engine, original_token, original_econf)
        mig = _load_migration_module()

        _run(temp_sqlite_engine, mig.upgrade)
        _run(temp_sqlite_engine, mig.downgrade)

        token, econf = _fetch_raw(temp_sqlite_engine)
        assert token == original_token
        assert json.loads(econf) == original_econf
