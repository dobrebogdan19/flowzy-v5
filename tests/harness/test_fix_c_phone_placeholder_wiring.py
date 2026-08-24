"""
FlowzyAI v5.0 - FIX-C (Session 55, D55 addendum): APPOINTMENT_CREATE_EXCEPTION
and SCHEDULE_INFO_NO_DATA now carry a {phone} placeholder in their approved
text. Both live call sites (chat.py:1157 for the first key; chat.py:1451 and
chat.py:2011 for the second) used to call get_message(key, lang) with no
.format() at all - applying Dobre's supplied text without wiring the call
sites would have leaked a literal "{phone}" to a customer. Dobre approved
wiring `phone = (client.contact or {}).get("phone", "")` into all three call
sites, the same pattern every other {phone}-rendering site in chat.py already
uses (MESSAGE_LIMIT_EXCEEDED, CALENDAR_CANNOT_VERIFY, MEDICAL_ADVICE_DEFLECTION).

This file proves: neither key ever renders a literal "{phone}", with a phone
configured; and reports+asserts what happens when the client has no phone
configured at all - the same pattern already used by every other
{phone}-site (a plain `.format(phone="")`, no special-casing), so the
sentence degrades to a trailing empty value rather than crashing or leaking
the placeholder token itself.
"""
from datetime import date

import pytest

from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_schedule_info_no_data_renders_phone_no_literal_placeholder(
    client, db_session, sample_client, openai_fake,
):
    sample_client.schedule = {}  # _build_schedule_summary("") -> falsy -> SCHEDULE_INFO_NO_DATA branch
    sample_client.contact = {**(sample_client.contact or {}), "phone": "0700000000"}
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    t = await convo.send("vreau o programare")
    assert t.message.startswith("Pentru ce serviciu"), convo  # ASK_SERVICE, sanity
    t2 = await convo.send("ce program aveți?")
    assert "0700000000" in t2.message, convo
    assert "{phone}" not in t2.message, convo
    assert t2.message.startswith("Nu am programul la îndemână."), convo
    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_schedule_info_no_data_with_no_phone_configured_degrades_sensibly(
    client, db_session, sample_client, openai_fake,
):
    """Report what happens with no phone configured: same pattern every
    other {phone} site already uses (a bare `.format(phone="")`), so the
    sentence ends "...sunați la ." rather than crashing or leaking the
    literal placeholder token. Not a new defect introduced by this fix -
    the identical behavior already exists at MESSAGE_LIMIT_EXCEEDED and
    CALENDAR_CANNOT_VERIFY; asserted explicitly here since this task asked
    for a direct answer, not just "it doesn't crash"."""
    sample_client.schedule = {}
    sample_client.contact = {**(sample_client.contact or {})}
    sample_client.contact.pop("phone", None)
    await db_session.commit()

    convo = Conversation(client, sample_client.client_id)
    await convo.send("vreau o programare")
    t2 = await convo.send("ce program aveți?")
    assert "{phone}" not in t2.message, convo
    # This call site (chat.py's general classifier, ~line 2011) appends the
    # next pending-field question after the answer - "sunați la ." is the
    # reported degradation, the trailing field-prompt is unrelated to it.
    assert t2.message.startswith("Nu am programul la îndemână. Vă rugăm să sunați la ."), convo
    assert openai_fake.call_count == 0, convo


@pytest.mark.api
async def test_appointment_create_exception_renders_phone_no_literal_placeholder(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today, monkeypatch,
):
    from app.services.appointment_service import AppointmentService

    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    sample_client.contact = {**(sample_client.contact or {}), "phone": "0700000000"}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[{
        "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
        "slots": ["10:00", "10:30", "11:00"],
    }])

    async def _boom(self, *a, **kw):
        raise RuntimeError("simulated DB failure")

    monkeypatch.setattr(AppointmentService, "create_appointment", _boom)

    convo = Conversation(client, sample_client.client_id)
    await convo.run(["vreau o programare", "Tuns bărbați", "Ion Popescu", "ion@test.ro", "marți", "10:00"])
    t = await convo.send("da")
    assert "0700000000" in t.message, convo
    assert "{phone}" not in t.message, convo
    assert t.message == "Nu am putut finaliza programarea. Vă rugăm să sunați la 0700000000.", convo


@pytest.mark.api
async def test_appointment_create_exception_with_no_phone_configured_degrades_sensibly(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today, monkeypatch,
):
    from app.services.appointment_service import AppointmentService

    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    sample_client.contact = {**(sample_client.contact or {})}
    sample_client.contact.pop("phone", None)
    await db_session.commit()
    calendar_fake.set_slots_available(days=[{
        "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
        "slots": ["10:00", "10:30", "11:00"],
    }])

    async def _boom(self, *a, **kw):
        raise RuntimeError("simulated DB failure")

    monkeypatch.setattr(AppointmentService, "create_appointment", _boom)

    convo = Conversation(client, sample_client.client_id)
    await convo.run(["vreau o programare", "Tuns bărbați", "Ion Popescu", "ion@test.ro", "marți", "10:00"])
    t = await convo.send("da")
    assert "{phone}" not in t.message, convo
    assert t.message == "Nu am putut finaliza programarea. Vă rugăm să sunați la .", convo
