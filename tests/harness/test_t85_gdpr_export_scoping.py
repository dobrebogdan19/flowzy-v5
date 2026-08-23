"""
T8.5 (D51) - GDPR data export scoped to one customer.

`GET /gdpr/data-export/{client_id}/{email}` used to be
`GET /gdpr/data-export/{client_id}` (no email at all) and returned every
customer's appointments for that tenant, with no chat session data. Fixed
to match `/gdpr/delete-customer/{client_id}/{email}`'s own shape and
coverage. The cross-tenant colliding-email case (same email at two
different tenants) is covered by
tests/harness/test_t4_3_same_email_two_tenants_gdpr_erasure.py's own export
test, not repeated here - this file covers same-tenant, two-customer
scoping and the export/erasure agreement property.
"""
from datetime import date, datetime, time

import pytest
from sqlalchemy import select

from app.models import Appointment
from app.models.session import ChatSession
from tests.conftest import TEST_ADMIN_KEY


@pytest.mark.api
@pytest.mark.isolation
async def test_export_scoped_to_one_customer_not_the_whole_tenant_table(
    client, db_session, sample_client
):
    """Two customers at the same tenant - export for one must not surface
    the other's appointment, proving the fix is customer-scoping, not just
    URL cosmetics."""
    apt_1 = Appointment(
        appointment_id="APT-T85S0001",
        client_id=sample_client.client_id,
        customer_name="Customer One",
        customer_email="customer1@example.com",
        service="Tuns bărbați",
        appointment_date=date(2030, 6, 1),
        appointment_time=time(10, 0),
        status="confirmed",
    )
    apt_2 = Appointment(
        appointment_id="APT-T85S0002",
        client_id=sample_client.client_id,
        customer_name="Customer Two",
        customer_email="customer2@example.com",
        service="Tuns femei",
        appointment_date=date(2030, 6, 2),
        appointment_time=time(11, 0),
        status="confirmed",
    )
    db_session.add_all([apt_1, apt_2])
    await db_session.commit()

    resp = await client.get(
        f"/gdpr/data-export/{sample_client.client_id}/customer1@example.com",
        headers={"X-Admin-Key": TEST_ADMIN_KEY},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    exported_ids = {a["appointment_id"] for a in body["appointments"]}
    assert exported_ids == {"APT-T85S0001"}


@pytest.mark.api
async def test_export_covers_appointments_and_chat_sessions(
    client, db_session, sample_client
):
    apt = Appointment(
        appointment_id="APT-T85S0003",
        client_id=sample_client.client_id,
        customer_name="Customer Three",
        customer_email="customer3@example.com",
        service="Tuns bărbați",
        appointment_date=date(2030, 6, 3),
        appointment_time=time(9, 0),
        status="confirmed",
    )
    session = ChatSession(
        session_id="t85-export-coverage-session",
        client_id=sample_client.client_id,
        messages=[{"role": "email_tag", "content": "customer3@example.com"}],
        expires_at=datetime(2030, 1, 1),
    )
    db_session.add_all([apt, session])
    await db_session.commit()

    resp = await client.get(
        f"/gdpr/data-export/{sample_client.client_id}/customer3@example.com",
        headers={"X-Admin-Key": TEST_ADMIN_KEY},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert {a["appointment_id"] for a in body["appointments"]} == {"APT-T85S0003"}
    assert {s["session_id"] for s in body["chat_sessions"]} == {"t85-export-coverage-session"}


@pytest.mark.api
async def test_export_requires_admin_key(client, sample_client):
    resp = await client.get(f"/gdpr/data-export/{sample_client.client_id}/anyone@example.com")
    assert resp.status_code == 403


@pytest.mark.api
async def test_export_and_erasure_agree_on_what_belongs_to_a_customer(
    client, db_session, sample_client
):
    """Whatever export returns for a customer, erasure must remove -
    asserted directly (every id export listed is gone after erasure), not
    eyeballed."""
    email = "agree@example.com"
    apt = Appointment(
        appointment_id="APT-T85S0004",
        client_id=sample_client.client_id,
        customer_name="Agree Customer",
        customer_email=email,
        service="Tuns bărbați",
        appointment_date=date(2030, 6, 4),
        appointment_time=time(12, 0),
        status="confirmed",
    )
    session = ChatSession(
        session_id="t85-agree-session",
        client_id=sample_client.client_id,
        messages=[{"role": "email_tag", "content": email}],
        expires_at=datetime(2030, 1, 1),
    )
    db_session.add_all([apt, session])
    await db_session.commit()

    export_resp = await client.get(
        f"/gdpr/data-export/{sample_client.client_id}/{email}",
        headers={"X-Admin-Key": TEST_ADMIN_KEY},
    )
    assert export_resp.status_code == 200, export_resp.text
    exported = export_resp.json()
    exported_appointment_ids = {a["appointment_id"] for a in exported["appointments"]}
    exported_session_ids = {s["session_id"] for s in exported["chat_sessions"]}
    assert exported_appointment_ids  # sanity: the fixture data above is present
    assert exported_session_ids

    delete_resp = await client.delete(
        f"/gdpr/delete-customer/{sample_client.client_id}/{email}",
        headers={"X-Admin-Key": TEST_ADMIN_KEY},
    )
    assert delete_resp.status_code == 200, delete_resp.text

    for appointment_id in exported_appointment_ids:
        result = await db_session.execute(
            select(Appointment).where(Appointment.appointment_id == appointment_id)
        )
        assert result.scalar_one_or_none() is None, f"{appointment_id} exported but erasure left it behind"

    for session_id in exported_session_ids:
        result = await db_session.execute(
            select(ChatSession).where(ChatSession.session_id == session_id)
        )
        assert result.scalar_one_or_none() is None, f"{session_id} exported but erasure left it behind"
