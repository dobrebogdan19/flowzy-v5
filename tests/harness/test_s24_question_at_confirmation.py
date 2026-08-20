"""
FlowzyAI v5.0 - T3d.5 S24 (docs/SCENARII-COMPORTAMENT.md, Grupa 5)

Fixed this session (D38): SC2's question-answering branch used to require
a date signal (T0.6f Defect 1's own narrow scope) - a plain non-date
question like "cât durează?" fell through to the unchanged confirmation
re-render, never answered (D25's own "Revisit if", Session 16). The
branch's gate was widened to any question that isn't a time answer,
date-bearing or not - same three-way D20 boundary it already used
(medical deflection, services/schedule Python lookup, "other" escalates
to GPT once), same re-render via build_final_confirmation_message().
"""
from datetime import date

import pytest

from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_s24_plain_question_at_confirmation_gets_answered(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    freeze_today(date(2026, 8, 24))

    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()
    days = [{
        "date": "2026-08-25", "day_name": "marți", "day": 25,
        "month": "august", "slots": ["10:00", "10:30", "11:00"],
    }]
    calendar_fake.set_slots_available(days=days)
    openai_fake.script(["Detartrajul durează aproximativ 30 de minute."])

    convo = Conversation(client, sample_client.client_id)
    await convo.run([
        "vreau o programare", "Tuns bărbați", "Ion Popescu",
        "ion@test.ro", "marți", "10:00",
    ])
    state = await convo.booking_state(db_session)
    assert state["phase"] == "scheduling", convo

    turn = await convo.send("cât durează?")

    # Table: gets an answer, then the confirmation is re-shown in full,
    # with the email line - and no appointment is accidentally created.
    assert "30 de minute" in turn.message, convo
    assert "10:00" in turn.message, convo
    assert "ion@test.ro" in turn.message, convo
    assert openai_fake.call_count == 1, convo

    state = await convo.booking_state(db_session)
    assert state["phase"] == "scheduling", convo
    assert turn.data.get("appointment_created") is not True, convo

    # Confirming afterward still books normally - the widened branch only
    # answers and re-renders, it never touches the selection.
    final = await convo.send("da")
    assert final.data["appointment_created"] is True, convo
