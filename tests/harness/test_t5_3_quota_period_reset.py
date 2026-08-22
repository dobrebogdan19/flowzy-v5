"""
FlowzyAI v5.0 - T5 S3 (D45)

Dobre's decision 3: the period is the calendar month, not a rolling 30
days or a per-client billing anniversary - Usage.current_period() already
returned "%Y-%m", so this proves the existing behaviour rather than
changing it. Uses freeze_today (D38, extended this task to also freeze
Usage.current_period()'s clock - see tests/harness/conftest.py) so the
rollover is driven by a clock the test controls, not the real date
(Session 35's established pattern).
"""
import pytest
from sqlalchemy import select
from datetime import date

from app.models import Usage
from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_counter_resets_across_a_calendar_month_boundary(
    client, db_session, sample_starter_client, freeze_today, openai_fake
):
    # Each Conversation below is a fresh session - both openers reach GPT
    # (empty chat_history each time).
    openai_fake.script(["Bună! Cu ce vă pot ajuta?", "Bună! Cu ce vă pot ajuta?"])

    freeze_today(date(2026, 8, 31))
    convo = Conversation(client, sample_starter_client.client_id)
    await convo.send("salut")

    result = await db_session.execute(
        select(Usage).where(
            Usage.client_id == sample_starter_client.client_id,
            Usage.period == "2026-08",
        )
    )
    august_usage = result.scalar_one()
    assert august_usage.messages_count == 1

    # Cross into September - a new calendar month, a new period row. The
    # August row must be untouched, not reset in place.
    freeze_today(date(2026, 9, 1))
    convo2 = Conversation(client, sample_starter_client.client_id)
    await convo2.send("salut din septembrie")

    result = await db_session.execute(
        select(Usage).where(
            Usage.client_id == sample_starter_client.client_id,
            Usage.period == "2026-09",
        )
    )
    september_usage = result.scalar_one()
    assert september_usage.messages_count == 1

    result = await db_session.execute(
        select(Usage).where(
            Usage.client_id == sample_starter_client.client_id,
            Usage.period == "2026-08",
        )
    )
    august_usage_again = result.scalar_one()
    assert august_usage_again.messages_count == 1, "the prior period's row must not be touched by rollover"


@pytest.mark.api
async def test_quota_check_respects_the_frozen_period_not_real_clock(
    client, db_session, sample_starter_client, freeze_today, openai_fake
):
    """A client at its limit in August must be allowed again once the
    (frozen) clock reads September - a new period, not a reset flag."""
    # Only convo2's opener reaches GPT - convo's is blocked by quota first.
    openai_fake.script(["Bună! Cu ce vă pot ajuta?"])
    freeze_today(date(2026, 8, 15))
    usage = Usage(
        client_id=sample_starter_client.client_id,
        period="2026-08",
        messages_count=sample_starter_client.message_limit,
    )
    db_session.add(usage)
    await db_session.commit()

    convo = Conversation(client, sample_starter_client.client_id)
    blocked = await convo.send("salut")
    assert blocked.data["success"] is False, convo

    freeze_today(date(2026, 9, 1))
    convo2 = Conversation(client, sample_starter_client.client_id)
    allowed = await convo2.send("salut")
    assert allowed.data["success"] is True, convo2
