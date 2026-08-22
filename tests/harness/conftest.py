"""
FlowzyAI v5.0 - T1 test harness fixtures (BACKEND-ROADMAP.md T1, D29)

Scoped to tests/harness/ only. This file does NOT modify tests/conftest.py -
pytest scopes conftest.py fixtures and hooks to the directory they're
collected under, so nothing here (including the postgres_only skip hook
below) affects any test outside this directory. Autouse fixtures defined in
the parent tests/conftest.py (the SMTP fake, D28; the session-teardown
engine dispose, D27) are still inherited automatically - they are not
redefined here.

DB backend selection: FLOWZY_TEST_DB_BACKEND=sqlite (default, no Docker
needed) | postgres (opt-in, requires the Postgres 16 container from T0.8 on
port 5433). See BACKEND-STATE.md's Current position for the one-paragraph
summary and D29 for why SQLite is the default.
"""
import os
from datetime import date, datetime

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from app.database import Base, get_db
from main import app

from tests.harness.fakes import OpenAIFake, CalendarFake

POSTGRES_TEST_URL = "postgresql+asyncpg://flowzy:flowzy@localhost:5433/flowzy_test"
SQLITE_TEST_URL = "sqlite+aiosqlite:///./data/test_flowzy_harness.db"


def _backend() -> str:
    return os.environ.get("FLOWZY_TEST_DB_BACKEND", "sqlite").strip().lower()


# ─── Postgres-only marker: registered here, skipped (not failed) on SQLite ──

def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "postgres_only: row-locking tests SQLite cannot prove (D2) - "
        "skipped, not failed, unless FLOWZY_TEST_DB_BACKEND=postgres",
    )


def pytest_collection_modifyitems(config, items):
    if _backend() == "postgres":
        return
    skip_pg = pytest.mark.skip(
        reason="postgres_only: SQLite silently ignores .with_for_update() "
        "(D2) - rerun with FLOWZY_TEST_DB_BACKEND=postgres"
    )
    for item in items:
        if "postgres_only" in item.keywords:
            item.add_marker(skip_pg)


# ─── DB engine / session / HTTP client, parameterized on the backend ────────

@pytest_asyncio.fixture(scope="function")
async def db_engine():
    backend = _backend()

    if backend == "postgres":
        url = POSTGRES_TEST_URL
        engine = create_async_engine(url, echo=False)
        try:
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
        except Exception as e:
            await engine.dispose()
            raise RuntimeError(
                f"FLOWZY_TEST_DB_BACKEND=postgres but could not connect to "
                f"{url}: {e!r}. Is the Postgres 16 container running on "
                f"port 5433? This is a hard failure, not a fallback - a "
                f"silent switch back to SQLite here would make the "
                f"postgres_only tests appear to run when they didn't (D2)."
            ) from e
    elif backend == "sqlite":
        url = SQLITE_TEST_URL
        engine = create_async_engine(url, echo=False)
    else:
        raise RuntimeError(
            f"FLOWZY_TEST_DB_BACKEND={backend!r} is not recognized - use "
            f"'sqlite' (default) or 'postgres'."
        )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def db_session(db_engine):
    async_session = async_sessionmaker(
        db_engine, class_=AsyncSession, expire_on_commit=False
    )
    async with async_session() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture(scope="function")
async def client(db_session, db_engine, monkeypatch):
    """Same D27 pattern as tests/conftest.py's own `client` fixture (route
    both Depends(get_db) and the handful of call sites that bypass it via a
    direct `app.database.AsyncSessionLocal` import through this test's own
    engine) - reimplemented here, against the harness's own db_engine,
    rather than modifying the shared fixture.

    T3e.5 (D41): `override_get_db` hands out a FRESH session per request
    (via `_test_sessionmaker`, built once, called fresh each time - same
    shape as the AsyncSessionLocal bypass sites below, and as production's
    own get_db(), app/database.py), commits on success and rolls back on
    exception, exactly like production. It used to `yield db_session` - the
    SAME session object for every request in a test - which works for
    sequential turns (each request finishes, including its own flush, before
    the next begins) but corrupts under two genuinely concurrent requests:
    SQLAlchemy's AsyncSession is not safe for concurrent use from two
    coroutines at once (`InvalidRequestError: Session is already flushing`,
    found investigating S27, T3e/Session 36). Per-request sessions fixed
    that AND made this fixture more faithful to how a real deployment
    actually behaves - not a testing-only accommodation.

    `db_session` itself is untouched and still available to every test for
    its own setup/assertions (`sample_client.foo = ...`, `convo.
    booking_state(db_session)`) - a separate session against the same
    `db_engine`/database, so committed writes from a request's own fresh
    session are visible to it exactly as they would be to any other
    real client reading the same database.
    """
    _test_sessionmaker = async_sessionmaker(
        db_engine, class_=AsyncSession, expire_on_commit=False
    )

    async def override_get_db():
        async with _test_sessionmaker() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = override_get_db

    import app.database as _db_module
    monkeypatch.setattr(_db_module, "AsyncSessionLocal", _test_sessionmaker)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()


# ─── OpenAI / Calendar fakes ─────────────────────────────────────────────────

@pytest.fixture
def openai_fake(monkeypatch) -> OpenAIFake:
    """Replaces AIService.client (the AsyncOpenAI instance), not
    AIService.chat - monkeypatches the already-constructed process-wide
    singleton's instance attribute, restored automatically at test teardown.
    See D29."""
    from app.services.ai_service import get_ai_service

    fake = OpenAIFake()
    ai = get_ai_service()
    monkeypatch.setattr(ai, "client", fake)
    return fake


@pytest.fixture
def freeze_today(monkeypatch):
    """T3d.5 (D38, opt-in - not autouse). Returns a callable that freezes
    date.today() to a fixed date, for both app.services.ai_service and
    app.services.appointment_service - each independently imports `date`
    from `datetime`, and appointment_service.create_appointment()'s own
    `if apt_date < date.today()` guard re-validates against the REAL
    machine clock at booking time regardless of what date a test's fixture
    data hardcodes. A harness test that books a hardcoded future date
    without freezing this stays green only until the real calendar catches
    up to that date - exactly what broke TestAfterBookingPhone (Session 34
    Finding, fixed in test_t06d_day_outcomes_and_wording.py, D38). Opt-in
    rather than autouse: most harness tests never complete a booking (or
    use calendar_fake data without comparing it to a real "today" at all),
    and S13/S14 specifically test day-outcome behavior *relative to* the
    real clock (DAY_IN_THE_PAST, DAY_OUTSIDE_WINDOW) - forcing a frozen
    clock on every harness test would risk changing what "past"/"beyond
    window" means for exactly the tests built to prove those outcomes."""
    def _freeze(frozen: date):
        class _FixedDate(date):
            @classmethod
            def today(cls):
                return frozen

        class _FixedDateTime(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(frozen.year, frozen.month, frozen.day, tzinfo=tz)

        monkeypatch.setattr("app.services.ai_service.date", _FixedDate)
        monkeypatch.setattr("app.services.appointment_service.date", _FixedDate)
        # T5 (D45): also freezes Usage.current_period()'s clock
        # (app.models.usage imports datetime independently, same shape as
        # the two `date` imports above) - needed to test calendar-month
        # period rollover with a clock the test controls, not the real
        # date.
        monkeypatch.setattr("app.models.usage.datetime", _FixedDateTime)
    return _freeze


@pytest.fixture
def calendar_fake(monkeypatch) -> CalendarFake:
    """Replaces the object get_calendar_service(client) returns.

    get_calendar_service is imported by name into TWO module namespaces
    that each call it independently: app.routers.chat (slot lookups during
    the conversation) and app.services.appointment_service (the
    is_slot_available/create_event calls made at booking time). The
    existing T0.7/T0.10/T0.6f tests only ever patched the chat.py binding,
    which is enough for them (they never inspect calendar-write behavior);
    T1's proof test does, so both bindings must be patched or the calendar
    write silently falls through to the real, uncredentialed
    CalendarService instead of this fake."""
    fake = CalendarFake()
    monkeypatch.setattr(
        "app.routers.chat.get_calendar_service", lambda client: fake
    )
    monkeypatch.setattr(
        "app.services.appointment_service.get_calendar_service", lambda client: fake
    )
    return fake


# ─── Two-tenant fixtures, real clients/ folder config ────────────────────────

def _load_client_from_folder(folder_name: str):
    from pathlib import Path
    import json
    from app.models import Client

    clients_dir = Path(__file__).resolve().parents[2] / "clients"
    folder = clients_dir / folder_name
    config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    knowledge_file = folder / "knowledge.txt"
    knowledge = knowledge_file.read_text(encoding="utf-8") if knowledge_file.exists() else ""
    return Client.from_config_dict(folder_name, config, knowledge)


@pytest_asyncio.fixture
async def two_tenant_clients(db_session):
    """Two real clients/ folder configs, loaded verbatim through
    Client.from_config_dict (app/models/client.py) - not hand-written
    fixture data. demo_professional (booking-capable: calendar+email) and
    demo_starter (chatbot only, no calendar/email features) exercise both
    plan branches. Returns (professional, starter)."""
    professional = _load_client_from_folder("demo_professional")
    starter = _load_client_from_folder("demo_starter")
    db_session.add_all([professional, starter])
    await db_session.commit()
    await db_session.refresh(professional)
    await db_session.refresh(starter)
    return professional, starter


@pytest_asyncio.fixture
async def demo_professional_en_client(db_session):
    """T2 (S4): the one English-configured (`widget_config.language == "en"`),
    booking-capable (calendar+email) client of the 8 clients/ folders -
    clients/demo_professional_en/config.json. T1a found no existing helper
    loaded folder config into a Client row; T1 built `_load_client_from_folder`
    (above) for `two_tenant_clients`, which only ever loads
    demo_professional/demo_starter. This fixture is that same helper, generalized
    to a third folder - no new loading mechanism, just one more call site."""
    client = _load_client_from_folder("demo_professional_en")
    db_session.add(client)
    await db_session.commit()
    await db_session.refresh(client)
    return client
