"""
FlowzyAI v5.0 - T3a S6 (docs/SCENARII-COMPORTAMENT.md, Grupa 2)

Customer gives their name, then changes their mind about the service ("de
fapt vreau vopsit"). The bot must acknowledge the new service and continue
from wherever it was - not restart the booking, not lose the name.
"""
import pytest

from app.messages import get_message
from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_s6_service_changed_mid_flow_keeps_name_and_continues(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = {"Tuns bărbați": 30, "Vopsit": 90}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[{
        "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
        "slots": ["10:00", "10:30", "11:00"],
    }])

    convo = Conversation(client, sample_client.client_id)
    await convo.run([
        "vreau o programare",
        "Tuns bărbați",
        "Ion Popescu",
    ])
    state = await convo.booking_state(db_session)
    assert state["service"] == "Tuns bărbați", convo
    assert state["name"] == "Ion Popescu", convo
    assert state["awaiting_field"] == "email", convo

    # ── Changes their mind about the service ──
    t = await convo.send("de fapt vreau vopsit")

    assert t.message == get_message("SERVICE_CHANGE_ACK_EMAIL", "ro").format(service="Vopsit"), convo

    state = await convo.booking_state(db_session)
    assert state["service"] == "Vopsit", convo
    assert state["name"] == "Ion Popescu", convo
    # awaiting_field continues from where it was (email was next before the
    # change too) - not reset back to service/name.
    assert state["awaiting_field"] == "email", convo

    assert openai_fake.call_count == 0, convo
