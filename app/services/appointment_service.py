"""
FlowzyAI v5.0 - Appointment Service
Handles appointment creation, management, and queries
FIXED: Removed duplicate methods, kept best validations from both versions
"""

from datetime import datetime, date, time, timedelta, timezone
from typing import Optional, List, Tuple
from sqlalchemy import select, update, delete, and_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception
from googleapiclient.errors import HttpError
from google.auth.exceptions import RefreshError, TransportError

from app.models import Appointment, AppointmentStatus, Client
from app.services.ai_service import _nearest_slot
from app.services.calendar_service import (
    get_calendar_service, invalidate_slots_cache, categorize_calendar_failure, is_retryable_calendar_error,
)
from app.services.email_service import get_email_service
from app.services.usage_service import UsageService
from app.services.session_service import SessionService
from app.messages import get_message
from app.utils.logger import get_logger

logger = get_logger(__name__)

# T6 (D46): the exception types a calendar call can raise, now that
# calendar_service.create_event() re-raises instead of swallowing.
_CALENDAR_EXCEPTIONS = (HttpError, RefreshError, TransportError, TimeoutError)

APPOINTMENT_RETENTION_DAYS = 730  # 24 months (D47)


# T6 (D46): retry lives here, at the call site, not decorated onto
# CalendarService.create_event() itself — CalendarFake replaces the whole
# calendar_svc object in every harness test (D29), so a decorator on one
# specific implementation would never run when a test exercises the fake,
# making retry count unprovable through the only seam this codebase tests
# calendar behaviour through. 3 attempts, exponential 1-5s backoff — the
# same numbers the old (dead) decorator declared. Only retries what
# is_retryable_calendar_error() says is worth retrying; a permanently
# non-retryable failure (revoked token, HttpError 401/403) is attempted
# once, not three times.
@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=5),
    retry=retry_if_exception(is_retryable_calendar_error),
    reraise=True,
)
async def _create_calendar_event_with_retry(calendar_svc, appointment_data: dict) -> Optional[str]:
    return await calendar_svc.create_event(appointment_data)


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
                return (None, get_message("APPOINTMENT_MISSING_DATE_TIME", "en" if _en else "ro"))
            try:
                apt_date = datetime.strptime(date_str, '%Y-%m-%d').date()
                apt_time = datetime.strptime(time_str, '%H:%M').time()
            except ValueError:
                return (None, get_message("APPOINTMENT_INVALID_DATE_FORMAT", "en" if _en else "ro"))

            if apt_date < date.today():
                return (None, get_message("APPOINTMENT_DATE_IN_PAST", "en" if _en else "ro"))

            # T3e.5 (D41): fast-path existence check only — no .with_for_update().
            # A lock cannot serialize two requests that both find zero rows here
            # (the exact double-booking case: neither has anything to lock), so
            # it never actually prevented the race it looked like it guarded
            # against (proved directly against real Postgres, T3e/Session 36).
            # The real guarantee is migration 008's partial unique index on
            # (client_id, appointment_date, appointment_time) WHERE status !=
            # 'cancelled' — the database rejects the loser's INSERT outright;
            # caught below as an IntegrityError. This check just avoids paying
            # for a doomed insert (calendar call, email, etc.) in the common,
            # non-race case where the slot was already taken well before this
            # request arrived.
            existing_query = select(Appointment).where(
                Appointment.client_id == client_id,
                Appointment.appointment_date == apt_date,
                Appointment.appointment_time == apt_time,
                Appointment.status != AppointmentStatus.CANCELLED.value
            )
            result = await self.db.execute(existing_query)
            existing = result.scalar_one_or_none()
            if existing:
                invalidate_slots_cache(client_id)
                return (None, get_message("APPOINTMENT_SLOT_JUST_BOOKED", "en" if _en else "ro"))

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
                try:
                    is_available = await calendar_svc.is_slot_available(
                        date_str, time_str, service_duration_minutes=duration_minutes
                    )
                except Exception as e:
                    # T6 (D46): is_slot_available() itself never raises for a
                    # calendar failure today (get_busy_slots swallows and
                    # returns [] internally) — this only fires for a genuinely
                    # unexpected local bug. Logged with its category anyway,
                    # then re-raised unchanged into the outer except below,
                    # which still aborts the booking with no row created and
                    # the same generic message as before. Behaviour
                    # unchanged; only the log line is new.
                    logger.error(
                        f"❌ [{client_id}] is_slot_available failed "
                        f"({categorize_calendar_failure(e) if isinstance(e, _CALENDAR_EXCEPTIONS) else type(e).__name__}): {e}"
                    )
                    raise
                if not is_available:
                    invalidate_slots_cache(client_id)
                    return (None, get_message("APPOINTMENT_SLOT_NO_LONGER_AVAILABLE", "en" if _en else "ro"))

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
            try:
                # A SAVEPOINT (begin_nested), not a plain flush — a bare
                # `self.db.rollback()` on IntegrityError would roll back the
                # WHOLE session and unconditionally expire every object it
                # already tracks (SQLAlchemy does this regardless of
                # expire_on_commit — that flag only governs commit), including
                # the `client` object chat.py loaded before ever calling this
                # method and keeps using afterward (e.g. `client.bot_name` in
                # its own response). Under AsyncSession, touching an expired
                # attribute outside an explicit `await session.refresh(...)`
                # raises MissingGreenlet, not a silent reload - confirmed
                # directly this way while building S27 (T3e.5). A savepoint
                # rolls back only this insert (add() included, so a failed
                # attempt doesn't leave a half-pending object behind either);
                # the rest of the session, including `client`, is untouched.
                async with self.db.begin_nested():
                    self.db.add(appointment)
                    await self.db.flush()
            except IntegrityError:
                # T3e.5 (D41): the real double-booking guard — migration 008's
                # partial unique index rejected this insert because another
                # request won the race for the identical slot between our
                # existence check above and this flush. The loser gets the
                # same reply as picking an already-taken time mid-conversation
                # (TIME_REQUESTED_TAKEN), not a raw error. `nearest` is
                # computed from the day's known slots (passed through from
                # chat.py's own booking_state["day_slots"] — the same list the
                # customer was already shown), excluding the exact time that
                # just lost the race, since that slot's own staleness is what
                # caused the race in the first place.
                invalidate_slots_cache(client_id)
                known_slots = [
                    s for s in appointment_data.get('day_slots', []) if s != time_str
                ]
                nearest = _nearest_slot(time_str, known_slots)
                if nearest:
                    return (None, get_message("TIME_REQUESTED_TAKEN", "en" if _en else "ro").format(
                        time=time_str, nearest=nearest,
                    ))
                return (None, get_message("APPOINTMENT_SLOT_JUST_BOOKED", "en" if _en else "ro"))
            logger.info(f"🎯 [{client_id}] Created appointment {appointment.appointment_id}")

            # Tag the session with customer email so GDPR erasure can find it
            if session_id and appointment.customer_email:
                try:
                    session_svc = SessionService(self.db)
                    await session_svc.tag_session_email(session_id, appointment.customer_email)
                except Exception as e:
                    logger.warning(f"⚠️ [{client_id}] Could not tag session email: {e}")

            if 'calendar' in client.features:
                # T6 (D46): keep the row, mark it, notify the owner — do not
                # fail the booking. The customer has already been told it's
                # confirmed by this point; retracting that is worse than a
                # row the business can act on. Two ways this branch fails:
                # create_event() raises (after retries, for a retryable
                # failure, or immediately for a non-retryable one), or it
                # returns falsy with no exception at all (no valid token from
                # the start — Shape A, D46 addition 1 — the more serious of
                # the two because nothing else in this codebase signals it).
                failure_category = None
                try:
                    apt_data_with_duration = {**appointment_data, 'duration_minutes': duration_minutes}
                    calendar_svc = get_calendar_service(client)
                    event_id = await _create_calendar_event_with_retry(calendar_svc, apt_data_with_duration)
                    if event_id:
                        appointment.calendar_event_id = event_id
                        await self.db.flush()
                    else:
                        failure_category = "revoked_token"
                        logger.warning(f"⚠️ [{client_id}] Calendar sync skipped — token invalid or expired")
                except _CALENDAR_EXCEPTIONS as e:
                    failure_category = categorize_calendar_failure(e)
                    logger.error(
                        f"⚠️ [{client_id}] Calendar event failed after retries "
                        f"({failure_category}, appointment still created): {e}"
                    )
                except Exception as e:
                    failure_category = "server_error"
                    logger.error(
                        f"⚠️ [{client_id}] Calendar event failed "
                        f"(unexpected {type(e).__name__}, appointment still created): {e}"
                    )

                if failure_category:
                    appointment.calendar_sync_failed_at = datetime.now(timezone.utc).replace(tzinfo=None)
                    await self.db.flush()
                    try:
                        await self._notify_owner_calendar_sync_failed(client, appointment, failure_category)
                    except Exception as e:
                        logger.error(f"⚠️ [{client_id}] Owner calendar-sync-failed alert could not be sent: {e}")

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
            return (None, get_message("APPOINTMENT_CREATION_ERROR_GENERIC", "en" if _en else "ro"))

    async def _notify_owner_calendar_sync_failed(
        self, client: Client, appointment: Appointment, failure_category: str
    ) -> None:
        """T6 (D46): tells the business owner a confirmed booking never
        reached their Google Calendar. Same seam as D45's quota alerts —
        EmailService.send_owner_alert() to client.contact['email'] — not a
        second sending path. The customer's own confirmation is unchanged;
        this is the only place that knows the sync failed."""
        owner_email = (client.contact or {}).get("email")
        if not owner_email:
            logger.warning(f"⚠️ [{client.client_id}] No owner contact email — cannot send calendar-sync-failed alert")
            return

        language = (client.widget_config or {}).get("language", "ro")
        lang = language if language == "en" else "ro"
        reason_key = {
            "revoked_token": "CALENDAR_FAILURE_REASON_REVOKED_TOKEN",
            "timeout": "CALENDAR_FAILURE_REASON_TIMEOUT",
            "server_error": "CALENDAR_FAILURE_REASON_SERVER_ERROR",
        }[failure_category]
        reason = get_message(reason_key, lang)

        body = get_message("OWNER_CALENDAR_SYNC_FAILED", lang).format(
            customer_name=appointment.customer_name,
            customer_email=appointment.customer_email or "",
            service=appointment.service,
            date=appointment.appointment_date.isoformat(),
            time=appointment.appointment_time.strftime("%H:%M"),
            appointment_id=appointment.appointment_id,
            reason=reason,
        )
        subject = get_message("OWNER_CALENDAR_SYNC_FAILED_SUBJECT", lang).format(
            business_name=client.business_name,
        )

        email_svc = get_email_service(client)
        await email_svc.send_owner_alert(owner_email, subject, body)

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

    async def delete_old_appointments(self) -> int:
        """D47: 24 months from appointment_date, across all tenants - a plain
        conditional DELETE, same concurrency-safety reasoning as
        SessionService.cleanup_expired() (D47): re-running it, including
        concurrently from another worker, only ever removes rows already
        past the cutoff."""
        cutoff = date.today() - timedelta(days=APPOINTMENT_RETENTION_DAYS)
        result = await self.db.execute(
            delete(Appointment).where(Appointment.appointment_date < cutoff)
        )
        count = result.rowcount
        if count > 0:
            await self.db.commit()
            logger.info(f"🧹 Retention cleanup: deleted {count} appointments older than {APPOINTMENT_RETENTION_DAYS} days")
        return count

