from typing import List, Optional
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services import ClientService, AppointmentService
from app.models import AppointmentStatus
from app.auth import verify_client_key
from app.utils.logger import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/api", tags=["appointments"])



class AppointmentResponse(BaseModel):
    id: str
    client_id: str
    customer: dict
    service: str
    date: str
    time: str
    status: str
    calendar_event_id: Optional[str]
    created_at: str



@router.get("/appointments/{client_id}")
async def get_appointments(
    client_id: str,
    start_date: Optional[date] = Query(None, description="Filter from date"),
    end_date: Optional[date] = Query(None, description="Filter to date"),
    status: Optional[str] = Query(None, description="Filter by status"),
    limit: int = Query(100, le=500),
    db: AsyncSession = Depends(get_db),
    _: bool = Depends(verify_client_key)
):
    client_svc = ClientService(db)
    client = await client_svc.get_client(client_id)
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")

    apt_svc = AppointmentService(db)
    appointments = await apt_svc.get_client_appointments(
        client_id=client_id,
        from_date=start_date,
        to_date=end_date,
        status=status,
        limit=limit
    )

    return {
        "client_id": client_id,
        "count": len(appointments),
        "appointments": [apt.to_dict() for apt in appointments]
    }


@router.get("/appointments/{client_id}/today")
async def get_today_appointments(
    client_id: str,
    db: AsyncSession = Depends(get_db),
    _: bool = Depends(verify_client_key)
):
    client_svc = ClientService(db)
    client = await client_svc.get_client(client_id)
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")

    apt_svc = AppointmentService(db)
    appointments = await apt_svc.get_today_appointments(client_id)

    return {
        "client_id": client_id,
        "date": date.today().isoformat(),
        "count": len(appointments),
        "appointments": [apt.to_dict() for apt in appointments]
    }


@router.get("/appointments/{client_id}/upcoming")
async def get_upcoming_appointments(
    client_id: str,
    days: int = Query(7, le=30, description="Number of days ahead"),
    db: AsyncSession = Depends(get_db),
    _: bool = Depends(verify_client_key)
):
    client_svc = ClientService(db)
    client = await client_svc.get_client(client_id)
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")

    apt_svc = AppointmentService(db)
    appointments = await apt_svc.get_upcoming_appointments(client_id, days=days)

    return {
        "client_id": client_id,
        "days": days,
        "count": len(appointments),
        "appointments": [apt.to_dict() for apt in appointments]
    }


@router.post("/appointments/{appointment_id}/cancel")
async def cancel_appointment(
    appointment_id: str,
    client_id: str = Query(..., description="Client ID that owns this appointment"),
    reason: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    _: bool = Depends(verify_client_key)
):
    apt_svc = AppointmentService(db)

    appointment = await apt_svc.get_appointment(appointment_id)
    if not appointment:
        raise HTTPException(status_code=404, detail="Appointment not found")
    if appointment.client_id != client_id:
        # Return 404 rather than 403 to avoid leaking that the appointment exists
        raise HTTPException(status_code=404, detail="Appointment not found")

    success = await apt_svc.cancel_appointment(appointment_id, reason)
    if not success:
        raise HTTPException(status_code=404, detail="Appointment not found")

    return {
        "status": "cancelled",
        "appointment_id": appointment_id
    }


@router.post("/appointments/{appointment_id}/complete")
async def complete_appointment(
    appointment_id: str,
    client_id: str = Query(..., description="Client ID that owns this appointment"),
    db: AsyncSession = Depends(get_db),
    _: bool = Depends(verify_client_key)
):
    apt_svc = AppointmentService(db)

    appointment = await apt_svc.get_appointment(appointment_id)
    if not appointment:
        raise HTTPException(status_code=404, detail="Appointment not found")
    if appointment.client_id != client_id:
        raise HTTPException(status_code=404, detail="Appointment not found")

    success = await apt_svc.complete_appointment(appointment_id)
    if not success:
        raise HTTPException(status_code=404, detail="Appointment not found")

    return {
        "status": "completed",
        "appointment_id": appointment_id
    }
