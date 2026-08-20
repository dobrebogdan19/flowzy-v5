"""
FlowzyAI v5.0 - T3a S10 (docs/SCENARII-COMPORTAMENT.md, Grupa 1)

Customer describes what they need vaguely, the bot recommends a service
through GPT, and the customer says "da". Python must resolve that
affirmation against the recommendation and move on to the next field -
zero further GPT calls, since the unwanted second GPT call was half the
original defect.

Fixed by T3a.5 (D33) - Sessions 28/29 found this scenario fails against
current code (`extract_all_fields()` has no mechanism to resolve an
affirmation against a service the bot itself recommended the turn before),
filed as a Finding, and this test was deleted until the defect was fixed.
Reuses `pending_disambiguation` (T0.6e) - recorded from the bot's own GPT
reply, resolved in the idle-phase turn handling.
"""
import pytest

from app.messages import get_message
from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_s10_yes_to_recommended_service_is_captured(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = {"Detartraj": 30}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[{
        "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
        "slots": ["10:00", "10:30", "11:00"],
    }])
    # Only one scripted reply - the recommendation. A second GPT call for
    # the "da" turn would raise OpenAIScriptExhausted.
    openai_fake.script(["Pentru curățare vă recomand detartraj. Doriți o programare?"])

    convo = Conversation(client, sample_client.client_id)
    await convo.send("vreau ceva pentru curatare")
    assert openai_fake.call_count == 1, convo

    # ── Customer accepts the bot's own recommendation ──
    t = await convo.send("da")

    assert t.message == get_message("SERVICE_RECOMMENDED_ACCEPTED", "ro").format(service="Detartraj"), convo

    state = await convo.booking_state(db_session)
    assert state["service"] == "Detartraj", convo
    assert state["phase"] == "collecting", convo
    assert state["awaiting_field"] == "name", convo

    # The "da" turn itself makes zero GPT calls - it did not increase past
    # the one call the recommendation itself legitimately made.
    assert openai_fake.call_count == 1, convo
