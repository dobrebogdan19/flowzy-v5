"""
FlowzyAI v5.0 - Credential encryption at rest (T8, D50)

Encrypts Client.google_token and Client.email_config transparently at the
SQLAlchemy column level (EncryptedText / EncryptedJSON below), so no read or
write site can accidentally bypass it. The key comes from one function,
get_encryption_key() - moving to a KMS later changes only that function.

Storage shape: the ciphertext is self-describing, not tracked by a separate
column or flag.
  - EncryptedText (google_token, a Text column): stored value is prefixed
    ENC_PREFIX; anything unprefixed is legacy plaintext, returned as-is.
  - EncryptedJSON (email_config, a JSON column): an encrypted row's DB value
    is a JSON *string* (the whole dict, json.dumps'd, then encrypted); a
    legacy, not-yet-migrated row's DB value is still a JSON *object* (dict).
    The value's own shape is the marker - no schema change needed.

Decryption failure is never returned as a working credential and never
raises at the ORM boundary (that would break every unrelated read of the
same Client row - listing clients, an incoming chat message, GDPR export -
over one corrupted column). Instead each type decorator logs ERROR and
returns a distinguishable sentinel (DECRYPTION_FAILED for text,
{"_encryption_error": True} for JSON) that downstream code can recognize
explicitly (see EmailService, CalendarService, main.py's startup check).
"""
import json
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import JSON, Text
from sqlalchemy.types import TypeDecorator

from app.config import get_settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

ENC_PREFIX = "enc:v1:"

# Sentinel for a Text column whose stored value was prefixed but failed to
# decrypt. Not valid JSON, not a valid hex pickle, not empty - any existing
# consumer's own exception handling (calendar_service._authenticate()) treats
# it as "no usable credential" the same way it already treats any other
# garbage value, without needing to know this constant exists.
DECRYPTION_FAILED = "\x00ENCRYPTED_VALUE_UNREADABLE\x00"

# Key used inside the JSON sentinel dict returned for a corrupted
# EncryptedJSON column. Never a legitimate email_config key.
CORRUPTED_JSON_MARKER = "_encryption_error"


class DecryptionError(Exception):
    """Raised by decrypt_value() when a prefixed value cannot be decrypted
    with the configured key (wrong key, or the ciphertext itself is
    corrupted). Callers of decrypt_value() directly (the migration script,
    the startup verification check) are expected to catch this; the
    TypeDecorators below catch it themselves and never let it escape."""


def get_encryption_key() -> bytes:
    """The one place the encryption key comes from. Moving to a KMS later
    means changing only this function's body."""
    settings = get_settings()
    return settings.CREDENTIAL_ENCRYPTION_KEY.encode()


@lru_cache()
def _get_fernet() -> Fernet:
    return Fernet(get_encryption_key())


def encrypt_value(plaintext: str) -> str:
    """None/"" pass through unchanged - nothing to protect, and keeps
    existing falsy-checks (`if client.google_token:`) working unchanged."""
    if not plaintext:
        return plaintext
    token = _get_fernet().encrypt(plaintext.encode()).decode()
    return ENC_PREFIX + token


def decrypt_value(stored: str) -> str:
    """None/"" pass through unchanged. An unprefixed value is legacy
    plaintext (pre-migration, or migration hasn't run) and is returned
    as-is - not an error. A prefixed value that fails to decrypt raises
    DecryptionError; it is never silently returned as if it were the real
    secret."""
    if not stored:
        return stored
    if not stored.startswith(ENC_PREFIX):
        return stored
    token = stored[len(ENC_PREFIX):]
    try:
        return _get_fernet().decrypt(token.encode()).decode()
    except (InvalidToken, ValueError) as e:
        raise DecryptionError(f"could not decrypt stored value: {e}") from e


class EncryptedText(TypeDecorator):
    """Transparent Fernet encryption for a Text column (Client.google_token).
    cache_ok=True: this type has no per-instance state that would make a
    cached statement produce a wrong result for a different bind value."""
    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return encrypt_value(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        try:
            return decrypt_value(value)
        except DecryptionError:
            logger.error(
                "[crypto] Failed to decrypt an EncryptedText column value "
                "(wrong key or corrupted data) - treating as unusable, not "
                "returning it as a working credential."
            )
            return DECRYPTION_FAILED


class EncryptedJSON(TypeDecorator):
    """Transparent Fernet encryption for a JSON column (Client.email_config).
    The whole dict is serialized and encrypted as one blob - see module
    docstring for why the stored shape (str vs. dict) is the marker."""
    impl = JSON
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return encrypt_value(json.dumps(value))

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, dict):
            # Legacy, not-yet-migrated plaintext row.
            return value
        if isinstance(value, str):
            try:
                plaintext = decrypt_value(value)
            except DecryptionError:
                logger.error(
                    "[crypto] Failed to decrypt an EncryptedJSON column "
                    "value (wrong key or corrupted data) - treating as "
                    "unusable, not returning it as a working credential."
                )
                return {CORRUPTED_JSON_MARKER: True}
            return json.loads(plaintext)
        # Unexpected shape (neither dict nor str) - fail safe, not fail open.
        logger.error(f"[crypto] Unexpected stored shape for EncryptedJSON column: {type(value).__name__}")
        return {CORRUPTED_JSON_MARKER: True}
