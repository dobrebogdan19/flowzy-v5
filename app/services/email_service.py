import re
import smtplib
import asyncio
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional
from concurrent.futures import ThreadPoolExecutor

EMAIL_REGEX = re.compile(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$')

def is_valid_email(email: str) -> bool:
    return bool(email and EMAIL_REGEX.match(email))

from tenacity import retry, stop_after_attempt, wait_exponential

from app.models import Client, Appointment
from app.config import get_settings
from app.utils.logger import get_logger
from app.utils.crypto import CORRUPTED_JSON_MARKER
from app.utils.text import capitalize_name

logger = get_logger(__name__)
settings = get_settings()

# Thread pool for blocking SMTP calls
executor = ThreadPoolExecutor(max_workers=2)


class EmailService:
    def __init__(self, client: Client):
        self.client = client
        self.client_id = client.client_id
        self.business_name = client.business_name
        
        # Get contact info
        contact = client.contact or {}
        self.phone = contact.get("phone", "")
        self.address = contact.get("address", "")

        raw_email_config = client.email_config or {}
        # T8 (D50): a corrupted (undecryptable) email_config comes back from
        # the EncryptedJSON column as {"_encryption_error": True}, not the
        # client's real config - never treat it as valid credentials. Kept
        # as its own flag (not collapsed into "not configured") so a caller
        # that needs to react differently to the two states can
        # (AppointmentService.create_appointment() does - see D50).
        self.credentials_corrupted = bool(raw_email_config.get(CORRUPTED_JSON_MARKER))
        email_config = {} if self.credentials_corrupted else raw_email_config

        self.host = email_config.get("smtp_host") or settings.SMTP_HOST
        self.port = int(email_config.get("smtp_port") or settings.SMTP_PORT)
        self.user = email_config.get("smtp_user") or settings.SMTP_USER
        self.password = email_config.get("smtp_pass") or settings.SMTP_PASS
        self.from_email = email_config.get("from_email") or self.user

        self.template = client.email_template or {}
        self.enabled = bool(self.user and self.password)

        if self.credentials_corrupted:
            # T8 (D50): distinct from "not configured" - ERROR, not
            # WARNING, and a different message, so this is never mistaken
            # for a client who simply never set up email. `self.enabled`
            # above may still be True here if a system-level SMTP_USER/
            # SMTP_PASS fallback is configured (settings.SMTP_*) - that's
            # enough to let send_owner_alert() reach the owner even though
            # the client's own credential is unusable, which is exactly
            # what it's used for (see AppointmentService's
            # _notify_owner_email_credentials_corrupted()).
            logger.error(
                f"❌ [{self.client_id}] SMTP credentials could not be decrypted "
                f"(wrong key or corrupted data) - client's own email is "
                f"disabled for this instance."
            )
        elif not self.enabled:
            logger.warning(
                f"⚠️ [{self.client_id}] Email not configured"
            )
    
    def _build_body(self, appointment_data: dict) -> str:
        template_body = self.template.get("body")
        
        if template_body:
            try:
                return template_body.format(
                    client_name=capitalize_name(appointment_data.get('customer_name', '')),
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
        return f"""Bună ziua {capitalize_name(appointment_data.get('customer_name', ''))},

Programarea dumneavoastră a fost confirmată!

📅 Data: {appointment_data.get('date', '')}
🕐 Ora: {appointment_data.get('time', '')}
💼 Serviciu: {appointment_data.get('service', '')}
📍 Locație: {self.address}

Pentru întrebări sau modificări: {self.phone}

Vă așteptăm!
{self.business_name}"""
    
    def _send_email_sync(self, to: str, subject: str, body: str) -> bool:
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
        to = appointment_data.get('customer_email', '')
        
        if not is_valid_email(to):
            # T7.1 (D48): customer email - DEBUG only.
            logger.debug(f"[{self.client_id}] Invalid email format: {to}")
            return False

        if self.credentials_corrupted:
            # T8 (D50): deliberately do NOT fall back to a system-level
            # SMTP account for a CUSTOMER-facing send, even if self.enabled
            # ended up True via that fallback (see __init__) - a customer
            # confirmation silently going out from a different account than
            # the one the client configured is a bigger, undiscussed change
            # than this task asked for. Treated like calendar's "cannot
            # verify": the booking still succeeds, this one channel doesn't.
            logger.error(f"❌ [{self.client_id}] Confirmation email skipped - SMTP credentials corrupted")
            return False

        if not self.enabled:
            logger.debug(f"📧 [{self.client_id}] [MOCK] Email to {to}")
            return True

        subject = self.template.get(
            "subject",
            f"✅ Confirmare programare - {self.business_name}"
        )
        body = self._build_body(appointment_data)
        
        loop = asyncio.get_running_loop()
        success = await loop.run_in_executor(
            executor,
            lambda: self._send_email_sync(to, subject, body)
        )
        
        if success:
            # T7.1 (D48): customer email - DEBUG only.
            logger.debug(f"✅ [{self.client_id}] Email sent to {to}")

        return success
    
    async def send_owner_alert(self, to: str, subject: str, body: str) -> bool:
        """T5 (D45): sends an operational alert (e.g. quota threshold) to
        the business owner's own contact email — not a customer-facing
        confirmation. Reuses the same SMTP seam (the client's own
        credentials if configured, else the system default via `self.
        enabled`) as send_confirmation(), since D11 already established
        that as the correct "which mailbox does this come from" answer;
        this is a different recipient and body, not a different transport.
        No retry decorator: an owner alert that fails to send once is not
        worth the same retry budget as a customer-facing booking
        confirmation, and D45's once-per-period flag is already flipped by
        the time this is called — a failed send here is a lost
        notification, not a duplicate risk."""
        if not is_valid_email(to):
            # T7.1 (D48): owner's own contact email - DEBUG only, same
            # posture as the customer-facing sites above.
            logger.debug(f"[{self.client_id}] Invalid owner contact email: {to}")
            return False

        if not self.enabled:
            logger.debug(f"📧 [{self.client_id}] [MOCK] Owner alert to {to}: {subject}")
            return True

        loop = asyncio.get_running_loop()
        success = await loop.run_in_executor(
            executor,
            lambda: self._send_email_sync(to, subject, body)
        )

        if success:
            # T7.1 (D48): owner's own contact email - DEBUG only.
            logger.debug(f"✅ [{self.client_id}] Owner alert sent to {to}")

        return success

    async def send_reminder(self, appointment: Appointment) -> bool:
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
            # T7.1 (D48): customer email - DEBUG only.
            logger.debug(f"📧 [MOCK] Reminder to {appointment.customer_email}")
            return True
        
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            executor,
            lambda: self._send_email_sync(appointment.customer_email, subject, body)
        )


def get_email_service(client: Client) -> EmailService:
    return EmailService(client)
