"""
FlowzyAI v5.0 - Test Configuration & Fixtures
Shared fixtures for all tests
"""

import os
import asyncio
from datetime import datetime, date, time, timezone
from typing import AsyncGenerator, Generator

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

# Set test environment BEFORE importing app
os.environ["ENVIRONMENT"] = "testing"
os.environ["DEBUG"] = "true"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./data/test_flowzy.db"
os.environ["OPENAI_API_KEY"] = "sk-test-fake-key-for-testing-only-12345"
os.environ["ADMIN_API_KEY"] = "test-admin-key-123"
os.environ["RATE_LIMIT_REQUESTS_PER_MINUTE"] = "10000"
os.environ["RATE_LIMIT_REQUESTS_PER_HOUR"] = "100000"

TEST_ADMIN_KEY = "test-admin-key-123"

from app.database import Base, get_db
from app.models import Client, Appointment, Usage, AppointmentStatus
from app.config import get_settings

# Import app after setting env vars
from main import app


# =============================================================================
# DATABASE FIXTURES
# =============================================================================

@pytest.fixture(scope="session")
def event_loop() -> Generator:
    """Create event loop for async tests"""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def db_engine():
    """Create test database engine"""
    engine = create_async_engine(
        "sqlite+aiosqlite:///./data/test_flowzy.db",
        echo=False
    )
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    yield engine
    
    # Cleanup
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def db_session(db_engine) -> AsyncGenerator[AsyncSession, None]:
    """Create test database session"""
    async_session = async_sessionmaker(
        db_engine,
        class_=AsyncSession,
        expire_on_commit=False
    )
    
    async with async_session() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture(scope="function")
async def client(db_session) -> AsyncGenerator[AsyncClient, None]:
    """Create test HTTP client"""
    
    # Override database dependency
    async def override_get_db():
        yield db_session
    
    app.dependency_overrides[get_db] = override_get_db
    
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    
    app.dependency_overrides.clear()


# =============================================================================
# DATA FIXTURES
# =============================================================================

@pytest_asyncio.fixture
async def sample_client(db_session: AsyncSession) -> Client:
    """Create a sample client for testing"""
    client = Client(
        client_id="test_salon",
        business_name="Test Salon",
        business_type="beauty",
        bot_name="TestBot",
        plan="professional",
        active=True,
        contact={
            "phone": "0700000000",
            "email": "test@testsalon.ro",
            "address": "Test Street 123"
        },
        schedule={
            "monday": {"start": 9, "end": 18},
            "tuesday": {"start": 9, "end": 18},
            "wednesday": {"start": 9, "end": 18},
            "thursday": {"start": 9, "end": 18},
            "friday": {"start": 9, "end": 17},
            "saturday": None,
            "sunday": None
        },
        widget_config={
            "primary_color": "#10b981",
            "bot_avatar": "💇",
            "welcome_message": "Bună! Sunt TestBot. Cu ce te pot ajuta?"
        },
        knowledge_base="""
Test Salon - Servicii și Prețuri

SERVICII:
- Tuns bărbați: 50 RON (30 min)
- Tuns femei: 80 RON (45 min)
- Vopsit: 150 RON (90 min)
- Coafat: 100 RON (60 min)

PROGRAM:
Luni - Vineri: 09:00 - 18:00
Sâmbătă - Duminică: Închis

CONTACT:
Tel: 0700000000
Email: test@testsalon.ro
"""
    )
    
    db_session.add(client)
    await db_session.commit()
    await db_session.refresh(client)
    
    return client


@pytest_asyncio.fixture
async def sample_starter_client(db_session: AsyncSession) -> Client:
    """Create a starter plan client (no calendar)"""
    client = Client(
        client_id="test_starter",
        business_name="Test Starter Business",
        bot_name="StarterBot",
        plan="starter",
        active=True,
        contact={
            "phone": "0711111111",
            "email": "starter@test.ro"
        },
        knowledge_base="Test knowledge base for starter plan."
    )
    
    db_session.add(client)
    await db_session.commit()
    await db_session.refresh(client)
    
    return client


@pytest_asyncio.fixture
async def sample_appointment(db_session: AsyncSession, sample_client: Client) -> Appointment:
    """Create a sample appointment for testing"""
    appointment = Appointment(
        appointment_id="APT-TEST1234",
        client_id=sample_client.client_id,
        customer_name="Ion Popescu",
        customer_email="ion@test.ro",
        customer_phone="0722222222",
        service="Tuns bărbați",
        appointment_date=date(2026, 1, 25),
        appointment_time=time(10, 0),
        duration_minutes=30,
        status=AppointmentStatus.CONFIRMED.value,
        session_id="test-session-123"
    )
    
    db_session.add(appointment)
    await db_session.commit()
    await db_session.refresh(appointment)
    
    return appointment


@pytest_asyncio.fixture
async def sample_usage(db_session: AsyncSession, sample_client: Client) -> Usage:
    """Create sample usage data for testing"""
    usage = Usage(
        client_id=sample_client.client_id,
        period=datetime.now(timezone.utc).strftime("%Y-%m"),
        messages_count=50,
        appointments_count=5,
        emails_count=3
    )
    
    db_session.add(usage)
    await db_session.commit()
    await db_session.refresh(usage)
    
    return usage


# =============================================================================
# MOCK FIXTURES
# =============================================================================

@pytest.fixture
def mock_openai_response():
    """Mock OpenAI API response"""
    return {
        "id": "chatcmpl-test123",
        "object": "chat.completion",
        "created": 1234567890,
        "model": "gpt-4o-mini",
        "choices": [{
            "index": 0,
            "message": {
                "role": "assistant",
                "content": "Bună! Cu ce vă pot ajuta astăzi?"
            },
            "finish_reason": "stop"
        }],
        "usage": {
            "prompt_tokens": 100,
            "completion_tokens": 20,
            "total_tokens": 120
        }
    }


@pytest.fixture
def mock_appointment_response():
    """Mock AI response with appointment data"""
    return """Am înregistrat programarea dumneavoastră!

[PROGRAMARE: nume="Maria Test", telefon="N/A", email="maria@test.ro", serviciu="Tuns femei", data="2026-01-25", ora="14:00"]

✅ Programare confirmată! Veți primi email de confirmare."""
