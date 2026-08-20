"""
FlowzyAI v5.0 - T3c.5 S16 (docs/SCENARII-COMPORTAMENT.md, Grupa 4)

Fixed this session (D36): find_fuzzy_service_guess() (ai_service.py) tries
an edit-distance guess when the exact/prefix pass (find_service_candidates)
finds nothing at all. One service within threshold -> guess and ask for
confirmation (SERVICE_GUESS_CONFIRM, reusing pending_disambiguation, T0.6e/
D24/D33). Two or more tied at the same best distance -> ask which, via the
existing AMBIGUOUS_SERVICE wording. Neither -> the existing service list,
unchanged.
"""
import pytest

from app.messages import get_message
from tests.harness.conversation import Conversation

SERVICES = {"Consultatie de urgenta": 30, "Tuns bărbați": 30}


@pytest.mark.api
async def test_s16_one_letter_wrong_guesses_and_asks(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = dict(SERVICES)
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await convo.send("vreau o programare")
    # "cpnsultatie" - one substitution ('o'->'p') from "consultatie".
    turn = await convo.send("cpnsultatie de urgenta")

    assert turn.message == get_message("SERVICE_GUESS_CONFIRM", "ro").format(
        service="Consultatie de urgenta"
    ), convo
    state = await convo.booking_state(db_session)
    assert state["service"] is None, convo
    assert state["pending_disambiguation"] == ["Consultatie de urgenta"], convo

    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_s16_three_letters_wrong_no_guess_shows_list(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = dict(SERVICES)
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await convo.send("vreau o programare")
    # Three substitutions away from "consultatie de urgenta" - beyond the
    # table's own 2-character ceiling.
    turn = await convo.send("cxnsyltatze de urgenta")

    # No guess made - the reply must not be a SERVICE_GUESS_CONFIRM for any
    # service, and no service is captured; state is unchanged, existing
    # list/redirect fallback still applies.
    assert "Ați vrut" not in turn.message, convo
    state = await convo.booking_state(db_session)
    assert state["service"] is None, convo
    assert state.get("pending_disambiguation") in (None, []), convo

    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_s16_two_services_equally_close_asks_which(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = {
        "Consultatie generala": 30,
        "Consultatie generela": 30,
    }
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await convo.send("vreau o programare")
    # Distance 1 from both "generala" and "generela" - a genuine tie.
    turn = await convo.send("Consultatie generila")

    assert turn.message == get_message("AMBIGUOUS_SERVICE", "ro").format(
        a="Consultatie generala", b="Consultatie generela"
    ), convo
    state = await convo.booking_state(db_session)
    assert state["service"] is None, convo
    assert set(state["pending_disambiguation"]) == {
        "Consultatie generala", "Consultatie generela",
    }, convo

    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_s16_da_after_guess_captures_service(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = dict(SERVICES)
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await convo.send("vreau o programare")
    guess_turn = await convo.send("cpnsultatie de urgenta")
    assert guess_turn.message == get_message("SERVICE_GUESS_CONFIRM", "ro").format(
        service="Consultatie de urgenta"
    ), convo

    turn = await convo.send("da")

    state = await convo.booking_state(db_session)
    assert state["service"] == "Consultatie de urgenta", convo
    assert state["pending_disambiguation"] is None, convo
    assert state["awaiting_field"] == "name", convo

    assert openai_fake.call_count == 0, convo
