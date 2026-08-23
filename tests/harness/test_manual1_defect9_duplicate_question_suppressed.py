"""
FlowzyAI v5.0 - FIX-MANUAL-1 Defect 9

Manual-testing transcript: "Cum vă numiți?" appeared twice in one reply -
once from GPT's own answer, once from Python's deterministic pending-field
append (D20's classifier QUESTION(other) escalation,
app/routers/chat.py). answering_question=True already tells GPT not to ask
for the field itself (T0.10, D20) - correctly passed at this call site
(verified directly, not assumed) - but GPT doesn't always follow that, and
Python used to append its own re-ask unconditionally regardless.

Fixed with gpt_reply_already_asks_field() (D52): a keyword-substring check
generalized from the existing SUFFIX mechanism (BUG 3 FIX / S14), reused
rather than reinvented, so this stays in the same deterministic style as
the rest of T0.10's classification.
"""
import pytest

from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_gpt_reply_already_asking_name_is_not_duplicated(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    # Scripted to reproduce the transcript's own shape: GPT answers an
    # off-topic question AND asks for the pending field (name) itself,
    # ignoring the system prompt's "don't ask for the next field" rule.
    openai_fake.script(["Avem și tratamente speciale la cerere. Cum vă numiți?"])

    convo = Conversation(client, sample_client.client_id)
    await convo.send("vreau o programare")
    turn = await convo.send("tuns")  # matches "Tuns bărbați" -> service captured
    state = await convo.booking_state(db_session)
    assert state["service"] == "Tuns bărbați", convo
    assert state["awaiting_field"] == "name", convo

    turn = await convo.send("cât costă un tuns de lux?")

    assert openai_fake.call_count == 1, convo
    # The name question must appear exactly once, not twice.
    assert turn.message.lower().count("cum vă numiți") == 1, convo
    assert turn.message == "Avem și tratamente speciale la cerere. Cum vă numiți?", convo


@pytest.mark.api
async def test_gpt_reply_not_asking_field_still_gets_python_reask(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    """Non-regression: when GPT answers WITHOUT asking for the pending
    field (the normal case, e.g. S20's own price-question scenario), the
    Python re-ask must still append exactly as before - the suppression is
    conditional, not a blanket removal of the append."""
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    openai_fake.script(["Avem și tratamente speciale la cerere."])

    convo = Conversation(client, sample_client.client_id)
    await convo.send("vreau o programare")
    await convo.send("tuns")
    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "name", convo

    turn = await convo.send("cât costă un tuns de lux?")

    assert openai_fake.call_count == 1, convo
    assert "cum vă numiți" in turn.message.lower(), turn.message
