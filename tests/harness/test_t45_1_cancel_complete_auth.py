"""
FlowzyAI v5.0 - T4.5 Gap 1 (docs/BACKEND-ROADMAP.md T4.5)

`POST /api/appointments/{id}/cancel` and `.../complete` now require
`verify_client_key` (D1's own dependency, T0), the same one the three GET
appointment endpoints already use. Verified: no browser caller exists
(`static/widget.js` only calls `/api/chat/{client_id}` and
`/api/widget-config/{client_id}` - grepped directly, D44) - see BACKEND-
DECISIONS.md D44 for the full trace.

Two distinct "not this caller's data" outcomes exist here, deliberately
not conflated:
- wrong key FOR THE CLAIMED client_id -> 403 (verify_client_key's own
  contract, D1: "client A's key against client B's path -> 403") -
  never reaches the route body at all.
- correct key for the CALLER'S OWN client_id, but the target
  appointment_id belongs to a different tenant -> 404 (D15, unchanged) -
  verify_client_key succeeds (the caller really does own that client_id),
  the route body's own ownership check is what returns 404.
"""
from datetime import date, time

import pytest
import pytest_asyncio

from app.models import Appointment
from tests.conftest import TEST_ADMIN_KEY


@pytest_asyncio.fixture
async def apt_for_professional(db_session, two_tenant_clients):
    professional, _starter = two_tenant_clients
    apt = Appointment(
        appointment_id="APT-T45A0001",
        client_id=professional.client_id,
        customer_name="Auth Test Customer",
        customer_email="authtest@t45.ro",
        service="Consultație inițială",
        appointment_date=date(2030, 6, 1),
        appointment_time=time(9, 0),
        status="confirmed",
    )
    db_session.add(apt)
    await db_session.commit()
    return apt


@pytest.mark.api
@pytest.mark.isolation
class TestCancelAuth:
    async def test_no_key_returns_401(self, client, two_tenant_clients, apt_for_professional):
        professional, _starter = two_tenant_clients
        resp = await client.post(
            f"/api/appointments/{apt_for_professional.appointment_id}/cancel"
            f"?client_id={professional.client_id}"
        )
        assert resp.status_code == 401, resp.text

    async def test_wrong_tenants_key_for_claimed_client_id_returns_403(
        self, client, two_tenant_clients, apt_for_professional,
    ):
        """Caller claims to be `professional` (query client_id) but
        authenticates with `starter`'s key - verify_client_key's own
        mismatch, never reaches the ownership check."""
        professional, starter = two_tenant_clients
        resp = await client.post(
            f"/api/appointments/{apt_for_professional.appointment_id}/cancel"
            f"?client_id={professional.client_id}",
            headers={"X-Client-Key": starter.api_key},
        )
        assert resp.status_code == 403, resp.text

    async def test_correct_key_for_wrong_owner_returns_404(
        self, client, two_tenant_clients, apt_for_professional,
    ):
        """Caller genuinely authenticates as `starter` (own key, own
        claimed client_id) but the appointment belongs to `professional` -
        D15's 404, from the route body's ownership check, not auth."""
        professional, starter = two_tenant_clients
        resp = await client.post(
            f"/api/appointments/{apt_for_professional.appointment_id}/cancel"
            f"?client_id={starter.client_id}",
            headers={"X-Client-Key": starter.api_key},
        )
        assert resp.status_code == 404, resp.text

    async def test_correct_key_and_owner_returns_200(
        self, client, db_session, two_tenant_clients, apt_for_professional,
    ):
        professional, _starter = two_tenant_clients
        resp = await client.post(
            f"/api/appointments/{apt_for_professional.appointment_id}/cancel"
            f"?client_id={professional.client_id}",
            headers={"X-Client-Key": professional.api_key},
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["status"] == "cancelled"

    async def test_admin_key_overrides_returns_200(
        self, client, two_tenant_clients, apt_for_professional,
    ):
        professional, _starter = two_tenant_clients
        resp = await client.post(
            f"/api/appointments/{apt_for_professional.appointment_id}/cancel"
            f"?client_id={professional.client_id}",
            headers={"X-Admin-Key": TEST_ADMIN_KEY},
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["status"] == "cancelled"


@pytest.mark.api
@pytest.mark.isolation
class TestCompleteAuth:
    async def test_no_key_returns_401(self, client, two_tenant_clients, apt_for_professional):
        professional, _starter = two_tenant_clients
        resp = await client.post(
            f"/api/appointments/{apt_for_professional.appointment_id}/complete"
            f"?client_id={professional.client_id}"
        )
        assert resp.status_code == 401, resp.text

    async def test_wrong_tenants_key_for_claimed_client_id_returns_403(
        self, client, two_tenant_clients, apt_for_professional,
    ):
        professional, starter = two_tenant_clients
        resp = await client.post(
            f"/api/appointments/{apt_for_professional.appointment_id}/complete"
            f"?client_id={professional.client_id}",
            headers={"X-Client-Key": starter.api_key},
        )
        assert resp.status_code == 403, resp.text

    async def test_correct_key_for_wrong_owner_returns_404(
        self, client, two_tenant_clients, apt_for_professional,
    ):
        professional, starter = two_tenant_clients
        resp = await client.post(
            f"/api/appointments/{apt_for_professional.appointment_id}/complete"
            f"?client_id={starter.client_id}",
            headers={"X-Client-Key": starter.api_key},
        )
        assert resp.status_code == 404, resp.text

    async def test_correct_key_and_owner_returns_200(
        self, client, two_tenant_clients, apt_for_professional,
    ):
        professional, _starter = two_tenant_clients
        resp = await client.post(
            f"/api/appointments/{apt_for_professional.appointment_id}/complete"
            f"?client_id={professional.client_id}",
            headers={"X-Client-Key": professional.api_key},
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["status"] == "completed"

    async def test_admin_key_overrides_returns_200(
        self, client, two_tenant_clients, apt_for_professional,
    ):
        professional, _starter = two_tenant_clients
        resp = await client.post(
            f"/api/appointments/{apt_for_professional.appointment_id}/complete"
            f"?client_id={professional.client_id}",
            headers={"X-Admin-Key": TEST_ADMIN_KEY},
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["status"] == "completed"
