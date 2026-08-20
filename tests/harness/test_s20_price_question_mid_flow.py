"""
FlowzyAI v5.0 - T3d S20 (docs/SCENARII-COMPORTAMENT.md, Grupa 5)

Price question mid-booking. Table: answers from the knowledge base (GPT,
"other" topic per D20) + re-asks the current field, in the same message.
Exactly one GPT call - this is the topic that has no direct Python field
behind it, unlike S21's schedule question.

The service asked about ("detartraj") is deliberately NOT one of this
client's configured services (only "Tuns bărbați" is) - proves the
question itself doesn't set booking_state["service"] (T0.10's founding
defect: a service name appearing anywhere in a message used to get
silently captured regardless of whether the customer was choosing it or
merely asking about it). A message that both names a REAL configured
service AND asks a question is a different, already-covered case
(test_t10_classification.py's QUESTION_AND_ANSWER test) where committing
the service is the correct, intended behaviour - S20 tests the other side
of that line.
"""
import pytest

from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_s20_price_question_answers_and_reasks_field_one_gpt_call(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    openai_fake.script(["Detartrajul costă 150 RON."])

    convo = Conversation(client, sample_client.client_id)
    await convo.run(["vreau o programare", "Tuns bărbați", "Ion Popescu"])
    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "email", convo

    turn = await convo.send("cât costă detartrajul?")

    assert openai_fake.call_count == 1, convo
    assert "150 RON" in turn.message, convo

    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "email", convo
    # T0.10 founding-defect regression: the question does NOT set the
    # service, even though it names one (not this client's own, but the
    # point holds either way - asking about a service is not choosing it).
    assert state["service"] == "Tuns bărbați", convo
