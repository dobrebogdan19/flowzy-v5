"""
FlowzyAI v5.0 - FIX-D (D56): GPT re-greeted and re-introduced itself at
messages 3, 5, 7 of the same real conversation, and used its "max 2 emoji"
allowance on every reply, not just the opening.

Root cause (see BACKEND-DECISIONS.md D56 for the full write-up):
build_system_prompt() handed GPT the literal greeting template text and a
generic, turn-position-agnostic "don't introduce yourself again" line on
EVERY turn - nothing derived from chat_history (available at every call
site, unused) made either instruction aware of whether this was message 1
or message 7. Fixed by threading a new `is_first_turn` parameter
(`not chat_history`) into all three `build_system_prompt()` call sites in
chat.py: on the first turn, behavior is unchanged (greeting template shown,
up to 2 emoji allowed); on any later turn, the greeting template is not
shown to GPT at all (nothing to copy) and an explicit, unconditional
"do not greet again" instruction replaces it, and emoji are disallowed
entirely rather than merely capped.

A third, separate defect shared the transcript but not the cause: GPT
re-offering to start a booking ("Vă pot ajuta cu o programare?") while one
was already in progress, answering a mid-booking price question. D20's own
answering_question=True prompt already forbade GPT from asking for the next
field itself, but never forbade re-offering to book - a different overreach
with its own explicit prohibition added, unrelated to turn position (it
applies from the very first mid-booking question, not just later ones).

These are prompt-content assertions, not conversational-flow ones - GPT's
actual reply is scripted by openai_fake, so this harness cannot prove GPT
follows the prompt (same limitation test_manual1_defect1_greetings.py's own
docstring documents). What CAN be proven directly: the exact system prompt
text sent to GPT for a given turn, captured via openai_fake.calls.
"""
import pytest

from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_turn_1_gpt_prompt_still_has_the_greeting_template(
    client, db_session, sample_client, openai_fake,
):
    openai_fake.script(["Cu plăcere!", "Ok!", "Bineînțeles!"])
    convo = Conversation(client, sample_client.client_id)
    await convo.send("salut")  # idle-phase greeting on turn 1 -> reaches GPT unaffected
    assert openai_fake.call_count == 1, convo
    system_prompt = openai_fake.calls[0][0]["content"]
    assert "Template salutare" in system_prompt, system_prompt
    assert "maxim 2 emoji" in system_prompt, system_prompt


@pytest.mark.api
async def test_turn_3_gpt_prompt_has_no_greeting_and_no_emoji_allowance(
    client, db_session, sample_client, openai_fake,
):
    openai_fake.script(["Cu plăcere!", "Da, desigur!", "Mă bucur să aud!"])
    convo = Conversation(client, sample_client.client_id)
    await convo.send("salut")  # turn 1: GPT call #1, is_first_turn=True
    await convo.send("sunteți foarte amabili")  # turn 2: GPT call #2, is_first_turn=False
    await convo.send("chiar apreciez ajutorul")  # turn 3: GPT call #3, is_first_turn=False
    assert openai_fake.call_count == 3, convo

    turn3_prompt = openai_fake.calls[2][0]["content"]
    assert "Template salutare" not in turn3_prompt, turn3_prompt
    assert "Salutări (bună, salut" not in turn3_prompt, turn3_prompt
    assert "Conversația este deja în desfășurare" in turn3_prompt, turn3_prompt
    assert "fără emoji" in turn3_prompt, turn3_prompt
    assert "maxim 2 emoji" not in turn3_prompt, turn3_prompt

    # Turn 2's prompt already shows the fix - not just turn 3.
    turn2_prompt = openai_fake.calls[1][0]["content"]
    assert "Template salutare" not in turn2_prompt, turn2_prompt
    assert "Conversația este deja în desfășurare" in turn2_prompt, turn2_prompt


@pytest.mark.api
async def test_gpt_prompt_mid_booking_question_forbids_re_offering_a_booking(
    client, db_session, sample_client, openai_fake,
):
    """The real transcript: a price question answered mid-booking, then GPT
    also re-offered to start a booking that was already in progress. Proves
    the instruction now explicitly forbids that re-offer, not just asking
    for the next field verbatim (D20's pre-existing prohibition)."""
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    openai_fake.script(["Costă 50 RON."])

    convo = Conversation(client, sample_client.client_id)
    await convo.send("vreau o programare")  # -> ASK_SERVICE, Python-only
    await convo.send("Tuns bărbați")  # -> ASK_NAME, Python-only, phase=collecting
    await convo.send("cât costă?")  # -> price question mid-booking, GPT escalation

    assert openai_fake.call_count == 1, convo
    system_prompt = openai_fake.calls[0][0]["content"]
    assert "NU oferi să faci o programare" in system_prompt, system_prompt
    assert "NU cere tu următorul câmp" in system_prompt, system_prompt  # D20's pre-existing rule, unchanged
