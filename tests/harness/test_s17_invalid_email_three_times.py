"""
FlowzyAI v5.0 - T3c.5 S17 (docs/SCENARII-COMPORTAMENT.md, Grupa 4)

Fixed this session (D36): looks_like_email_typo() now also catches one
adjacent-character transposition (Damerau-Levenshtein distance 1), not
just substitution/insertion/deletion. "gmial.com" (a transposition of
"gmail.com") is caught; "gmail.cmm" (a substitution, already worked before
this session) must keep working.
"""
import pytest

from app.messages import get_message
from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_s17_invalid_email_three_times_then_valid_unfamiliar_domain(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await convo.run(["vreau o programare", "Tuns bărbați", "Ion Popescu"])
    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "email", convo

    t1 = await convo.send("ion")
    assert t1.message == get_message("INVALID_EMAIL", "ro"), convo
    state = await convo.booking_state(db_session)
    assert state["email"] is None, convo

    t2 = await convo.send("ion@")
    assert t2.message == get_message("INVALID_EMAIL", "ro"), convo
    state = await convo.booking_state(db_session)
    assert state["email"] is None, convo

    t3 = await convo.send("ion@gmial.com")
    assert t3.message == get_message("EMAIL_LOOKS_LIKE_TYPO", "ro"), convo
    state = await convo.booking_state(db_session)
    assert state["email"] is None, convo

    # A valid-but-unfamiliar domain IS saved - the typo check must not
    # reject real addresses.
    await convo.send("ion@dermaclinic.ro")
    state = await convo.booking_state(db_session)
    assert state["email"] == "ion@dermaclinic.ro", convo

    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_s17_substitution_typo_still_caught(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    """gmail.cmm (a substitution) already worked before this session's
    transposition fix - must keep working."""
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await convo.run(["vreau o programare", "Tuns bărbați", "Ion Popescu"])

    turn = await convo.send("ion@gmail.cmm")
    assert turn.message == get_message("EMAIL_LOOKS_LIKE_TYPO", "ro"), convo
    state = await convo.booking_state(db_session)
    assert state["email"] is None, convo

    assert openai_fake.call_count == 0, convo
