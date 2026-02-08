"""
FlowzyAI v5.0 - Appointments Router
Endpoints for managing appointments
"""

from typing import List, Optional
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services import ClientService, AppointmentService
from app.models import AppointmentStatus
from app.utils.logger import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/api", tags=["appointments"])


# =============================================================================
# SCHEMAS
# =============================================================================

class AppointmentResponse(BaseModel):
    """Appointment response schema"""
    id: str
    client_id: str
    customer: dict
    service: str
    date: str
    time: str
    status: str
    calendar_event_id: Optional[str]
    created_at: str


# =============================================================================
# ENDPOINTS
# =============================================================================

@router.get("/appointments/{client_id}")
async def get_appointments(
    client_id: str,
    start_date: Optional[date] = Query(None, description="Filter from date"),
    end_date: Optional[date] = Query(None, description="Filter to date"),
    status: Optional[str] = Query(None, description="Filter by status"),
    limit: int = Query(100, le=500),
    db: AsyncSession = Depends(get_db)
):
    """
    Get appointments for a client.
    
    Query params:
        start_date: Filter appointments from this date
        end_date: Filter appointments until this date
        status: Filter by status (pending, confirmed, cancelled, completed)
        limit: Maximum results (default 100, max 500)
    """
    # Verify client exists
    client_svc = ClientService(db)
    client = await client_svc.get_client(client_id)
    if not client:
        raise HTTPException(status_code=404, detail="Client not found")
    
    # Get appointments
    apt_svc = AppointmentService(db)
    appointments = await apt_svc.get_client_appointments(
        client_id=client_id,
        start_date=start_date,
        end_date=end_date,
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
    db: AsyncSession = Depends(get_db)
):
    """Get all appointments for today"""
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
    db: AsyncSession = Depends(get_db)
):
    """Get upcoming appointments for the next X days"""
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
    reason: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    """Cancel an appointment"""
    apt_svc = AppointmentService(db)
    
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
    db: AsyncSession = Depends(get_db)
):
    """Mark appointment as completed"""
    apt_svc = AppointmentService(db)
    
    success = await apt_svc.complete_appointment(appointment_id)
    
    if not success:
        raise HTTPException(status_code=404, detail="Appointment not found")
    
    return {
        "status": "completed",
        "appointment_id": appointment_id
    }
