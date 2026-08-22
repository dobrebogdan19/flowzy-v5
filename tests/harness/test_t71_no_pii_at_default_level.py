"""
FlowzyAI v5.0 - T7.1 (D48): no customer PII in real log output, at the app's
actual default settings - no caplog.set_level override.

T7's own proof test (test_t7_2_no_raw_message_at_default_log_level.py) used
`caplog.set_level(logging.DEBUG)`. Checked directly (not assumed) what that
override does: it sets Python's ROOT logger's level to DEBUG and installs
caplog's own capturing handler on root - both independent of whether
get_logger(__name__) loggers are namespaced under "flowzy" or not.
Reproduced with a deliberately disconnected logger name
("totally.disconnected.name") - caplog.set_level(DEBUG) still captured its
output. So T7's test was validating the .info()->.debug() code change
correctly the whole time; the hierarchy bug it was filed alongside never
made that specific test vacuous, because caplog's override bypasses
per-logger configuration entirely.

What the hierarchy bug actually affected, and what T7's test never checked
either way, is REAL production output: logs/flowzy.log, logs/errors.log,
and the console handler, all only reachable through "flowzy"'s own
configuration. This file checks that instead, two ways:

1. No caplog override at all - relying on the app's genuine default
   LOG_LEVEL=INFO now that get_logger()'s namespacing fix (T7.1) makes
   that level actually apply to service/router loggers. Before T7.1 this
   variant would have captured nothing either way (effective level was
   WARNING, filtered at the source) - it would have been a vacuous test
   of the acceptance criterion. It is not vacuous now: a `.info()` call
   with the marker WOULD be captured if any site had reverted to `.info()`.
2. The real files on disk (logs/flowzy.log, logs/errors.log) - the
   literal thing "log output" means in production. Byte-offset diffed so
   only this test's own writes are inspected.
"""
from datetime import date
from pathlib import Path

import pytest

from app.config import get_settings
from tests.harness.conversation import Conversation

settings = get_settings()

CUSTOMER_NAME = "Zzyzxenia Marker Popescu"
CUSTOMER_EMAIL = "t71piicheck@exemplu-marker.ro"
MESSAGE_MARKER = "T71MSGMARKER0099"

DAY_ENTRY = {
    "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
    "slots": ["10:00", "10:30", "11:00"],
}


@pytest.mark.api
async def test_no_customer_pii_in_caplog_at_genuine_default_level(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today, caplog
):
    """No `caplog.set_level(...)` call anywhere in this test - whatever is
    captured reflects the app's actual default LOG_LEVEL, for real."""
    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[DAY_ENTRY])

    convo = Conversation(client, sample_client.client_id)
    await convo.run([
        f"vreau o programare {MESSAGE_MARKER}",
        "Tuns bărbați",
        CUSTOMER_NAME,
        CUSTOMER_EMAIL,
        "marți",
        "10:00",
        "da",
    ])

    for pii, label in [
        (CUSTOMER_NAME, "customer name"),
        (CUSTOMER_EMAIL, "customer email"),
        (MESSAGE_MARKER, "message content"),
    ]:
        hits = [r for r in caplog.records if pii in r.getMessage()]
        assert not hits, (
            f"{label} ({pii!r}) appeared in log output at the app's real "
            f"default level: {[(r.levelname, r.getMessage()) for r in hits]}"
        )


@pytest.mark.api
async def test_no_customer_pii_in_the_real_log_files(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    """Same conversation, checked against the literal files production
    writes to - logs/flowzy.log and logs/errors.log - not a caplog proxy."""
    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[DAY_ENTRY])

    flowzy_log = Path(settings.LOG_FILE)
    errors_log = Path(settings.LOGS_PATH) / "errors.log"
    before = {
        p: (p.stat().st_size if p.exists() else 0)
        for p in (flowzy_log, errors_log)
    }

    convo = Conversation(client, sample_client.client_id)
    await convo.run([
        f"vreau o programare {MESSAGE_MARKER}",
        "Tuns bărbați",
        CUSTOMER_NAME,
        CUSTOMER_EMAIL,
        "marți",
        "10:00",
        "da",
    ])

    for path in (flowzy_log, errors_log):
        if not path.exists():
            continue
        with open(path, "r", encoding="utf-8") as f:
            f.seek(before[path])
            new_content = f.read()
        for pii, label in [
            (CUSTOMER_NAME, "customer name"),
            (CUSTOMER_EMAIL, "customer email"),
            (MESSAGE_MARKER, "message content"),
        ]:
            assert pii not in new_content, (
                f"{label} ({pii!r}) appeared in {path} - the file production "
                "actually writes to"
            )
