"""
FlowzyAI v5.0 - Health Router
Health check endpoints for monitoring and deployment
"""

from datetime import datetime
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db, check_db_health
from app.config import get_settings
from app.utils.logger import get_logger

logger = get_logger(__name__)
settings = get_settings()
router = APIRouter(tags=["health"])


@router.get("/")
async def root():
    """Root endpoint - basic server info"""
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "status": "running"
    }


@router.get("/health")
async def health():
    """
    Basic health check.
    
    Returns 200 if server is responding.
    Used by load balancers and container orchestrators.
    """
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat() + "Z"
    }


@router.get("/health/detailed")
async def health_detailed(db: AsyncSession = Depends(get_db)):
    """
    Detailed health check.
    
    Checks:
    - Server status
    - Database connection
    - Memory usage
    
    Returns detailed status for monitoring dashboards.
    """
    import psutil
    import sys
    
    # Database health
    db_health = await check_db_health()
    
    # Memory info
    process = psutil.Process()
    memory = process.memory_info()
    
    # Overall status
    is_healthy = db_health["status"] == "healthy"
    
    return {
        "status": "healthy" if is_healthy else "degraded",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "checks": {
            "database": db_health,
            "memory": {
                "rss_mb": round(memory.rss / 1024 / 1024, 2),
                "vms_mb": round(memory.vms / 1024 / 1024, 2)
            },
            "python": {
                "version": sys.version.split()[0]
            }
        }
    }


@router.get("/health/ready")
async def ready(db: AsyncSession = Depends(get_db)):
    """
    Readiness probe.
    
    Returns 200 only if the server is ready to accept traffic.
    Checks database connectivity.
    """
    db_health = await check_db_health()
    
    if db_health["status"] != "healthy":
        return {
            "status": "not_ready",
            "reason": "Database connection failed",
            "details": db_health
        }
    
    return {
        "status": "ready",
        "timestamp": datetime.utcnow().isoformat() + "Z"
    }


@router.get("/health/live")
async def live():
    """
    Liveness probe.
    
    Returns 200 if the server process is alive.
    Used by Kubernetes/Docker to determine if container needs restart.
    """
    return {
        "status": "alive",
        "timestamp": datetime.utcnow().isoformat() + "Z"
    }
