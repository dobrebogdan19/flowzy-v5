"""
FlowzyAI v5.0 - Calendar Service
Handles Google Calendar integration with retry logic and timezone support
"""

import pickle
import json
import asyncio
from pathlib import Path
from datetime import datetime, timedelta, date
from typing import Optional, List, Dict, Any
from concurrent.futures import ThreadPoolExecutor

from app.models import Client
from app.config import get_settings
from app.utils.logger import get_logger
from app.utils.crypto import DECRYPTION_FAILED

logger = get_logger(__name__)
settings = get_settings()

_calendar_cache: Dict[str, dict] = {}
_CACHE_TTL_SECONDS = 3600

# Short-lived cache for get_next_available_days results — avoids repeated sequential API calls
# during the same conversation (every collecting turn re-fetches calendar). TTL = 5 minutes.
_slots_cache: Dict[str, dict] = {}
_SLOTS_CACHE_TTL_SECONDS = 300


def invalidate_slots_cache(client_id: str) -> None:
    """Remove all slots cache entries for a client (call on booking conflict)."""
    keys_to_delete = [k for k in _slots_cache if k.startswith(f"{client_id}:")]
    for k in keys_to_delete:
        del _slots_cache[k]

# Thread pool for blocking Google API calls
executor = ThreadPoolExecutor(max_workers=4)

# Try to import Google Calendar libraries
try:
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    from google.auth.exceptions import RefreshError, TransportError
    GCAL_AVAILABLE = True
except ImportError:
    GCAL_AVAILABLE = False
    logger.warning("⚠️ Google Calendar libraries not installed")


# T6 (D46): verified against the installed googleapiclient/google-auth
# packages (not from memory) — see D46 for the exact source read. A revoked
# or permanently-invalid token (HttpError 401/403, or RefreshError whose own
# `.retryable` is False) will not succeed on a second attempt; retrying it
# three times just delays the same outcome. Everything else (a timeout, a
# transient 5xx/429, or a RefreshError the token endpoint itself flagged
# retryable) is worth retrying.
_RETRYABLE_HTTP_STATUSES = {429, 500, 502, 503, 504}


def is_retryable_calendar_error(exc: BaseException) -> bool:
    if GCAL_AVAILABLE and isinstance(exc, HttpError):
        status = getattr(exc.resp, "status", None)
        return status in _RETRYABLE_HTTP_STATUSES
    if GCAL_AVAILABLE and isinstance(exc, RefreshError):
        return bool(getattr(exc, "retryable", False))
    if isinstance(exc, TimeoutError):
        return True
    if GCAL_AVAILABLE and isinstance(exc, TransportError):
        return True
    return False


def categorize_calendar_failure(exc: BaseException) -> str:
    """Maps a raised calendar exception to one of the three owner-facing
    reason categories (app.messages CALENDAR_FAILURE_REASON_*). Where two
    real failure modes cannot be told apart (a revoked token and a token
    refresh failure both surface as RefreshError, or as HttpError 401/403
    if the token looked valid but Google rejected it mid-call), they share
    the same category on purpose rather than inventing a distinction the
    exception itself doesn't carry."""
    if GCAL_AVAILABLE and isinstance(exc, HttpError):
        status = getattr(exc.resp, "status", None)
        if status in (401, 403):
            return "revoked_token"
        return "server_error"
    if GCAL_AVAILABLE and isinstance(exc, RefreshError):
        return "revoked_token"
    if isinstance(exc, TimeoutError):
        return "timeout"
    if GCAL_AVAILABLE and isinstance(exc, TransportError):
        return "timeout"
    return "server_error"

# Timezone handling
try:
    from zoneinfo import ZoneInfo
    ROMANIA_TZ = ZoneInfo("Europe/Bucharest")
except ImportError:
    import pytz
    ROMANIA_TZ = pytz.timezone("Europe/Bucharest")


class CalendarService:
    """
    Service for Google Calendar operations.
    Handles:
    - Authentication and token management
    - Availability checking
    - Event creation with retry logic
    - Timezone handling (DST aware)
    """
    
    SCOPES = ['https://www.googleapis.com/auth/calendar.events']
    
    def __init__(self, client: Client):
        self.client = client
        self.client_id = client.client_id
        self.service = None
        self.work_hours = self._parse_schedule(client.schedule)
        
        # Load Google token
        if GCAL_AVAILABLE:
            self._authenticate()
    
    def _parse_schedule(self, schedule: Optional[dict]) -> dict:
        """Parse schedule from config to internal format"""
        if not schedule:
            # Default: Mon-Fri 9-18
            return {0: (9, 18), 1: (9, 18), 2: (9, 18), 3: (9, 18), 4: (9, 18), 5: None, 6: None}
        
        day_map = {
            'monday': 0, 'tuesday': 1, 'wednesday': 2, 'thursday': 3,
            'friday': 4, 'saturday': 5, 'sunday': 6
        }
        
        work_hours = {i: None for i in range(7)}
        
        for day_name, hours in schedule.items():
            day_num = day_map.get(day_name.lower())
            if day_num is not None and hours:
                if hours.get('start') is not None and hours.get('end') is not None:
                    # Integer format: {"start": 9, "end": 18}
                    work_hours[day_num] = (int(hours['start']), int(hours['end']))
                elif hours.get('open') is not None and hours.get('close') is not None:
                    # String format: {"open": "09:00", "close": "18:00"}
                    work_hours[day_num] = (
                        int(str(hours['open']).split(':')[0]),
                        int(str(hours['close']).split(':')[0])
                    )
        
        return work_hours
    
    def _save_token_to_db(self, creds) -> None:
        """Serialize token and persist to client.google_token column (survives redeploys)."""
        try:
            import asyncio
            from app.database import AsyncSessionLocal
            from sqlalchemy import update
            from app.models import Client as ClientModel

            token_json = creds.to_json()

            async def _write():
                async with AsyncSessionLocal() as session:
                    await session.execute(
                        update(ClientModel)
                        .where(ClientModel.client_id == self.client_id)
                        .values(google_token=token_json)
                    )
                    await session.commit()

            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    asyncio.ensure_future(_write())
                else:
                    loop.run_until_complete(_write())
            except RuntimeError:
                asyncio.run(_write())

        except Exception as e:
            logger.warning(f"⚠️ [{self.client_id}] Could not persist token to DB: {e}")

    def _authenticate(self):
        """Authenticate with Google Calendar.

        Token loading priority:
          1. client.google_token DB column (survives Railway redeploys)
          2. Pickle file fallback (local dev)
        After any successful auth the token is written back to both locations.
        """
        token_file = Path(settings.GOOGLE_TOKEN_PATH) / f"token_{self.client_id}.pickle"

        creds = None

        # T8 (D50): the EncryptedText column returns this sentinel, not the
        # real token, when the stored value was encrypted but couldn't be
        # decrypted (wrong key or corrupted data). Checked explicitly so the
        # log line below says why, directly - without this check the same
        # outcome is still reached (json.loads()/pickle.loads() on the
        # sentinel both raise, caught by the except below, creds stays
        # None), just via two extra caught exceptions and a less specific
        # message.
        if self.client.google_token == DECRYPTION_FAILED:
            logger.error(
                f"❌ [{self.client_id}] Stored Google Calendar token could not "
                f"be decrypted (wrong key or corrupted data) - treating as no "
                f"valid credentials."
            )
        # 1. Try DB-stored token first (hex-encoded pickle bytes)
        elif self.client.google_token:
            try:
                raw = self.client.google_token
                try:
                    from google.oauth2.credentials import Credentials as GoogleCredentials
                    creds = GoogleCredentials.from_authorized_user_info(json.loads(raw))
                except Exception:
                    creds = pickle.loads(bytes.fromhex(raw))
                logger.debug(f"📂 Loaded token from DB for {self.client_id}")
            except Exception as e:
                logger.warning(f"⚠️ [{self.client_id}] DB token load failed, trying pickle: {e}")
                creds = None

        # 2. Fallback to pickle file (local dev)
        if creds is None and token_file.exists():
            try:
                with open(token_file, 'rb') as f:
                    creds = pickle.load(f)
                logger.debug(f"📂 Loaded token from pickle for {self.client_id}")
            except Exception as e:
                logger.error(f"❌ Error loading pickle token for {self.client_id}: {e}")

        # Refresh expired token
        if creds and not creds.valid and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
                # Persist refreshed token to both locations
                self._save_token_to_db(creds)
                with open(token_file, 'wb') as f:
                    pickle.dump(creds, f)
                logger.info(f"🔄 Token refreshed for {self.client_id}")
            except RefreshError as e:
                # T6 (D46): the token endpoint itself rejected the refresh —
                # verified via google.oauth2._client._handle_error_response,
                # this is what a revoked/invalid_grant refresh token raises.
                # `.retryable` distinguishes a dead grant from a transient
                # token-endpoint error, but either way self.service stays
                # unset here — a future call retries authentication from
                # scratch, not this refresh attempt.
                logger.error(
                    f"❌ [{self.client_id}] Token refresh rejected (revoked/expired, "
                    f"retryable={getattr(e, 'retryable', False)}): {e}"
                )
                creds = None
            except TransportError as e:
                logger.error(f"❌ [{self.client_id}] Token refresh failed (network/timeout): {e}")
                creds = None
            except Exception as e:
                logger.error(f"❌ [{self.client_id}] Token refresh failed (unexpected {type(e).__name__}): {e}")
                creds = None

        if not creds or not creds.valid:
            logger.warning(f"⚠️ No valid credentials for {self.client_id} - calendar disabled")
            return

        # Build service
        try:
            self.service = build('calendar', 'v3', credentials=creds)
            logger.debug(f"✅ Calendar ready for {self.client_id}")
        except Exception as e:
            logger.error(f"❌ Calendar build failed for {self.client_id}: {e}")
    
    def _get_tz_offset(self, dt: datetime) -> str:
        """Get timezone offset for Romania (DST aware)"""
        try:
            if hasattr(ROMANIA_TZ, 'localize'):
                local_dt = ROMANIA_TZ.localize(dt)
            else:
                local_dt = dt.replace(tzinfo=ROMANIA_TZ)
            offset = local_dt.strftime('%z')
            return f"{offset[:3]}:{offset[3:]}"
        except:
            return "+02:00"
    
    async def get_busy_slots(self, date_str: str, calendar_id: str = 'primary') -> Optional[List[tuple]]:
        """
        Get busy time ranges from calendar for a specific date.

        Args:
            date_str: Date in YYYY-MM-DD format
            calendar_id: Google Calendar ID

        Returns:
            List of (start_minutes, end_minutes) tuples (minutes since
            midnight) — possibly empty, meaning the check ran and genuinely
            found nothing booked. None if availability could not be
            determined at all (no valid token, or the read itself failed) —
            T6.5 (D49): distinct from [] on purpose. Before this, both cases
            returned [], which get_available_slots() read as "nothing is
            booked" and computed every working hour as free (D46's Shape A
            Finding, left open at T6).
        """
        if not self.service:
            logger.warning(
                f"⚠️ [{self.client_id}] No valid calendar token — cannot "
                f"determine busy events for {date_str}"
            )
            return None

        try:
            date_obj = datetime.strptime(date_str, '%Y-%m-%d')
            tz_offset = self._get_tz_offset(date_obj)

            start_datetime = f"{date_str}T00:00:00{tz_offset}"
            end_datetime = f"{date_str}T23:59:59{tz_offset}"

            # Run in thread pool to avoid blocking
            loop = asyncio.get_event_loop()
            events_result = await loop.run_in_executor(
                executor,
                lambda: self.service.events().list(
                    calendarId=calendar_id,
                    timeMin=start_datetime,
                    timeMax=end_datetime,
                    singleEvents=True,
                    orderBy='startTime'
                ).execute()
            )

            busy_ranges = []
            for event in events_result.get('items', []):
                start = event['start'].get('dateTime', event['start'].get('date'))
                end = event['end'].get('dateTime', event['end'].get('date'))
                if 'T' in start and 'T' in end:
                    sh = int(start.split('T')[1].split(':')[0])
                    sm = int(start.split('T')[1].split(':')[1])
                    eh = int(end.split('T')[1].split(':')[0])
                    em = int(end.split('T')[1].split(':')[1])
                    busy_ranges.append((sh * 60 + sm, eh * 60 + em))

            return busy_ranges

        except (HttpError, RefreshError, TransportError, TimeoutError) as e:
            # T6.5 (D49): was `return []` — the read itself failed, which is
            # "couldn't determine", not "determined and found nothing busy".
            category = categorize_calendar_failure(e)
            logger.error(
                f"❌ [{self.client_id}] Calendar availability check failed "
                f"({category}, {type(e).__name__}) for {date_str}: {e}"
            )
            return None
        except Exception as e:
            logger.error(f"❌ [{self.client_id}] Error checking calendar ({type(e).__name__}): {e}")
            return None

    async def get_available_slots(self, date_str: str, calendar_id: str = 'primary',
                                   service_duration_minutes: int = None) -> Optional[List[str]]:
        """
        Get available time slots for a specific date.

        Args:
            date_str: Date in YYYY-MM-DD format
            calendar_id: Google Calendar ID
            service_duration_minutes: Duration of the service; overrides global slot_duration_minutes (FIX 2)

        Returns:
            List of available times in HH:MM format, stepped by
            slot_duration_minutes — possibly empty (a genuinely fully-booked
            or closed day). None if get_busy_slots() could not determine
            busy events at all (T6.5/D49) — never computed as "everything
            free" in that case.
        """
        try:
            target_date = datetime.strptime(date_str, '%Y-%m-%d')
            weekday = target_date.weekday()

            # Check if it's a working day — a determined fact from client.schedule,
            # not a calendar read, so this stays [] (not None) either way.
            if weekday not in self.work_hours or self.work_hours[weekday] is None:
                return []

            start_h, end_h = self.work_hours[weekday]
            # step = how often slots appear (slot_duration_minutes from config)
            # busy_duration = how long the service actually takes (blocks calendar)
            step = getattr(self.client, 'slot_duration_minutes', None) or 60
            busy_duration = service_duration_minutes or step
            busy_ranges = await self.get_busy_slots(date_str, calendar_id)
            if busy_ranges is None:
                return None

            available = []
            slot_start = start_h * 60
            day_end = end_h * 60

            while slot_start + busy_duration <= day_end:
                slot_end = slot_start + busy_duration
                is_busy = any(
                    slot_start < b_end and slot_end > b_start
                    for b_start, b_end in busy_ranges
                )
                if not is_busy:
                    h, m = divmod(slot_start, 60)
                    available.append(f"{h:02d}:{m:02d}")
                slot_start += step

            return available

        except Exception as e:
            logger.error(f"❌ [{self.client_id}] Error getting slots: {e}")
            return []
    
    async def get_next_available_days(self, num_days: int = 5,
                                        service_duration_minutes: int = None) -> Optional[List[dict]]:
        """
        Get the next X days with available slots, starting from today (FIX 10).
        Today's past slots are filtered out.

        Args:
            service_duration_minutes: Per-service duration for slot calculation (FIX 2)

        Returns:
            List of dicts with date info and available slots. None if
            availability could not be determined for a day inside the
            scanned window (T6.5/D49) — self.service is fixed for this
            object's lifetime, so a dead token fails identically on every
            date; the first None from get_available_slots() aborts the scan
            rather than returning a partial list that looks complete. Not
            cached — a dead token today may be a fixed one in 5 minutes.
        """
        # Cache per (client_id, num_days, duration) — avoids repeated sequential API calls
        # during the same conversation. Multiple collecting turns would otherwise each
        # trigger 7+ sequential Google Calendar calls (timeout risk).
        _cache_key = f"{self.client_id}:{num_days}:{service_duration_minutes}"
        _now_ts = datetime.now().timestamp()
        _cached = _slots_cache.get(_cache_key)
        if _cached and (_now_ts - _cached["ts"]) < _SLOTS_CACHE_TTL_SECONDS:
            logger.debug(f"[{self.client_id}] Slots cache HIT ({_cache_key})")
            return _cached["days"]

        available_days = []
        now = datetime.now()
        now_minutes = now.hour * 60 + now.minute
        current = now.replace(hour=0, minute=0, second=0, microsecond=0)
        checked = 0
        max_checks = 30

        day_names = ['luni', 'marți', 'miercuri', 'joi', 'vineri', 'sâmbătă', 'duminică']
        month_names = ['', 'ianuarie', 'februarie', 'martie', 'aprilie', 'mai',
                      'iunie', 'iulie', 'august', 'septembrie', 'octombrie',
                      'noiembrie', 'decembrie']

        while len(available_days) < num_days and checked < max_checks:
            checked += 1
            weekday = current.weekday()

            if weekday in self.work_hours and self.work_hours[weekday] is not None:
                date_str = current.strftime('%Y-%m-%d')
                slots = await self.get_available_slots(date_str, service_duration_minutes=service_duration_minutes)

                if slots is None:
                    # T6.5 (D49): can't verify this date — don't return a
                    # list that silently omits it (looks like "full") or
                    # includes fabricated slots. Abort the whole scan.
                    logger.warning(
                        f"⚠️ [{self.client_id}] Availability undetermined for "
                        f"{date_str} — aborting get_next_available_days"
                    )
                    return None

                # For today, filter slots that are already in the past
                if current.date() == now.date():
                    slots = [s for s in slots
                             if int(s.split(':')[0]) * 60 + int(s.split(':')[1]) > now_minutes]

                if slots:
                    available_days.append({
                        'date': date_str,
                        'day_name': day_names[weekday],
                        'day': current.day,
                        'month': month_names[current.month],
                        'slots': slots
                    })

            current += timedelta(days=1)

        _slots_cache[_cache_key] = {"days": available_days, "ts": _now_ts}
        return available_days

    async def is_slot_available(self, date_str: str, time_str: str, calendar_id: str = 'primary',
                                 service_duration_minutes: int = None) -> Optional[bool]:
        """Check if a specific slot is available (FIX 2: uses service_duration_minutes).

        Returns None (T6.5/D49) if availability could not be determined —
        callers must not treat that as either True or False; a booking
        cannot be safely created into an unverified slot."""
        available = await self.get_available_slots(date_str, calendar_id, service_duration_minutes)
        if available is None:
            return None
        return time_str in available
    
    # T6 (D46): a @retry decorator used to live directly on this method, but
    # it was dead code — the function's own try/except caught every
    # exception internally and returned None instead of re-raising, so
    # tenacity never saw a failure to retry (proved directly: a forced
    # HttpError produced exactly 1 call, 0s elapsed, not 3 calls with
    # backoff). Fixing the swallow wasn't enough on its own, either: retry
    # belongs at the CALLER (appointment_service.create_appointment()), not
    # decorated onto this specific implementation — CalendarFake replaces
    # this whole object in every harness test (D29), so a decorator here
    # would never run when a test exercises the fake, making retry count
    # unprovable through the one seam this codebase actually tests through.
    # See appointment_service.py's _create_calendar_event_with_retry().
    async def create_event(
        self,
        appointment_data: dict,
        calendar_id: str = 'primary'
    ) -> Optional[str]:
        """
        Create event in Google Calendar.

        Args:
            appointment_data: Dict with customer_name, service, date, time, email
            calendar_id: Google Calendar ID

        Returns:
            Event ID if created. None if there was never a usable token to
            try with (nothing to retry). Raises HttpError/RefreshError/
            TransportError/TimeoutError if the write itself failed —
            callers decide what "the write failed" means for the
            appointment row (T6/D46: mark it, notify the owner) and how
            many times to retry.
        """
        if not self.service:
            logger.warning(f"⚠️ [{self.client_id}] Calendar service unavailable — no valid token, event not created")
            return None
        
        try:
            dt = appointment_data.get('date', '')
            tm = appointment_data.get('time', '10:00')
            h, m = map(int, tm.split(':'))

            # Use per-service duration if provided, else global slot_duration_minutes
            duration_minutes = appointment_data.get('duration_minutes') or getattr(self.client, 'slot_duration_minutes', None) or 60
            end_total_minutes = h * 60 + m + duration_minutes
            end_h = end_total_minutes // 60
            end_m = end_total_minutes % 60
            end_date = dt
            if end_h >= 24:
                end_h -= 24
                end_date_obj = datetime.strptime(dt, '%Y-%m-%d') + timedelta(days=1)
                end_date = end_date_obj.strftime('%Y-%m-%d')

            date_obj = datetime.strptime(dt, '%Y-%m-%d')
            tz_offset = self._get_tz_offset(date_obj)

            # Build placeholder substitution map
            _ph = {
                'name': appointment_data.get('customer_name', ''),
                'email': appointment_data.get('customer_email', ''),
                'service': appointment_data.get('service', ''),
                'date': dt,
                'time': tm,
                'duration': str(duration_minutes),
                'phone': appointment_data.get('customer_phone', 'N/A') or 'N/A',
                'business_name': self.client.business_name or '',
            }

            def _fill(template: str) -> str:
                for key, val in _ph.items():
                    template = template.replace('{' + key + '}', val)
                return template

            cal_cfg = self.client.calendar_config or {}
            title_tpl = cal_cfg.get('event_title_template', '{service} - {name}')
            desc_tpl = cal_cfg.get(
                'event_description_template',
                'Client: {name}\nEmail: {email}\nServiciu: {service}'
            )

            event = {
                'summary': _fill(title_tpl),
                'description': _fill(desc_tpl),
                'start': {
                    'dateTime': f"{dt}T{h:02d}:{m:02d}:00{tz_offset}",
                    'timeZone': 'Europe/Bucharest'
                },
                'end': {
                    'dateTime': f"{end_date}T{end_h:02d}:{end_m:02d}:00{tz_offset}",
                    'timeZone': 'Europe/Bucharest'
                },
                'reminders': {
                    'useDefault': False,
                    'overrides': [
                        {'method': 'email', 'minutes': 1440},  # 24h before
                        {'method': 'popup', 'minutes': 60}      # 1h before
                    ]
                }
            }
            
            # Run in thread pool
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                executor,
                lambda: self.service.events().insert(calendarId=calendar_id, body=event).execute()
            )
            
            event_id = result.get('id')
            logger.info(
                f"✅ [{self.client_id}] Calendar event created: {event_id}"
            )
            return event_id
            
        except (HttpError, RefreshError, TransportError, TimeoutError) as e:
            # T6 (D46): re-raise (was: swallow + return None) so `@retry`
            # above can actually act, and so the caller
            # (appointment_service.create_appointment) can mark the row and
            # notify the owner instead of the failure vanishing into a log
            # line. Logged on every attempt, including ones `@retry` will
            # retry — this is what makes retry count/backoff visible in logs.
            category = categorize_calendar_failure(e)
            logger.error(f"❌ [{self.client_id}] Calendar event creation failed ({category}, {type(e).__name__}): {e}")
            raise
        except Exception as e:
            logger.error(f"❌ [{self.client_id}] Calendar event creation failed (unexpected {type(e).__name__}): {e}")
            raise

    async def delete_event(self, event_id: str, calendar_id: str = 'primary') -> bool:
        """Delete a Google Calendar event by event ID. Returns True on success."""
        if not event_id:
            return False
        await self._ensure_service()
        if not self.service:
            logger.warning(f"[{self.client_id}] Calendar service unavailable — cannot delete event {event_id}")
            return False
        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                executor,
                lambda: self.service.events().delete(calendarId=calendar_id, eventId=event_id).execute()
            )
            logger.info(f"✅ [{self.client_id}] Calendar event deleted: {event_id}")
            return True
        except HttpError as e:
            logger.warning(f"⚠️  [{self.client_id}] Calendar delete failed (HttpError): {e}")
            return False
        except Exception as e:
            logger.warning(f"⚠️  [{self.client_id}] Calendar delete failed: {e}")
            return False


def get_calendar_service(client: Client) -> CalendarService:
    client_id = client.client_id
    now = datetime.now().timestamp()
    cached = _calendar_cache.get(client_id)
    if cached and (now - cached["created_at"]) < _CACHE_TTL_SECONDS:
        return cached["service"]
    service = CalendarService(client)
    _calendar_cache[client_id] = {"service": service, "created_at": now}
    return service
