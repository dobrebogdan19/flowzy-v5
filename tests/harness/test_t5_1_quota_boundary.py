"""
FlowzyAI v5.0 - T5 S1 (docs/BACKEND-DECISIONS.md D45)

The message-quota boundary itself: the last message the plan's limit
allows succeeds normally; the next one gets Dobre's approved polite
unavailability message with the business phone number, not an error and
not a silent pass-through. Proven at both plan limits named on the public
pricing page (Starter 2000, Professional 5000) - each test presets
Usage.messages_count to one below the limit (rather than sending 2000/5000
real requests) and sends exactly two more turns.
"""
import pytest

from app.messages import get_message
from app.models import Usage
from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_starter_2000th_message_succeeds_2001st_blocked(
    client, db_session, sample_starter_client, openai_fake
):
    # A fresh conversation's opening "salut" reaches GPT (chat_history is
    # empty, so it isn't read as a REPEATED greeting) - one scripted reply
    # covers turn 1; turn 2 is blocked before GPT is ever reached.
    openai_fake.script(["Bună! Cu ce vă pot ajuta?"])

    usage = Usage(
        client_id=sample_starter_client.client_id,
        period=Usage.current_period(),
        messages_count=1999,
    )
    db_session.add(usage)
    await db_session.commit()

    convo = Conversation(client, sample_starter_client.client_id)

    t_2000 = await convo.send("salut")
    assert t_2000.data["success"] is True, convo

    # Same message again - is_greeting_message() + non-empty chat_history
    # routes this to the Python-only REPEATED_GREETING reply, but it never
    # gets that far: the quota gate blocks it first.
    t_2001 = await convo.send("salut")
    assert t_2001.data["success"] is False, convo
    phone = (sample_starter_client.contact or {}).get("phone", "")
    assert t_2001.message == get_message("MESSAGE_LIMIT_EXCEEDED", "ro").format(phone=phone), convo


@pytest.mark.api
async def test_professional_5000th_message_succeeds_5001st_blocked(
    client, db_session, sample_client, calendar_fake, openai_fake
):
    openai_fake.script(["Bună! Cu ce vă pot ajuta?"])

    usage = Usage(
        client_id=sample_client.client_id,
        period=Usage.current_period(),
        messages_count=4999,
    )
    db_session.add(usage)
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)

    t_5000 = await convo.send("salut")
    assert t_5000.data["success"] is True, convo

    t_5001 = await convo.send("salut")
    assert t_5001.data["success"] is False, convo
    phone = (sample_client.contact or {}).get("phone", "")
    assert t_5001.message == get_message("MESSAGE_LIMIT_EXCEEDED", "ro").format(phone=phone), convo


@pytest.mark.api
async def test_blocked_message_in_english_client(
    client, db_session, demo_professional_en_client, calendar_fake
):
    """Same boundary, English-configured client (D45's wording table has
    both languages) - the reply must come back in English, not Romanian."""
    usage = Usage(
        client_id=demo_professional_en_client.client_id,
        period=Usage.current_period(),
        messages_count=demo_professional_en_client.message_limit,
    )
    db_session.add(usage)
    await db_session.commit()

    convo = Conversation(client, demo_professional_en_client.client_id)
    t = await convo.send("hi")
    assert t.data["success"] is False, convo
    phone = (demo_professional_en_client.contact or {}).get("phone", "")
    assert t.message == get_message("MESSAGE_LIMIT_EXCEEDED", "en").format(phone=phone), convo
