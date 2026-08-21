"""
FlowzyAI v5.0 - T4 item 1 (docs/BACKEND-ROADMAP.md T4)

Two tenants booking simultaneously, over real HTTP, with genuine
concurrency on the final confirmation turn (asyncio.gather - same pattern
T3e.5's S27 proved works through this harness's per-request-session
`client` fixture, D41). Unlike S27 this is not a same-slot race: the two
conversations run against two DIFFERENT client_ids
(`two_tenant_clients`'s `professional` = demo_professional, RO, and
`demo_professional_en_client` = demo_professional_en, EN) - the point
isn't who wins a shared slot, it's that concurrent requests for two
different tenants never cross wires (wrong row, wrong calendar event,
wrong email). Not marked postgres_only - nothing here depends on
`.with_for_update()` or the unique constraint; it's provable on SQLite too.
"""
from datetime import date

import pytest
import asyncio
from sqlalchemy import select

from app.models import Appointment
from tests.harness.conversation import Conversation

DAY_ENTRY = {
    "date": "2026-08-25", "day_name": "marți", "day": 25, "month": "august",
    "slots": ["10:00", "10:30", "11:00"],
}


@pytest.mark.api
@pytest.mark.isolation
async def test_two_tenants_concurrent_booking_no_cross_contamination(
    client, db_session, two_tenant_clients, demo_professional_en_client,
    calendar_fake, openai_fake, sent_emails, freeze_today,
):
    freeze_today(date(2026, 8, 24))
    professional, _starter = two_tenant_clients
    professional.service_durations = {"Consultație inițială": 30}
    await db_session.commit()
    calendar_fake.set_slots_available(days=[DAY_ENTRY])

    convo_a = Conversation(client, professional.client_id)
    await convo_a.run([
        "vreau o programare", "Consultație inițială", "Ion TenantA",
        "iona@tenanta.ro", "marți", "10:00",
    ])
    convo_b = Conversation(client, demo_professional_en_client.client_id)
    await convo_b.run([
        "I'd like an appointment", "dental cleaning", "John TenantB",
        "johnb@tenantb.co.uk", "Tuesday", "10:30",
    ])

    # Genuine concurrency on the two independent final confirmations.
    result_a, result_b = await asyncio.gather(
        convo_a.send("da"), convo_b.send("yes"),
    )

    assert result_a.data["appointment_created"] is True, convo_a
    assert result_b.data["appointment_created"] is True, convo_b

    apt_id_a = result_a.data["appointment_details"]["id"]
    apt_id_b = result_b.data["appointment_details"]["id"]
    assert apt_id_a != apt_id_b

    row_a = (await db_session.execute(
        select(Appointment).where(Appointment.appointment_id == apt_id_a)
    )).scalar_one()
    row_b = (await db_session.execute(
        select(Appointment).where(Appointment.appointment_id == apt_id_b)
    )).scalar_one()

    assert row_a.client_id == professional.client_id
    assert row_a.customer_name == "Ion TenantA"
    assert row_a.customer_email == "iona@tenanta.ro"

    assert row_b.client_id == demo_professional_en_client.client_id
    assert row_b.customer_name == "John TenantB"
    assert row_b.customer_email == "johnb@tenantb.co.uk"

    # Neither tenant's rows contain the other tenant's customer data.
    a_rows = (await db_session.execute(
        select(Appointment).where(Appointment.client_id == professional.client_id)
    )).scalars().all()
    b_rows = (await db_session.execute(
        select(Appointment).where(Appointment.client_id == demo_professional_en_client.client_id)
    )).scalars().all()
    assert all(r.customer_email != "johnb@tenantb.co.uk" for r in a_rows), a_rows
    assert all(r.customer_email != "iona@tenanta.ro" for r in b_rows), b_rows

    # Calendar events: exactly two, each attributed to its own customer only.
    assert calendar_fake.events_created_count == 2
    events_by_email = {
        e["customer_email"]: e for e in calendar_fake.events_created
    }
    assert "Ion TenantA" in events_by_email["iona@tenanta.ro"]["summary"]
    assert "John TenantB" not in events_by_email["iona@tenanta.ro"]["summary"]
    assert "John TenantB" in events_by_email["johnb@tenantb.co.uk"]["summary"]
    assert "Ion TenantA" not in events_by_email["johnb@tenantb.co.uk"]["summary"]

    # Emails: exactly two, correctly and exclusively addressed.
    assert len(sent_emails) == 2
    to_addrs = {e["to"] for e in sent_emails}
    assert to_addrs == {"iona@tenanta.ro", "johnb@tenantb.co.uk"}
    for email in sent_emails:
        if email["to"] == "iona@tenanta.ro":
            assert "John TenantB" not in email["body"]
            assert "johnb@tenantb.co.uk" not in email["body"]
        else:
            assert "Ion TenantA" not in email["body"]
            assert "iona@tenanta.ro" not in email["body"]

    # D5: both are clean bookings, zero GPT calls between them.
    assert openai_fake.call_count == 0, (convo_a, convo_b)
