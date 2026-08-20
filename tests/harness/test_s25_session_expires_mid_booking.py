"""
FlowzyAI v5.0 - T3e S25 (docs/SCENARII-COMPORTAMENT.md, Grupa 6)

Session expires mid-booking (TTL: 1 hour of inactivity, ChatSession.expires_at,
app/models/session.py). A returning visitor past that gets a new session and
starts over - the bot must not pretend to remember.

Clock mechanism (reported before writing, per this task's own instruction):
Session 35's `freeze_today` fixture monkeypatches date.today() in
ai_service/appointment_service - both DATE (calendar-day) questions,
unrelated to this. Session expiry is a `datetime` question:
SessionService.get_or_create() (session_service.py:73) compares
`ChatSession.expires_at > datetime.utcnow()` against the row's own stored
timestamp, set once at creation to `datetime.now(utc) + 1h`
(ChatSession.default_expiry()). Neither utcnow() nor "today" needs
freezing - the row's `expires_at` column is aged directly, in the test,
via the harness's own db_session, straight after the setup turns and
before the follow-up message. No dependency, no clock mocking at all.

D13 note: conversation rows are retained 30 days, independent of the
1-hour session TTL. The old row is NOT expected to be deleted synchronously
when a new session is created (cleanup_expired() is a separate, periodic
background task, main.py's cleanup_expired_sessions() loop) - this test
asserts session USABILITY (a new session_id, no leaked state), not the old
row's existence, per this task's own explicit instruction. "niciun rând
orfan" (the table's own bullet) is read as "no leaked DUPLICATE rows from
the retry/expiry mechanism itself" - exactly two rows (old + new), not
three or more - not "the expired row must already be gone".
"""
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app.models.session import ChatSession
from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_s25_expired_session_starts_fresh_no_state_leak(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await convo.run(["vreau o programare", "Tuns bărbați", "Ion Popescu", "ion@test.ro"])
    old_session_id = convo.session_id
    old_state = await convo.booking_state(db_session)
    assert old_state["awaiting_field"] == "day", convo

    # Age the row directly - the clock under test, not the real one.
    result = await db_session.execute(
        select(ChatSession).where(ChatSession.session_id == old_session_id)
    )
    old_row = result.scalar_one()
    old_row.expires_at = datetime.utcnow() - timedelta(minutes=1)
    await db_session.commit()

    # "marți" - the exact word that would have answered the OLD session's
    # pending day question. A contextless idle-phase message with no
    # recognized intent has no direct Python field behind it - unlike
    # S20/S21's cases, this correctly escalates to GPT once (the table's
    # own S25 bullets don't require zero GPT, unlike S26's explicit one -
    # only the general Grupa 6 summary line does, which this test's own
    # investigation found does not hold for this literal example; see
    # D39).
    openai_fake.script(["Bună! Cu ce te pot ajuta?"])
    turn = await convo.send("marți")

    assert turn.session_id != old_session_id, convo
    assert turn.message == "Bună! Cu ce te pot ajuta?", convo
    assert openai_fake.call_count == 1, convo

    new_state = await convo.booking_state(db_session)
    assert new_state["phase"] == "idle", convo
    assert new_state["service"] is None, convo
    assert new_state["name"] is None, convo
    assert new_state["email"] is None, convo
    assert new_state["day"] is None, convo
    assert new_state["awaiting_field"] is None, convo

    # No leaked/duplicate rows - exactly the old (still present, per D13 -
    # deletion is a separate, periodic concern) and the one new row.
    result2 = await db_session.execute(
        select(ChatSession).where(ChatSession.client_id == sample_client.client_id)
    )
    all_rows = result2.scalars().all()
    assert len(all_rows) == 2, convo
    assert {r.session_id for r in all_rows} == {old_session_id, turn.session_id}, convo
