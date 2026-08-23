"""
FlowzyAI v5.0 - API Tests
Tests for all API endpoints
"""

import pytest
from httpx import AsyncClient

from app.models import Client, Appointment
from tests.conftest import TEST_ADMIN_KEY


# =============================================================================
# HEALTH ENDPOINT TESTS
# =============================================================================

class TestHealthEndpoints:
    """Tests for health check endpoints"""

    @pytest.mark.api
    async def test_health_check(self, client: AsyncClient):
        """Test basic health endpoint"""
        response = await client.get("/health")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "timestamp" in data

    @pytest.mark.api
    async def test_health_detailed(self, client: AsyncClient):
        """Test detailed health endpoint"""
        response = await client.get("/health/detailed")

        assert response.status_code == 200
        data = response.json()
        assert "database" in data["checks"]
        assert "memory" in data["checks"]


# =============================================================================
# CHAT ENDPOINT TESTS
# =============================================================================

class TestChatEndpoints:
    """Tests for chat API endpoints"""

    @pytest.mark.api
    async def test_chat_client_not_found(self, client: AsyncClient):
        """Test chat with non-existent client"""
        response = await client.post(
            "/api/chat/nonexistent_client",
            json={"message": "Bună ziua!"}
        )

        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    @pytest.mark.api
    async def test_chat_empty_message(self, client: AsyncClient, sample_client: Client):
        """Test chat with empty message"""
        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": ""}
        )

        # Should fail validation
        assert response.status_code == 422

    @pytest.mark.api
    async def test_chat_message_too_long(self, client: AsyncClient, sample_client: Client):
        """Test chat with message exceeding max length"""
        long_message = "A" * 5000  # Over 2000 limit

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": long_message}
        )

        assert response.status_code == 422

    @pytest.mark.api
    async def test_chat_inactive_client(self, client: AsyncClient, db_session, sample_client: Client):
        """Test chat with inactive client"""
        sample_client.active = False
        await db_session.commit()

        response = await client.post(
            f"/api/chat/{sample_client.client_id}",
            json={"message": "Bună ziua!"}
        )

        assert response.status_code == 404


# =============================================================================
# CLIENT ENDPOINT TESTS
# =============================================================================

class TestClientEndpoints:
    """Tests for client management endpoints"""

    @pytest.mark.api
    async def test_get_client_config(self, client: AsyncClient, sample_client: Client):
        """Test getting client configuration"""
        response = await client.get(f"/api/widget-config/{sample_client.client_id}")

        assert response.status_code == 200
        data = response.json()
        assert data["business_name"] == sample_client.business_name
        assert "primary_color" in data

    @pytest.mark.api
    async def test_get_client_config_not_found(self, client: AsyncClient):
        """Test getting config for non-existent client"""
        response = await client.get("/api/widget-config/nonexistent")

        assert response.status_code == 404

    @pytest.mark.api
    async def test_list_clients(self, client: AsyncClient, sample_client: Client):
        """Test listing all clients — endpoint returns a JSON array"""
        response = await client.get("/api/clients", headers={"X-Admin-Key": TEST_ADMIN_KEY})

        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1
        assert any(c["client_id"] == sample_client.client_id for c in data)


# =============================================================================
# APPOINTMENT ENDPOINT TESTS
# =============================================================================

class TestAppointmentEndpoints:
    """Tests for appointment management endpoints"""

    @pytest.mark.api
    async def test_list_appointments(self, client: AsyncClient, sample_client: Client, sample_appointment: Appointment):
        """Test listing appointments"""
        response = await client.get(
            f"/api/appointments/{sample_client.client_id}",
            headers={"X-Admin-Key": TEST_ADMIN_KEY},
        )
        assert response.status_code == 200
        data = response.json()
        assert "appointments" in data
        assert len(data["appointments"]) >= 1

    @pytest.mark.api
    async def test_list_appointments_empty(self, client: AsyncClient, sample_starter_client: Client):
        """Test listing appointments for client with none"""
        response = await client.get(
            f"/api/appointments/{sample_starter_client.client_id}",
            headers={"X-Admin-Key": TEST_ADMIN_KEY},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["appointments"] == []

    @pytest.mark.api
    async def test_cancel_appointment(self, client: AsyncClient, sample_client: Client, sample_appointment: Appointment):
        """Test canceling an appointment"""
        response = await client.post(
            f"/api/appointments/{sample_appointment.appointment_id}/cancel"
            f"?client_id={sample_client.client_id}",
            headers={"X-Admin-Key": TEST_ADMIN_KEY},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "cancelled"

    @pytest.mark.api
    async def test_cancel_appointment_wrong_owner(self, client: AsyncClient, sample_appointment: Appointment):
        """Test that canceling with wrong client_id returns 404 (not 403 — avoids leaking that the appointment exists)"""
        response = await client.post(
            f"/api/appointments/{sample_appointment.appointment_id}/cancel"
            f"?client_id=wrong_client",
            headers={"X-Admin-Key": TEST_ADMIN_KEY},
        )

        assert response.status_code == 404

    @pytest.mark.api
    async def test_cancel_appointment_missing_client_id(self, client: AsyncClient, sample_appointment: Appointment):
        """Test that canceling without client_id returns 422"""
        response = await client.post(
            f"/api/appointments/{sample_appointment.appointment_id}/cancel",
            headers={"X-Admin-Key": TEST_ADMIN_KEY},
        )

        assert response.status_code == 422


# =============================================================================
# DEMO & WIDGET TESTS
# =============================================================================

class TestDemoEndpoints:
    """Tests for demo and widget endpoints"""

    @pytest.mark.api
    async def test_demo_page(self, client: AsyncClient, sample_client: Client):
        """Test demo page renders"""
        response = await client.get(f"/demo/{sample_client.client_id}")

        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]
        assert sample_client.business_name in response.text

    @pytest.mark.api
    async def test_demo_page_not_found(self, client: AsyncClient):
        """Test demo page for non-existent client"""
        response = await client.get("/demo/nonexistent")

        assert response.status_code == 404

    @pytest.mark.api
    async def test_privacy_policy(self, client: AsyncClient):
        """Test privacy policy page"""
        response = await client.get("/privacy-policy")

        assert response.status_code == 200
        assert "Confidențialitate" in response.text

    @pytest.mark.api
    async def test_terms_of_service(self, client: AsyncClient):
        """Test terms of service page"""
        response = await client.get("/terms-of-service")

        assert response.status_code == 200
        assert "Termeni" in response.text


# =============================================================================
# GDPR ENDPOINT TESTS
# =============================================================================

class TestGDPREndpoints:
    """Tests for GDPR compliance endpoints"""

    @pytest.mark.api
    async def test_data_export(self, client: AsyncClient, sample_client: Client, sample_appointment: Appointment):
        """T8.5 (D51): export is scoped to (client_id, email), matching
        delete-customer's own shape. This test used to hit a URL with no
        email at all and assert only that a whole-tenant export came back —
        that shape was the exact defect T8.5 closes (a compliance request
        for one person returned every customer's data). Updated to the new
        URL and to assert the scoped response, including the new
        `chat_sessions` key — not a weakened assertion, D6."""
        response = await client.get(
            f"/gdpr/data-export/{sample_client.client_id}/{sample_appointment.customer_email}",
            headers={"X-Admin-Key": TEST_ADMIN_KEY}
        )

        assert response.status_code == 200
        data = response.json()
        assert "client" in data
        assert "appointments" in data
        assert "chat_sessions" in data
        assert "export_date" in data
        assert data["appointments"][0]["appointment_id"] == sample_appointment.appointment_id

    @pytest.mark.api
    async def test_data_export_requires_auth(self, client: AsyncClient, sample_client: Client):
        """T8.5 (D51): URL now takes an email segment, matching
        delete-customer — a placeholder email keeps this test exercising
        what it actually tests (the missing X-Admin-Key), rather than a URL
        that no longer routes to anything at all."""
        response = await client.get(f"/gdpr/data-export/{sample_client.client_id}/someone@example.com")

        assert response.status_code == 403

    @pytest.mark.api
    async def test_data_export_not_found(self, client: AsyncClient):
        """T8.5 (D51): same URL-shape update as the two tests above."""
        response = await client.get(
            "/gdpr/data-export/nonexistent/someone@example.com",
            headers={"X-Admin-Key": TEST_ADMIN_KEY}
        )

        assert response.status_code == 404

    @pytest.mark.api
    async def test_delete_customer_data(self, client: AsyncClient, sample_client: Client, sample_appointment: Appointment):
        """Test GDPR data deletion"""
        email = sample_appointment.customer_email

        response = await client.delete(
            f"/gdpr/delete-customer/{sample_client.client_id}/{email}",
            headers={"X-Admin-Key": TEST_ADMIN_KEY}
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] == True
        assert "1 appointments" in data["message"]
