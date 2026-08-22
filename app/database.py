"""
FlowzyAI v5.0 - Database Configuration
SQLAlchemy async setup with connection pooling and health checks
"""

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import text
from contextlib import asynccontextmanager
import logging

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class Base(DeclarativeBase):
    """Base class for all database models"""
    pass


def get_database_url() -> str:
    """
    Convert database URL to async format.
    SQLite: sqlite:/// -> sqlite+aiosqlite:///
    PostgreSQL: postgresql:// -> postgresql+asyncpg://
    """
    url = settings.DATABASE_URL
    
    if url.startswith("sqlite:///"):
        return url.replace("sqlite:///", "sqlite+aiosqlite:///")
    elif url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+asyncpg://")
    elif url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+asyncpg://")
    
    return url


# Create async engine
engine = create_async_engine(
    get_database_url(),
    echo=settings.DEBUG,
    # T7.1 (D48): without this, SQLAlchemy's default StatementError.__str__
    # (what `str(e)` produces on an IntegrityError/OperationalError/etc.)
    # includes the bound parameter values, not just the SQL shape. Several
    # `except Exception as e: logger.error(f"...{e}")` sites wrap inserts
    # that carry customer_name/customer_email/customer_phone
    # (appointment_service.create_appointment() and friends) - with
    # get_logger()'s namespacing fix (also this session) making that ERROR
    # output real for the first time, an unhandled DB error there would
    # have put raw customer PII in logs/errors.log. This hides parameter
    # values from both exception messages and `echo` SQL logging; the
    # statement shape (still useful for debugging which query failed)
    # stays visible.
    hide_parameters=True,
    pool_pre_ping=True,  # Check connection health before using
    # SQLite doesn't support pool settings
    **({"pool_size": settings.DB_POOL_SIZE, 
        "max_overflow": settings.DB_MAX_OVERFLOW,
        "pool_timeout": settings.DB_POOL_TIMEOUT} 
       if not settings.DATABASE_URL.startswith("sqlite") else {})
)

# Session factory
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False
)


async def init_db():
    """
    Initialize database - create all tables.
    Called on application startup.
    """
    from app.models import client, usage, appointment, session  # Import all models
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    logger.info("✅ Database initialized successfully")


async def check_db_health() -> dict:
    """
    Health check for database connection.
    Returns status and latency.
    """
    import time
    
    try:
        start = time.time()
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        latency = (time.time() - start) * 1000  # ms
        
        return {
            "status": "healthy",
            "latency_ms": round(latency, 2),
            "type": "postgresql" if "postgresql" in settings.DATABASE_URL else "sqlite"
        }
    except Exception as e:
        logger.error(f"❌ Database health check failed: {e}")
        return {
            "status": "unhealthy",
            "error": str(e)
        }


@asynccontextmanager
async def get_db_session():
    """
    Async context manager for database sessions.
    Usage:
        async with get_db_session() as session:
            result = await session.execute(query)
    """
    session = AsyncSessionLocal()
    try:
        yield session
        await session.commit()
    except Exception as e:
        await session.rollback()
        logger.error(f"❌ Database session error: {e}")
        raise
    finally:
        await session.close()


async def get_db() -> AsyncSession:
    """
    Dependency for FastAPI routes.
    Usage:
        @app.get("/")
        async def route(db: AsyncSession = Depends(get_db)):
            ...
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def close_db():
    """
    Close database connections.
    Called on application shutdown.
    """
    await engine.dispose()
    logger.info("✅ Database connections closed")
