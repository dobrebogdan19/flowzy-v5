"""
FlowzyAI v5.0 - Chat Router
FIXED: Sessions persist in PostgreSQL via SessionService
"""

import asyncio
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db, get_db_session
from app.models import Client
from app.services import (
    ClientService, UsageService, AppointmentService,
    get_ai_service, get_calendar_service
)
from app.services.session_service import SessionService
from app.utils.logger import get_logger, LogContext

logger = get_logger(__name__)
router = APIRouter(prefix="/api", tags=["chat"])


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: Optional[str] = None


class ChatResponse(BaseModel):
    success: bool
    message: str
    session_id: str
    bot_name: str
    appointment_created: bool = False
    appointment_details: Optional[dict] = None


async def cleanup_expired_sessions():
    """Clean up expired sessions from DB — runs every hour"""
    while True:
        try:
            async with get_db_session() as db:
                svc = SessionService(db)
                await svc.cleanup_expired()
        except Exception as e:
            logger.error(f"Session cleanup error: {e}")
        await asyncio.sleep(3600)


@router.post("/chat/{client_id}", response_model=ChatResponse)
async def chat(
    client_id: str,
    request: ChatRequest,
    http_request: Request,
    db: AsyncSession = Depends(get_db)
):
    with LogContext(client_id=client_id, endpoint="/chat"):
        client_svc = ClientService(db)
        client = await client_svc.get_active_client(client_id)

        if not client:
            raise HTTPException(status_code=404, detail="Client not found or inactive")

        usage_svc = UsageService(db)

        client_ip = http_request.client.host if http_request.client else "unknown"
        rate_ok, rate_msg = await usage_svc.check_rate_limit(client_id)
        if not rate_ok:
            return ChatResponse(success=False, message=rate_msg, session_id="", bot_name=client.bot_name)

        is_spam, spam_msg = await usage_svc.check_spam(client_id, request.message)
        if is_spam:
            return ChatResponse(success=False, message=spam_msg, session_id="", bot_name=client.bot_name)

        allowed, used, limit = await usage_svc.check_message_limit(client_id, client.message_limit)
        if not allowed:
            return ChatResponse(
                success=False,
                message=f"Limita de {limit} mesaje pe lună a fost atinsă. Contactați administratorul pentru upgrade.",
                session_id="", bot_name=client.bot_name
            )

        session_svc = SessionService(db)
        session_id, history = await session_svc.get_or_create(client_id, request.session_id)

        ai_service = get_ai_service()

        available_days = None
        if "calendar" in client.features:
            calendar_svc = get_calendar_service(client)
            available_days = await calendar_svc.get_next_available_days(5)

        system_prompt = ai_service.build_system_prompt(client, available_days)

        messages = [{"role": "system", "content": system_prompt}]
        for msg in history[-10:]:
            messages.append(msg)
        messages.append({"role": "user", "content": request.message})

        ai_response, metadata = await ai_service.chat(
            messages=messages,
            max_tokens=client.token_limit,
            client_id=client_id
        )

        if "error" in metadata:
            return ChatResponse(success=False, message=ai_response, session_id=session_id, bot_name=client.bot_name)

        appointment_created = False
        appointment_details = None

        if "calendar" in client.features:
            apt_data = ai_service.parse_appointment(ai_response)
            if apt_data:
                apt_svc = AppointmentService(db)
                appointment, apt_msg = await apt_svc.create_appointment(
                    client=client, appointment_data=apt_data, session_id=session_id
                )
                if appointment:
                    appointment_created = True
                    appointment_details = appointment.to_dict()
                    ai_response = ai_service.clean_response(ai_response)
                else:
                    ai_response = apt_msg

        await session_svc.save_messages(session_id, request.message, ai_response)
        await usage_svc.increment_messages(client_id)
        await client_svc.update_last_activity(client_id)

        return ChatResponse(
            success=True, message=ai_response, session_id=session_id,
            bot_name=client.bot_name, appointment_created=appointment_created,
            appointment_details=appointment_details
        )
