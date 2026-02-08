"""
FlowzyAI v5.0 - Calendar Service
Handles Google Calendar integration with retry logic and timezone support
"""

import pickle
import asyncio
import time
from pathlib import Path
from datetime import datetime, timedelta, date, time
from typing import Optional, List, Dict, Any
from concurrent.futures import ThreadPoolExecutor

from tenacity import retry, stop_after_attempt, wait_exponential

from app.models import Client
from app.config import get_settings
from app.utils.logger import get_logger

logger = get_logger(__name__)
settings = get_settings()

_calendar_cache: Dict[str, dict] = {}
_CACHE_TTL_SECONDS = 3600

# Thread pool for blocking Google API calls
executor = ThreadPoolExecutor(max_workers=4)

# Try to import Google Calendar libraries
try:
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError
    GCAL_AVAILABLE = True
except ImportError:
    GCAL_AVAILABLE = False
    logger.warning("⚠️ Google Calendar libraries not installed")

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
    
    SCOPES = ['https://www.googleapis.com/auth/calendar']
    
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
                    work_hours[day_num] = (hours['start'], hours['end'])
        
        return work_hours
    
    def _authenticate(self):
        """Authenticate with Google Calendar"""
        token_file = Path(settings.GOOGLE_TOKEN_PATH) / f"token_{self.client_id}.pickle"
        creds_file = Path(settings.GOOGLE_CREDENTIALS_PATH)
        
        creds = None
        
        # Load existing token
        if token_file.exists():
            try:
                with open(token_file, 'rb') as f:
                    creds = pickle.load(f)
                logger.debug(f"📂 Loaded token for {self.client_id}")
            except Exception as e:
                logger.error(f"❌ Error loading token for {self.client_id}: {e}")
        
        # Refresh or get new token
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                try:
                    creds.refresh(Request())
                    with open(token_file, 'wb') as f:
                        pickle.dump(creds, f)
                    logger.info(f"🔄 Token refreshed for {self.client_id}")
                except Exception as e:
                    logger.error(f"❌ Token refresh failed for {self.client_id}: {e}")
                    creds = None
            
            if not creds:
                logger.warning(f"⚠️ No valid credentials for {self.client_id} - calendar disabled")
                return
        
        # Build service
        if creds:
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
    
    async def get_busy_slots(self, date_str: str, calendar_id: str = 'primary') -> List[int]:
        """
        Get busy hours from calendar for a specific date.
        
        Args:
            date_str: Date in YYYY-MM-DD format
            calendar_id: Google Calendar ID
        
        Returns:
            List of busy hours (integers 0-23)
        """
        if not self.service:
            return []
        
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
            
            busy_hours = []
            for event in events_result.get('items', []):
                start = event['start'].get('dateTime', event['start'].get('date'))
                if 'T' in start:
                    hour = int(start.split('T')[1].split(':')[0])
                    busy_hours.append(hour)
            
            return busy_hours
            
        except HttpError as e:
            logger.error(f"❌ [{self.client_id}] Calendar API error: {e}")
            return []
        except Exception as e:
            logger.error(f"❌ [{self.client_id}] Error checking calendar: {e}")
            return []
    
    async def get_available_slots(self, date_str: str, calendar_id: str = 'primary') -> List[str]:
        """
        Get available time slots for a specific date.
        
        Args:
            date_str: Date in YYYY-MM-DD format
            calendar_id: Google Calendar ID
        
        Returns:
            List of available times in HH:MM format
        """
        try:
            target_date = datetime.strptime(date_str, '%Y-%m-%d')
            weekday = target_date.weekday()
            
            # Check if it's a working day
            if weekday not in self.work_hours or self.work_hours[weekday] is None:
                return []
            
            start_h, end_h = self.work_hours[weekday]
            busy_hours = await self.get_busy_slots(date_str, calendar_id)
            
            available = []
            for hour in range(start_h, end_h):
                if hour not in busy_hours:
                    available.append(f"{hour:02d}:00")
            
            return available
            
        except Exception as e:
            logger.error(f"❌ [{self.client_id}] Error getting slots: {e}")
            return []
    
    async def get_next_available_days(self, num_days: int = 5) -> List[dict]:
        """
        Get the next X days with available slots.
        
        Returns:
            List of dicts with date info and available slots
        """
        available_days = []
        current = datetime.now()
        checked = 0
        max_checks = 30
        
        day_names = ['luni', 'marți', 'miercuri', 'joi', 'vineri', 'sâmbătă', 'duminică']
        month_names = ['', 'ianuarie', 'februarie', 'martie', 'aprilie', 'mai',
                      'iunie', 'iulie', 'august', 'septembrie', 'octombrie',
                      'noiembrie', 'decembrie']
        
        while len(available_days) < num_days and checked < max_checks:
            current += timedelta(days=1)
            checked += 1
            
            weekday = current.weekday()
            if weekday not in self.work_hours or self.work_hours[weekday] is None:
                continue
            
            date_str = current.strftime('%Y-%m-%d')
            slots = await self.get_available_slots(date_str)
            
            if slots:
                available_days.append({
                    'date': date_str,
                    'day_name': day_names[weekday],
                    'day': current.day,
                    'month': month_names[current.month],
                    'slots': slots
                })
        
        return available_days
    
    async def is_slot_available(self, date_str: str, time_str: str, calendar_id: str = 'primary') -> bool:
        """Check if a specific slot is available"""
        available = await self.get_available_slots(date_str, calendar_id)
        return time_str in available
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=5)
    )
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
            Event ID or None if failed
        """
        if not self.service:
            logger.warning(f"⚠️ [MOCK] Event for {self.client_id}")
            import uuid
            return f"mock_{uuid.uuid4().hex[:8]}"
        
        try:
            dt = appointment_data.get('date', '')
            tm = appointment_data.get('time', '10:00')
            h, m = map(int, tm.split(':'))
            
            # Handle hour 23 edge case
            end_h = h + 1
            end_date = dt
            if end_h >= 24:
                end_h = 0
                end_date_obj = datetime.strptime(dt, '%Y-%m-%d') + timedelta(days=1)
                end_date = end_date_obj.strftime('%Y-%m-%d')
            
            date_obj = datetime.strptime(dt, '%Y-%m-%d')
            tz_offset = self._get_tz_offset(date_obj)
            
            event = {
                'summary': f"{appointment_data.get('service', '')} - {appointment_data.get('customer_name', '')}",
                'description': (
                    f"📋 Client: {appointment_data.get('customer_name', '')}\n"
                    f"✉️ Email: {appointment_data.get('customer_email', '')}\n"
                    f"📞 Tel: {appointment_data.get('customer_phone', 'N/A')}\n"
                    f"🤖 Programat prin FlowzyAI"
                ),
                'start': {
                    'dateTime': f"{dt}T{h:02d}:{m:02d}:00{tz_offset}",
                    'timeZone': 'Europe/Bucharest'
                },
                'end': {
                    'dateTime': f"{end_date}T{end_h:02d}:{m:02d}:00{tz_offset}",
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
            
        except HttpError as e:
            logger.error(f"❌ [{self.client_id}] Calendar API error: {e}")
            return None
        except Exception as e:
            logger.error(f"❌ [{self.client_id}] Calendar error: {e}")
            return None


def get_calendar_service(client: Client) -> CalendarService:
    client_id = client.client_id
    now = time.time()
    cached = _calendar_cache.get(client_id)
    if cached and (now - cached["created_at"]) < _CACHE_TTL_SECONDS:
        return cached["service"]
    service = CalendarService(client)
    _calendar_cache[client_id] = {"service": service, "created_at": now}
    return service
