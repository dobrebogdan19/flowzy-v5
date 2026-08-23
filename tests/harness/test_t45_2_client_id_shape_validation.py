"""
FlowzyAI v5.0 - T4.5 Gap 3 (docs/BACKEND-ROADMAP.md T4.5)

`app/auth.py::validate_client_id_shape()` (D44) rejects any `client_id`
outside `^[a-zA-Z0-9_-]+$` with a 404, before any DB query runs - applied
directly to every route taking a `client_id` that doesn't already go
through `verify_client_key` (which now calls it internally, first thing,
before its own query - covering the three GET appointment endpoints and
cancel/complete). This is what T4 (Session 39) found missing: a NUL byte
in `client_id` reached `Client.client_id == client_id` unvalidated and
500'd on Postgres (`asyncpg.exceptions.CharacterNotInRepertoireError` -
UTF8 wire-protocol validation) while SQLite's TEXT affinity accepted it
silently. Every route below must now return 404 on both backends -
verified directly, not inferred, since that Postgres/SQLite divergence is
exactly what this gap was about.
"""
from datetime import date, time

import pytest

from app.models import Appointment
from tests.conftest import TEST_ADMIN_KEY

# Percent-encoded - decodes server-side to a real NUL byte in the path
# parameter. A raw literal \x00 in the URL string makes httpx itself
# raise InvalidURL before any request is sent (same reason T4's
# test_t4_5_hostile_client_id_values.py encodes it this way). These tests
# run identically on both backends - no postgres_only marker, since the
# whole point of D44's fix is that the shape check now intercepts before
# either backend's DB driver ever sees the byte.
NUL_ID = "demo_professional%00"


@pytest.mark.api
@pytest.mark.isolation
async def test_chat_endpoint_nul_byte_client_id_returns_404_not_500(client):
    resp = await client.post(f"/api/chat/{NUL_ID}", json={"message": "hello"})
    assert resp.status_code == 404, resp.text


@pytest.mark.api
@pytest.mark.isolation
async def test_widget_config_nul_byte_client_id_returns_404_not_500(client):
    resp = await client.get(f"/api/widget-config/{NUL_ID}")
    assert resp.status_code == 404, resp.text


@pytest.mark.api
@pytest.mark.isolation
async def test_client_detail_nul_byte_client_id_returns_404_not_500(client):
    resp = await client.get(
        f"/api/clients/{NUL_ID}", headers={"X-Admin-Key": TEST_ADMIN_KEY},
    )
    assert resp.status_code == 404, resp.text


@pytest.mark.api
@pytest.mark.isolation
async def test_usage_nul_byte_client_id_returns_404_not_500(client):
    resp = await client.get(
        f"/api/usage/{NUL_ID}", headers={"X-Admin-Key": TEST_ADMIN_KEY},
    )
    assert resp.status_code == 404, resp.text


@pytest.mark.api
@pytest.mark.isolation
async def test_validate_nul_byte_client_id_returns_404_not_500(client):
    resp = await client.get(
        f"/api/validate/{NUL_ID}", headers={"X-Admin-Key": TEST_ADMIN_KEY},
    )
    assert resp.status_code == 404, resp.text


@pytest.mark.api
@pytest.mark.isolation
async def test_appointment_read_nul_byte_client_id_returns_404_not_500(client):
    resp = await client.get(
        f"/api/appointments/{NUL_ID}",
        headers={"X-Client-Key": "irrelevant-shape-checked-first"},
    )
    assert resp.status_code == 404, resp.text


@pytest.mark.api
@pytest.mark.isolation
async def test_appointment_today_nul_byte_client_id_returns_404_not_500(client):
    resp = await client.get(
        f"/api/appointments/{NUL_ID}/today",
        headers={"X-Client-Key": "irrelevant-shape-checked-first"},
    )
    assert resp.status_code == 404, resp.text


@pytest.mark.api
@pytest.mark.isolation
async def test_appointment_upcoming_nul_byte_client_id_returns_404_not_500(client):
    resp = await client.get(
        f"/api/appointments/{NUL_ID}/upcoming",
        headers={"X-Client-Key": "irrelevant-shape-checked-first"},
    )
    assert resp.status_code == 404, resp.text


@pytest.mark.api
@pytest.mark.isolation
async def test_cancel_nul_byte_client_id_returns_404_not_500(client, db_session, two_tenant_clients):
    professional, _starter = two_tenant_clients
    apt = Appointment(
        appointment_id="APT-T45B0001", client_id=professional.client_id,
        customer_name="Shape Test", customer_email="shape@t45.ro",
        service="x", appointment_date=date(2030, 6, 1), appointment_time=time(9, 0),
        status="confirmed",
    )
    db_session.add(apt)
    await db_session.commit()

    resp = await client.post(
        f"/api/appointments/{apt.appointment_id}/cancel?client_id={NUL_ID}",
        headers={"X-Client-Key": "irrelevant-shape-checked-first"},
    )
    assert resp.status_code == 404, resp.text


@pytest.mark.api
@pytest.mark.isolation
async def test_complete_nul_byte_client_id_returns_404_not_500(client, db_session, two_tenant_clients):
    professional, _starter = two_tenant_clients
    apt = Appointment(
        appointment_id="APT-T45B0002", client_id=professional.client_id,
        customer_name="Shape Test", customer_email="shape2@t45.ro",
        service="x", appointment_date=date(2030, 6, 2), appointment_time=time(9, 0),
        status="confirmed",
    )
    db_session.add(apt)
    await db_session.commit()

    resp = await client.post(
        f"/api/appointments/{apt.appointment_id}/complete?client_id={NUL_ID}",
        headers={"X-Client-Key": "irrelevant-shape-checked-first"},
    )
    assert resp.status_code == 404, resp.text


@pytest.mark.api
@pytest.mark.isolation
async def test_gdpr_export_nul_byte_client_id_returns_404_not_500(client):
    # T8.5 (D51): URL now takes an email segment, matching
    # /gdpr/delete-customer/{client_id}/{email} below - the shape-validation
    # dependency still runs (and still rejects) before either segment's
    # content matters.
    resp = await client.get(
        f"/gdpr/data-export/{NUL_ID}/someone@example.com", headers={"X-Admin-Key": TEST_ADMIN_KEY},
    )
    assert resp.status_code == 404, resp.text


@pytest.mark.api
@pytest.mark.isolation
async def test_gdpr_delete_nul_byte_client_id_returns_404_not_500(client):
    resp = await client.delete(
        f"/gdpr/delete-customer/{NUL_ID}/someone@example.com",
        headers={"X-Admin-Key": TEST_ADMIN_KEY},
    )
    assert resp.status_code == 404, resp.text


@pytest.mark.api
@pytest.mark.isolation
async def test_valid_shape_client_id_still_works_normally(client, two_tenant_clients):
    """The validator must not become a second, competing 'not found'
    mechanism for ordinary unknown-but-valid-shaped ids - confirms the
    normal 404 (widget-config) still comes from the real client lookup,
    not a false positive in the shape check."""
    professional, _starter = two_tenant_clients
    resp = await client.get(f"/api/widget-config/{professional.client_id}")
    assert resp.status_code == 200, resp.text
    resp2 = await client.get("/api/widget-config/some_valid_shaped_unknown_id")
    assert resp2.status_code == 404, resp2.text
