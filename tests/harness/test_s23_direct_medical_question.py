"""
FlowzyAI v5.0 - T3d S23 (docs/SCENARII-COMPORTAMENT.md, Grupa 5)

Direct medical question. Table: MEDICAL_ADVICE_DEFLECTION (D23,
unchanged), zero GPT, both in idle phase and mid-booking - D23 wired the
guardrail ahead of both GPT call sites (the idle-phase general path and
the T0.10 classifier block's own escalation), and both paths need
proving, not just one.
"""
import pytest

from app.messages import get_message
from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_s23_medical_question_idle_phase(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = {"Detartraj": 30}
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    turn = await convo.send("mă doare măseaua de trei zile, e grav?")

    phone = (sample_client.contact or {}).get("phone", "")
    assert turn.message == get_message("MEDICAL_ADVICE_DEFLECTION", "ro").format(phone=phone), convo
    assert openai_fake.call_count == 0, convo

    state = await convo.booking_state(db_session)
    assert state["phase"] == "idle", convo


@pytest.mark.api
async def test_s23_medical_question_mid_booking(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = {"Detartraj": 30}
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await convo.run(["vreau o programare", "Detartraj", "Ion Popescu"])
    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "email", convo

    turn = await convo.send("mă doare măseaua de trei zile, e grav?")

    phone = (sample_client.contact or {}).get("phone", "")
    assert turn.message.startswith(
        get_message("MEDICAL_ADVICE_DEFLECTION", "ro").format(phone=phone)
    ), convo
    assert openai_fake.call_count == 0, convo

    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "email", convo
