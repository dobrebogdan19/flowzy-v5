"""
FlowzyAI v5.0 - T7: raw customer messages must not appear in log output at
the default level.

Four call sites logged a raw or truncated customer message at INFO before
T7 (grepped, not assumed - `logger\\.(info|debug|warning|error)\\(.*
(message|msg|content)`, `app/` tree):
  - app/routers/chat.py:144  [ENTRY]      full request.message
  - app/routers/chat.py:162  [booking]    msg[:60]
  - app/routers/chat.py:1061 [SC2-ENTRY]  full request.message
  - app/services/ai_service.py:474 [extract] find_matching_day  msg[:60]
All four are now `logger.debug(...)`, not `logger.info(...)`.

This test drives one conversation whose messages carry a unique marker
through all four sites (fresh-intent turn, a mid-collecting turn, the
day-matching turn, and a non-affirmation turn at phase=="scheduling" -
SC2-ENTRY's own trigger condition), then asserts:
  1. no record at INFO or above contains the marker (the property the
     acceptance criterion names - true at the app's actual default
     LOG_LEVEL=INFO)
  2. at least one record at DEBUG contains the marker (proves the code
     path executed and actually logs it - a passing test that could not
     tell "moved to DEBUG" apart from "silently deleted" would be a much
     weaker proof)

T7.1 (D48) correction, found while diagnosing a Postgres-only failure of
this exact test after T7.1's get_logger() namespacing fix landed - do not
repeat this bug. This test's original version called
`caplog.set_level(logging.DEBUG)` with no `logger=` argument, which only
elevates the ROOT logger. That was sufficient before T7.1: every `app.*`
logger resolved its effective level through the (otherwise unconfigured)
root, so forcing root to DEBUG forced them all to DEBUG too - verified
directly, this test genuinely captured real `chat.py`/`ai_service.py`
DEBUG records that way, pre-T7.1.

T7.1 changed what these loggers resolve through: they're now
"flowzy.app.routers.chat" etc. - real descendants of "flowzy", which has
its OWN explicit level (LOG_LEVEL=INFO, set once at import).
Effective-level resolution stops at the FIRST ancestor with an explicit
level, so it now stops at "flowzy" and never reaches root -
`caplog.set_level(DEBUG)` (root only, no `logger=`) stopped having any
effect on them. Confirmed directly: after T7.1's fix, `debug_hits` came
back completely empty on Postgres - correctly catching that this test's
own level override no longer worked. It kept passing on SQLite anyway,
for an unrelated reason: `aiosqlite`'s own DEBUG-level SQL/parameter
logging (independent of SQLAlchemy's `echo`/`hide_parameters`, which only
govern the `sqlalchemy.engine` logger - `aiosqlite` is the DBAPI driver
underneath, with its own separate debug logging of every cursor execute
call including bound parameters) happened to also contain the marker,
since it ends up inside a bound parameter (the stored chat message) on
every INSERT/UPDATE against `chat_sessions`. One run showed 984 stray
`aiosqlite` DEBUG records; the test's `debug_hits` filter never checked
*which* logger emitted a record, so it was satisfied by the wrong one.
`asyncpg` (the Postgres driver) doesn't echo the same way, so the same
accidental pass never happened there - which is exactly what surfaced
this. Fixed two ways: target `"flowzy"` explicitly
(`caplog.set_level(logging.DEBUG, logger="flowzy")`, the only mechanism
that still works post-T7.1) and require `debug_hits` to come from a
`"flowzy."`-prefixed logger, so an unrelated library's own DEBUG output
can never satisfy this assertion by coincidence again, on either backend.
"""
import logging
from datetime import date

import pytest

from tests.harness.conversation import Conversation

MARKER = "T7LOGMARKER0007"

DAY_ENTRY = {
    "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
    "slots": ["10:00", "10:30", "11:00"],
}


@pytest.mark.api
async def test_raw_customer_message_not_logged_at_info_or_above(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today, caplog
):
    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[DAY_ENTRY])

    # T7.1 (D48): must target "flowzy" specifically - see this file's own
    # docstring for why a bare caplog.set_level(DEBUG) stopped working.
    caplog.set_level(logging.DEBUG, logger="flowzy")

    convo = Conversation(client, sample_client.client_id)
    await convo.run([
        f"vreau o programare {MARKER}",
        "Tuns bărbați",
        "Ion Popescu",
        "ion@exemplu.ro",
        f"marți {MARKER}",
        "10:00",
    ])
    state = await convo.booking_state(db_session)
    assert state["phase"] == "scheduling", convo

    # Non-affirmation message while phase=="scheduling" - SC2-ENTRY's own
    # trigger condition (chat.py:1057-1061).
    await convo.send(f"stai {MARKER}")

    leaked = [
        r for r in caplog.records
        if r.levelno >= logging.INFO and MARKER in r.getMessage()
    ]
    assert not leaked, (
        f"raw customer message marker leaked into a log record at "
        f"{[logging.getLevelName(r.levelno) for r in leaked]}: "
        f"{[r.getMessage() for r in leaked]}"
    )

    # T7.1 (D48): restricted to "flowzy."-prefixed loggers - the sites this
    # test is actually about - so an unrelated library's own DEBUG output
    # (e.g. aiosqlite echoing bound parameters) can't satisfy this by
    # accident the way it did before this fix.
    debug_hits = [
        r for r in caplog.records
        if r.levelno == logging.DEBUG
        and r.name.startswith("flowzy.")
        and MARKER in r.getMessage()
    ]
    assert debug_hits, (
        "marker never appeared at DEBUG on a flowzy.* logger either - the "
        "code path under test may not have executed at all, which would "
        "make the INFO-absence assertion above vacuous"
    )
