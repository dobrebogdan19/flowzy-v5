"""
FlowzyAI v5.0 - T3a S10 multi-candidate case (docs/SCENARII-COMPORTAMENT.md)

Dobre's decision: when the bot recommends TWO OR MORE services and the
customer says "da", the bot asks which one - it does not pick. Routed
through the existing AMBIGUOUS_SERVICE wording, not new text. Zero GPT
calls, same as the single-candidate case.

Not in the table itself (S10's own table entry is single-candidate only) -
added per T3a.5's explicit instruction to cover the branch Dobre's
decision describes.
"""
import pytest

from app.messages import get_message
from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_s10_multi_candidate_recommendation_asks_which_one(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = {"Detartraj": 30, "Albire": 90}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[{
        "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
        "slots": ["10:00", "10:30", "11:00"],
    }])
    openai_fake.script(["Vă recomand fie detartraj, fie albire, în funcție de ce vă doriți."])

    convo = Conversation(client, sample_client.client_id)
    await convo.send("vreau ceva pentru curatare")
    assert openai_fake.call_count == 1, convo

    # ── Customer says "da" to a recommendation that named two services ──
    t = await convo.send("da")

    assert t.message == get_message("AMBIGUOUS_SERVICE", "ro").format(a="Detartraj", b="Albire"), convo

    state = await convo.booking_state(db_session)
    assert state["service"] is None, convo
    assert state["phase"] == "collecting", convo
    assert state["pending_disambiguation"] == ["Detartraj", "Albire"], convo

    # Zero GPT calls for the "da" turn itself.
    assert openai_fake.call_count == 1, convo

    # ── Follow-up: customer names one - resolved by the existing
    #    collecting-phase pending_disambiguation mechanism (T0.6e), reused
    #    unchanged, no new code needed for this turn. ──
    t2 = await convo.send("albire")
    assert t2.message == get_message("ASK_NAME", "ro").format(service="Albire"), convo
    state2 = await convo.booking_state(db_session)
    assert state2["service"] == "Albire", convo
    assert state2["awaiting_field"] == "name", convo
    assert openai_fake.call_count == 1, convo
