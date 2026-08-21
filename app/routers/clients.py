from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services import ClientService, UsageService
from app.auth import verify_admin_key, validate_client_id_shape
from app.utils.logger import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/api", tags=["clients"])



class ClientInfo(BaseModel):
    client_id: str
    business_name: str
    plan: str
    active: bool
    usage: dict


class ClientUsage(BaseModel):
    client_id: str
    plan: str
    messages: dict
    appointments: int
    emails: int
    period: str


class WidgetConfig(BaseModel):
    client_id: str
    business_name: str
    bot_name: str
    bot_avatar: str
    welcome_message: str
    primary_color: str
    header_title: str
    features: List[str]



@router.get("/widget-config/{client_id}", response_model=WidgetConfig)
async def get_widget_config(
    client_id: str,
    db: AsyncSession = Depends(get_db),
    _: str = Depends(validate_client_id_shape),
):
    """Public — no admin key required. Used by the embeddable widget."""
    client_svc = ClientService(db)
    client = await client_svc.get_active_client(client_id)

    if not client:
        raise HTTPException(status_code=404, detail="Client not found or inactive")

    widget = client.widget_config or {}

    # T0.6f Wording 1: the widget's very first message (rendered client-side,
    # before any /api/chat request) used to come from welcome_message alone,
    # which can drift from greeting_template — the wording the rest of the
    # booking flow's own greeting logic uses (app/services/ai_service.py,
    # build_system_prompt()'s greeting_template substitution). Prefer
    # greeting_template, formatted the same way, when the client's config
    # has one; fall back to welcome_message (then the hardcoded default)
    # otherwise. No client config file is edited by this — the two fields
    # already live in the same widget_config JSON.
    _greeting_template = widget.get("greeting_template", "")
    if _greeting_template:
        _welcome = (
            _greeting_template
            .replace("{bot_name}", client.bot_name)
            .replace("{business_name}", client.business_name)
        )
    else:
        _welcome = widget.get("welcome_message", "Bună ziua! Cu ce vă pot ajuta?")

    return WidgetConfig(
        client_id=client_id,
        business_name=client.business_name,
        bot_name=client.bot_name,
        bot_avatar=widget.get("bot_avatar", "🤖"),
        welcome_message=_welcome,
        primary_color=widget.get("primary_color", "#10b981"),
        header_title=widget.get("header_title", client.business_name),
        features=client.features,
    )



@router.get("/clients", response_model=List[ClientInfo])
async def list_clients(
    active_only: bool = True,
    db: AsyncSession = Depends(get_db),
    _: bool = Depends(verify_admin_key),
):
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
                "emails": usage.emails_count,
            },
        ))

    return result


@router.get("/clients/{client_id}")
async def get_client(
    client_id: str,
    db: AsyncSession = Depends(get_db),
    _admin: bool = Depends(verify_admin_key),
    _shape: str = Depends(validate_client_id_shape),
):
    client_svc = ClientService(db)
    client = await client_svc.get_client(client_id)

    if not client:
        raise HTTPException(status_code=404, detail="Client not found")

    return client.to_dict()


@router.get("/usage/{client_id}", response_model=ClientUsage)
async def get_usage(
    client_id: str,
    db: AsyncSession = Depends(get_db),
    _admin: bool = Depends(verify_admin_key),
    _shape: str = Depends(validate_client_id_shape),
):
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
        period=stats["period"],
    )


@router.post("/sync-clients")
async def sync_clients(
    db: AsyncSession = Depends(get_db),
    _: bool = Depends(verify_admin_key),
):
    client_svc = ClientService(db)
    stats = await client_svc.sync_from_folders()

    logger.info(f"📁 Client sync: {stats}")

    return {
        "status": "success",
        "created": stats["created"],
        "updated": stats["updated"],
        "skipped": stats["skipped"],
        "errors": stats["errors"],
    }


@router.get("/validate/{client_id}")
async def validate_client(
    client_id: str,
    db: AsyncSession = Depends(get_db),
    _admin: bool = Depends(verify_admin_key),
    _shape: str = Depends(validate_client_id_shape),
):
    client_svc = ClientService(db)
    result = await client_svc.validate_client_config(client_id)

    return result
