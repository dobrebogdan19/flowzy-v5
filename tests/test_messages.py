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
        # T5 (D45): replaced outright with Dobre's approved boundary
        # wording — a polite unavailability message with the business
        # phone number, not the old "contact the administrator" text. See
        # D45 for why {phone}, not {limit}.
        phone = "0700000000"
        assert get_message("MESSAGE_LIMIT_EXCEEDED", "ro").format(phone=phone) == (
            "Momentan nu vă pot răspunde. Vă rugăm să sunați la 0700000000."
        )
        assert get_message("MESSAGE_LIMIT_EXCEEDED", "en").format(phone=phone) == (
            "I can't respond right now. Please call us at 0700000000."
        )

    @pytest.mark.unit
    def test_session_already_done(self):
        # FIX-C (Session 55, D55): replaced with Dobre's approved formal
        # text — supplied copy, not a stale-test judgment call.
        assert get_message("SESSION_ALREADY_DONE", "ro") == (
            "Programarea a fost finalizată. Dacă doriți altceva, îmi spuneți."
        )
        assert get_message("SESSION_ALREADY_DONE", "en") == (
            "The booking has been completed. If you'd like anything else, just let me know."
        )

    @pytest.mark.unit
    def test_cancelled_mid_flow(self):
        # FIX-C (Session 55, D55): replaced with Dobre's approved formal
        # text — supplied copy, not a stale-test judgment call.
        assert get_message("CANCELLED_MID_FLOW", "ro") == (
            "Am anulat programarea. Dacă vă răzgândiți, îmi spuneți."
        )
        assert get_message("CANCELLED_MID_FLOW", "en") == (
            "I've cancelled the booking. If you change your mind, just let me know."
        )

    @pytest.mark.unit
    def test_service_change_ack(self):
        # T2.5 (D32): the RO variant's trailing "Cum te cheamă?" is replaced
        # with the newly-approved UNIVERSAL_NAME_ASK phrase ("Cum vă
        # numiți?") — one of T0.6c's original 5 "Cum te cheamă?" sites,
        # reachable and therefore in scope for T2.5's "route the reachable
        # ones through the new key" instruction. The EN variant already
        # matched the approved wording and is unchanged.
        # FIX-C (Session 55, D55): EMAIL and DAY variants replaced with
        # Dobre's approved formal text — supplied copy, not a stale-test
        # judgment call.
        svc = "albire profesionala"
        assert get_message("SERVICE_CHANGE_ACK_NAME", "ro").format(service=svc) == f"Schimbăm la {svc}! Cum vă numiți?"
        assert get_message("SERVICE_CHANGE_ACK_NAME", "en").format(service=svc) == f"Switching to {svc}! What's your name?"
        assert get_message("SERVICE_CHANGE_ACK_EMAIL", "ro").format(service=svc) == f"Am schimbat la {svc}. Pe ce adresă de email să trimit confirmarea?"
        assert get_message("SERVICE_CHANGE_ACK_DAY", "ro").format(service=svc) == f"Am schimbat la {svc}. În ce zi doriți programarea?"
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
        # FIX-C (Session 55, D55 addendum): replaced with Dobre's approved
        # formal text once the call site (chat.py:1157) was wired to format
        # its new {phone} placeholder — supplied copy, not a stale-test
        # judgment call.
        phone = "0700000000"
        assert get_message("APPOINTMENT_CREATE_EXCEPTION", "ro").format(phone=phone) == (
            f"Nu am putut finaliza programarea. Vă rugăm să sunați la {phone}."
        )
        assert get_message("APPOINTMENT_CREATE_EXCEPTION", "en").format(phone=phone) == (
            f"We couldn't complete the booking. Please call {phone}."
        )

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
        assert get_message("INVALID_EMAIL", "ro") == "Email invalid. Care este adresa dumneavoastră de email?"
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


class TestT5OwnerQuotaAlertsApprovedWording:
    """
    D45: Dobre's approved copy for the 80%/100% owner-alert emails,
    supplied directly (not derived from a stale pre-existing test) —
    same D22-style "supplied copy replaces a placeholder" situation, not
    a defect argument. The original DRAFT text these keys shipped with
    (this same task) is fully replaced; pin the approved text byte for
    byte so a future edit to this copy is a deliberate, visible change,
    not a silent regression.
    """

    @pytest.mark.unit
    def test_owner_quota_warning_80(self):
        rendered_ro = get_message("OWNER_QUOTA_WARNING_80_SUBJECT", "ro").format(
            business_name="DentPlus Clinic"
        )
        assert rendered_ro == "DentPlus Clinic — ați folosit 80% din mesajele lunii"

        rendered_en = get_message("OWNER_QUOTA_WARNING_80_SUBJECT", "en").format(
            business_name="DentPlus Clinic"
        )
        assert rendered_en == "DentPlus Clinic — you've used 80% of this month's messages"

        body_ro = get_message("OWNER_QUOTA_WARNING_80", "ro").format(
            business_name="DentPlus Clinic", used=1600, limit=2000, reset_date="1 septembrie 2026",
        )
        assert body_ro == (
            "Bună ziua,\n\n"
            "Chatbotul DentPlus Clinic a folosit 1600 din 2000 mesaje disponibile "
            "luna aceasta.\n\n"
            "Când se atinge limita, chatbotul nu mai răspunde vizitatorilor până la "
            "începutul lunii următoare. Dacă vă așteptați la mai mult trafic, ne puteți "
            "scrie ca să trecem pe un plan mai mare.\n\n"
            "Contorul se resetează pe 1 septembrie 2026.\n\n"
            "SomehowAI"
        )

        body_en = get_message("OWNER_QUOTA_WARNING_80", "en").format(
            business_name="DentPlus Clinic", used=1600, limit=2000, reset_date="1 September 2026",
        )
        assert body_en == (
            "Hello,\n\n"
            "The DentPlus Clinic chatbot has used 1600 of 2000 messages available "
            "this month.\n\n"
            "Once the limit is reached, the chatbot stops responding to visitors until "
            "the start of next month. If you're expecting more traffic, feel free to "
            "message us about moving to a larger plan.\n\n"
            "The counter resets on 1 September 2026.\n\n"
            "SomehowAI"
        )

    @pytest.mark.unit
    def test_owner_quota_limit_reached(self):
        rendered_ro = get_message("OWNER_QUOTA_LIMIT_REACHED_SUBJECT", "ro").format(
            business_name="DentPlus Clinic"
        )
        assert rendered_ro == "DentPlus Clinic — limita de mesaje a fost atinsă"

        rendered_en = get_message("OWNER_QUOTA_LIMIT_REACHED_SUBJECT", "en").format(
            business_name="DentPlus Clinic"
        )
        assert rendered_en == "DentPlus Clinic — message limit reached"

        body_ro = get_message("OWNER_QUOTA_LIMIT_REACHED", "ro").format(
            business_name="DentPlus Clinic", limit=2000, reset_date="1 septembrie 2026",
        )
        assert body_ro == (
            "Bună ziua,\n\n"
            "Chatbotul DentPlus Clinic a atins limita de 2000 mesaje pentru luna "
            "aceasta.\n\n"
            "Vizitatorii care scriu acum primesc un mesaj că nu li se poate răspunde, "
            "împreună cu numărul dumneavoastră de telefon. Programările începute "
            "înainte de limită se pot finaliza.\n\n"
            "Contorul se resetează pe 1 septembrie 2026. Dacă doriți un plan mai mare, ne "
            "puteți scrie oricând.\n\n"
            "SomehowAI"
        )

        body_en = get_message("OWNER_QUOTA_LIMIT_REACHED", "en").format(
            business_name="DentPlus Clinic", limit=2000, reset_date="1 September 2026",
        )
        assert body_en == (
            "Hello,\n\n"
            "The DentPlus Clinic chatbot has reached its limit of 2000 messages for "
            "this month.\n\n"
            "Visitors writing in now receive a message saying they can't be helped "
            "right now, along with your phone number. Bookings already in progress "
            "before the limit can still finish.\n\n"
            "The counter resets on 1 September 2026. If you'd like a larger plan, feel free "
            "to message us anytime.\n\n"
            "SomehowAI"
        )


class TestT5ResetDateFormatting:
    """D45: {reset_date} is computed by usage_service.py, not app/messages.py
    itself — pinned here since it's the value that actually lands in the
    approved copy above."""

    @pytest.mark.unit
    def test_reset_date_is_first_of_next_month(self):
        from app.services.usage_service import _reset_date_for_period, _format_reset_date
        from datetime import date

        assert _reset_date_for_period("2026-08") == date(2026, 9, 1)
        assert _reset_date_for_period("2026-12") == date(2027, 1, 1)

    @pytest.mark.unit
    def test_reset_date_formatting_ro_and_en(self):
        from app.services.usage_service import _format_reset_date
        from datetime import date

        assert _format_reset_date(date(2026, 9, 1), "ro") == "1 septembrie 2026"
        # Day-month(-year) order, matching the app's existing EN date
        # rendering (_day_phrase_from_entry's "Monday 30 March"), not the
        # US "September 1, 2026" order.
        assert _format_reset_date(date(2026, 9, 1), "en") == "1 September 2026"
