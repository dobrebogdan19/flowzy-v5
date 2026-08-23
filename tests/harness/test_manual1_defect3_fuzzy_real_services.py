"""
FlowzyAI v5.0 - FIX-MANUAL-1 Defect 3

Manual-testing transcript against demo_professional_ro (11 real dental
services): "coroane" (plural) missed the fuzzy guess while "coroana"
(singular, an exact prefix match) worked. find_fuzzy_service_guess()
(T3c.5, D36) compared the whole message against the whole service name -
"coroane" vs "coroana ceramica" is far apart as whole strings, but
"coroane" vs the WORD "coroana" is one edit. Fixed by comparing per word
(see D52). Regression-tested against the real 11-service table quoted in
the defect report, not a toy fixture - this is deliberately the exact
service_durations dict from clients/demo_professional_ro/config.json.
"""
import pytest

from app.messages import get_message
from tests.harness.conversation import Conversation

# Exact copy of clients/demo_professional_ro/config.json's service_durations,
# per the defect report's own claim ("exactly 11 services, none is a
# zirconium crown").
DEMO_PROFESSIONAL_RO_SERVICES = {
    "consultatie": 30,
    "consultatie de urgenta": 30,
    "detartraj": 45,
    "detartraj ultrasonic": 60,
    "albire profesionala": 90,
    "plomba simpla": 45,
    "plomba medie": 60,
    "extractie simpla": 30,
    "tratament de canal": 90,
    "coroana ceramica": 60,
    "implant dentar": 120,
}


@pytest.mark.api
async def test_plural_coroane_guesses_coroana_ceramica(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = dict(DEMO_PROFESSIONAL_RO_SERVICES)
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await convo.send("vreau o programare")
    turn = await convo.send("coroane")

    assert turn.message == get_message("SERVICE_GUESS_CONFIRM", "ro").format(
        service="coroana ceramica"
    ), convo
    state = await convo.booking_state(db_session)
    assert state["service"] is None, convo
    assert state["pending_disambiguation"] == ["coroana ceramica"], convo

    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_detartraz_typo_guesses_detartraj_not_ambiguous_with_ultrasonic(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    """The specific regression risk per-word matching introduces: both
    "detartraj" and "detartraj ultrasonic" share the word "detartraj", so a
    naive per-word implementation ties them and asks which one — D52's
    coverage rule (full-word-count coverage required when the message has
    as many words as the service name) is what keeps this a single guess.
    "detartraz" (not "detartraje" from the transcript's own wording, which
    turns out to already be caught by the exact/prefix tier one step
    earlier in the pipeline and never reaches the fuzzy tier at all -
    verified directly, not assumed) is a one-substitution typo that skips
    straight to the fuzzy path."""
    sample_client.service_durations = dict(DEMO_PROFESSIONAL_RO_SERVICES)
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await convo.send("vreau o programare")
    turn = await convo.send("detartraz")

    assert turn.message == get_message("SERVICE_GUESS_CONFIRM", "ro").format(
        service="detartraj"
    ), convo
    state = await convo.booking_state(db_session)
    assert state["pending_disambiguation"] == ["detartraj"], convo

    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_detartraje_from_transcript_is_captured_directly_by_prefix_tier(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    """Documents what "detartraje" (the literal word used elsewhere in this
    defect's write-up) actually does: find_service_in_message()'s
    exact/prefix tier already matches it to "detartraj" one step before the
    fuzzy tier would ever run, so it's captured directly - no confirmation
    prompt, no ambiguity with "detartraj ultrasonic". Correct behavior,
    verified rather than assumed after the fuzzy-focused test above needed
    a genuine typo instead."""
    sample_client.service_durations = dict(DEMO_PROFESSIONAL_RO_SERVICES)
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await convo.send("vreau o programare")
    turn = await convo.send("detartraje")

    assert "Ați vrut" not in turn.message, convo
    state = await convo.booking_state(db_session)
    assert state["service"] == "detartraj", convo

    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_genuinely_unrelated_word_shows_the_list_not_a_guess(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = dict(DEMO_PROFESSIONAL_RO_SERVICES)
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await convo.send("vreau o programare")
    turn = await convo.send("xilofon bicicleta")

    assert "Ați vrut" not in turn.message, convo
    state = await convo.booking_state(db_session)
    assert state["service"] is None, convo
    assert state.get("pending_disambiguation") in (None, []), convo

    assert openai_fake.call_count == 0, convo
