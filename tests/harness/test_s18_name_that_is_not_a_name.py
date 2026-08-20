"""
FlowzyAI v5.0 - T3c S18 (docs/SCENARII-COMPORTAMENT.md, Grupa 4)

Client sends "plm" (structurally invalid - under two characters, or no
vowel at all, per is_structurally_invalid_name()) four times in a row
while awaiting the name field. Table: reject, reject, explain, accept
(INVALID_NAME, INVALID_NAME, NAME_REQUIRED_EXPLANATION, then accepted on
the fourth attempt) - the same reject/reject/explain/accept sequence
T0.6f wired for the name-rejection loop's third attempt.

Separately: a real name that is merely short or unusual must not be
rejected on the same structural grounds - is_structurally_invalid_name()
is deliberately narrow (no word-count or capitalization requirement) for
exactly this reason.
"""
import pytest

from app.messages import get_message
from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_s18_invalid_name_four_times_reject_reject_explain_accept(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await convo.run(["vreau o programare", "Tuns bărbați"])
    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "name", convo

    t1 = await convo.send("plm")
    assert t1.message == get_message("INVALID_NAME", "ro"), convo
    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "name", convo
    assert state["name"] is None, convo

    t2 = await convo.send("plm")
    assert t2.message == get_message("INVALID_NAME", "ro"), convo
    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "name", convo
    assert state["name"] is None, convo

    t3 = await convo.send("plm")
    assert t3.message == get_message("NAME_REQUIRED_EXPLANATION", "ro"), convo
    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "name", convo
    assert state["name"] is None, convo

    await convo.send("plm")
    state = await convo.booking_state(db_session)
    assert state["name"] == "plm", convo
    assert state["awaiting_field"] == "email", convo

    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_s18_short_unusual_real_name_not_rejected(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await convo.run(["vreau o programare", "Tuns bărbați"])
    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "name", convo

    turn = await convo.send("Ada")

    state = await convo.booking_state(db_session)
    assert state["name"] == "Ada", convo
    assert state["awaiting_field"] == "email", convo
    assert turn.message != get_message("INVALID_NAME", "ro"), convo

    assert openai_fake.call_count == 0, convo
