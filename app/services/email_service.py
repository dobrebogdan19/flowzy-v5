"""
FlowzyAI v5.0 - Email Service
Handles email sending with retry logic and templates
"""

import re
import smtplib
import asyncio
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional
from concurrent.futures import ThreadPoolExecutor

# Email validation regex
EMAIL_REGEX = re.compile(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$')

def is_valid_email(email: str) -> bool:
    """Validate email format"""
    return bool(email and EMAIL_REGEX.match(email))

from tenacity import retry, stop_after_attempt, wait_exponential

from app.models import Client, Appointment
from app.config import get_settings
from app.utils.logger import get_logger

logger = get_logger(__name__)
settings = get_settings()

# Thread pool for blocking SMTP calls
executor = ThreadPoolExecutor(max_workers=2)


class EmailService:
    """
    Service for sending emails.
    Handles:
    - SMTP connection with retry logic
    - Template-based emails
    - Fallback to mock mode if not configured
    """
    
    def __init__(self, client: Client):
        self.client = client
        self.client_id = client.client_id
        self.business_name = client.business_name
        
        # Get contact info
        contact = client.contact or {}
        self.phone = contact.get("phone", "")
        self.address = contact.get("address", "")
        
        # Get email config (from client or global settings)
        email_config = client.email_config or {}
        self.host = email_config.get("smtp_host") or settings.SMTP_HOST
        self.port = int(email_config.get("smtp_port") or settings.SMTP_PORT)
        self.user = email_config.get("smtp_user") or settings.SMTP_USER
        self.password = email_config.get("smtp_pass") or settings.SMTP_PASS
        self.from_email = email_config.get("from_email") or self.user
        
        # Email template
        self.template = client.email_template or {}
        
        # Check if email is configured
        self.enabled = bool(self.user and self.password)
        
        if not self.enabled:
            logger.warning(
                f"⚠️ [{self.client_id}] Email not configured"
            )
    
    def _build_body(self, appointment_data: dict) -> str:
        """Build email body from template or default"""
        template_body = self.template.get("body")
        
        if template_body:
            try:
                return template_body.format(
                    client_name=appointment_data.get('customer_name', ''),
                    date=appointment_data.get('date', ''),
                    time=appointment_data.get('time', ''),
                    service=appointment_data.get('service', ''),
                    address=self.address,
                    phone=self.phone,
                    business_name=self.business_name
                )
            except KeyError as e:
                logger.warning(f"Template error: missing key {e}")
        
        # Default template
        return f"""Bună ziua {appointment_data.get('customer_name', '')},

Programarea dumneavoastră a fost confirmată!

📅 Data: {appointment_data.get('date', '')}
🕐 Ora: {appointment_data.get('time', '')}
💼 Serviciu: {appointment_data.get('service', '')}
📍 Locație: {self.address}

Pentru întrebări sau modificări: {self.phone}

Vă așteptăm!
{self.business_name}"""
    
    def _send_email_sync(self, to: str, subject: str, body: str) -> bool:
        """Synchronous email sending (runs in thread pool)"""
        try:
            msg = MIMEMultipart()
            msg['From'] = f"{self.business_name} <{self.from_email}>"
            msg['To'] = to
            msg['Subject'] = subject
            msg.attach(MIMEText(body, 'plain', 'utf-8'))
            
            with smtplib.SMTP(self.host, self.port, timeout=30) as server:
                server.starttls()
                server.login(self.user, self.password)
                server.send_message(msg)
            
            return True
            
        except smtplib.SMTPAuthenticationError as e:
            logger.error(f"❌ [{self.client_id}] SMTP auth error: {e}")
            return False
        except smtplib.SMTPException as e:
            logger.error(f"❌ [{self.client_id}] SMTP error: {e}")
            raise  # Allow retry
        except Exception as e:
            logger.error(f"❌ [{self.client_id}] Email error: {e}")
            return False
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10)
    )
    async def send_confirmation(self, appointment_data: dict) -> bool:
        """
        Send appointment confirmation email.
        
        Args:
            appointment_data: Dict with customer_name, customer_email, service, date, time
        
        Returns:
            True if sent successfully, False otherwise
        """
        to = appointment_data.get('customer_email', '')
        
        if not is_valid_email(to):
            logger.warning(f"[{self.client_id}] Invalid email format: {to}")
            return False
        
        if not self.enabled:
            logger.info(f"📧 [{self.client_id}] [MOCK] Email to {to}")
            return True  # Mock success
        
        subject = self.template.get(
            "subject",
            f"✅ Confirmare programare - {self.business_name}"
        )
        body = self._build_body(appointment_data)
        
        # Run in thread pool to avoid blocking
        loop = asyncio.get_event_loop()
        success = await loop.run_in_executor(
            executor,
            lambda: self._send_email_sync(to, subject, body)
        )
        
        if success:
            logger.info(f"✅ [{self.client_id}] Email sent to {to}")
        
        return success
    
    async def send_reminder(self, appointment: Appointment) -> bool:
        """
        Send appointment reminder email.
        
        Args:
            appointment: Appointment model instance
        
        Returns:
            True if sent successfully
        """
        if not appointment.customer_email:
            return False
        
        subject = f"⏰ Reminder: Programare mâine - {self.business_name}"
        body = f"""Bună ziua {appointment.customer_name},

Vă reamintim că aveți o programare mâine:

📅 Data: {appointment.appointment_date}
🕐 Ora: {appointment.appointment_time.strftime('%H:%M')}
💼 Serviciu: {appointment.service}
📍 Locație: {self.address}

Dacă doriți să reprogramați sau anulați, vă rugăm să ne contactați la: {self.phone}

Vă așteptăm!
{self.business_name}"""
        
        if not self.enabled:
            logger.info(f"📧 [MOCK] Reminder to {appointment.customer_email}")
            return True
        
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            executor,
            lambda: self._send_email_sync(appointment.customer_email, subject, body)
        )


def get_email_service(client: Client) -> EmailService:
    """Factory function to get email service for a client"""
    return EmailService(client)
