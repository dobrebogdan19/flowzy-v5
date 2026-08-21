"""
FlowzyAI v5.0 - T4 item 4 (docs/BACKEND-ROADMAP.md T4)

Cross-tenant read/cancel/complete attempted through every real route, using
the harness's real two-tenant fixtures. `tests/test_client_key_auth.py`
already exhaustively parametrizes 401/403/200 for the three GET endpoints
with synthetic clients - this file exists to (a) exercise the SAME contract
against the harness's real `clients/` folder-loaded tenants (config paths,
not hand-written fixture data), and (b) cover the routes that file doesn't:
cancel/complete (D15 - 404, not 403), and the admin-gated
client-detail/usage/validate endpoints scoped cross-tenant.

T4.5 (D44) added `verify_client_key` to cancel/complete - they used to
require no credential at all (BACKEND-ROADMAP.md T0's own "add alongside,
never replace" line, BACKEND-STATE.md's T4 route inventory). This file's
own `TestCrossTenantCancelComplete` was updated in the same session to send
a real key, per the same regression rule D44 applied to
`tests/test_api.py`/`tests/test_isolation.py`.

D15's reasoning is settled (404 to avoid confirming the appointment exists
to a non-owner) - asserted here, not relitigated.
"""
from datetime import date, time

import pytest

from app.models import Appointment
from tests.conftest import TEST_ADMIN_KEY


@pytest.mark.api
@pytest.mark.isolation
class TestCrossTenantAppointmentReads:
    async def test_no_key_returns_401(self, client, two_tenant_clients):
        professional, _starter = two_tenant_clients
        resp = await client.get(f"/api/appointments/{professional.client_id}")
        assert resp.status_code == 401

    async def test_wrong_tenants_key_returns_403(self, client, two_tenant_clients):
        professional, starter = two_tenant_clients
        resp = await client.get(
            f"/api/appointments/{professional.client_id}",
            headers={"X-Client-Key": starter.api_key},
        )
        assert resp.status_code == 403

    async def test_own_key_returns_200_scoped(
        self, client, db_session, two_tenant_clients,
    ):
        professional, starter = two_tenant_clients
        apt_p = Appointment(
            appointment_id="APT-T4R0001P", client_id=professional.client_id,
            customer_name="Own Tenant Customer", customer_email="p@own.ro",
            service="x", appointment_date=date(2030, 6, 1), appointment_time=time(9, 0),
            status="confirmed",
        )
        apt_s = Appointment(
            appointment_id="APT-T4R0001S", client_id=starter.client_id,
            customer_name="Other Tenant Customer", customer_email="s@other.ro",
            service="y", appointment_date=date(2030, 6, 1), appointment_time=time(9, 0),
            status="confirmed",
        )
        db_session.add_all([apt_p, apt_s])
        await db_session.commit()

        resp = await client.get(
            f"/api/appointments/{professional.client_id}",
            headers={"X-Client-Key": professional.api_key},
        )
        assert resp.status_code == 200
        ids = {a["id"] for a in resp.json()["appointments"]}
        assert "APT-T4R0001P" in ids
        assert "APT-T4R0001S" not in ids


@pytest.mark.api
@pytest.mark.isolation
class TestCrossTenantCancelComplete:
    """T4.5 (D44): these two routes now require `verify_client_key`, the
    same dependency the three GET appointment endpoints already use - see
    tests/harness/test_t45_1_cancel_complete_auth.py for the full auth
    matrix (no key/wrong key/right key/admin key). This class stays
    narrowly focused on what it always tested: the caller genuinely
    authenticates as the tenant it claims to be (its own valid
    X-Client-Key for its own client_id), and still gets D15's 404 when the
    appointment it names belongs to someone else - the ownership check,
    not the auth layer, is what's under test here."""

    async def test_cancel_cross_tenant_returns_404(self, client, db_session, two_tenant_clients):
        professional, starter = two_tenant_clients
        apt_s = Appointment(
            appointment_id="APT-T4C0001S", client_id=starter.client_id,
            customer_name="Starter Customer", customer_email="s@t4c.ro",
            service="y", appointment_date=date(2030, 6, 1), appointment_time=time(9, 0),
            status="confirmed",
        )
        db_session.add(apt_s)
        await db_session.commit()

        resp = await client.post(
            f"/api/appointments/{apt_s.appointment_id}/cancel"
            f"?client_id={professional.client_id}",
            headers={"X-Client-Key": professional.api_key},
        )
        assert resp.status_code == 404

    async def test_complete_cross_tenant_returns_404(self, client, db_session, two_tenant_clients):
        professional, starter = two_tenant_clients
        apt_p = Appointment(
            appointment_id="APT-T4C0002P", client_id=professional.client_id,
            customer_name="Professional Customer", customer_email="p@t4c.ro",
            service="x", appointment_date=date(2030, 6, 1), appointment_time=time(9, 0),
            status="confirmed",
        )
        db_session.add(apt_p)
        await db_session.commit()

        resp = await client.post(
            f"/api/appointments/{apt_p.appointment_id}/complete"
            f"?client_id={starter.client_id}",
            headers={"X-Client-Key": starter.api_key},
        )
        assert resp.status_code == 404


@pytest.mark.api
@pytest.mark.isolation
class TestCrossTenantAdminGatedRoutes:
    async def test_client_detail_requires_admin_key(self, client, two_tenant_clients):
        professional, _starter = two_tenant_clients
        resp = await client.get(f"/api/clients/{professional.client_id}")
        assert resp.status_code in (401, 403)

    async def test_usage_requires_admin_key(self, client, two_tenant_clients):
        professional, _starter = two_tenant_clients
        resp = await client.get(f"/api/usage/{professional.client_id}")
        assert resp.status_code in (401, 403)

    async def test_validate_requires_admin_key(self, client, two_tenant_clients):
        professional, _starter = two_tenant_clients
        resp = await client.get(f"/api/validate/{professional.client_id}")
        assert resp.status_code in (401, 403)

    async def test_client_detail_with_admin_key_returns_only_requested_tenant(
        self, client, two_tenant_clients,
    ):
        professional, starter = two_tenant_clients
        resp = await client.get(
            f"/api/clients/{professional.client_id}",
            headers={"X-Admin-Key": TEST_ADMIN_KEY},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["client_id"] == professional.client_id
        assert starter.client_id not in str(body)


@pytest.mark.api
@pytest.mark.isolation
class TestPubliclyReachableRoutesStayScoped:
    """POST /api/chat and GET /api/widget-config are deliberately public
    (T0's own out-of-scope line) - confirm each still only ever returns/acts
    on the client_id in the path, never bleeds into the other tenant."""

    async def test_widget_config_is_scoped_to_path_client_id(
        self, client, two_tenant_clients,
    ):
        professional, starter = two_tenant_clients
        resp = await client.get(f"/api/widget-config/{professional.client_id}")
        assert resp.status_code == 200
        body = resp.json()
        assert body["business_name"] == professional.business_name
        assert body["business_name"] != starter.business_name

    async def test_chat_endpoint_unknown_client_returns_404_not_processed(self, client):
        resp = await client.post(
            "/api/chat/definitely_not_a_real_client_id_xyz",
            json={"message": "hello"},
        )
        assert resp.status_code == 404
