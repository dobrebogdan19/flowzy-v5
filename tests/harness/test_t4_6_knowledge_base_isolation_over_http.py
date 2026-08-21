"""
FlowzyAI v5.0 - T4 item 6 (docs/BACKEND-ROADMAP.md T4)

`tests/test_isolation.py::TestKnowledgeBaseIsolation` proves
`build_system_prompt()` embeds only the given client's knowledge base by
calling it directly. This proves the same property at the network
boundary: two real `clients/` folders' `knowledge.txt` content, a genuine
GPT escalation (a price question - D20's "other" topic - triggered for
each tenant, one turn each), and an assertion against
`openai_fake.calls` (the actual list of messages sent to the fake, which
stands in for the real OpenAI request boundary - see D29) that neither
tenant's unique knowledge-base string ever appears in the other tenant's
recorded prompt.
"""
import pytest

from tests.harness.conversation import Conversation

# Unique strings, verified present in exactly one of the two real
# clients/ folders' knowledge.txt (grep-checked before writing this test).
MARKER_RO = "Dr. Andrei Popa"          # clients/demo_professional/knowledge.txt
MARKER_EN = "Medenta Finance"          # clients/demo_professional_en/knowledge.txt


def _all_prompt_text(messages: list[dict]) -> str:
    return " ".join(m.get("content", "") for m in messages)


@pytest.mark.api
@pytest.mark.isolation
async def test_recorded_prompts_never_cross_tenant_knowledge_base(
    client, db_session, two_tenant_clients, demo_professional_en_client,
    calendar_fake, openai_fake,
):
    professional, _starter = two_tenant_clients
    professional.service_durations = {"Consultație inițială": 30}
    await db_session.commit()

    openai_fake.script([
        "Albirea profesională costă 800 lei.",
        "Teeth whitening costs from £250 for the home kit.",
    ])

    convo_a = Conversation(client, professional.client_id)
    await convo_a.run(["vreau o programare", "Consultație inițială", "Ion Popescu"])
    await convo_a.send("cât costă albirea?")

    convo_b = Conversation(client, demo_professional_en_client.client_id)
    await convo_b.run(["I'd like an appointment", "dental cleaning", "John Smith"])
    await convo_b.send("how much is teeth whitening?")

    assert openai_fake.call_count == 2, (convo_a, convo_b)
    prompt_a = _all_prompt_text(openai_fake.calls[0])
    prompt_b = _all_prompt_text(openai_fake.calls[1])

    assert MARKER_RO in prompt_a, "tenant A's own knowledge must reach its own prompt"
    assert MARKER_EN not in prompt_a, "tenant B's knowledge must NOT reach tenant A's prompt"

    assert MARKER_EN in prompt_b, "tenant B's own knowledge must reach its own prompt"
    assert MARKER_RO not in prompt_b, "tenant A's knowledge must NOT reach tenant B's prompt"

    # Business names are likewise not swapped between prompts (bot_name is
    # skipped here - "Ana" vs "AI Assistant" carries no cross-contamination
    # risk worth asserting; business_name is the meaningful identifier).
    assert professional.business_name in prompt_a
    assert demo_professional_en_client.business_name not in prompt_a
    assert demo_professional_en_client.business_name in prompt_b
    assert professional.business_name not in prompt_b
