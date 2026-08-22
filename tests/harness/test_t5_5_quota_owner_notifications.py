"""
FlowzyAI v5.0 - T5 S5 (D45)

Dobre's decision 2: the business owner is told by email, once at 80% and
once at 100% of the plan's message limit, per period - not once per
message over the line. Asserted against the SMTP fake (D28, `sent_emails`)
which records every real send attempt, so a duplicate send is directly
observable as a second entry, not inferred.

The wording itself (app/messages.py OWNER_QUOTA_WARNING_80 /
OWNER_QUOTA_LIMIT_REACHED) is approved (D45) and pinned byte-for-byte in
tests/test_messages.py. These tests assert the MECHANISM instead
(recipient, thresholds, once-per-period, that every placeholder the copy
needs is actually populated) - deliberately not duplicating the exact
wording pin here, so a future approved wording change only needs to
update one file.
"""
import pytest
from sqlalchemy import select

from app.models import Usage
from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_80_and_100_percent_each_send_exactly_one_owner_email(
    client, db_session, sample_starter_client, sent_emails, openai_fake
):
    owner_email = sample_starter_client.contact["email"]
    limit = sample_starter_client.message_limit  # 2000
    threshold_80 = int(limit * 0.8)  # 1600

    # Turn 1's opening "salut" reaches GPT (empty chat_history); every
    # later turn reuses the SAME message, which is_greeting_message() +
    # non-empty history route to the Python-only REPEATED_GREETING reply
    # (starter plan: `not is_professional` is always true) - no further
    # GPT calls.
    openai_fake.script(["Bună! Cu ce vă pot ajuta?"])

    usage = Usage(
        client_id=sample_starter_client.client_id,
        period=Usage.current_period(),
        messages_count=threshold_80 - 1,
    )
    db_session.add(usage)
    await db_session.commit()

    convo = Conversation(client, sample_starter_client.client_id)

    # Crosses 80% exactly.
    await convo.send("salut")
    assert len(sent_emails) == 1, sent_emails
    warning = sent_emails[0]
    assert warning["to"] == owner_email
    assert sample_starter_client.business_name in warning["subject"]
    assert str(threshold_80) in warning["body"]
    assert str(limit) in warning["body"]

    # One more ordinary message, still under 100% - must NOT resend the
    # 80% warning.
    await convo.send("salut")
    assert len(sent_emails) == 1, sent_emails

    # Jump straight to one below the limit, then cross it.
    result = await db_session.execute(
        select(Usage).where(
            Usage.client_id == sample_starter_client.client_id,
            Usage.period == Usage.current_period(),
        )
    )
    usage_row = result.scalar_one()
    usage_row.messages_count = limit - 1
    await db_session.commit()

    await convo.send("salut")
    assert len(sent_emails) == 2, sent_emails
    reached = sent_emails[1]
    assert reached["to"] == owner_email
    assert str(limit) in reached["body"]
    assert reached is not warning


@pytest.mark.api
async def test_limit_reached_email_does_not_resend_for_every_over_limit_turn(
    client, db_session, sample_client, calendar_fake, sent_emails, freeze_today, openai_fake
):
    """A booking already in progress (D45's mid-booking completion rule)
    keeps sending turns past the limit - the owner alert must still fire
    only once, on the turn that crosses the threshold, not again for every
    subsequent over-limit turn in the same booking. A clean structured
    booking never reaches GPT (D5) - openai_fake is present only as a
    network-call tripwire, with no script entries needed."""
    from datetime import date

    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[{
        "date": "2026-08-25", "day_name": "marți", "day": 25,
        "month": "august", "slots": ["10:00"],
    }])

    convo = Conversation(client, sample_client.client_id)
    await convo.send("vreau o programare")
    await convo.send("Tuns bărbați")

    result = await db_session.execute(
        select(Usage).where(
            Usage.client_id == sample_client.client_id,
            Usage.period == Usage.current_period(),
        )
    )
    usage = result.scalar_one()
    usage.messages_count = sample_client.message_limit - 1
    await db_session.commit()

    # Turn 1: crosses the limit - one email.
    await convo.send("Ion Popescu")
    assert len(sent_emails) == 1, sent_emails

    # Turns 2-4: still mid-booking, still over the limit, must not resend.
    await convo.send("ion@test.ro")
    await convo.send("marți")
    await convo.send("10:00")
    assert len(sent_emails) == 1, sent_emails
