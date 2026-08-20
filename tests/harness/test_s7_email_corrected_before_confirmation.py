"""
FlowzyAI v5.0 - T3a S7 (docs/SCENARII-COMPORTAMENT.md, Grupa 2)

Customer gives an email, then immediately corrects it before ever reaching
FINAL_CONFIRMATION. The table requires EMAIL_CHANGED_MID_FLOW acknowledged
explicitly, not a silent overwrite.

Fixed by T3a.5 (D33) - Session 28 found this scenario failed against
current code (collecting-phase email correction was completely silent,
`EMAIL_CHANGED_MID_FLOW` was wired only for the scheduling phase), filed as
a Finding, and this test was deleted until the defect was fixed.
"""
import pytest

from app.messages import get_message
from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_s7_email_corrected_before_confirmation_is_acknowledged(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = {"Tuns bărbați": 30}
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
        "ion@exempu.ro",
    ])
    state = await convo.booking_state(db_session)
    assert state["email"] == "ion@exempu.ro", convo

    # ── Corrects the email immediately, before FINAL_CONFIRMATION ──
    t = await convo.send("scuze, ion@exemplu.ro")

    expected_ack = get_message("EMAIL_CHANGED_MID_FLOW", "ro").format(email="ion@exemplu.ro")
    assert t.message.startswith(expected_ack), convo
    # Acknowledges, then continues - does not replace what the turn was
    # already going to say, does not add a whole extra turn.
    assert len(t.message) > len(expected_ack), convo

    state = await convo.booking_state(db_session)
    assert state["email"] == "ion@exemplu.ro", convo

    assert openai_fake.call_count == 0, convo
