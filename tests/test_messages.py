"""
T0.6c: tests for app/messages.py and for byte-identical output at every
site this task rewired to use it.
"""
import pytest

from app.messages import MESSAGES, get_message, MessageKeyError, MessageLanguageError


class TestMessagesModule:
    @pytest.mark.unit
    def test_every_key_has_ro_and_en(self):
        missing = {
            key: sorted(set(("ro", "en")) - set(entry.keys()))
            for key, entry in MESSAGES.items()
            if not {"ro", "en"}.issubset(entry.keys())
        }
        assert missing == {}, f"keys missing a language: {missing}"

    @pytest.mark.unit
    def test_missing_key_raises(self):
        with pytest.raises(MessageKeyError):
            get_message("NOT_A_REAL_KEY", "ro")

    @pytest.mark.unit
    def test_missing_language_raises(self):
        with pytest.raises(MessageLanguageError):
            get_message("ASK_EMAIL", "fr")

    @pytest.mark.unit
    def test_get_message_never_returns_empty_string(self):
        for key, entry in MESSAGES.items():
            for lang, text in entry.items():
                assert text.strip() != "", f"{key}[{lang}] is empty"


class TestT06cByteIdenticalRewire:
    """
    Pin the exact string every rewired site returned BEFORE this task,
    now sourced through app.messages.get_message(). A regression here
    means the extraction changed customer-visible behaviour.
    """

    @pytest.mark.unit
    def test_message_limit_exceeded(self):
        limit = 2000
        assert get_message("MESSAGE_LIMIT_EXCEEDED", "ro").format(limit=limit) == (
            "Limita de 2000 mesaje pe lună a fost atinsă. "
            "Contactați administratorul pentru upgrade."
        )
        assert get_message("MESSAGE_LIMIT_EXCEEDED", "en").format(limit=limit) == (
            "Your monthly limit of 2000 messages has been reached. "
            "Please contact the administrator for an upgrade."
        )

    @pytest.mark.unit
    def test_session_already_done(self):
        assert get_message("SESSION_ALREADY_DONE", "ro") == (
            "Programarea ta a fost înregistrată! Pentru o nouă programare "
            "te rog să începi o conversație nouă. 😊"
        )
        assert get_message("SESSION_ALREADY_DONE", "en") == (
            "Your appointment has been registered! For a new booking, "
            "please start a new conversation. 😊"
        )

    @pytest.mark.unit
    def test_cancelled_mid_flow(self):
        assert get_message("CANCELLED_MID_FLOW", "ro") == (
            "Am înțeles! Dacă vrei o nouă programare, îmi poți spune oricând."
        )
        assert get_message("CANCELLED_MID_FLOW", "en") == (
            "Alright! If you'd like to make a new appointment, just let me know."
        )

    @pytest.mark.unit
    def test_service_change_ack(self):
        # T2.5 (D32): the RO variant's trailing "Cum te cheamă?" is replaced
        # with the newly-approved UNIVERSAL_NAME_ASK phrase ("Cum vă
        # numiți?") — one of T0.6c's original 5 "Cum te cheamă?" sites,
        # reachable and therefore in scope for T2.5's "route the reachable
        # ones through the new key" instruction. The EN variant already
        # matched the approved wording and is unchanged.
        svc = "albire profesionala"
        assert get_message("SERVICE_CHANGE_ACK_NAME", "ro").format(service=svc) == f"Schimbăm la {svc}! Cum vă numiți?"
        assert get_message("SERVICE_CHANGE_ACK_NAME", "en").format(service=svc) == f"Switching to {svc}! What's your name?"
        assert get_message("SERVICE_CHANGE_ACK_EMAIL", "ro").format(service=svc) == f"Schimbăm la {svc}! Care este email-ul tău?"
        assert get_message("SERVICE_CHANGE_ACK_DAY", "ro").format(service=svc) == f"Schimbăm la {svc}! Ce zi preferi?"
        assert get_message("SERVICE_CHANGE_ACK_TIME", "ro").format(service=svc) == f"Schimbăm la {svc}! La ce oră?"
        assert get_message("SERVICE_CHANGE_ACK_GENERIC", "ro").format(service=svc) == f"Schimbăm la {svc}!"
        assert get_message("SERVICE_CHANGE_ACK_GENERIC", "en").format(service=svc) == f"Switching to {svc}!"

    @pytest.mark.unit
    def test_day_weekday_mismatch(self):
        rendered = get_message("DAY_WEEKDAY_MISMATCH", "ro").format(
            day_number="27", weekday="vineri", available_days="LUNI 30 MARTIE, MARȚI 31 MARTIE",
        )
        assert rendered == (
            "Data 27 nu corespunde zilei de vineri. "
            "Avem disponibil: LUNI 30 MARTIE, MARȚI 31 MARTIE. Ce zi preferi?"
        )
        rendered_en = get_message("DAY_WEEKDAY_MISMATCH", "en").format(
            day_number="27", weekday="Friday", available_days="MON 30 MARCH",
        )
        assert rendered_en == (
            "Day 27 doesn't fall on a Friday. "
            "Available days: MON 30 MARCH. Which would you prefer?"
        )

    @pytest.mark.unit
    def test_appointment_create_exception_message(self):
        assert get_message("APPOINTMENT_CREATE_EXCEPTION", "ro") == "Eroare la crearea programării. Te rog încearcă din nou."
        assert get_message("APPOINTMENT_CREATE_EXCEPTION", "en") == "Error creating appointment. Please try again."

    @pytest.mark.unit
    def test_after_booking_default(self):
        # T0.6d: replaced the old informal, no-phone wording (D10 requires the
        # business phone; the old text had no placeholder for it at all — see
        # BACKEND.md §3's Known-defects row 8).
        rendered_ro = get_message("AFTER_BOOKING_DEFAULT", "ro").format(
            business_name="DentPlus Clinic", service="detartraj", day="luni, 30 martie",
            time="09:30", email="ion@test.ro", phone="0712345678",
        )
        assert rendered_ro == (
            "Gata, sunteți programat la DentPlus Clinic: detartraj, luni, 30 martie "
            "la 09:30. Confirmarea a plecat pe ion@test.ro. Dacă doriți să "
            "reprogramați sau să modificați ceva, sunați la 0712345678."
        )
        rendered_en = get_message("AFTER_BOOKING_DEFAULT", "en").format(
            business_name="DentPlus Clinic", service="cleaning", day="Monday 30 March",
            time="09:30", email="john@test.com", phone="0712345678",
        )
        assert rendered_en == (
            "Done — you are booked at DentPlus Clinic: cleaning, Monday 30 March "
            "at 09:30. The confirmation has been sent to john@test.com. To "
            "reschedule or change anything, please call 0712345678."
        )

    @pytest.mark.unit
    def test_after_booking_phone_line(self):
        assert get_message("AFTER_BOOKING_PHONE_LINE", "ro").format(phone="0712345678") == (
            "Dacă doriți să reprogramați sau să modificați ceva, sunați la 0712345678."
        )
        assert get_message("AFTER_BOOKING_PHONE_LINE", "en").format(phone="0712345678") == (
            "To reschedule or change anything, please call 0712345678."
        )

    @pytest.mark.unit
    def test_day_beyond_window(self):
        assert get_message("DAY_BEYOND_WINDOW", "ro").format(last_day="luni, 30 martie", phone="0712345678") == (
            "Momentan pot face programări doar până pe luni, 30 martie. "
            "Pentru o dată mai îndepărtată, sunați la 0712345678."
        )
        assert get_message("DAY_BEYOND_WINDOW", "en").format(last_day="Monday 30 March", phone="0712345678") == (
            "I can currently book up to Monday 30 March. For a later date, please call 0712345678."
        )

    @pytest.mark.unit
    def test_final_confirmation_email_line(self):
        # T0.6f Wording 4: RO text updated to Dobre's approved phrasing —
        # see BACKEND-DECISIONS.md D25. EN text is unchanged.
        assert get_message("FINAL_CONFIRMATION_EMAIL_LINE", "ro").format(email="ion@test.ro") == (
            "Confirmarea va fi trimisă pe ion@test.ro."
        )
        assert get_message("FINAL_CONFIRMATION_EMAIL_LINE", "en").format(email="ion@test.ro") == (
            "The confirmation will be sent to ion@test.ro."
        )

    @pytest.mark.unit
    def test_day_changed_ack(self):
        assert get_message("DAY_CHANGED_ACK", "ro") == "Am schimbat ziua."
        assert get_message("DAY_CHANGED_ACK", "en") == "Day changed."

    @pytest.mark.unit
    def test_invalid_email(self):
        assert get_message("INVALID_EMAIL", "ro") == "Email invalid. Ce email ai?"
        assert get_message("INVALID_EMAIL", "en") == "Invalid email. What's your email?"

    @pytest.mark.unit
    def test_appointment_service_failure_reasons_ro_en(self):
        expected = {
            "APPOINTMENT_MISSING_DATE_TIME": (
                "Date sau oră lipsă. Vă rugăm completați toate datele.",
                "Missing date or time. Please fill in all details.",
            ),
            "APPOINTMENT_INVALID_DATE_FORMAT": (
                "Format de dată sau oră invalid.",
                "Invalid date or time format.",
            ),
            "APPOINTMENT_DATE_IN_PAST": (
                "Nu se pot face programări în trecut. Vă rugăm alegeți o dată viitoare.",
                "Appointments cannot be made in the past. Please choose a future date.",
            ),
            "APPOINTMENT_SLOT_JUST_BOOKED": (
                "Acest slot tocmai a fost rezervat. Vă rugăm alegeți altă oră.",
                "This slot was just booked. Please choose another time.",
            ),
            "APPOINTMENT_SLOT_NO_LONGER_AVAILABLE": (
                "Acest slot nu mai este disponibil. Vă rugăm alegeți altă oră.",
                "This slot is no longer available. Please choose another time.",
            ),
            "APPOINTMENT_CREATION_ERROR_GENERIC": (
                "Eroare la crearea programării. Vă rugăm încercați din nou.",
                "Error creating appointment. Please try again.",
            ),
        }
        for key, (ro, en) in expected.items():
            assert get_message(key, "ro") == ro
            assert get_message(key, "en") == en

    @pytest.mark.unit
    def test_openai_error_fallbacks(self):
        assert get_message("OPENAI_API_ERROR", "ro") == "Îmi pare rău, am întâmpinat o problemă tehnică. Vă rog încercați din nou."
        assert get_message("OPENAI_API_ERROR", "en") == "Sorry, we encountered a technical issue. Please try again."
        assert get_message("OPENAI_GENERIC_ERROR", "ro") == "Eroare tehnică. Vă rugăm încercați din nou sau contactați-ne direct."
        assert get_message("OPENAI_GENERIC_ERROR", "en") == "Technical error. Please try again or contact us directly."

    @pytest.mark.unit
    def test_appointment_service_actually_uses_messages_module(self):
        """
        Not just 'the key has the right text' — prove AppointmentService's
        source calls get_message() rather than a re-inlined literal.
        """
        import inspect
        from app.services import appointment_service as apt_mod
        src = inspect.getsource(apt_mod)
        assert "get_message(" in src
        assert "Missing date or time" not in src  # the old literal is gone

    @pytest.mark.unit
    def test_generate_booking_message_actually_uses_messages_module(self):
        import inspect
        from app.services import ai_service as ai_mod
        src = inspect.getsource(ai_mod.generate_booking_message)
        assert "get_message(" in src
        assert "Cum te cheamă" not in src  # not reintroduced as a re-inlined literal
