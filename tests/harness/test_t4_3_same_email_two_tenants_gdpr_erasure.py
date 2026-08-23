"""
FlowzyAI v5.0 - T4 item 3 (docs/BACKEND-ROADMAP.md T4)

The same customer email books at two different tenants. Both rows exist
independently; erasure scoped to one tenant
(`DELETE /gdpr/delete-customer/{client_id}/{email}`,
`AppointmentService.delete_customer_data()` filters on client_id AND
customer_email, `SessionService.delete_customer_sessions()` filters on
client_id and scans message content for the email) must remove only that
tenant's row and session - never the other tenant's, despite the identical
email. This was verified at the SQL level by reading the code (Session 5)
but never exercised over HTTP with a colliding email until now.
"""
from datetime import date, datetime, time

import pytest
from sqlalchemy import select

from app.models import Appointment
from app.models.session import ChatSession
from tests.conftest import TEST_ADMIN_KEY

SHARED_EMAIL = "cross.tenant.customer@example.com"


@pytest.mark.api
@pytest.mark.isolation
async def test_erasure_scoped_to_one_tenant_does_not_delete_the_others_row(
    client, db_session, two_tenant_clients, demo_professional_en_client,
):
    professional, _starter = two_tenant_clients

    apt_a = Appointment(
        appointment_id="APT-T4E0001A",
        client_id=professional.client_id,
        customer_name="Same Person",
        customer_email=SHARED_EMAIL,
        service="Consultație inițială",
        appointment_date=date(2030, 6, 1),
        appointment_time=time(10, 0),
        status="confirmed",
    )
    apt_b = Appointment(
        appointment_id="APT-T4E0001B",
        client_id=demo_professional_en_client.client_id,
        customer_name="Same Person",
        customer_email=SHARED_EMAIL,
        service="dental cleaning",
        appointment_date=date(2030, 6, 2),
        appointment_time=time(11, 0),
        status="confirmed",
    )
    session_a = ChatSession(
        session_id="t4-erasure-session-a",
        client_id=professional.client_id,
        messages=[{"role": "email_tag", "content": SHARED_EMAIL}],
        expires_at=datetime(2030, 1, 1),
    )
    session_b = ChatSession(
        session_id="t4-erasure-session-b",
        client_id=demo_professional_en_client.client_id,
        messages=[{"role": "email_tag", "content": SHARED_EMAIL}],
        expires_at=datetime(2030, 1, 1),
    )
    db_session.add_all([apt_a, apt_b, session_a, session_b])
    await db_session.commit()

    # Erase the customer's data scoped to tenant A only.
    resp = await client.delete(
        f"/gdpr/delete-customer/{professional.client_id}/{SHARED_EMAIL}",
        headers={"X-Admin-Key": TEST_ADMIN_KEY},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["deleted"]["appointments"] == 1
    assert body["deleted"]["chat_sessions"] == 1

    # Tenant A's row and session are gone.
    result_a = await db_session.execute(
        select(Appointment).where(Appointment.appointment_id == "APT-T4E0001A")
    )
    assert result_a.scalar_one_or_none() is None

    result_sa = await db_session.execute(
        select(ChatSession).where(ChatSession.session_id == "t4-erasure-session-a")
    )
    assert result_sa.scalar_one_or_none() is None

    # Tenant B's row and session, same email, are untouched.
    result_b = await db_session.execute(
        select(Appointment).where(Appointment.appointment_id == "APT-T4E0001B")
    )
    row_b = result_b.scalar_one()
    assert row_b.client_id == demo_professional_en_client.client_id
    assert row_b.customer_email == SHARED_EMAIL

    result_sb = await db_session.execute(
        select(ChatSession).where(ChatSession.session_id == "t4-erasure-session-b")
    )
    assert result_sb.scalar_one() is not None


@pytest.mark.api
@pytest.mark.isolation
async def test_data_export_scoped_to_one_tenant_does_not_include_the_others_row(
    client, db_session, two_tenant_clients, demo_professional_en_client,
):
    """Same colliding-email setup, but for the read side.

    T8.5 (D51): `GET /gdpr/data-export/{client_id}` used to take no email at
    all and return every appointment for the whole tenant — this test's own
    old assertion (`data-export/{client_id}`, no email) exercised exactly
    that defect, not a property worth preserving. The URL now matches
    `/gdpr/delete-customer/{client_id}/{email}`'s shape
    (`/gdpr/data-export/{client_id}/{email}`); updated in place per D6, and
    extended to prove tenant isolation for the new `chat_sessions` key too,
    with the same colliding-email setup the erasure test above already
    uses (not a new mechanism)."""
    professional, _starter = two_tenant_clients

    apt_a = Appointment(
        appointment_id="APT-T4X0001A",
        client_id=professional.client_id,
        customer_name="Same Person",
        customer_email=SHARED_EMAIL,
        service="Consultație inițială",
        appointment_date=date(2030, 6, 1),
        appointment_time=time(10, 0),
        status="confirmed",
    )
    apt_b = Appointment(
        appointment_id="APT-T4X0001B",
        client_id=demo_professional_en_client.client_id,
        customer_name="Same Person",
        customer_email=SHARED_EMAIL,
        service="dental cleaning",
        appointment_date=date(2030, 6, 2),
        appointment_time=time(11, 0),
        status="confirmed",
    )
    session_a = ChatSession(
        session_id="t4-export-session-a",
        client_id=professional.client_id,
        messages=[{"role": "email_tag", "content": SHARED_EMAIL}],
        expires_at=datetime(2030, 1, 1),
    )
    session_b = ChatSession(
        session_id="t4-export-session-b",
        client_id=demo_professional_en_client.client_id,
        messages=[{"role": "email_tag", "content": SHARED_EMAIL}],
        expires_at=datetime(2030, 1, 1),
    )
    db_session.add_all([apt_a, apt_b, session_a, session_b])
    await db_session.commit()

    resp = await client.get(
        f"/gdpr/data-export/{professional.client_id}/{SHARED_EMAIL}",
        headers={"X-Admin-Key": TEST_ADMIN_KEY},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    exported_ids = {a["appointment_id"] for a in body["appointments"]}
    assert "APT-T4X0001A" in exported_ids
    assert "APT-T4X0001B" not in exported_ids

    exported_session_ids = {s["session_id"] for s in body["chat_sessions"]}
    assert "t4-export-session-a" in exported_session_ids
    assert "t4-export-session-b" not in exported_session_ids
