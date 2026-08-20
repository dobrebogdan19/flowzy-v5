"""
FlowzyAI v5.0 - T3d.5 S21 (docs/SCENARII-COMPORTAMENT.md, Grupa 5)

Fixed this session (D38): _SCHEDULE_QUESTION_RE's \bprogram\b did not
match "programul" (the Romanian definite-article form) - the word
boundary right after "program" never occurs inside the longer, articled
word. Widened to \bprogram(?:ul|e|ele)?\b (and the same shape for
"orar"), still excluding the booking-verb family ("programare",
"programez", "programați") that shares the same root.
"""
import pytest

from app.messages import get_message
from app.services.ai_service import _build_schedule_summary
from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_s21_schedule_question_zero_gpt_calls(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.service_durations = {"Tuns bărbați": 30}
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await convo.run(["vreau o programare", "Tuns bărbați", "Ion Popescu"])
    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "email", convo

    turn = await convo.send("care e programul?")

    assert openai_fake.call_count == 0, convo
    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "email", convo

    # The schedule answer comes from client.schedule via the same helper
    # ASK_DAY_WITH_SCHEDULE already uses - not invented, not from GPT.
    expected_summary = _build_schedule_summary(sample_client.schedule, is_english=False)
    expected_answer = get_message("SCHEDULE_INFO", "ro").format(schedule_summary=expected_summary)
    assert expected_answer in turn.message, convo
