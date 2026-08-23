"""
T8 (D50) - the full booking flow still works end-to-end with encrypted
credentials, driven through the real HTTP harness (not just unit tests
against the ORM in isolation).

Same shape as tests/harness/test_proof_happy_path.py (T1's own proof test),
with two additions: the client's own SMTP credentials and Google Calendar
token are set (and asserted encrypted at rest) before the booking runs, and
the confirmation email's presence/recipient (via the real EmailService code
path, only faked at the smtplib socket boundary - see conftest.py's
_fake_smtp, D28) is the proof that decryption is transparent to a genuine
caller: if it weren't, EmailService.credentials_corrupted would be True and
AppointmentService would skip send_confirmation() entirely in favour of an
owner-alert (see app/services/appointment_service.py's email block, D50).
"""
from datetime import date

import pytest
from sqlalchemy import select, text

from app.models import Appointment
from app.utils.crypto import ENC_PREFIX
from tests.harness.conversation import Conversation


@pytest.mark.api
async def test_booking_end_to_end_with_encrypted_smtp_and_calendar_credentials(
    client, db_session, sample_client, calendar_fake, openai_fake, sent_emails, freeze_today
):
    freeze_today(date(2026, 8, 24))
    sample_client.service_durations = {"Tuns bărbați": 30}
    sample_client.google_token = "ya29.a-real-looking-google-oauth-token-value"
    sample_client.email_config = {
        "smtp_host": "smtp.testclinic.ro",
        "smtp_port": 587,
        "smtp_user": "clinic@testclinic.ro",
        "smtp_pass": "realsecretpass456",
        "from_email": "clinic@testclinic.ro",
    }
    await db_session.commit()

    # Prove the credentials are actually encrypted at rest before the
    # booking runs, not just decrypted-on-read correctly later - raw SQL,
    # bypassing the ORM's own transparent decryption.
    raw = (await db_session.execute(
        text("SELECT google_token, email_config FROM clients WHERE client_id = :cid"),
        {"cid": sample_client.client_id},
    )).one()
    assert raw.google_token.startswith(ENC_PREFIX)
    assert "ya29.a-real-looking-google-oauth-token-value" not in raw.google_token
    assert "realsecretpass456" not in raw.email_config
    assert "clinic@testclinic.ro" not in raw.email_config

    calendar_fake.set_slots_available(days=[{
        "date": "2026-08-25", "day_name": "marți", "day": 25,
        "month": "august", "slots": ["10:00", "10:30", "11:00"],
    }])

    convo = Conversation(client, sample_client.client_id)
    *_, final = await convo.run([
        "vreau o programare",
        "Tuns bărbați",
        "Ion Popescu",
        "ion@test.ro",
        "marți",
        "10:00",
        "da",
    ])

    assert final.data["appointment_created"] is True, convo
    apt_id = final.data["appointment_details"]["id"]

    result = await db_session.execute(
        select(Appointment).where(Appointment.appointment_id == apt_id)
    )
    appt = result.scalar_one()
    assert appt.customer_name == "Ion Popescu"
    assert appt.customer_email == "ion@test.ro"

    assert calendar_fake.events_created_count == 1, convo

    # Exactly one email - the customer's confirmation, sent through the real
    # EmailService code path using the transparently-decrypted client
    # credential. If decryption had silently failed (credentials_corrupted),
    # AppointmentService would skip this send and alert the owner instead -
    # a run where that happened would show 0 or a different recipient here,
    # not this.
    assert len(sent_emails) == 1, convo
    assert sent_emails[0]["to"] == "ion@test.ro"

    assert openai_fake.call_count == 0, convo  # D5
