"""
FlowzyAI v5.0 - Appointment Service
Handles appointment creation, management, and queries
FIXED: Removed duplicate methods, kept best validations from both versions
"""

from datetime import datetime, date, time, timedelta, timezone
from typing import Optional, List, Tuple
from sqlalchemy import select, update, delete, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Appointment, AppointmentStatus, Client
from app.services.calendar_service import get_calendar_service, invalidate_slots_cache
from app.services.email_service import get_email_service
from app.services.usage_service import UsageService
from app.services.session_service import SessionService
from app.utils.logger import get_logger

logger = get_logger(__name__)


class AppointmentService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_appointment(
        self, client: Client, appointment_data: dict, session_id: Optional[str] = None
    ) -> Tuple[Optional[Appointment], str]:
        client_id = client.client_id
        _lang = (client.widget_config or {}).get('language', 'ro')
        _en = _lang == 'en'
        try:
            date_str = appointment_data.get('date', '')
            time_str = appointment_data.get('time', '')
            if not date_str or not time_str:
                return (None, "Missing date or time. Please fill in all details." if _en else "Date sau oră lipsă. Vă rugăm completați toate datele.")
            try:
                apt_date = datetime.strptime(date_str, '%Y-%m-%d').date()
                apt_time = datetime.strptime(time_str, '%H:%M').time()
            except ValueError:
                return (None, "Invalid date or time format." if _en else "Format de dată sau oră invalid.")

            if apt_date < date.today():
                return (None, "Appointments cannot be made in the past. Please choose a future date." if _en else "Nu se pot face programări în trecut. Vă rugăm alegeți o dată viitoare.")

            from app.config import get_settings
            settings = get_settings()
            existing_query = select(Appointment).where(
                Appointment.client_id == client_id,
                Appointment.appointment_date == apt_date,
                Appointment.appointment_time == apt_time,
                Appointment.status != AppointmentStatus.CANCELLED.value
            )
            if "sqlite" not in settings.DATABASE_URL:
                existing_query = existing_query.with_for_update()
            result = await self.db.execute(existing_query)
            existing = result.scalar_one_or_none()
            if existing:
                invalidate_slots_cache(client_id)
                return (None, "This slot was just booked. Please choose another time." if _en else "Acest slot tocmai a fost rezervat. Vă rugăm alegeți altă oră.")

            # Duration: use explicit value from appointment_data if provided (e.g. 60 for all),
            # otherwise fall back to per-service config then global slot_duration_minutes.
            service_key = appointment_data.get('service', '').lower().strip()
            service_durations = client.service_durations or {}
            duration_minutes = appointment_data.get('duration_minutes') or next(
                (mins for k, mins in service_durations.items() if k.lower().strip() == service_key),
                client.slot_duration_minutes or 60
            )

            if 'calendar' in client.features:
                calendar_svc = get_calendar_service(client)
                is_available = await calendar_svc.is_slot_available(
                    date_str, time_str, service_duration_minutes=duration_minutes
                )
                if not is_available:
                    invalidate_slots_cache(client_id)
                    return (None, "This slot is no longer available. Please choose another time." if _en else "Acest slot nu mai este disponibil. Vă rugăm alegeți altă oră.")

            appointment = Appointment(
                appointment_id=Appointment.generate_id(),
                client_id=client_id,
                customer_name=appointment_data.get('customer_name', ''),
                customer_email=appointment_data.get('customer_email'),
                customer_phone=appointment_data.get('customer_phone'),
                service=appointment_data.get('service', ''),
                appointment_date=apt_date,
                appointment_time=apt_time,
                duration_minutes=duration_minutes,
                status=AppointmentStatus.CONFIRMED.value,
                session_id=session_id
            )
            self.db.add(appointment)
            await self.db.flush()
            logger.info(f"🎯 [{client_id}] Created appointment {appointment.appointment_id}")

            # Tag the session with customer email so GDPR erasure can find it
            if session_id and appointment.customer_email:
                try:
                    session_svc = SessionService(self.db)
                    await session_svc.tag_session_email(session_id, appointment.customer_email)
                except Exception as e:
                    logger.warning(f"⚠️ [{client_id}] Could not tag session email: {e}")

            if 'calendar' in client.features:
                try:
                    apt_data_with_duration = {**appointment_data, 'duration_minutes': duration_minutes}
                    calendar_svc = get_calendar_service(client)
                    event_id = await calendar_svc.create_event(apt_data_with_duration)
                    if event_id:
                        appointment.calendar_event_id = event_id
                        await self.db.flush()
                    else:
                        logger.warning(f"⚠️ [{client_id}] Calendar sync skipped — token invalid or expired")
                except Exception as e:
                    logger.error(f"⚠️ [{client_id}] Calendar event failed (appointment still created): {e}")

            if 'email' in client.features and appointment.customer_email:
                try:
                    email_svc = get_email_service(client)
                    email_sent = await email_svc.send_confirmation(appointment_data)
                    if email_sent:
                        appointment.confirmation_email_sent = datetime.now(timezone.utc).replace(tzinfo=None)
                        await self.db.flush()
                        usage_svc = UsageService(self.db)
                        await usage_svc.increment_emails(client_id)
                except Exception as e:
                    logger.error(f"⚠️ [{client_id}] Email failed (appointment still created): {e}")

            usage_svc = UsageService(self.db)
            await usage_svc.increment_appointments(client_id)
            return (appointment, "Appointment confirmed!" if _en else "Programare confirmată cu succes!")
        except Exception as e:
            logger.error(f"❌ [{client_id}] Error creating appointment: {e}")
            return (None, "Error creating appointment. Please try again." if _en else "Eroare la crearea programării. Vă rugăm încercați din nou.")

    async def get_appointment(self, appointment_id: str) -> Optional[Appointment]:
        result = await self.db.execute(
            select(Appointment).where(Appointment.appointment_id == appointment_id)
        )
        return result.scalar_one_or_none()

    async def get_client_appointments(
        self, client_id: str, from_date: Optional[date] = None,
        to_date: Optional[date] = None, status: Optional[str] = None, limit: int = 100
    ) -> List[Appointment]:
        query = select(Appointment).where(Appointment.client_id == client_id)
        if status:
            query = query.where(Appointment.status == status)
        if from_date:
            query = query.where(Appointment.appointment_date >= from_date)
        if to_date:
            query = query.where(Appointment.appointment_date <= to_date)
        query = query.order_by(Appointment.appointment_date, Appointment.appointment_time).limit(limit)
        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def get_today_appointments(self, client_id: str) -> List[Appointment]:
        today = date.today()
        return await self.get_client_appointments(client_id, from_date=today, to_date=today)

    async def get_upcoming_appointments(self, client_id: str, days: int = 7) -> List[Appointment]:
        today = date.today()
        end = today + timedelta(days=days)
        return await self.get_client_appointments(
            client_id, from_date=today, to_date=end, status=AppointmentStatus.CONFIRMED.value
        )

    async def get_appointments_needing_reminder(self) -> List[Appointment]:
        # TODO: implement scheduler to call this — reminder emails not sent yet
        tomorrow = date.today() + timedelta(days=1)
        result = await self.db.execute(
            select(Appointment).where(
                and_(
                    Appointment.appointment_date == tomorrow,
                    Appointment.status == AppointmentStatus.CONFIRMED.value,
                    Appointment.reminder_email_sent.is_(None),
                    Appointment.customer_email.isnot(None)
                )
            )
        )
        return list(result.scalars().all())

    async def update_status(self, appointment_id: str, new_status: AppointmentStatus) -> Optional[Appointment]:
        appointment = await self.get_appointment(appointment_id)
        if not appointment:
            return None
        appointment.status = new_status.value
        appointment.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        await self.db.flush()
        return appointment

    async def cancel_appointment(self, appointment_id: str, reason: Optional[str] = None) -> bool:
        appointment = await self.get_appointment(appointment_id)
        if not appointment:
            return False
        cal_event_id = appointment.calendar_event_id
        client_id = appointment.client_id
        appointment.status = AppointmentStatus.CANCELLED.value
        if reason:
            appointment.notes = f"Cancelled: {reason}"
        appointment.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        await self.db.flush()
        return True

    async def complete_appointment(self, appointment_id: str) -> bool:
        appointment = await self.get_appointment(appointment_id)
        if not appointment:
            return False
        appointment.status = AppointmentStatus.COMPLETED.value
        appointment.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        await self.db.flush()
        return True

    async def delete_customer_data(self, client_id: str, email: str) -> int:
        result = await self.db.execute(
            delete(Appointment).where(
                and_(Appointment.client_id == client_id, Appointment.customer_email == email)
            )
        )
        await self.db.commit()
        return result.rowcount

