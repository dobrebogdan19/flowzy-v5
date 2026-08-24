"""
FlowzyAI v5.0 - Customer-facing message templates (T0.6c)

Single source of truth for strings a customer can read in a chat reply.
Each key maps to {"ro": "...", "en": "..."}. Templates may contain
str.format()-style {placeholders}; callers are responsible for filling
them — this module only stores and looks up text, it does not render it.

This module does NOT yet cover every customer-facing string in the repo.
See docs/BACKEND-STATE.md's Session 9 (T0.6c) log entry for the full
Phase 1 inventory, and Session 14 (T0.6d) for which of the divergent sites
it catalogued were unified this session. In particular:
  - T0.6d (Session 14) rewired the four divergent-wording sites T0.6c left
    untouched (nearest-slot-proposed, day-change, rejected-time, and the
    SC2/SC3 final-confirmation-ask pair) to TIME_REQUESTED_TAKEN,
    DAY_CHANGED_ACK + ASK_TIME_WITH_SLOTS, and FINAL_CONFIRMATION +
    FINAL_CONFIRMATION_EMAIL_LINE respectively, and added the five
    DAY_REQUESTED_FULL/DAY_OUTSIDE_WORKING_HOURS/DAY_IN_THE_PAST/
    DAY_NOT_UNDERSTOOD/DAY_BEYOND_WINDOW outcomes' first real call site
    (app/services/ai_service.py::resolve_day_outcome() +
    build_day_outcome_message(), wired in app/routers/chat.py). The
    "Cum te cheamă?" literals (Universal name re-ask) had no approved
    equivalent until T2.5 (D32), which added UNIVERSAL_NAME_ASK and
    rewired the two reachable sites (chat.py's Universal name re-ask,
    SERVICE_CHANGE_ACK_NAME's own RO text). Two sites remain deliberately
    untouched — see the note below and BACKEND-STATE.md's T2.5 log entry.
  - A handful of sites are unreachable dead code (downstream of a GPT
    call that structurally cannot happen while phase is
    collecting/scheduling — see Session 7 and Session 9's Findings) and
    were deliberately left as literals rather than moved here.

Key naming: SCREAMING_SNAKE_CASE, grouped by where the message is used.
"""

from typing import Dict

MESSAGES: Dict[str, Dict[str, str]] = {

    # ── Booking flow: per-field asks (T0.6/T0.6b approved wording).
    #    Live via app/services/ai_service.py::generate_booking_message(). ──

    "ASK_SERVICE": {
        "ro": "Pentru ce serviciu doriți programare? Avem: {services}.",
        "en": "What service would you like to book? We offer: {services}.",
    },
    "ASK_SERVICE_NO_LIST": {
        "ro": "Pentru ce serviciu doriți programare?",
        "en": "What service would you like to book?",
    },
    "ASK_NAME": {
        "ro": "Mulțumesc. Pentru {service}, cum vă numiți?",
        "en": "Thank you. For {service}, what is your name?",
    },
    "ASK_EMAIL": {
        "ro": "Pe ce adresă de email să trimit confirmarea?",
        "en": "What email address should I send the confirmation to?",
    },
    "ASK_DAY_WITH_SCHEDULE": {
        "ro": "Lucrăm {schedule_summary}. În ce zi doriți programarea?",
        "en": "We are open {schedule_summary}. What day would you like?",
    },
    "ASK_DAY_NO_SCHEDULE": {
        "ro": "În ce zi doriți programarea?",
        "en": "What day would you like?",
    },
    "ASK_TIME_WITH_SLOTS": {
        "ro": "{day} am liber {times}. La ce oră vă așteptăm?",
        "en": "On {day} I have {times} available. What time works for you?",
    },
    "ASK_TIME_NO_SLOTS": {
        "ro": "Pentru {day} nu mai am ore libere. Vă pot propune altă zi?",
        "en": "I don't have any free times left for {day}. Can I suggest another day?",
    },

    # ── Booking flow: other approved messages, LIVE at exactly one site. ──

    "INVALID_EMAIL": {
        "ro": "Email invalid. Care este adresa dumneavoastră de email?",
        "en": "Invalid email. What's your email?",
    },
    "EMAIL_LOOKS_LIKE_TYPO": {
        "ro": "Adresa nu pare validă. O puteți scrie din nou?",
        "en": "That address does not look valid. Could you write it again?",
    },
    "CANCELLED_MID_FLOW": {
        "ro": "Am anulat programarea. Dacă vă răzgândiți, îmi spuneți.",
        "en": "I've cancelled the booking. If you change your mind, just let me know.",
    },
    "AFTER_BOOKING_DEFAULT": {
        "ro": "Gata, sunteți programat la {business_name}: {service}, {day} la {time}. Confirmarea a plecat pe {email}. Dacă doriți să reprogramați sau să modificați ceva, sunați la {phone}.",
        "en": "Done — you are booked at {business_name}: {service}, {day} at {time}. The confirmation has been sent to {email}. To reschedule or change anything, please call {phone}.",
    },
    # T0.6d: appended to a CLIENT'S OWN configured confirmation_message when
    # that template has no {phone} placeholder of its own — D10 requires the
    # phone number regardless of which template rendered. Same clause as
    # AFTER_BOOKING_DEFAULT's own closing sentence, kept as its own key so it
    # can be appended standalone.
    "AFTER_BOOKING_PHONE_LINE": {
        "ro": "Dacă doriți să reprogramați sau să modificați ceva, sunați la {phone}.",
        "en": "To reschedule or change anything, please call {phone}.",
    },

    # ── Booking flow: session/limit/error messages. ──

    # T5 (D45, Dobre's decision 1): at the limit, the visitor sees this —
    # a polite unavailability message with the business phone number, not
    # an error and not a normal-looking reply that hides the problem. A
    # booking already in progress (phase in "collecting"/"scheduling")
    # never reaches this — see D45's mid-booking completion rule.
    "MESSAGE_LIMIT_EXCEEDED": {
        "ro": "Momentan nu vă pot răspunde. Vă rugăm să sunați la {phone}.",
        "en": "I can't respond right now. Please call us at {phone}.",
    },

    # T5 (D45) — approved by Dobre. Sent to the business owner's own
    # contact email, not the visitor. {reset_date} is the first day of the
    # calendar month after the period this alert is for (see D45 for why
    # this format/order, not "dd.mm.yyyy" or the US month-day order).
    "OWNER_QUOTA_WARNING_80_SUBJECT": {
        "ro": "{business_name} — ați folosit 80% din mesajele lunii",
        "en": "{business_name} — you've used 80% of this month's messages",
    },
    "OWNER_QUOTA_WARNING_80": {
        "ro": (
            "Bună ziua,\n\n"
            "Chatbotul {business_name} a folosit {used} din {limit} mesaje disponibile "
            "luna aceasta.\n\n"
            "Când se atinge limita, chatbotul nu mai răspunde vizitatorilor până la "
            "începutul lunii următoare. Dacă vă așteptați la mai mult trafic, ne puteți "
            "scrie ca să trecem pe un plan mai mare.\n\n"
            "Contorul se resetează pe {reset_date}.\n\n"
            "SomehowAI"
        ),
        "en": (
            "Hello,\n\n"
            "The {business_name} chatbot has used {used} of {limit} messages available "
            "this month.\n\n"
            "Once the limit is reached, the chatbot stops responding to visitors until "
            "the start of next month. If you're expecting more traffic, feel free to "
            "message us about moving to a larger plan.\n\n"
            "The counter resets on {reset_date}.\n\n"
            "SomehowAI"
        ),
    },
    "OWNER_QUOTA_LIMIT_REACHED_SUBJECT": {
        "ro": "{business_name} — limita de mesaje a fost atinsă",
        "en": "{business_name} — message limit reached",
    },
    "OWNER_QUOTA_LIMIT_REACHED": {
        "ro": (
            "Bună ziua,\n\n"
            "Chatbotul {business_name} a atins limita de {limit} mesaje pentru luna "
            "aceasta.\n\n"
            "Vizitatorii care scriu acum primesc un mesaj că nu li se poate răspunde, "
            "împreună cu numărul dumneavoastră de telefon. Programările începute "
            "înainte de limită se pot finaliza.\n\n"
            "Contorul se resetează pe {reset_date}. Dacă doriți un plan mai mare, ne "
            "puteți scrie oricând.\n\n"
            "SomehowAI"
        ),
        "en": (
            "Hello,\n\n"
            "The {business_name} chatbot has reached its limit of {limit} messages for "
            "this month.\n\n"
            "Visitors writing in now receive a message saying they can't be helped "
            "right now, along with your phone number. Bookings already in progress "
            "before the limit can still finish.\n\n"
            "The counter resets on {reset_date}. If you'd like a larger plan, feel free "
            "to message us anytime.\n\n"
            "SomehowAI"
        ),
    },
    # T6 (D46): owner alert for a booking whose Google Calendar write did not
    # succeed. Sent to client.contact['email'] via EmailService.send_owner_alert()
    # (D45's seam) — the customer's own confirmation is unchanged, this is
    # operational, business-facing text only. {reason} is one of three
    # approved phrases, chosen by category at the call site (revoked/expired
    # token and a token refresh failure share one phrase — both mean "we no
    # longer have a working connection", and the owner's next step is the
    # same either way).
    "OWNER_CALENDAR_SYNC_FAILED_SUBJECT": {
        "ro": "{business_name} — o programare nu a fost adăugată în Google Calendar",
        "en": "{business_name} — a booking wasn't added to Google Calendar",
    },
    "OWNER_CALENDAR_SYNC_FAILED": {
        "ro": (
            "Bună ziua,\n\n"
            "Programarea lui {customer_name} ({customer_email}) pentru {service} pe "
            "{date} la {time} a fost confirmată clientului, dar nu a putut fi adăugată "
            "automat în Google Calendar — {reason}.\n\n"
            "Programarea există în sistem (ID: {appointment_id}). Vă rugăm să o adăugați "
            "manual în calendar pentru moment; ne puteți scrie ca să verificăm conexiunea "
            "cu Google Calendar.\n\n"
            "SomehowAI"
        ),
        "en": (
            "Hello,\n\n"
            "{customer_name}'s booking ({customer_email}) for {service} on {date} at "
            "{time} was confirmed to the customer, but could not be automatically added "
            "to Google Calendar — {reason}.\n\n"
            "The booking exists in the system (ID: {appointment_id}). Please add it to "
            "your calendar manually for now; feel free to message us to check the Google "
            "Calendar connection.\n\n"
            "SomehowAI"
        ),
    },
    # The three reason phrases OWNER_CALENDAR_SYNC_FAILED's {reason} is filled
    # with, keyed by category (see calendar_service.categorize_calendar_failure).
    "CALENDAR_FAILURE_REASON_REVOKED_TOKEN": {
        "ro": "conexiunea cu Google Calendar a expirat",
        "en": "the Google Calendar connection has expired",
    },
    "CALENDAR_FAILURE_REASON_TIMEOUT": {
        "ro": "Google Calendar nu a răspuns la timp",
        "en": "Google Calendar didn't respond in time",
    },
    "CALENDAR_FAILURE_REASON_SERVER_ERROR": {
        "ro": "o eroare temporară Google Calendar",
        "en": "a temporary Google Calendar error",
    },
    # T6.5 (D49): distinct from MESSAGE_LIMIT_EXCEEDED and from the
    # genuinely-no-slots wording (ASK_TIME_NO_SLOTS, DAY_REQUESTED_FULL) -
    # this fires only when availability itself could not be determined
    # (calendar_service.get_busy_slots() returned None, not []), never when
    # it was determined and came back empty. Approved verbatim by Dobre.
    # Live at three call sites: chat.py's day/time-ask short-circuit, and
    # AppointmentService.create_appointment()'s booking-time guard.
    "CALENDAR_CANNOT_VERIFY": {
        "ro": "Momentan nu pot verifica disponibilitatea. Vă rugăm să sunați la {phone} pentru o programare.",
        "en": "I can't check availability right now. Please call {phone} to book.",
    },
    # T6.5 (D49): owner alert for a customer who reached booking confirmation
    # while availability could not be verified. No appointment row exists to
    # mark calendar_sync_failed_at on (unlike OWNER_CALENDAR_SYNC_FAILED,
    # T6/D46) - the booking was never created, so this is the only signal
    # the owner gets. Same seam as D45/D46: EmailService.send_owner_alert().
    "OWNER_CALENDAR_UNAVAILABLE_AT_BOOKING_SUBJECT": {
        "ro": "{business_name} — o programare nu a putut fi verificată în Google Calendar",
        "en": "{business_name} — a booking could not be verified against Google Calendar",
    },
    "OWNER_CALENDAR_UNAVAILABLE_AT_BOOKING": {
        "ro": (
            "Bună ziua,\n\n"
            "{customer_name} ({customer_email}) a încercat să facă o programare pentru "
            "{service} pe {date} la {time}, dar disponibilitatea nu a putut fi verificată "
            "în Google Calendar — conexiunea nu funcționează momentan.\n\n"
            "Nu a fost creată nicio programare în sistem. Clientul a fost rugat să sune la "
            "{phone}. Vă rugăm verificați conexiunea cu Google Calendar cât mai curând.\n\n"
            "SomehowAI"
        ),
        "en": (
            "Hello,\n\n"
            "{customer_name} ({customer_email}) tried to book {service} on {date} at "
            "{time}, but availability could not be verified against Google Calendar — the "
            "connection isn't working right now.\n\n"
            "No appointment was created in the system. The customer was asked to call "
            "{phone}. Please check the Google Calendar connection as soon as possible.\n\n"
            "SomehowAI"
        ),
    },
    # T8 (D50): the client's own email_config could not be decrypted (wrong
    # key or corrupted data). Fires from AppointmentService when a booking's
    # confirmation email was skipped for this reason, and from main.py's
    # startup verification check when it finds a damaged row proactively
    # (no appointment context in that case - hence no {customer_name} etc.).
    "OWNER_EMAIL_CREDENTIALS_CORRUPTED_SUBJECT": {
        "ro": "{business_name} — datele de email nu pot fi citite",
        "en": "{business_name} — your email credentials can't be read",
    },
    "OWNER_EMAIL_CREDENTIALS_CORRUPTED": {
        "ro": (
            "Bună ziua,\n\n"
            "Datele de conectare la contul dumneavoastră de email (folosite pentru "
            "confirmările trimise clienților) nu mai pot fi citite din sistem. Este "
            "posibil ca emailurile de confirmare să nu mai ajungă la clienți până "
            "când reconfigurați aceste date.\n\n"
            "Vă rugăm să ne contactați pentru a le reconfigura.\n\n"
            "SomehowAI"
        ),
        "en": (
            "Hello,\n\n"
            "Your email account credentials (used for the confirmations sent to "
            "your customers) can no longer be read by the system. Confirmation "
            "emails may not be reaching your customers until these are "
            "reconfigured.\n\n"
            "Please contact us to reconfigure them.\n\n"
            "SomehowAI"
        ),
    },
    # T8 (D50): the client's own Google Calendar token could not be
    # decrypted. Only fires from main.py's startup verification check - a
    # live booking attempt with the same underlying problem already goes
    # through CALENDAR_CANNOT_VERIFY / OWNER_CALENDAR_UNAVAILABLE_AT_BOOKING
    # (T6.5), which has appointment context this doesn't.
    "OWNER_CALENDAR_CREDENTIALS_CORRUPTED_SUBJECT": {
        "ro": "{business_name} — conexiunea cu Google Calendar nu poate fi citită",
        "en": "{business_name} — your Google Calendar connection can't be read",
    },
    "OWNER_CALENDAR_CREDENTIALS_CORRUPTED": {
        "ro": (
            "Bună ziua,\n\n"
            "Datele de conectare la Google Calendar nu mai pot fi citite din "
            "sistem. Este posibil ca programările noi să nu mai fie adăugate "
            "automat în calendar până când reconectați contul.\n\n"
            "Vă rugăm să ne contactați pentru a reconecta Google Calendar.\n\n"
            "SomehowAI"
        ),
        "en": (
            "Hello,\n\n"
            "Your Google Calendar connection details can no longer be read by "
            "the system. New bookings may not be added to your calendar "
            "automatically until it's reconnected.\n\n"
            "Please contact us to reconnect Google Calendar.\n\n"
            "SomehowAI"
        ),
    },
    "SESSION_ALREADY_DONE": {
        "ro": "Programarea a fost finalizată. Dacă doriți altceva, îmi spuneți.",
        "en": "The booking has been completed. If you'd like anything else, just let me know.",
    },
    "APPOINTMENT_CREATE_EXCEPTION": {
        "ro": "Nu am putut finaliza programarea. Vă rugăm să sunați la {phone}.",
        "en": "We couldn't complete the booking. Please call {phone}.",
    },

    # ── Booking flow: service-change mid-flow acknowledgment. No approved
    #    equivalent when this group was first added — the wording table
    #    never covered this scenario. RO "name" was fixed first: T2.5 (D32)
    #    replaced its trailing "Cum te cheamă?" with the newly-approved
    #    UNIVERSAL_NAME_ASK phrase (one of T0.6c's original 5 "Cum te
    #    cheamă?" sites) — the EN variant already matched and needed no
    #    change. RO "email"/"day" were fixed later, FIX-C (Session 55, D55) —
    #    Dobre's approved formal text, supplied directly. TIME/GENERIC remain
    #    informal-by-omission (no "tu"/"dumneavoastră" marker either way) and
    #    were not part of either fix. ──

    "SERVICE_CHANGE_ACK_NAME": {
        "ro": "Schimbăm la {service}! Cum vă numiți?",
        "en": "Switching to {service}! What's your name?",
    },
    "SERVICE_CHANGE_ACK_EMAIL": {
        "ro": "Am schimbat la {service}. Pe ce adresă de email să trimit confirmarea?",
        "en": "Switched to {service}. What email address should I send the confirmation to?",
    },
    "SERVICE_CHANGE_ACK_DAY": {
        "ro": "Am schimbat la {service}. În ce zi doriți programarea?",
        "en": "Switched to {service}. What day would you like to book?",
    },
    "SERVICE_CHANGE_ACK_TIME": {
        "ro": "Schimbăm la {service}! La ce oră?",
        "en": "Switching to {service}! At what time?",
    },
    "SERVICE_CHANGE_ACK_GENERIC": {
        "ro": "Schimbăm la {service}!",
        "en": "Switching to {service}!",
    },

    # ── Booking flow: day+weekday mismatch ("27 vineri" but 27 isn't a
    #    Friday). No approved equivalent. ──

    "DAY_WEEKDAY_MISMATCH": {
        "ro": "Data {day_number} nu corespunde zilei de {weekday}. Avem disponibil: {available_days}. Ce zi preferi?",
        "en": "Day {day_number} doesn't fall on a {weekday}. Available days: {available_days}. Which would you prefer?",
    },

    # ── Appointment creation failure reasons (app/services/appointment_service.py). ──

    "APPOINTMENT_MISSING_DATE_TIME": {
        "ro": "Date sau oră lipsă. Vă rugăm completați toate datele.",
        "en": "Missing date or time. Please fill in all details.",
    },
    "APPOINTMENT_INVALID_DATE_FORMAT": {
        "ro": "Format de dată sau oră invalid.",
        "en": "Invalid date or time format.",
    },
    "APPOINTMENT_DATE_IN_PAST": {
        "ro": "Nu se pot face programări în trecut. Vă rugăm alegeți o dată viitoare.",
        "en": "Appointments cannot be made in the past. Please choose a future date.",
    },
    "APPOINTMENT_SLOT_JUST_BOOKED": {
        "ro": "Acest slot tocmai a fost rezervat. Vă rugăm alegeți altă oră.",
        "en": "This slot was just booked. Please choose another time.",
    },
    "APPOINTMENT_SLOT_NO_LONGER_AVAILABLE": {
        "ro": "Acest slot nu mai este disponibil. Vă rugăm alegeți altă oră.",
        "en": "This slot is no longer available. Please choose another time.",
    },
    "APPOINTMENT_CREATION_ERROR_GENERIC": {
        "ro": "Eroare la crearea programării. Vă rugăm încercați din nou.",
        "en": "Error creating appointment. Please try again.",
    },

    # ── OpenAI call failure fallbacks (app/services/ai_service.py::AIService.chat()).
    #    Reachable for Starter-plan clients (no booking state machine at all)
    #    and for Professional clients during genuine idle-phase chat. ──

    "OPENAI_API_ERROR": {
        "ro": "Îmi pare rău, am întâmpinat o problemă tehnică. Vă rog încercați din nou.",
        "en": "Sorry, we encountered a technical issue. Please try again.",
    },
    "OPENAI_GENERIC_ERROR": {
        "ro": "Eroare tehnică. Vă rugăm încercați din nou sau contactați-ne direct.",
        "en": "Technical error. Please try again or contact us directly.",
    },

    # ── Approved messages with NO call site anywhere in the code today.
    #    Added unused per T0.6c's instructions — nothing currently renders
    #    this text; see BACKEND-STATE.md Session 9 Findings for what
    #    partially-overlapping-but-differently-worded code exists instead. ──

    "DAY_REQUESTED_FULL": {
        "ro": "{day} este ocupat. Cea mai apropiată zi liberă este {next_day}, de la {first_slot}. Vă convine?",
        "en": "{day} is fully booked. The next available day is {next_day}, from {first_slot}. Does that work?",
    },
    "DAY_OUTSIDE_WORKING_HOURS": {
        "ro": "{day} nu lucrăm. Prima zi disponibilă este {next_day}. Vă convine?",
        "en": "We are closed on {day}. The first available day is {next_day}. Does that work?",
    },
    "DAY_IN_THE_PAST": {
        "ro": "Ziua aceea a trecut deja. Cea mai apropiată disponibilitate este {next_day}. Vă convine?",
        "en": "That day has already passed. The nearest availability is {next_day}. Does that work?",
    },
    "DAY_NOT_UNDERSTOOD": {
        "ro": "Nu am înțeles ziua. Îmi puteți spune data sau ziua săptămânii?",
        "en": "I did not catch the day. Could you give me the date or the weekday?",
    },
    "DAY_BEYOND_WINDOW": {
        "ro": "Momentan pot face programări doar până pe {last_day}. Pentru o dată mai îndepărtată, sunați la {phone}.",
        "en": "I can currently book up to {last_day}. For a later date, please call {phone}.",
    },
    # D-Manual-1 #5: a bare day number ("12") with no month, that resolves
    # into the past — ambiguous about which month, not a deliberate past
    # reference. Distinct from DAY_IN_THE_PAST, which still fires for an
    # explicit month+day naming a past date on purpose.
    "ASK_WHICH_MONTH": {
        "ro": "Pentru ce lună? Spuneți-mi data completă, de exemplu «12 septembrie».",
        "en": "Which month? Please give me the full date, for example «12 September».",
    },
    # D-Manual-1 #7: a bare month name ("august") — an incomplete date, not
    # a request beyond the booking window.
    "ASK_DAY_IN_MONTH": {
        "ro": "În ce zi din {month}?",
        "en": "Which day in {month}?",
    },
    "EMAIL_CHANGED_MID_FLOW": {
        "ro": "Am notat noul email: {email}.",
        "en": "Noted, new email: {email}.",
    },

    # ── T0.10: turn classification — service disambiguation, name validation,
    #    and the two direct-field mid-flow question answers (services, schedule).
    #    Live via app/routers/chat.py's turn classifier. ──

    "AMBIGUOUS_SERVICE": {
        "ro": "Care serviciu doriți: {a} sau {b}?",
        "en": "Which service would you like: {a} or {b}?",
    },
    # ── T3c.5 (S16, D36): fuzzy service-name guess confirmation. Live via
    #    app/routers/chat.py's turn classifier, find_fuzzy_service_guess()
    #    (ai_service.py) - only reached when the exact/prefix pass above
    #    found nothing at all and exactly one service is within the table's
    #    edit-distance threshold. ──
    "SERVICE_GUESS_CONFIRM": {
        "ro": "Ați vrut *{service}*?",
        "en": "Did you mean *{service}*?",
    },
    # ── D53 (FIX-A): output-guard redirect. Shown instead of GPT's own reply
    #    whenever ai_service.contains_booking_confirmation_language() fires
    #    on genuine GPT output with no real appointment created this turn —
    #    live via app/routers/chat.py's guard at all three ai_service.chat()
    #    call sites. Approved wording, not a generic error message. ──
    "BOOKING_CONFIRMATION_GUARD_REDIRECT": {
        "ro": "Vă pot programa acum. Pentru ce serviciu doriți programare?",
        "en": "I can book that for you. Which service would you like?",
    },
    "INVALID_NAME": {
        "ro": "Nu am înțeles numele. Îmi puteți spune cum vă numiți?",
        "en": "I did not catch that. Could you tell me your name?",
    },
    "SERVICES_LIST": {
        "ro": "Serviciile noastre sunt: {services}.",
        "en": "Our services are: {services}.",
    },
    "SCHEDULE_INFO": {
        "ro": "Lucrăm {schedule_summary}.",
        "en": "We are open {schedule_summary}.",
    },
    "SCHEDULE_INFO_NO_DATA": {
        "ro": "Nu am programul la îndemână. Vă rugăm să sunați la {phone}.",
        "en": "I don't have the schedule on hand. Please call {phone}.",
    },

    # ── Added for T0.6d, deliberately NOT wired to any call site yet.
    #    Several existing chat.py sites duplicate these scenarios with
    #    divergent wording; T0.6d decides which text wins and rewires
    #    them. See BACKEND-STATE.md Session 9 Findings for the full list
    #    of divergent sites and which of this module's keys each one
    #    should eventually converge on. ──

    "TIME_REQUESTED_TAKEN": {
        "ro": "{time} este ocupat. Cel mai apropiat liber este {nearest}. Vă convine?",
        "en": "{time} is taken. The nearest available is {nearest}. Does that work?",
    },
    "FINAL_CONFIRMATION": {
        "ro": "Vă rezerv {service} {day} la {time}, pe numele {name}. Confirmați?",
        "en": "I will book {service} on {day} at {time}, under {name}. Shall I confirm?",
    },
    # Approved by Dobre alongside FINAL_CONFIRMATION — the wording table's own
    # line has no email placeholder, but the customer needs to see the address
    # before confirming, so it's appended as its own sentence.
    "FINAL_CONFIRMATION_EMAIL_LINE": {
        "ro": "Confirmarea va fi trimisă pe {email}.",
        "en": "The confirmation will be sent to {email}.",
    },
    # Day-change acknowledgment, formal register, paired with ASK_TIME_WITH_SLOTS
    # for the actual time question (T0.6d Part B site 2).
    "DAY_CHANGED_ACK": {
        "ro": "Am schimbat ziua.",
        "en": "Day changed.",
    },

    # ── T0.6e: medical-advice guardrail. GPT must never be asked to answer a
    #    symptom/medical-advice question — this is a liability boundary, not a
    #    wording choice. See BACKEND-DECISIONS.md D23. ──

    "MEDICAL_ADVICE_DEFLECTION": {
        "ro": "Nu pot oferi sfaturi medicale. Pentru orice problemă de sănătate, sunați la {phone} și vorbiți cu un medic.",
        "en": "I cannot give medical advice. For any health concern, please call {phone} and speak with a doctor.",
    },

    # ── D42: professional-advice deflection (S22), all verticals. Distinct
    #    from MEDICAL_ADVICE_DEFLECTION above — that one is symptom-specific
    #    and vertical-gated (health only); these three fire for any client
    #    asking the bot to make a professional judgment call it isn't
    #    qualified to make (a clutch, a contract clause, a molar). The fixed
    #    sentence ends where the approved wording's own follow-up field
    #    question would begin — the actual next field is rendered by the
    #    same generate_booking_message()/build_final_confirmation_message()
    #    call every other classifier branch already uses, not hardcoded here,
    #    since it isn't always "service" (see D42). ──

    "ADVICE_DEFLECTION_FRESH_BOOKING": {
        "ro": "Nu pot să vă spun eu cât de grav e — asta vede un specialist la fața locului. Hai să vă facem o programare.",
        "en": "I can't tell you how serious it is — a specialist needs to see it in person. Let's get you booked in.",
    },
    "ADVICE_DEFLECTION_MIDFLOW": {
        "ro": "Nu pot să vă dau o părere despre asta. Vă spune specialistul când veniți.",
        "en": "I can't give you an opinion on that. The specialist will tell you when you come in.",
    },
    "ADVICE_DEFLECTION_STANDALONE": {
        "ro": "Asta nu pot să vă spun eu — e nevoie de un specialist. Vă pot face o programare, sau ne puteți suna la {phone}.",
        "en": "I can't advise on that — you need a specialist. I can book you an appointment, or you can call us at {phone}.",
    },

    # ── T0.6f Wording 2: a repeated greeting mid-conversation (no booking in
    #    progress) must not echo the same greeting sentence verbatim. ──

    "REPEATED_GREETING": {
        "ro": "Spuneți-mi cu ce vă pot ajuta.",
        "en": "Tell me how I can help.",
    },

    # ── T0.6f Defect 2: name rejection loop's third attempt — explains why a
    #    full name is needed instead of accepting silently. Reject, reject,
    #    explain, accept. ──

    "NAME_REQUIRED_EXPLANATION": {
        "ro": "Am nevoie de numele dumneavoastră complet pentru programare. Îl puteți scrie?",
        "en": "I need your full name for the booking. Could you write it?",
    },

    # ── T2.5 (D32): approved replacement for the "Universal name re-ask"
    #    hardcoded literal ("Cum te cheamă?") — an open gap since T0.6d.
    #    Live via chat.py's Universal name re-ask short-circuit and
    #    SERVICE_CHANGE_ACK_NAME's own RO text. ──

    "UNIVERSAL_NAME_ASK": {
        "ro": "Cum vă numiți?",
        "en": "What's your name?",
    },

    # ── T3a.5 (D33): approved wording for accepting a GPT-recommended
    #    service on "da" (S10). Hardcodes the name step as the follow-up -
    #    verified true by construction, not assumed: this only ever renders
    #    right after booking_state is reset to DEFAULT_BOOKING_STATE (the
    #    same idle->collecting transition every other entry point uses), so
    #    name/email/day/time are always None at this point. Live via
    #    chat.py's idle-phase pending_disambiguation resolution. ──

    "SERVICE_RECOMMENDED_ACCEPTED": {
        "ro": "Am notat: {service}. Cum vă numiți?",
        "en": "Noted: {service}. What's your name?",
    },
}


class MessageKeyError(KeyError):
    """Raised when a message key does not exist in MESSAGES."""


class MessageLanguageError(KeyError):
    """Raised when a message key exists but has no entry for the requested language."""


def get_message(key: str, language: str) -> str:
    """
    Look up a message template by key and language.

    Fails loudly — a typo'd key or an unsupported language raises
    immediately, rather than silently returning "" and shipping a blank
    reply to a customer.
    """
    if key not in MESSAGES:
        raise MessageKeyError(f"Unknown message key: {key!r}")
    entry = MESSAGES[key]
    if language not in entry:
        raise MessageLanguageError(
            f"No {language!r} text for message key {key!r} (has: {sorted(entry.keys())})"
        )
    return entry[language]
