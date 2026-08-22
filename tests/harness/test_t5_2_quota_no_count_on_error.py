"""
FlowzyAI v5.0 - T5 S2 (D45)

Dobre's decision 4 ("what counts"): a visitor message counts only once it
reaches the bot's own logic. A request that errors before that - unknown
client_id, or blocked earlier by rate-limiting/spam detection - must not
increment the counter. chat.py already structurally guarantees this (every
increment_messages() call site sits deep inside the booking/reply logic,
after the 404/rate-limit/spam/quota gates) - these tests are the proof, not
a behaviour change.
"""
import pytest
from sqlalchemy import select

from app.models import Usage
from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_unknown_client_id_creates_no_usage_row(client, db_session):
    resp = await client.post(
        "/api/chat/no_such_client_at_all", json={"message": "salut"}
    )
    assert resp.status_code == 404

    result = await db_session.execute(
        select(Usage).where(Usage.client_id == "no_such_client_at_all")
    )
    assert result.scalar_one_or_none() is None


@pytest.mark.api
async def test_spam_blocked_turn_does_not_increment(
    client, db_session, sample_starter_client, monkeypatch, openai_fake
):
    from app.services import usage_service as usage_service_module

    # Deterministic: default SPAM_DETECTION_THRESHOLD (5) would need 5
    # identical turns to prove the point; a lower threshold makes the test
    # fast without changing the mechanism being tested.
    monkeypatch.setattr(usage_service_module.settings, "SPAM_DETECTION_THRESHOLD", 2)
    # Turn 1's opening "salut" reaches GPT (empty chat_history); turn 2 is
    # blocked as spam before GPT is ever reached.
    openai_fake.script(["Bună! Cu ce vă pot ajuta?"])

    convo = Conversation(client, sample_starter_client.client_id)
    t1 = await convo.send("salut")
    assert t1.data["success"] is True, convo

    t2 = await convo.send("salut")
    assert t2.data["success"] is False, convo
    assert "spam" in t2.message.lower(), convo

    result = await db_session.execute(
        select(Usage).where(Usage.client_id == sample_starter_client.client_id)
    )
    usage = result.scalar_one()
    assert usage.messages_count == 1, (
        "only the first (non-spam) turn should have reached the bot's own "
        f"logic and counted; got {usage.messages_count}"
    )


@pytest.mark.api
async def test_rate_limited_turn_does_not_increment(
    client, db_session, sample_starter_client, monkeypatch
):
    from app.services.usage_service import UsageService

    async def _blocked(self, identifier, identifier_type="client", max_per_minute=None, max_per_hour=None):
        return (False, "Rate limit exceeded.")

    monkeypatch.setattr(UsageService, "check_rate_limit", _blocked)

    resp = await client.post(
        f"/api/chat/{sample_starter_client.client_id}", json={"message": "salut"}
    )
    assert resp.json()["success"] is False

    result = await db_session.execute(
        select(Usage).where(Usage.client_id == sample_starter_client.client_id)
    )
    assert result.scalar_one_or_none() is None
