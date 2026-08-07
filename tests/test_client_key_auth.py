"""
FlowzyAI v5.0 - Client-key authentication tests (T0)

Covers the per-client X-Client-Key auth added to the appointment read
endpoints: GET /api/appointments/{client_id}, /today and /upcoming.
These tests must fail if verify_client_key is ever removed from a route.
"""

import pytest
import pytest_asyncio
from datetime import date, time
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import TEST_ADMIN_KEY
from app.models import Client, Appointment, AppointmentStatus


READ_PATHS = [
    "/api/appointments/{client_id}",
    "/api/appointments/{client_id}/today",
    "/api/appointments/{client_id}/upcoming",
]


@pytest_asyncio.fixture
async def client_a(db_session: AsyncSession) -> Client:
    c = Client(
        client_id="keyauth_client_a",
        business_name="Key Auth Salon A",
        bot_name="BotA",
        plan="starter",
        active=True,
        contact={"phone": "0700000001", "email": "a@keyauth.ro"},
        knowledge_base="Key Auth Salon A knowledge base.",
    )
    db_session.add(c)
    await db_session.commit()
    await db_session.refresh(c)
    return c


@pytest_asyncio.fixture
async def client_b(db_session: AsyncSession) -> Client:
    c = Client(
        client_id="keyauth_client_b",
        business_name="Key Auth Clinic B",
        bot_name="BotB",
        plan="starter",
        active=True,
        contact={"phone": "0700000002", "email": "b@keyauth.ro"},
        knowledge_base="Key Auth Clinic B knowledge base.",
    )
    db_session.add(c)
    await db_session.commit()
    await db_session.refresh(c)
    return c


@pytest_asyncio.fixture
async def apt_a(db_session: AsyncSession, client_a: Client) -> Appointment:
    a = Appointment(
        appointment_id="APT-KEYA0001",
        client_id=client_a.client_id,
        customer_name="Alice KeyAuth",
        customer_email="alice@keyauth.ro",
        customer_phone="0711111111",
        service="Haircut",
        appointment_date=date(2030, 6, 1),
        appointment_time=time(10, 0),
        status=AppointmentStatus.CONFIRMED.value,
    )
    db_session.add(a)
    await db_session.commit()
    await db_session.refresh(a)
    return a


class TestModelGeneratesKey:
    """A Client always gets a unique api_key, even without one being set explicitly."""

    @pytest.mark.isolation
    async def test_two_clients_get_distinct_keys(self, client_a: Client, client_b: Client):
        assert client_a.api_key
        assert client_b.api_key
        assert client_a.api_key != client_b.api_key


class TestAppointmentReadAuth:
    """GET /api/appointments/{client_id}[/today|/upcoming] require a client key."""

    @pytest.mark.isolation
    @pytest.mark.parametrize("path_tpl", READ_PATHS)
    async def test_no_header_returns_401(
        self, client: AsyncClient, client_a: Client, path_tpl: str
    ):
        resp = await client.get(path_tpl.format(client_id=client_a.client_id))
        assert resp.status_code == 401

    @pytest.mark.isolation
    @pytest.mark.parametrize("path_tpl", READ_PATHS)
    async def test_unknown_client_id_returns_401(
        self, client: AsyncClient, path_tpl: str
    ):
        resp = await client.get(
            path_tpl.format(client_id="does_not_exist_xyz"),
            headers={"X-Client-Key": "some-random-key"},
        )
        assert resp.status_code == 401

    @pytest.mark.isolation
    @pytest.mark.parametrize("path_tpl", READ_PATHS)
    async def test_other_clients_key_returns_403(
        self, client: AsyncClient, client_a: Client, client_b: Client, path_tpl: str
    ):
        resp = await client.get(
            path_tpl.format(client_id=client_a.client_id),
            headers={"X-Client-Key": client_b.api_key},
        )
        assert resp.status_code == 403

    @pytest.mark.isolation
    async def test_correct_key_returns_200_scoped_to_client(
        self,
        client: AsyncClient,
        client_a: Client,
        client_b: Client,
        apt_a: Appointment,
    ):
        resp = await client.get(
            f"/api/appointments/{client_a.client_id}",
            headers={"X-Client-Key": client_a.api_key},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["client_id"] == client_a.client_id
        ids = {a["id"] for a in data["appointments"]}
        assert apt_a.appointment_id in ids

    @pytest.mark.isolation
    @pytest.mark.parametrize("path_tpl", READ_PATHS)
    async def test_admin_key_overrides(
        self, client: AsyncClient, client_a: Client, path_tpl: str
    ):
        resp = await client.get(
            path_tpl.format(client_id=client_a.client_id),
            headers={"X-Admin-Key": TEST_ADMIN_KEY},
        )
        assert resp.status_code == 200
