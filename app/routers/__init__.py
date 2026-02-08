"""
FlowzyAI v5.0 - Routers
"""

from app.routers.health import router as health_router
from app.routers.chat import router as chat_router
from app.routers.clients import router as clients_router
from app.routers.appointments import router as appointments_router

__all__ = [
    "health_router",
    "chat_router", 
    "clients_router",
    "appointments_router"
]
