"""
FlowzyAI v5.0 - FIX-MANUAL-1 Defect 2 (MOST SERIOUS)

Manual-testing transcript: "alta coroana ai?" (idle phase, no booking
started) got "Avem și coroane din zirconiu." - a service that does not
exist in demo_professional_ro's real 11-service table. T0.9 (Session 22)
found the root cause: _build_booking_instruction()'s idle-phase branch
returned a single line with no anti-invention wording at all, unlike the
collecting/scheduling branch and the answering_question=True escalation,
both of which already had it. Fixed by adding the same constraint (D52) to
the idle branch and to the Starter (no-calendar) prompt block, which never
called _build_booking_instruction() at all.

These tests cannot prove GPT itself refuses to invent (the harness fakes
GPT) - what they prove is that the SYSTEM PROMPT sent to GPT on every path
that can answer now carries the anti-invention instruction, closing the gap
T0.9 found. Exactly one GPT call each, asserted directly against
openai_fake.calls[0] (the actual system message content), not inferred.
"""
import pytest

from tests.harness.conversation import Conversation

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


def _system_prompt(openai_fake, call_index=0) -> str:
    messages = openai_fake.calls[call_index]
    return next(m["content"] for m in messages if m["role"] == "system")


@pytest.mark.api
async def test_idle_phase_professional_system_prompt_forbids_invention(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    """Professional client, idle phase (no booking started yet) - the same
    situation "alta coroana ai?" hit in the transcript. Uses a differently-
    worded question ("faceti fatete dentare?" - veneers, not in this
    client's 11 services) rather than the transcript's own literal words,
    because "alta coroana ai?" contains "coroana" - a real substring of
    "coroana ceramica" - which find_service_in_message()'s own exact/prefix
    tier now (correctly) reads as implicit booking intent and captures
    directly, zero GPT, before this idle-phase prompt is ever built;
    verified directly, not assumed. GPT is scripted with a harmless reply
    (the fake can't refuse to invent on its own - what's asserted is that
    the prompt it received told it not to)."""
    sample_client.service_durations = dict(DEMO_PROFESSIONAL_RO_SERVICES)
    await db_session.commit()
    openai_fake.script(["Nu am informația asta. Vă pot spune ce servicii avem."])

    convo = Conversation(client, sample_client.client_id)
    turn = await convo.send("faceti fatete dentare?")

    assert openai_fake.call_count == 1, convo
    prompt = _system_prompt(openai_fake)
    assert "NU inventa" in prompt, prompt
    assert "servicii" in prompt, prompt
    # T0.9's own finding: the idle branch used to be exactly this one line,
    # with nothing else - confirm the anti-invention sentence is actually
    # attached to the booking-instruction section, not just present
    # somewhere unrelated in the prompt.
    assert "Dacă utilizatorul vrea o programare" in prompt, prompt


@pytest.mark.api
async def test_starter_plan_system_prompt_forbids_invention(
    client, db_session, sample_starter_client, calendar_fake, openai_fake, sent_emails
):
    """Starter plan clients have no booking state machine at all - every
    turn takes the no-calendar prompt block, which never called
    _build_booking_instruction() and so never had the constraint at all
    before this fix (T0.9 item (a): "Starter clients, always")."""
    sample_starter_client.service_durations = {"Tuns bărbați": 50}
    await db_session.commit()
    openai_fake.script(["Nu am informația asta. Vă pot spune ce servicii avem."])

    convo = Conversation(client, sample_starter_client.client_id)
    turn = await convo.send("aveti coroane de zirconiu?")

    assert openai_fake.call_count == 1, convo
    prompt = _system_prompt(openai_fake)
    assert "NU inventa" in prompt, prompt
    assert "servicii" in prompt, prompt


@pytest.mark.api
async def test_mid_booking_other_topic_escalation_still_forbids_invention(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    """The third path T0.9 traced (answering_question=True, mid-booking
    "other" topic escalation) already had the constraint before this
    session - this is a non-regression check, not a new fix."""
    sample_client.service_durations = dict(DEMO_PROFESSIONAL_RO_SERVICES)
    await db_session.commit()
    openai_fake.script(["Nu am informația asta despre acel serviciu."])

    convo = Conversation(client, sample_client.client_id)
    await convo.run(["vreau o programare", "detartraj", "Ion Popescu"])
    turn = await convo.send("dar aveti si coroane de aur?")

    assert openai_fake.call_count == 1, convo
    prompt = _system_prompt(openai_fake)
    assert "NU inventa" in prompt, prompt
