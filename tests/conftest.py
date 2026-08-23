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

# T8 (D50): a fixed, valid Fernet key so every test run decrypts what it
# just encrypted - Settings() (app/config.py) fails at import time without
# one, the same way OPENAI_API_KEY already does above. Fixed, not
# regenerated per run, so a test can assert against a specific stored
# ciphertext shape without the key itself changing under it.
os.environ["CREDENTIAL_ENCRYPTION_KEY"] = "zGz8x4x1Qw3RfN0lXzq6Z0v3s1oKq8h9m2Fj7Yb5Dn0="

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


@pytest.fixture(scope="session", autouse=True)
def _dispose_app_database_engine():
    """T0.8a (D27) defense-in-depth. `app.database.engine` is a process-
    lifetime singleton, never disposed under this test client (ASGITransport
    never triggers FastAPI's lifespan, so close_db() never runs). The
    `client` fixture's monkeypatch below already stops every known call site
    from touching it during a normal run; this guarantees it is disposed
    exactly once, unconditionally, at the end of the session, so a future
    call site that bypasses that patch can't silently reintroduce the leak
    Session 18 traced to 12 zombie `pytest` processes."""
    yield
    import asyncio
    import sys
    from app.database import engine as _app_engine

    asyncio.run(_app_engine.dispose())
    print(
        "\n[T0.8a] app.database.engine disposed at session teardown (D27 safety net)",
        file=sys.stderr,
    )


@pytest_asyncio.fixture(scope="function")
async def client(db_session, db_engine, monkeypatch) -> AsyncGenerator[AsyncClient, None]:
    """Create test HTTP client"""

    # Override database dependency
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    # T0.8a (D27): a few routes (main.py's /demo/{client_id} and /gdpr/*
    # endpoints, plus calendar_service._save_token_to_db) bypass
    # Depends(get_db) entirely and open sessions directly via
    # app.database.AsyncSessionLocal -- each one does `from app.database
    # import AsyncSessionLocal` inside its own function body, so patching
    # the module attribute here is picked up by every one of them. Route
    # them through this test's own db_engine instead of the undisposed
    # module-level engine, so they participate in the same create/dispose
    # cycle as everything else in this file.
    import app.database as _db_module
    _test_sessionmaker = async_sessionmaker(
        db_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    monkeypatch.setattr(_db_module, "AsyncSessionLocal", _test_sessionmaker)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()


# =============================================================================
# EMAIL / SMTP FIXTURES
# =============================================================================

@pytest.fixture
def sent_emails():
    """T0.8c. Populated by the autouse `_fake_smtp` fixture below: one
    {"to", "subject", "body"} dict per real `smtplib.SMTP(...).send_message()`
    call this test made, in call order. `EmailService.send_confirmation()`
    retries up to 3 times on `smtplib.SMTPException` and swallows every
    outcome from its caller's side either way (returns True/False, never
    raises past `appointment_service.create_appointment()`'s own
    try/except) -- a send that fails looks identical to one that succeeds
    unless a test can force the failure and check for it. Set
    `.raise_on_send` to an exception instance (e.g. `smtplib.SMTPException`)
    to make every subsequent send in this test raise that instead of
    succeeding, until cleared back to `None`."""
    class _Recorder(list):
        raise_on_send = None
    return _Recorder()


@pytest.fixture(autouse=True)
def _fake_smtp(monkeypatch, sent_emails):
    """T0.8c. No test may open a real socket via smtplib, ever -- autouse,
    not opt-in, for the same reason T0.8a's fixes were autouse: an opt-in
    fake means the next test someone writes silently sends real mail again.

    Fakes `smtplib.SMTP`/`SMTP_SSL` themselves, not `EmailService` -- the
    real `EmailService._send_email_sync()` still runs unchanged, including
    its `with smtplib.SMTP(...) as server:` usage, its `starttls()`/`login()`/
    `send_message()` calls, its exception handling, and `send_confirmation()`'s
    `@retry` decorator. Only the socket is replaced. See D28 for why this
    seam was chosen over faking `EmailService` directly."""
    import smtplib

    class _FakeSMTP:
        def __init__(self, host=None, port=None, timeout=None, *a, **kw):
            self._host, self._port = host, port

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def starttls(self, *a, **kw):
            pass

        def login(self, user, password):
            pass

        def send_message(self, msg, *a, **kw):
            if sent_emails.raise_on_send is not None:
                raise sent_emails.raise_on_send

            part = msg.get_payload()[0] if msg.is_multipart() else msg
            body = part.get_payload(decode=True)
            if isinstance(body, bytes):
                body = body.decode(part.get_content_charset() or "utf-8")

            sent_emails.append({
                "to": msg["To"],
                "subject": msg["Subject"],
                "body": body,
            })

        def quit(self):
            pass

    monkeypatch.setattr(smtplib, "SMTP", _FakeSMTP)
    monkeypatch.setattr(smtplib, "SMTP_SSL", _FakeSMTP)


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
