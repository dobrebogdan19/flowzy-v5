"""
T8 (D50) - encryption at rest for Client.google_token / Client.email_config.

Covers: the crypto module's own encrypt/decrypt contract, the ORM
TypeDecorators storing ciphertext and returning it decrypted transparently,
a corrupted stored value never coming back as if it were a working
credential (calendar and email each react to it explicitly, not by
crashing), the key-format startup validation, and that no key material or
plaintext secret ever reaches a log record.

Migration idempotency is proven directly against a real Alembic run in
tests/test_t08_migration_idempotent.py (a fresh, isolated SQLite file, not
the shared test DB this file's fixtures use) - not repeated here.
"""
import json

import pytest
from sqlalchemy import text

from app.models import Client
from app.config import Settings
from app.utils.crypto import (
    ENC_PREFIX,
    DECRYPTION_FAILED,
    CORRUPTED_JSON_MARKER,
    DecryptionError,
    encrypt_value,
    decrypt_value,
)
from app.services.email_service import EmailService
from app.services.calendar_service import CalendarService


# =============================================================================
# crypto.py - encrypt_value / decrypt_value contract
# =============================================================================

class TestEncryptDecryptValue:
    @pytest.mark.unit
    def test_roundtrip(self):
        plaintext = "ya29.a-real-looking-google-token-value"
        ciphertext = encrypt_value(plaintext)
        assert ciphertext.startswith(ENC_PREFIX)
        assert ciphertext != plaintext
        assert plaintext not in ciphertext
        assert decrypt_value(ciphertext) == plaintext

    @pytest.mark.unit
    def test_none_and_empty_pass_through_unchanged(self):
        assert encrypt_value(None) is None
        assert encrypt_value("") == ""
        assert decrypt_value(None) is None
        assert decrypt_value("") == ""

    @pytest.mark.unit
    def test_legacy_unprefixed_value_passes_through_as_plaintext(self):
        # Pre-migration rows, or a migration that hasn't run yet.
        assert decrypt_value("plain-legacy-token-no-prefix") == "plain-legacy-token-no-prefix"

    @pytest.mark.unit
    def test_corrupted_ciphertext_raises_decryption_error(self):
        garbage = ENC_PREFIX + "not-a-real-fernet-token"
        with pytest.raises(DecryptionError):
            decrypt_value(garbage)


# =============================================================================
# ORM round trip - writes are encrypted at rest, reads decrypt transparently
# =============================================================================

class TestColumnEncryptionAtRest:
    @pytest.mark.unit
    async def test_google_token_stored_encrypted_not_plaintext(self, db_session, sample_client):
        secret = "ya29.super-secret-calendar-token-abc123"
        sample_client.google_token = secret
        await db_session.commit()

        raw = (await db_session.execute(
            text("SELECT google_token FROM clients WHERE client_id = :cid"),
            {"cid": sample_client.client_id},
        )).scalar_one()
        assert raw.startswith(ENC_PREFIX)
        assert secret not in raw

        await db_session.refresh(sample_client)
        assert sample_client.google_token == secret

    @pytest.mark.unit
    async def test_email_config_stored_encrypted_not_plaintext(self, db_session, sample_client):
        secret_pass = "app-specific-password-xyz789"
        sample_client.email_config = {
            "smtp_host": "smtp.gmail.com",
            "smtp_user": "clinic@example.com",
            "smtp_pass": secret_pass,
        }
        await db_session.commit()

        raw = (await db_session.execute(
            text("SELECT email_config FROM clients WHERE client_id = :cid"),
            {"cid": sample_client.client_id},
        )).scalar_one()
        raw_text = raw if isinstance(raw, str) else json.dumps(raw)
        assert secret_pass not in raw_text
        assert "clinic@example.com" not in raw_text

        await db_session.refresh(sample_client)
        assert sample_client.email_config["smtp_pass"] == secret_pass
        assert sample_client.email_config["smtp_user"] == "clinic@example.com"

    @pytest.mark.unit
    async def test_null_and_empty_credentials_stay_null(self, db_session, sample_starter_client):
        # sample_starter_client never sets google_token/email_config -
        # encrypt_value()/decrypt_value() pass None straight through
        # (nothing to protect), so the ORM round-trips it as None
        # regardless of how the underlying column type represents an
        # absent value on disk (Text: SQL NULL; JSON: SQLAlchemy's own
        # none_as_null=False default stores JSON's own "null" literal, a
        # pre-existing JSON-column quirk, not something T8 changes).
        assert sample_starter_client.google_token is None
        assert sample_starter_client.email_config is None
        raw = (await db_session.execute(
            text("SELECT google_token, email_config FROM clients WHERE client_id = :cid"),
            {"cid": sample_starter_client.client_id},
        )).one()
        assert raw[0] is None


# =============================================================================
# Decryption failure - never returned as a working credential
# =============================================================================

class TestDecryptionFailureSurfacing:
    @pytest.mark.unit
    async def test_corrupted_google_token_reads_back_as_sentinel_not_garbage(self, db_session, sample_client):
        # Simulate a damaged row (wrong key at some point, bit rot, a bad
        # manual edit) by writing an unreadable-but-prefixed value directly,
        # bypassing the ORM so it isn't re-encrypted on the way in.
        await db_session.execute(
            text("UPDATE clients SET google_token = :v WHERE client_id = :cid"),
            {"v": ENC_PREFIX + "totally-not-a-fernet-token", "cid": sample_client.client_id},
        )
        await db_session.commit()
        await db_session.refresh(sample_client)

        assert sample_client.google_token == DECRYPTION_FAILED
        assert sample_client.google_token != "totally-not-a-fernet-token"

    @pytest.mark.unit
    async def test_corrupted_email_config_reads_back_as_marker_dict_not_garbage(self, db_session, sample_client):
        await db_session.execute(
            text("UPDATE clients SET email_config = :v WHERE client_id = :cid"),
            {"v": json.dumps(ENC_PREFIX + "totally-not-a-fernet-token"), "cid": sample_client.client_id},
        )
        await db_session.commit()
        await db_session.refresh(sample_client)

        assert sample_client.email_config == {CORRUPTED_JSON_MARKER: True}

    @pytest.mark.unit
    async def test_calendar_service_treats_corrupted_token_as_no_credentials_not_a_crash(self, db_session, sample_client):
        await db_session.execute(
            text("UPDATE clients SET google_token = :v WHERE client_id = :cid"),
            {"v": ENC_PREFIX + "totally-not-a-fernet-token", "cid": sample_client.client_id},
        )
        await db_session.commit()
        await db_session.refresh(sample_client)

        # Must not raise. Must end up with no usable calendar service - the
        # same end state as "no token was ever stored" (T6.5's own
        # "cannot verify" contract), not a crash and not a service that
        # looks ready but isn't.
        svc = CalendarService(sample_client)
        assert svc.service is None

    @pytest.mark.unit
    async def test_email_service_flags_corrupted_credentials_distinctly(self, db_session, sample_client):
        await db_session.execute(
            text("UPDATE clients SET email_config = :v WHERE client_id = :cid"),
            {"v": json.dumps(ENC_PREFIX + "totally-not-a-fernet-token"), "cid": sample_client.client_id},
        )
        await db_session.commit()
        await db_session.refresh(sample_client)

        svc = EmailService(sample_client)
        assert svc.credentials_corrupted is True

    @pytest.mark.unit
    async def test_send_confirmation_refuses_when_credentials_corrupted(self, db_session, sample_client, sent_emails):
        await db_session.execute(
            text("UPDATE clients SET email_config = :v WHERE client_id = :cid"),
            {"v": json.dumps(ENC_PREFIX + "totally-not-a-fernet-token"), "cid": sample_client.client_id},
        )
        await db_session.commit()
        await db_session.refresh(sample_client)

        svc = EmailService(sample_client)
        sent = await svc.send_confirmation({"customer_email": "customer@example.com"})

        # Never a silent "pretend it worked" (the MOCK path's normal True
        # for "not configured") for a credential that IS configured but
        # unreadable.
        assert sent is False
        assert len(sent_emails) == 0

    @pytest.mark.unit
    async def test_not_configured_is_still_distinguishable_from_corrupted(self, db_session, sample_client):
        # sample_client never sets email_config at all - the ordinary "not
        # configured" case must NOT be flagged as corrupted.
        svc = EmailService(sample_client)
        assert svc.credentials_corrupted is False


# =============================================================================
# Key validation - fails loudly at startup, not lazily at first decryption
# =============================================================================

class TestKeyValidationAtStartup:
    @pytest.mark.unit
    def test_missing_key_fails_settings_construction(self):
        with pytest.raises(Exception):
            Settings(OPENAI_API_KEY="sk-test", CREDENTIAL_ENCRYPTION_KEY="")

    @pytest.mark.unit
    def test_malformed_key_fails_settings_construction(self):
        with pytest.raises(Exception):
            Settings(OPENAI_API_KEY="sk-test", CREDENTIAL_ENCRYPTION_KEY="not-a-valid-fernet-key")

    @pytest.mark.unit
    def test_well_formed_key_constructs_cleanly(self):
        from cryptography.fernet import Fernet
        key = Fernet.generate_key().decode()
        s = Settings(OPENAI_API_KEY="sk-test", CREDENTIAL_ENCRYPTION_KEY=key)
        assert s.CREDENTIAL_ENCRYPTION_KEY == key


# =============================================================================
# No key material or plaintext secret in logs
# =============================================================================

class TestNoKeyMaterialInLogs:
    @pytest.mark.unit
    async def test_no_secret_or_key_in_logs_across_encrypt_decrypt_and_failure(self, db_session, sample_client, caplog):
        import logging
        from app.config import get_settings

        secret = "ya29.a-very-distinctive-secret-marker-998877"
        key_material = get_settings().CREDENTIAL_ENCRYPTION_KEY

        with caplog.at_level(logging.DEBUG, logger="flowzy"):
            sample_client.google_token = secret
            await db_session.commit()
            await db_session.refresh(sample_client)
            assert sample_client.google_token == secret

            # Also exercise the failure path's own logging.
            await db_session.execute(
                text("UPDATE clients SET google_token = :v WHERE client_id = :cid"),
                {"v": ENC_PREFIX + "garbage", "cid": sample_client.client_id},
            )
            await db_session.commit()
            await db_session.refresh(sample_client)
            assert sample_client.google_token == DECRYPTION_FAILED

        all_log_text = "\n".join(r.getMessage() for r in caplog.records)
        assert secret not in all_log_text
        assert key_material not in all_log_text


# =============================================================================
# Startup verification - bounded failure rule (D50, Correction 2)
# =============================================================================

class TestStartupCredentialVerification:
    """main._verify_credential_encryption(): all-fail aborts (wrong key),
    partial-fail logs+notifies+continues (specific damaged rows), no
    encrypted data at all is a silent no-op."""

    @pytest.mark.unit
    async def test_no_encrypted_data_is_a_noop(self, db_session, sample_starter_client):
        from main import _verify_credential_encryption
        # Must not raise - nothing to verify yet.
        await _verify_credential_encryption(db_session)

    @pytest.mark.unit
    async def test_all_valid_credentials_pass_without_raising(self, db_session, sample_client):
        from main import _verify_credential_encryption
        sample_client.google_token = "ya29.a-real-token"
        await db_session.commit()
        await _verify_credential_encryption(db_session)  # must not raise

    @pytest.mark.unit
    async def test_every_credential_corrupted_aborts_startup(self, db_session, sample_client):
        from main import _verify_credential_encryption
        await db_session.execute(
            text("UPDATE clients SET google_token = :v WHERE client_id = :cid"),
            {"v": ENC_PREFIX + "garbage", "cid": sample_client.client_id},
        )
        await db_session.commit()
        # expire_on_commit=False (see conftest.py's db_session) means the
        # already-identity-mapped sample_client keeps its stale in-memory
        # google_token (None) unless explicitly refreshed - without this,
        # _verify_credential_encryption's own select(Client) would return
        # that same stale object and see nothing to check.
        await db_session.refresh(sample_client)

        with pytest.raises(RuntimeError, match="wrong key"):
            await _verify_credential_encryption(db_session)

    @pytest.mark.unit
    async def test_partial_corruption_does_not_abort_and_notifies_owner(
        self, db_session, sample_client, sample_starter_client, sent_emails
    ):
        from main import _verify_credential_encryption

        # One healthy credential (a different client) ...
        sample_starter_client.google_token = "ya29.a-real-token"
        # ... and one damaged one, on a client with a working owner-alert
        # channel (its own email_config, unrelated to the corrupted field).
        sample_client.email_config = {"smtp_user": "clinic@test.ro", "smtp_pass": "realpass123"}
        sample_client.contact = {"email": "owner@test.ro", "phone": "0700000000"}
        await db_session.commit()
        # Written via raw SQL, bypassing the ORM's own encrypt-on-write -
        # assigning ENC_PREFIX + "garbage" as a normal Python attribute
        # would just get encrypted like any other string and decrypt back
        # to that exact (harmless) text, not simulate corruption at all.
        await db_session.execute(
            text("UPDATE clients SET google_token = :v WHERE client_id = :cid"),
            {"v": ENC_PREFIX + "garbage", "cid": sample_client.client_id},
        )
        await db_session.commit()
        await db_session.refresh(sample_client)
        await db_session.refresh(sample_starter_client)

        # total_checked must include exactly one failure among more than
        # one credential - not "every credential fails" - to prove the
        # partial-failure branch, not the abort branch.
        await _verify_credential_encryption(db_session)  # must not raise

        assert len(sent_emails) == 1
        assert sent_emails[0]["to"] == "owner@test.ro"
