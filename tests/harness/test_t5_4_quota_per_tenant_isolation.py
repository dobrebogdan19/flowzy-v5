"""
FlowzyAI v5.0 - T5 S4 (D45)

Quota is scoped per client_id - one tenant sending messages, or being
pushed over its own limit, must not affect another tenant's counter or
its own ability to keep chatting.
"""
import pytest
from sqlalchemy import select

from app.models import Usage
from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_two_tenants_have_independent_counters(
    client, db_session, sample_client, sample_starter_client, calendar_fake, openai_fake
):
    # convo_a's turn 1 ("salut", empty chat_history) reaches GPT; turns 2-3
    # are the SAME message with non-empty history, so is_greeting_message()
    # routes them to the Python-only REPEATED_GREETING reply (D5's
    # short-circuit design, unaffected by T5) - no GPT call. convo_b's
    # turn 1 is a separate fresh conversation, so it reaches GPT too.
    openai_fake.script(["Bună! Cu ce vă pot ajuta?", "Bună! Cu ce vă pot ajuta?"])

    convo_a = Conversation(client, sample_client.client_id)
    for _ in range(3):
        await convo_a.send("salut")

    convo_b = Conversation(client, sample_starter_client.client_id)
    await convo_b.send("salut")

    result_a = await db_session.execute(
        select(Usage).where(Usage.client_id == sample_client.client_id)
    )
    usage_a = result_a.scalar_one()
    result_b = await db_session.execute(
        select(Usage).where(Usage.client_id == sample_starter_client.client_id)
    )
    usage_b = result_b.scalar_one()

    assert usage_a.messages_count == 3
    assert usage_b.messages_count == 1


@pytest.mark.api
async def test_tenant_a_exhausting_its_limit_does_not_block_tenant_b(
    client, db_session, sample_client, sample_starter_client, calendar_fake, openai_fake
):
    # Only convo_b's opener reaches GPT - convo_a is blocked by quota first.
    openai_fake.script(["Bună! Cu ce vă pot ajuta?"])
    usage_a = Usage(
        client_id=sample_client.client_id,
        period=Usage.current_period(),
        messages_count=sample_client.message_limit,
    )
    db_session.add(usage_a)
    await db_session.commit()

    convo_a = Conversation(client, sample_client.client_id)
    blocked = await convo_a.send("salut")
    assert blocked.data["success"] is False, convo_a

    convo_b = Conversation(client, sample_starter_client.client_id)
    allowed = await convo_b.send("salut")
    assert allowed.data["success"] is True, convo_b
