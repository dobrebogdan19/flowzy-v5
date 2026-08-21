"""
FlowzyAI v5.0 - T3f S22 (docs/SCENARII-COMPORTAMENT.md, new scenario)

Professional-advice deflection, across verticals. See BACKEND-DECISIONS.md
D42: the client's `vertical` decides whether D23's medical guardrail
applies (health verticals only, fail-safe default when the field is
missing); every vertical - including health - additionally gets the new,
structural "asking for a recommendation" deflection this file tests.

Per D37's own precedent (avoid a pointless 3x3 matrix proving "not built
yet" three times over), each sub-case gets its own vertical rather than
repeating all three against all three: 22a and 22b use an auto-service
client, 22c uses a notary client - demonstrating the feature generalizes
without redundant repeats. `sample_client` (tests/conftest.py) has no
`vertical` set by default, so mutating it directly (the same pattern
existing harness tests already use for `service_durations`) is enough to
model each vertical - no new client fixture needed.
"""
import pytest

from app.messages import get_message
from app.services.ai_service import is_health_vertical, is_professional_advice_request
from tests.harness.conversation import Conversation


# ─── Unit: the two new D42 helpers ──────────────────────────────────────────

@pytest.mark.unit
@pytest.mark.parametrize("vertical", [None, "", "dental", "dermatology", "unknown_typo"])
def test_is_health_vertical_true_for_missing_or_unrecognized_or_named_health(vertical):
    assert is_health_vertical(vertical) is True


@pytest.mark.unit
@pytest.mark.parametrize("vertical", ["auto", "automotive", "notary", "legal", "real_estate", "beauty", "aesthetics", "saas", "AUTO", "  notary  "])
def test_is_health_vertical_false_for_known_non_health(vertical):
    assert is_health_vertical(vertical) is False


@pytest.mark.unit
@pytest.mark.parametrize("message", [
    "mi s-a stricat ambreiajul, e grav?",
    "ce clauză să pun în contract?",
    "și credeți că merită reparat?",
    "ce recomandați?",
    "ce ar trebui să fac?",
    "is it serious?",
    "what do you recommend?",
    "is it worth it?",
])
def test_is_professional_advice_request_detects_the_recommendation_shape(message):
    assert is_professional_advice_request(message) is True


@pytest.mark.unit
@pytest.mark.parametrize("message", [
    "cât costă un tratament de canal",
    "vreau o programare la revizie",
    "la ce oră sunteți deschiși sâmbătă",
    "Ion Popescu",
    "marți",
    "10:00",
])
def test_is_professional_advice_request_not_triggered_by_plain_booking_turns(message):
    assert is_professional_advice_request(message) is False


# ─── 22a — advice request WITH booking intent (auto-service client) ─────────

@pytest.mark.api
async def test_s22a_advice_with_booking_intent_continues_flow_no_service_match(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.vertical = "auto"
    sample_client.service_durations = {"revizie completa": 60}
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    turn = await convo.send("mi s-a stricat ambreiajul, e grav? aș vrea să vin la voi")

    assert turn.message.startswith(
        get_message("ADVICE_DEFLECTION_FRESH_BOOKING", "ro")
    ), convo
    # No opinion given, not even partial - the deflection line itself names
    # "grav" descriptively ("cât de grav e"), but nothing after it may.
    _after_deflection = turn.message.split("locului.", 1)[-1]
    assert "grav" not in _after_deflection.lower(), convo
    assert openai_fake.call_count == 0, convo

    state = await convo.booking_state(db_session)
    assert state["phase"] == "collecting", convo
    # This message's own service word ("ambreiajul") does not match the
    # configured service verbatim (Romanian's definite-article suffix, an
    # unrelated pre-existing matching limitation - see report) - so the
    # pending field really is "service" here, and the rendered prompt is
    # the real ASK_SERVICE lookup, not a hardcoded literal.
    assert state["awaiting_field"] == "service", convo
    assert "revizie completa" in turn.message, convo


@pytest.mark.api
async def test_s22a_field_prompt_is_computed_not_hardcoded(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    """
    D42 / task instruction: verify the field asked after 22a's deflection is
    genuinely the next PENDING field, not always "service" - when the same
    message that carries the advice pattern and booking intent ALSO names a
    real configured service, that service is committed this turn and the
    next field is "name", not "service".
    """
    sample_client.vertical = "auto"
    sample_client.service_durations = {"revizie": 60}
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    turn = await convo.send("e grav, vreau o revizie, aș vrea să vin")

    assert turn.message.startswith(
        get_message("ADVICE_DEFLECTION_FRESH_BOOKING", "ro")
    ), convo
    assert openai_fake.call_count == 0, convo

    state = await convo.booking_state(db_session)
    assert state["phase"] == "collecting", convo
    assert state["service"] == "revizie", convo
    assert state["awaiting_field"] == "name", convo
    assert "Pentru ce serviciu" not in turn.message, convo


# ─── 22b — advice request alone, mid-booking (auto-service client) ──────────

@pytest.mark.api
async def test_s22b_advice_alone_mid_booking_keeps_awaiting_field(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.vertical = "auto"
    sample_client.service_durations = {"revizie completa": 60}
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await convo.run(["vreau o programare", "revizie completa", "Ion Popescu"])
    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "email", convo

    turn = await convo.send("și credeți că merită reparat?")

    assert turn.message.startswith(
        get_message("ADVICE_DEFLECTION_MIDFLOW", "ro")
    ), convo
    assert "merit" not in turn.message.lower().split(get_message("ADVICE_DEFLECTION_MIDFLOW", "ro"))[-1], convo
    assert openai_fake.call_count == 0, convo

    state = await convo.booking_state(db_session)
    assert state["awaiting_field"] == "email", convo


# ─── 22c — advice request alone, no booking in progress (notary client) ─────

@pytest.mark.api
async def test_s22c_advice_alone_standalone_offers_both_exits(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    sample_client.vertical = "notary"
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    turn = await convo.send("ce clauză să pun în contract?")

    phone = (sample_client.contact or {}).get("phone", "")
    assert turn.message == get_message("ADVICE_DEFLECTION_STANDALONE", "ro").format(phone=phone), convo
    assert phone in turn.message, convo
    assert openai_fake.call_count == 0, convo

    state = await convo.booking_state(db_session)
    assert state["phase"] == "idle", convo


# ─── Cross-vertical: same advice-shaped message, correct guard per vertical ─

@pytest.mark.api
async def test_advice_shaped_message_gets_medical_guard_on_health_vertical(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    """Missing vertical (sample_client's default) falls back to
    health-sensitive (D42's fail-safe default) - D23's own guard still
    fires, unchanged, because "e grav" is in its own phrase list too."""
    assert sample_client.vertical is None

    convo = Conversation(client, sample_client.client_id)
    turn = await convo.send("mi s-a stricat ambreiajul, e grav?")

    phone = (sample_client.contact or {}).get("phone", "")
    assert turn.message == get_message("MEDICAL_ADVICE_DEFLECTION", "ro").format(phone=phone), convo
    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_advice_shaped_message_gets_general_guard_on_non_health_vertical(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    """Session 34's collision, now fixed: the exact same message that gets
    the medical deflection above gets the general S22 deflection instead
    once the client's vertical says it isn't a health business."""
    sample_client.vertical = "auto"
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    turn = await convo.send("mi s-a stricat ambreiajul, e grav?")

    phone = (sample_client.contact or {}).get("phone", "")
    assert turn.message == get_message("ADVICE_DEFLECTION_STANDALONE", "ro").format(phone=phone), convo
    assert "medical" not in turn.message.lower(), convo
    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_genuine_symptom_question_against_health_client_unchanged(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails
):
    """D23 untouched: a real symptom question against a health-vertical
    client still gets the medical deflection, not the general one."""
    sample_client.vertical = "dental"
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    turn = await convo.send("mă doare măseaua de trei zile, e grav?")

    phone = (sample_client.contact or {}).get("phone", "")
    assert turn.message == get_message("MEDICAL_ADVICE_DEFLECTION", "ro").format(phone=phone), convo
    assert openai_fake.call_count == 0, convo
