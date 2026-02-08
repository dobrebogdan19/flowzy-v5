"""
FlowzyAI v5.0 - Clients Router
Handles client management endpoints
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services import ClientService, UsageService
from app.utils.logger import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/api", tags=["clients"])


# =============================================================================
# SCHEMAS
# =============================================================================

class ClientInfo(BaseModel):
    """Client info response"""
    client_id: str
    business_name: str
    plan: str
    active: bool
    usage: dict


class ClientUsage(BaseModel):
    """Client usage response"""
    client_id: str
    plan: str
    messages: dict
    appointments: int
    emails: int
    period: str


class WidgetConfig(BaseModel):
    """Widget configuration response"""
    client_id: str
    business_name: str
    bot_name: str
    bot_avatar: str
    welcome_message: str
    primary_color: str
    header_title: str
    features: List[str]


# =============================================================================
# ENDPOINTS
# =============================================================================

@router.get("/clients", response_model=List[ClientInfo])
async def list_clients(
    active_only: bool = True,
    db: AsyncSession = Depends(get_db)
):
    """
    List all clients with usage info.
    
    Query params:
        active_only: Filter to only active clients (default: True)
    """
    client_svc = ClientService(db)
    usage_svc = UsageService(db)
    
    clients = await client_svc.get_all_clients(active_only=active_only)
    
    result = []
    for client in clients:
        usage = await usage_svc.get_or_create_usage(client.client_id)
        result.append(ClientInfo(
            client_id=client.client_id,
            business_name=client.business_name,
            plan=client.plan,
            active=client.active,
            usage={
                "messages": f"{usage.messages_count}/{client.message_limit}",
                "appointments": usage.appointments_count,
                "emails": usage.emails_count
            }
        ))
    
    return result


@router.get("/clients/{client_id}")
async def get_client(
    client_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Get detailed client information"""
    client_svc = ClientService(db)
    client = await client_svc.get_client(client_id)
    
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    
    return client.to_dict()


@router.get("/usage/{client_id}", response_model=ClientUsage)
async def get_usage(
    client_id: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Get detailed usage stats for a client.
    
    Returns message count, appointments, emails for current period.
    """
    client_svc = ClientService(db)
    usage_svc = UsageService(db)
    
    client = await client_svc.get_client(client_id)
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    
    stats = await usage_svc.get_usage_stats(client_id)
    
    if "error" in stats:
        raise HTTPException(status_code=404, detail=stats["error"])
    
    return ClientUsage(
        client_id=client_id,
        plan=stats["plan"],
        messages=stats["messages"],
        appointments=stats["appointments"],
        emails=stats["emails"],
        period=stats["period"]
    )


@router.get("/widget-config/{client_id}", response_model=WidgetConfig)
async def get_widget_config(
    client_id: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Get widget configuration for embedding.
    
    Used by the chat widget to configure appearance and behavior.
    """
    client_svc = ClientService(db)
    client = await client_svc.get_active_client(client_id)
    
    if not client:
        raise HTTPException(status_code=404, detail="Client not found or inactive")
    
    widget = client.widget_config or {}
    
    return WidgetConfig(
        client_id=client_id,
        business_name=client.business_name,
        bot_name=client.bot_name,
        bot_avatar=widget.get("bot_avatar", "🤖"),
        welcome_message=widget.get("welcome_message", "Bună ziua! Cu ce vă pot ajuta?"),
        primary_color=widget.get("primary_color", "#10b981"),
        header_title=widget.get("header_title", client.business_name),
        features=client.features
    )


@router.post("/sync-clients")
async def sync_clients(db: AsyncSession = Depends(get_db)):
    """
    Manually trigger client sync from folders.
    
    Scans clients/ folder and updates database.
    Useful after adding new client folders.
    """
    client_svc = ClientService(db)
    stats = await client_svc.sync_from_folders()
    
    logger.info(f"📁 Client sync: {stats}")
    
    return {
        "status": "success",
        "created": stats["created"],
        "updated": stats["updated"],
        "skipped": stats["skipped"],
        "errors": stats["errors"]
    }


@router.get("/validate/{client_id}")
async def validate_client(
    client_id: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Validate client configuration.
    
    Returns validation errors and warnings for a client's config.
    """
    client_svc = ClientService(db)
    result = await client_svc.validate_client_config(client_id)
    
    return result
