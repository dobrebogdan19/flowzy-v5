"""
FlowzyAI v5.0 - FIX-C (Session 55): ASK_SERVICE must list every service,
not just the first six.

`generate_booking_message()`'s ASK_SERVICE branch (app/services/ai_service.py)
used to truncate to `service_list[:6]`. `demo_professional_ro` has eleven
services; the other five — including `tratament de canal` — were never
shown. A real manual conversation had a customer ask for `tratament de
canal` five times in a row and never get it, because it was never in the
list the bot itself offered. Fixed by dropping the `[:6]` slice (the only
truncating site — chat.py's two SERVICES_LIST call sites, for the "what
services do you offer" question, already rendered the full list untruncated;
checked directly, not assumed).
"""
import pytest

from app.messages import get_message
from tests.harness.conversation import Conversation

# Exact copy of clients/demo_professional_ro/config.json's service_durations
# (same fixture data test_d53_fix_a_output_guard.py and other D53/D-Manual
# harness tests use).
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
async def test_eleven_services_all_shown_including_the_seventh_onward(
    client, db_session, sample_client, openai_fake,
):
    sample_client.service_durations = dict(DEMO_PROFESSIONAL_RO_SERVICES)
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    t = await convo.send("vreau o programare")
    expected = get_message("ASK_SERVICE", "ro").format(
        services=", ".join(DEMO_PROFESSIONAL_RO_SERVICES.keys())
    )
    assert t.message == expected, convo
    # The specific service the real transcript's customer could never reach.
    assert "tratament de canal" in t.message, convo
    # Sanity: this is actually testing the >6 case, not silently passing
    # because the list happened to be short.
    assert len(DEMO_PROFESSIONAL_RO_SERVICES) > 6
    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_three_services_still_renders_cleanly(
    client, db_session, sample_client, openai_fake,
):
    sample_client.service_durations = {"Tuns bărbați": 30, "Tuns femei": 45, "Vopsit": 90}
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    t = await convo.send("vreau o programare")
    expected = get_message("ASK_SERVICE", "ro").format(
        services="Tuns bărbați, Tuns femei, Vopsit"
    )
    assert t.message == expected, convo
    assert openai_fake.call_count == 0, convo
