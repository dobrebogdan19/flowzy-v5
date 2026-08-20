"""
FlowzyAI v5.0 - T2 S3 (docs/SCENARII-COMPORTAMENT.md, Grupa 1)

Client opens with the service name alone, no booking-intent phrase ("vreau
o programare" never said). The bot must still enter the booking flow off
the detected service and ask for the name - not answer as if this were an
off-topic message, not ask for confirmation that a booking is wanted.

Fixed by T2.5 (D32) - see docs/BACKEND-STATE.md's T2.5 log entry. Session
26 found this scenario failed against current code (the bot returned the
hardcoded, unapproved "Cum te cheamă?" instead of the approved wording,
because chat.py's Universal name re-ask short-circuit fired before the
same-turn idle->collecting transition's own correct handler got a chance),
filed as a Finding, and this test was deleted after confirming the failure
until the defect was fixed.
"""
import pytest

from app.messages import get_message
from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_s3_bare_service_name_enters_flow_and_asks_name(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[{
        "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
        "slots": ["10:00", "10:30", "11:00"],
    }])

    convo = Conversation(client, sample_client.client_id)

    t1 = await convo.send("Tuns bărbați")
    assert t1.message == get_message("ASK_NAME", "ro").format(service="Tuns bărbați"), convo

    state = await convo.booking_state(db_session)
    assert state["phase"] == "collecting", convo
    assert state["awaiting_field"] == "name", convo
    assert state["service"] == "Tuns bărbați", convo
    assert state["name"] is None, convo

    assert openai_fake.call_count == 0, convo
