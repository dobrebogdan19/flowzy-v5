"""
FlowzyAI v5.0 - T3c S19 (docs/SCENARII-COMPORTAMENT.md, Grupa 4)

Client sends an empty or whitespace-only message mid-booking. Table: the
bot re-asks the current field, without complaining and without changing
state.

Only the whitespace-only case is exercised through the booking flow here.
A literal empty string never reaches app.routers.chat at all -
ChatRequest.message has Field(..., min_length=1), so POST /api/chat with
message="" is rejected by FastAPI/Pydantic at the request-validation layer
with a 422, before any booking logic runs. That is a real disagreement
with the table (a 422 is not "re-asks the field, without complaining" - it
is an HTTP-level complaint, and no chat reply is produced at all), so per
this task's own instruction it was written, confirmed to fail (see
BACKEND-STATE.md's Session log for this task), and deleted rather than
left in this file to pin a 422 as if it were the intended behaviour.
"""
import pytest

from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_s19_whitespace_only_reasks_field_without_changing_state(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await convo.run(["vreau o programare", "Tuns bărbați"])
    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "name", convo

    await convo.send("   ")

    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "name", convo
    assert state["service"] == "Tuns bărbați", convo
    assert not state["name"], convo
    assert state["email"] is None, convo

    # Same check repeated one field later (email), so the property isn't
    # pinned to just the "name" field by accident.
    await convo.send("Ion Popescu")
    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "email", convo

    await convo.send("   ")

    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "email", convo
    assert state["name"] == "Ion Popescu", convo
    assert not state["email"], convo

    assert openai_fake.call_count == 0, convo
