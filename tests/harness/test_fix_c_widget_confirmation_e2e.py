"""
FlowzyAI v5.0 - FIX-C: end-to-end proof that a client's own
`widget_config.confirmation_message` renders formal and with the
customer's name capitalized, over the real HTTP booking flow.

Companion to tests/test_fix_c_confirmation_formal_and_name_capitalization.py
(unit-level: capitalize_name(), build_final_confirmation_message(), and the
static sweep of every clients/*/config.json). This file proves the same fix
end to end: a client configured with demo_professional_ro's own (now formal)
confirmation_message text, a customer who types their name in lowercase, and
both the chat reply and the confirmation email showing it capitalized.
"""
from datetime import date

import pytest

from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_widget_confirmation_message_end_to_end_formal_and_capitalized(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today,
):
    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"detartraj": 30}
    sample_client.widget_config = {
        **(sample_client.widget_config or {}),
        "confirmation_message": (
            "✅ Gata, {name}! Vă așteptăm pentru {service} pe {date} la ora "
            "{time}. Veți primi un email cu detaliile."
        ),
    }
    await db_session.commit()
    calendar_fake.set_slots_available(days=[{
        "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
        "slots": ["10:00", "10:30", "11:00"],
    }])

    convo = Conversation(client, sample_client.client_id)
    await convo.run(["vreau o programare", "detartraj", "valentin popescu", "v@test.ro", "marți"])
    confirm = await convo.send("10:00")
    # FINAL_CONFIRMATION (ai_service.build_final_confirmation_message) —
    # capitalized even though the customer typed it lowercase.
    assert "Valentin Popescu" in confirm.message, convo

    final = await convo.send("da")
    assert final.data["appointment_created"] is True, convo
    # The client's own confirmation_message template, capitalized + formal.
    assert "Gata, Valentin Popescu!" in final.message, convo
    assert "Vă așteptăm" in final.message, convo
    assert "Veți primi" in final.message, convo
    assert "te așteptăm" not in final.message.lower(), convo
    assert "vei primi" not in final.message.lower(), convo

    # The confirmation email body also capitalizes the name.
    assert len(sent_emails) == 1, convo
    assert "Valentin Popescu" in sent_emails[0]["body"], sent_emails[0]["body"]
