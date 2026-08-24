"""
# RELOAD: v1
FlowzyAI v5.0 - Chat Router
Booking state is managed entirely by Python. The AI model only generates natural language.
"""

import asyncio
import re
import os
from datetime import date as _date_cls
from typing import Optional

_DEBUG = os.getenv("DEBUG", "").lower() in ("1", "true", "yes")
_turn_counter = 0  # Global turn counter for easier log correlation

def _diag(*args):
    """Structured diagnostic logger — stdout only, gated by DEBUG=true."""
    if not _DEBUG:
        return
    msg = " ".join(str(a) for a in args)
    __import__("builtins").print(msg, flush=True)

_EMAIL_RE = re.compile(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}')
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db, get_db_session
from app.models import Client
from app.services import (
    ClientService, UsageService, AppointmentService,
    get_ai_service, get_calendar_service
)
from app.services.calendar_service import categorize_calendar_failure
from app.services.session_service import SessionService, get_booking_state, DEFAULT_BOOKING_STATE
from app.services.ai_service import (
    is_booking_intent, extract_all_fields, _is_abort, _is_simple_affirmation, _extract_time,
    find_service_in_message, find_service_candidates, find_recommended_services, find_fuzzy_service_guess, _nearest_slot, _is_negation,
    generate_booking_message, _is_offtopic_collecting, find_matching_day,
    looks_like_email_typo, is_question_signal, classify_question_topic,
    contains_obscenity, _build_schedule_summary, _format_times, _day_phrase_from_state,
    _has_date_signal, resolve_day_outcome, build_day_outcome_message,
    build_final_confirmation_message, _parse_hhmm, is_medical_advice_request,
    match_disambiguation_reply, is_structurally_invalid_name, is_greeting_message,
    is_health_vertical, is_professional_advice_request, _is_email_change_intent,
    gpt_reply_already_asks_field, contains_booking_confirmation_language,
)
from app.messages import get_message
from app.auth import validate_client_id_shape


from app.utils.logger import get_logger, LogContext
from app.utils.text import capitalize_name

logger = get_logger(__name__)
router = APIRouter(prefix="/api", tags=["chat"])


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: Optional[str] = None


class ChatResponse(BaseModel):
    success: bool
    message: str
    session_id: str
    bot_name: str
    appointment_created: bool = False
    appointment_details: Optional[dict] = None


def _apply_confirmation_guard(
    reply_text: str, language: str, appointment_created: bool,
    client_id: str, session_id: str, phase: Optional[str],
) -> str:
    """
    D53 (FIX-A), Layer 2: the last line of defense against GPT confirming a
    booking that never happened. Call this on GPT's raw reply at EVERY
    ai_service.chat() call site in this file, immediately on return —
    before that text is combined with anything else or saved/returned.
    Never call it against a Python-templated FSM message: FINAL_CONFIRMATION's
    own approved wording contains "Vă rezerv", one of the trigger phrases
    ai_service.contains_booking_confirmation_language() checks for, so
    running this against a final response string would block a real
    confirmation, not just a hallucinated one.

    `appointment_created` must be the real fact for this request — whether
    AppointmentService.create_appointment() actually succeeded earlier on
    this control-flow path — never inferred from phase or from the reply
    text itself (see D53). Every call site in this file passes
    `_appointment_created_this_turn`, a single local flag set True only at
    the one place an appointment is actually created (SC-CONFIRM); since
    that block returns immediately on success, the flag is structurally
    always False by the time any of the three GPT call sites run today —
    but the guard reads the real variable rather than assuming that, so a
    future code path that legitimately creates a booking before calling GPT
    stays correctly un-blocked as long as it sets the same flag.
    """
    if appointment_created or not contains_booking_confirmation_language(reply_text):
        return reply_text
    logger.error(
        f"[D53-GUARD] GPT attempted a false booking confirmation — blocked. "
        f"client_id={client_id} session_id={session_id} phase={phase!r} "
        f"reply={reply_text[:200]!r}"
    )
    return get_message("BOOKING_CONFIRMATION_GUARD_REDIRECT", "en" if language == "en" else "ro")


async def cleanup_expired_sessions():
    """Retention cleanup — runs hourly, once per gunicorn worker (T7/D47:
    4 workers each run this loop against the same DB). Deletes ChatSession
    rows past the 30-day retention period (D13) and Appointment rows past
    the 24-month retention period (D47). Both are plain conditional
    DELETEs with no read-then-write step, so running this concurrently
    from multiple workers is safe — see D47."""
    while True:
        try:
            async with get_db_session() as db:
                svc = SessionService(db)
                await svc.cleanup_expired()
                appt_svc = AppointmentService(db)
                await appt_svc.delete_old_appointments()
        except Exception as e:
            logger.error(f"Retention cleanup error: {e}")
        await asyncio.sleep(3600)


@router.post("/chat/{client_id}", response_model=ChatResponse)
async def chat(
    client_id: str,
    request: ChatRequest,
    http_request: Request,
    db: AsyncSession = Depends(get_db),
    _shape: str = Depends(validate_client_id_shape),
):
    with LogContext(client_id=client_id, endpoint="/chat"):
        # D53 (FIX-A) Layer 2: real, request-scoped fact — set True only at
        # the one place an appointment is actually created (SC-CONFIRM,
        # below). Read by _apply_confirmation_guard() at every GPT call
        # site; never inferred from phase or from a reply's own text.
        _appointment_created_this_turn = False

        client_svc = ClientService(db)
        client = await client_svc.get_active_client(client_id)

        if not client:
            raise HTTPException(status_code=404, detail="Client not found or inactive")

        usage_svc = UsageService(db)

        rate_ok, rate_msg = await usage_svc.check_rate_limit(client_id)
        if not rate_ok:
            return ChatResponse(success=False, message=rate_msg, session_id="", bot_name=client.bot_name)

        is_spam, spam_msg = await usage_svc.check_spam(client_id, request.message)
        if is_spam:
            return ChatResponse(success=False, message=spam_msg, session_id="", bot_name=client.bot_name)

        session_svc = SessionService(db)
        is_professional = "calendar" in client.features

        # T5 (D45, Dobre's decision 5): a booking already in progress when
        # the quota runs out completes rather than being cut off — cutting
        # a customer off mid-flow is worse for the business than a few
        # messages over the line. "In progress" reads as the state machine
        # actively collecting fields or picking a slot. A read-only peek
        # (not get_or_create — that would create a session row for a
        # brand-new, quota-blocked visitor before we know we need one) at
        # any existing, non-expired session tells us the phase before the
        # quota gate decides. A visitor with no session_id yet cannot be
        # mid-booking by construction.
        _mid_booking = False
        if is_professional and request.session_id:
            _existing_messages = await session_svc.peek_active_session(client_id, request.session_id)
            if _existing_messages is not None:
                _mid_booking = get_booking_state(_existing_messages).get("phase") in ("collecting", "scheduling")

        allowed, used, limit = await usage_svc.check_message_limit(client_id, client.message_limit)
        if not allowed and not _mid_booking:
            _lang_check = (client.widget_config or {}).get('language', 'ro')
            _lang = _lang_check if _lang_check == 'en' else 'ro'
            _phone = (client.contact or {}).get('phone', '')
            _limit_msg = get_message("MESSAGE_LIMIT_EXCEEDED", _lang).format(phone=_phone)
            return ChatResponse(
                success=False,
                message=_limit_msg,
                session_id="", bot_name=client.bot_name
            )

        session_id, history = await session_svc.get_or_create(client_id, request.session_id)

        # Extract booking state and clean chat history
        booking_state = get_booking_state(history)
        chat_history = [m for m in history if m.get("role") != "system_state"]
        logger.debug(f"[ENTRY] phase={booking_state.get('phase')} | msg={repr(request.message)}")

        language = (client.widget_config or {}).get('language', 'ro')

        # ── Booking State Machine (3 phases: idle → collecting → scheduling → done) ──
        available_days: Optional[list] = None

        if is_professional:
            phase = booking_state.get("phase", "idle")
            msg = request.message

            global _turn_counter
            _turn_counter += 1
            _diag(f"\n{'=' * 60}")
            _diag(f"=== TURN {_turn_counter} | client={client_id} ===")
            _diag(f"[INPUT] User: {repr(msg[:120])}")
            _diag(f"[STATE BEFORE] phase={phase} | service={booking_state.get('service')!r} | name={booking_state.get('name')!r} | email={booking_state.get('email')!r} | day={booking_state.get('day')!r} | time={booking_state.get('time')!r} | awaiting_field={booking_state.get('awaiting_field')!r} | proposed_time={booking_state.get('proposed_time')!r}")

            logger.debug(f"[booking] client={client_id} phase={phase} msg={repr(msg[:60])}")

            # Abort detection — always checked first (except idle/done)
            if phase not in ("idle", "done") and _is_abort(msg):
                booking_state = dict(DEFAULT_BOOKING_STATE)
                phase = "idle"
                logger.info("[booking] Aborted — reset to idle")
                _abort_msg = get_message("CANCELLED_MID_FLOW", language if language == "en" else "ro")
                _abort_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                await session_svc.save_messages(session_id, request.message, _abort_msg, booking_state=_abort_clean)
                await usage_svc.increment_messages(client_id)
                await client_svc.update_last_activity(client_id)
                _diag(f"[ABORT] Aborted → returning Python msg, no GPT")
                return ChatResponse(success=True, message=_abort_msg, session_id=session_id, bot_name=client.bot_name)

            else:
                # Fetch available days when in active booking flow.
                # Cache in calendar_service (5-min TTL) means only the FIRST turn per conversation
                # makes a real API call; subsequent turns are instant cache hits.
                if phase in ("collecting", "scheduling"):
                    try:
                        # calculate per-service duration for slot checking
                        _svc_key = (booking_state.get("service") or "").lower().strip()
                        _svc_durations = client.service_durations or {}
                        _duration = next(
                            (mins for k, mins in _svc_durations.items() if k.lower().strip() == _svc_key),
                            None
                        ) if _svc_key else None
                        calendar_svc = get_calendar_service(client)
                        available_days = await asyncio.wait_for(
                            calendar_svc.get_next_available_days(14, service_duration_minutes=_duration),
                            timeout=8.0
                        )
                        if available_days is None:
                            # T6.5 (D49): token dead/missing before any call
                            # was attempted (Shape A, D46's own open Finding) -
                            # every hour would otherwise compute as free.
                            # Only short-circuits while the customer is
                            # actually being asked for a day/time answer that
                            # would need this data - service/name/email don't
                            # need calendar, and the scheduling-phase "da"
                            # confirmation goes through AppointmentService's
                            # own booking-time guard instead (see D49).
                            if phase == "collecting" and booking_state.get("awaiting_field") in ("day", "time"):
                                _cu_lang = "en" if language == "en" else "ro"
                                _cu_phone = (client.contact or {}).get("phone", "")
                                _cu_msg = get_message("CALENDAR_CANNOT_VERIFY", _cu_lang).format(phone=_cu_phone)
                                _cu_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                                await session_svc.save_messages(session_id, request.message, _cu_msg, booking_state=_cu_clean)
                                await usage_svc.increment_messages(client_id)
                                await client_svc.update_last_activity(client_id)
                                _diag(f"[CALENDAR-UNAVAILABLE] awaiting_field={booking_state.get('awaiting_field')!r} → Python message, no GPT")
                                return ChatResponse(success=True, message=_cu_msg, session_id=session_id, bot_name=client.bot_name)
                            available_days = []
                        _diag(f"[SLOTS] Phase: {booking_state.get('phase')}")
                        _diag(f"[SLOTS] Day selected: {booking_state.get('day')}")
                        _diag(f"[SLOTS] Available days fetched: {len(available_days)} days")
                        for d in available_days:
                            slots = d.get("slots", [])
                            _diag(f"[SLOTS]   {d.get('date')} ({d.get('day_name')}): {len(slots)} slots → {slots}")
                        # Log slots for the selected day specifically
                        _selected_day = booking_state.get("day", "")
                        _slots_for_day = []
                        for _d in available_days:
                            _day_name = (_d.get("day_name") or "").lower()
                            _date_str = (_d.get("date") or "")
                            if _selected_day and (_selected_day.lower() in _day_name or _selected_day.lower() in _date_str):
                                _slots_for_day = _d.get("slots", [])
                                break
                        _diag(f"[SLOTS] Slots for selected day ({_selected_day}): {_slots_for_day}")
                        _diag(f"[SLOTS] Number of slots for selected day: {len(_slots_for_day)}")
                    except Exception as e:
                        # T6 (D46): behaviour unchanged (still falls back to
                        # "no slots"), but the category is now in the log so
                        # a dead token doesn't read identically to a
                        # genuinely fully-booked window. In practice most
                        # calendar-originated failures never reach this
                        # except — calendar_service.get_busy_slots() already
                        # swallows and logs them one layer down (see D46) —
                        # this mainly catches the 8s wait_for timeout itself.
                        category = categorize_calendar_failure(e)
                        logger.warning(f"[booking] Calendar fetch error ({category}, {type(e).__name__}): {e}")
                        _diag(f"[SLOTS] ERROR fetching calendar ({category}): {e}")
                        available_days = []

                # DONE → block every message EXCEPT one carrying booking intent
                # (T3e.5, S26, D41): a customer asking for a second appointment
                # in the same conversation ("mai vreau una") must not be told
                # to start a new conversation - falls through to "idle" so the
                # existing idle-phase intent detection just below (the same
                # is_booking_intent()/find_service_in_message() check every
                # brand-new conversation already goes through) resets
                # booking_state completely and starts a fresh booking - not a
                # second mechanism. Anything else in the done phase is
                # unchanged.
                if phase == "done":
                    if is_booking_intent(msg, language):
                        phase = "idle"
                        # T8.5 (D51): a completed booking followed by a new
                        # one must never share a ChatSession row with a
                        # DIFFERENT customer's data - GDPR export/erasure
                        # (both scan a session's whole message content for
                        # one email, T8.5) would otherwise hand one
                        # customer's export the other's typed content, or
                        # delete it out from under them. The new booking's
                        # own email isn't known yet at this exact point (not
                        # collected this turn), so "only split if it turns
                        # out to differ" would mean retroactively re-keying
                        # messages already saved under the old session_id
                        # once the email IS known, deep inside this file's
                        # dispersed return sites - the kind of restructuring
                        # T1.5 gates. Splitting unconditionally is a strict
                        # superset of the safety property (never two
                        # customers in one row) and costs only: a same-
                        # person repeat booking (S26) now spans two
                        # ChatSession rows instead of one, which nothing in
                        # this codebase currently depends on. Reassigning
                        # session_id/history here is enough - both are
                        # locals every later save_messages()/ChatResponse()
                        # call in this request already references by name;
                        # no other call site changes. session_id=None forces
                        # get_or_create() down its own existing
                        # fresh-session path (same one an expired/unknown
                        # session_id already takes - not a new mechanism).
                        session_id, history = await session_svc.get_or_create(client_id, None)
                    else:
                        _done_msg = get_message("SESSION_ALREADY_DONE", language if language == "en" else "ro")
                        return ChatResponse(
                            success=True, message=_done_msg,
                            session_id=session_id, bot_name=client.bot_name
                        )

                # T0.10: True when THIS message is the one that starts the booking —
                # it already served its purpose (triggering the idle→collecting
                # transition below); the turn classifier must not reclassify it.
                _fresh_booking_start = False

                # T3a.5 (Defect 1, S7): initialized unconditionally here, not
                # inside "if phase == 'collecting':" below — SC2's own
                # "SKIP" fallthrough can reset booking_state["phase"] to
                # "collecting" mid-turn while the local `phase` variable
                # here was still "scheduling" when this function started,
                # which would otherwise leave this name unbound by the time
                # the classifier block reads it.
                _email_changed_mid_collecting_ack = None

                # IDLE → detect booking intent
                if phase == "idle":
                    # T3a.5 (Defect 3, S10): a reply to the bot's own
                    # GPT-driven service recommendation (recorded into
                    # `pending_disambiguation` by the GPT post-processing
                    # block further down, on whichever earlier turn produced
                    # it), resolved before the ordinary intent-detection
                    # checks below — same "the bot itself supplied this
                    # candidate set, so this is the most confident possible
                    # plain answer" reasoning T0.6e's own collecting-phase
                    # resolution already uses (chat.py's pending-disambiguation
                    # block inside the classifier), reused here rather than a
                    # second mechanism, per the task's own instruction — just
                    # triggered by a recommendation instead of a customer-typed
                    # ambiguous match, and resolved here (idle phase) rather
                    # than there (that block is gated to collecting/scheduling,
                    # which this turn hasn't reached yet).
                    _idle_pending_rec = booking_state.get("pending_disambiguation")
                    if _idle_pending_rec and _is_simple_affirmation(msg):
                        booking_state = dict(DEFAULT_BOOKING_STATE)
                        booking_state["phase"] = "collecting"
                        _rec_lang = "en" if language == "en" else "ro"
                        if len(_idle_pending_rec) == 1:
                            booking_state["service"] = _idle_pending_rec[0]
                            # Computed, not hardcoded, for the same reason
                            # every other awaiting_field derivation in this
                            # file is — but structurally this is always
                            # "name": booking_state was just reset above, so
                            # name/email/day/time are always None here. The
                            # approved wording ("Am notat: {service}. Cum vă
                            # numiți?") hardcodes name as the follow-up on
                            # that basis, verified here, not assumed.
                            if not booking_state.get("name"):        booking_state["awaiting_field"] = "name"
                            elif not booking_state.get("email"):     booking_state["awaiting_field"] = "email"
                            elif not booking_state.get("day"):       booking_state["awaiting_field"] = "day"
                            elif not booking_state.get("time"):      booking_state["awaiting_field"] = "time"
                            else:                                     booking_state["awaiting_field"] = None
                            _rec_msg = get_message("SERVICE_RECOMMENDED_ACCEPTED", _rec_lang).format(
                                service=booking_state["service"]
                            )
                        else:
                            # Dobre's decision: 2+ recommended services and a
                            # bare "da" — the bot asks which one, it does not
                            # pick. Existing AMBIGUOUS_SERVICE wording, no new
                            # text. `pending_disambiguation` stays set; the
                            # customer's next reply is resolved by the
                            # existing collecting-phase block (now reachable,
                            # since phase is "collecting" from here on).
                            booking_state["pending_disambiguation"] = _idle_pending_rec
                            booking_state["awaiting_field"] = "service"
                            _rec_head = ", ".join(_idle_pending_rec[:-1])
                            _rec_msg = get_message("AMBIGUOUS_SERVICE", _rec_lang).format(
                                a=_rec_head, b=_idle_pending_rec[-1]
                            )
                        phase = "collecting"
                        _rec_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                        await session_svc.save_messages(session_id, request.message, _rec_msg, booking_state=_rec_clean)
                        await usage_svc.increment_messages(client_id)
                        await client_svc.update_last_activity(client_id)
                        _diag(f"[GPT-RECOMMEND-RESOLVED] {_idle_pending_rec!r} → {_rec_msg[:80]!r}")
                        return ChatResponse(success=True, message=_rec_msg, session_id=session_id, bot_name=client.bot_name)
                    elif _idle_pending_rec:
                        # Not an affirmation - a stale recommendation from an
                        # earlier, unrelated turn must not linger and be
                        # accepted by a later, unrelated "da"-like reply that
                        # was never about it. Clear it and fall through to
                        # the ordinary intent-detection checks below - if
                        # this message names a service directly, they already
                        # handle it correctly without needing this mechanism.
                        booking_state["pending_disambiguation"] = None

                    _intent = is_booking_intent(msg, language)
                    _diag(f"[INTENT] is_booking_intent({repr(msg[:60])!r}) → {_intent}")

                    # Check 2: user mentions a known service (implicit booking intent)
                    # Guard: info questions ("cât costă", "price", etc.) are NOT booking intents
                    _detected_service: Optional[str] = None
                    _detected_candidates: list = []
                    if not _intent:
                        _info_keywords = [
                            "cât costă", "cat costa", "preț", "pret", "durează", "dureaza",
                            "detalii", "informații", "informatii", "info", "ce include",
                            "how much", "price", "cost", "details", "duration", "what is",
                            "despre", "explică", "explica", "spune-mi", "spune mi",
                        ]
                        _is_info = any(kw in msg.lower() for kw in _info_keywords)
                        _diag(f"[INTENT] info question check: {_is_info}")
                        if not _is_info:
                            from app.services.ai_service import find_service_in_message as _fsim
                            _detected_service = _fsim(msg, client.service_durations, client.knowledge_base or "")
                            _diag(f"[INTENT] find_service_in_message({repr(msg[:60])!r}) → {_detected_service!r}")
                            # D53 Layer 1: a bare prefix like "consult" or
                            # "detart" matches 2+ real services ("consultatie"
                            # AND "consultatie de urgenta") — find_service_in_message()
                            # is a single-value API and collapses that ambiguity
                            # to None, which used to mean the FSM was never
                            # entered at all: is_booking_intent() alone doesn't
                            # fire on a bare service fragment either, so the
                            # turn fell all the way through to the idle GPT
                            # path with nothing to stop it inventing a
                            # confirmation (real manual-testing transcript,
                            # D53). Recover the candidate set directly when the
                            # single-value lookup came back empty, so an
                            # ambiguous prefix still enters the FSM and asks
                            # which — never silently drops to idle.
                            if not _detected_service:
                                _detected_candidates = find_service_candidates(
                                    msg, client.service_durations, client.knowledge_base or ""
                                )
                                _diag(f"[INTENT] find_service_candidates({repr(msg[:60])!r}) → {_detected_candidates!r}")

                    if _intent or _detected_service:
                        booking_state = dict(DEFAULT_BOOKING_STATE)
                        booking_state["phase"] = "collecting"
                        # Pre-fill service even for explicit-intent messages ("vreau o programare la detartraj")
                        # _detected_service is only computed when not _intent, so re-check here.
                        _svc_prefill = _detected_service or find_service_in_message(msg, client.service_durations, client.knowledge_base or "")
                        if _svc_prefill:
                            booking_state["service"] = _svc_prefill
                        # Set awaiting_field immediately so _is_offtopic_collecting works correctly in SC4
                        if not booking_state.get("service"):     booking_state["awaiting_field"] = "service"
                        elif not booking_state.get("name"):      booking_state["awaiting_field"] = "name"
                        elif not booking_state.get("email"):     booking_state["awaiting_field"] = "email"
                        elif not booking_state.get("day"):       booking_state["awaiting_field"] = "day"
                        elif not booking_state.get("time"):      booking_state["awaiting_field"] = "time"
                        phase = "collecting"
                        _fresh_booking_start = True
                        logger.info(f"[booking] Intent detected (explicit={_intent}, service={_svc_prefill!r}) → collecting")
                        # Fetch days for this first collecting turn; use service duration for cache coherence
                        if available_days is None:
                            try:
                                _init_svc_key = (booking_state.get("service") or "").lower().strip()
                                _init_dur = next(
                                    (mins for k, mins in (client.service_durations or {}).items()
                                     if k.lower().strip() == _init_svc_key),
                                    None
                                ) if _init_svc_key else None
                                calendar_svc = get_calendar_service(client)
                                available_days = await asyncio.wait_for(
                                    calendar_svc.get_next_available_days(14, service_duration_minutes=_init_dur),
                                    timeout=8.0
                                )
                                if available_days is None:
                                    # T6.5 (D49): booking_state was just reset
                                    # above, so awaiting_field here can only be
                                    # "service" or "name" (never "day"/"time")
                                    # - no customer-facing message to show yet.
                                    # Normalize so len() below and every
                                    # downstream `available_days`-shaped read
                                    # don't have to special-case None.
                                    available_days = []
                                _diag(f"[SLOTS] Available days fetched (idle→collecting): {len(available_days)} days")
                            except Exception as e:
                                # T6 (D46): see the twin except block above —
                                # same reasoning, same category tag, same
                                # unchanged fallback behaviour.
                                category = categorize_calendar_failure(e)
                                logger.warning(f"[booking] Calendar fetch (idle→collecting) ({category}, {type(e).__name__}): {e}")
                                _diag(f"[SLOTS] ERROR fetching calendar (idle→collecting) ({category}): {e}")
                                available_days = []

                    elif len(_detected_candidates) >= 2:
                        # D53 Layer 1: 2+ services share this prefix ("consult"
                        # → consultatie / consultatie de urgenta). Same
                        # AMBIGUOUS_SERVICE mechanism the collecting-phase SC4
                        # block already uses for this exact situation
                        # (T0.6e/D24, T3a.5/D33) — just entered one phase
                        # earlier, from idle, instead of falling through to
                        # GPT with nothing telling it a booking was even
                        # requested. The customer's next reply is resolved by
                        # the same pre-existing pending_disambiguation block
                        # (chat.py's own T0.6e "no match → clear and fall
                        # through" escape hatch included — this sets the
                        # identical state shape, not a new one). Zero GPT
                        # calls (D5).
                        booking_state = dict(DEFAULT_BOOKING_STATE)
                        booking_state["phase"] = "collecting"
                        booking_state["pending_disambiguation"] = _detected_candidates
                        booking_state["awaiting_field"] = "service"
                        _idle_amb_lang = "en" if language == "en" else "ro"
                        _idle_amb_head = ", ".join(_detected_candidates[:-1])
                        _idle_amb_msg = get_message("AMBIGUOUS_SERVICE", _idle_amb_lang).format(
                            a=_idle_amb_head, b=_detected_candidates[-1]
                        )
                        _idle_amb_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                        await session_svc.save_messages(session_id, request.message, _idle_amb_msg, booking_state=_idle_amb_clean)
                        await usage_svc.increment_messages(client_id)
                        await client_svc.update_last_activity(client_id)
                        _diag(f"[INTENT-AMBIGUOUS] {_detected_candidates!r} → Python msg, NO GPT")
                        return ChatResponse(success=True, message=_idle_amb_msg, session_id=session_id, bot_name=client.bot_name)

                # COLLECTING → extract all fields from message
                extracted = {}
                if phase == "collecting":
                    # Service change detection — user mentions a different service mid-flow
                    # Does NOT reset other collected fields (name/email stay); just swaps the service.
                    # Short-circuits with a Python acknowledgment so bot explicitly mentions new service
                    # (test S4 checks that bot response contains "albire"/"schimb"/"serviciu").
                    if booking_state.get("service") and not _is_simple_affirmation(msg):
                        _new_svc = find_service_in_message(msg, client.service_durations, client.knowledge_base or "")
                        if _new_svc and _new_svc.lower() != booking_state.get("service", "").lower():
                            _old_svc = booking_state["service"]
                            booking_state["service"] = _new_svc
                            logger.info(f"[booking] Service changed mid-flow: {_old_svc!r} → {_new_svc!r}")
                            _diag(f"[SERVICE-CHANGE] {_old_svc!r} → {_new_svc!r}")
                            # Set awaiting_field for next missing field
                            if not booking_state.get("name"):        booking_state["awaiting_field"] = "name"
                            elif not booking_state.get("email"):     booking_state["awaiting_field"] = "email"
                            elif not booking_state.get("day"):       booking_state["awaiting_field"] = "day"
                            elif not booking_state.get("time"):      booking_state["awaiting_field"] = "time"
                            _nf = booking_state.get("awaiting_field")
                            _ack_lang = language if language == "en" else "ro"
                            _ack_key = {
                                "name": "SERVICE_CHANGE_ACK_NAME",
                                "email": "SERVICE_CHANGE_ACK_EMAIL",
                                "day": "SERVICE_CHANGE_ACK_DAY",
                                "time": "SERVICE_CHANGE_ACK_TIME",
                            }.get(_nf, "SERVICE_CHANGE_ACK_GENERIC")
                            _svc_ack = get_message(_ack_key, _ack_lang).format(service=_new_svc)
                            _clean_state = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                            await session_svc.save_messages(session_id, request.message, _svc_ack, booking_state=_clean_state)
                            await usage_svc.increment_messages(client_id)
                            await client_svc.update_last_activity(client_id)
                            _diag(f"[SERVICE-CHANGE-SC] Returning ack for {_new_svc!r}, next field={_nf!r}")
                            return ChatResponse(success=True, message=_svc_ack, session_id=session_id, bot_name=client.bot_name)

                    # Affirmation confirming a time the bot proposed in its last response
                    if _is_simple_affirmation(msg) and booking_state.get("proposed_time") and not booking_state.get("time"):
                        booking_state["time"] = booking_state.pop("proposed_time")
                        extracted = {"time": booking_state["time"], "_source": "proposed_time_confirmed"}
                        logger.info(f"[booking] Confirmed proposed_time: {booking_state['time']}")
                        # User already said "da" to this time — skip GPT confirmation in scheduling
                        booking_state["awaiting_booking_confirm"] = True
                    elif not _is_simple_affirmation(msg):
                        extracted = extract_all_fields(
                            msg, booking_state,
                            client.service_durations, client.knowledge_base or "",
                            available_days or []
                        )
                        _diag(f"[EXTRACT] extract_all_fields → {extracted}")
                        if not extracted:
                            _diag(f"[EXTRACT] Nothing extracted — awaiting_field={booking_state.get('awaiting_field')!r} | service_durations_keys={list((client.service_durations or {}).keys())}")
                        _old_day_before_extract = booking_state.get("day")
                        _old_day_name_before_extract = booking_state.get("day_name")
                        _old_time_before_extract = booking_state.get("time")
                        _old_email_before_extract = booking_state.get("email")
                        for key, value in extracted.items():
                            booking_state[key] = value
                        if booking_state.get("time"):
                            booking_state.pop("proposed_time", None)
                        if extracted:
                            # T7.1 (D48): `extracted` carries whatever the
                            # customer just gave (name/email included) -
                            # raw PII, not just a message. DEBUG only.
                            logger.debug(f"[booking] Extracted: {extracted}")

                        # T3a.5 (Defect 1, S7): a correction (an email already
                        # set, replaced by a different one this turn) must be
                        # acknowledged in the collecting phase too — until now
                        # EMAIL_CHANGED_MID_FLOW only fired once phase reached
                        # "scheduling" (SC-CONFIRM/SC2). Computed once here,
                        # right after the merge (overwrites the unconditional
                        # None set near `_fresh_booking_start` above);
                        # consumed below by prepending it to whatever the
                        # turn was already going to say (FRESH_INTENT/
                        # PLAIN_ANSWER) — never used standalone, never adds a
                        # turn. The invalid-email-typo short-circuit further
                        # down reverts booking_state["email"] and returns
                        # early in the same turn when it fires, so it never
                        # reaches the sites that consume this.
                        if (_old_email_before_extract is not None
                                and booking_state.get("email")
                                and booking_state.get("email") != _old_email_before_extract):
                            _ecmf_lang = "en" if language == "en" else "ro"
                            _email_changed_mid_collecting_ack = get_message(
                                "EMAIL_CHANGED_MID_FLOW", _ecmf_lang
                            ).format(email=booking_state["email"]) + " "

                        # T0.6f Defect 1: a question naming a weekday/date
                        # ("pai asta e sambata viitoare nu?") is not a day-change
                        # request — D20's question-signal check runs before any
                        # of the day short-circuits below get a chance to act on
                        # what extraction just resolved. Revert the day/time
                        # extraction made this turn so the selection is
                        # unchanged; the message falls through, unclassified as
                        # a day change, to D20's classifier further down, which
                        # answers the question and re-renders the still-pending
                        # field.
                        if (is_professional and "day" in extracted
                                and extracted["day"] != _old_day_before_extract
                                and is_question_signal(msg, language)):
                            booking_state["day"] = _old_day_before_extract
                            booking_state["day_name"] = _old_day_name_before_extract
                            booking_state["time"] = _old_time_before_extract
                            extracted = {
                                k: v for k, v in extracted.items()
                                if k not in ("day", "day_name", "time", "proposed_time")
                            }
                            _diag(f"[QUESTION-DAY-GUARD] question with date signal — day reverted to {_old_day_before_extract!r}")

                        # Fix 3: day+weekday mismatch — "27 vineri" but 27 isn't a Friday
                        # Fires when bot awaits a day, user typed number+weekday, but find_matching_day returned None
                        _day_weekday_map = {
                            "luni": "luni", "marti": "marți", "marți": "marți",
                            "miercuri": "miercuri", "joi": "joi",
                            "vineri": "vineri", "sambata": "sâmbătă", "sâmbătă": "sâmbătă",
                            "duminica": "duminică", "duminică": "duminică",
                            "monday": "Monday", "tuesday": "Tuesday", "wednesday": "Wednesday",
                            "thursday": "Thursday", "friday": "Friday",
                            "saturday": "Saturday", "sunday": "Sunday",
                        }
                        _mismatch_re = re.search(
                            r'(\d{1,2})\s+(' + '|'.join(_day_weekday_map) + r')|(' + '|'.join(_day_weekday_map) + r')\s+(\d{1,2})',
                            msg.lower()
                        )
                        if (phase == "collecting"
                                and booking_state.get("awaiting_field") == "day"
                                and not booking_state.get("day")
                                and "day" not in extracted
                                and _mismatch_re
                                and available_days):
                            _mm_num = _mismatch_re.group(1) or _mismatch_re.group(4)
                            _mm_wd_raw = _mismatch_re.group(2) or _mismatch_re.group(3)
                            _mm_wd = _day_weekday_map.get(_mm_wd_raw, _mm_wd_raw)
                            _avail_str = ", ".join(
                                f"{d.get('day_name','').upper()} {d.get('day','')} {d.get('month','')}"
                                for d in available_days[:5]
                            )
                            _mm_msg = get_message(
                                "DAY_WEEKDAY_MISMATCH", language if language == "en" else "ro"
                            ).format(day_number=_mm_num, weekday=_mm_wd, available_days=_avail_str)
                            _mm_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                            await session_svc.save_messages(session_id, request.message, _mm_msg, booking_state=_mm_clean)
                            await usage_svc.increment_messages(client_id)
                            await client_svc.update_last_activity(client_id)
                            _diag(f"[DAY-MISMATCH-SC] {_mm_num!r} + {_mm_wd!r} mismatch → Python message")
                            return ChatResponse(success=True, message=_mm_msg, session_id=session_id, bot_name=client.bot_name)

                        # S10 FIX: "Azi" short-circuit — AFTER extract_all_fields.
                        # If user said "azi" but no day was set (today not in available_days),
                        # return a Python message instead of GPT. Guards:
                        #   not _EMAIL_RE.search(msg) — prevents "azi.test@test.com" from matching
                        #   not booking_state.get("day") — fires only if day wasn't found by extract_all_fields
                        _diag(f"[TODAY-SC-CHECK] day={booking_state.get('day')!r} | email_in_msg={bool(_EMAIL_RE.search(msg))}")
                        if (phase == "collecting"
                                and not booking_state.get("day")
                                and not _EMAIL_RE.search(msg)
                                and booking_state.get("awaiting_field") != "email"
                                and re.search(r'\bazi\b|\bastazi\b|\bast[aă]zi\b|\btoday\b', msg.lower())):
                            _today_wd = _date_cls.today().weekday()
                            _first_avail = available_days[0] if available_days else None
                            _first_avail_name = (
                                f"{_first_avail.get('day_name', '').upper()} {_first_avail.get('day', '')} {_first_avail.get('month', '')}"
                                if _first_avail else ""
                            )
                            if _today_wd >= 5:  # weekend
                                if language == "en":
                                    _no_today = (
                                        "We're closed today. "
                                        + (f"The first available day is {_first_avail_name}. " if _first_avail_name else "")
                                        + "Which day would you prefer?"
                                    )
                                else:
                                    _no_today = (
                                        "Astăzi nu avem program. "
                                        + (f"Prima zi disponibilă este {_first_avail_name}. " if _first_avail_name else "")
                                        + "Ce zi preferi?"
                                    )
                            else:  # workday but no remaining slots today
                                if language == "en":
                                    _no_today = (
                                        "No slots available for today. "
                                        + (f"The first available day is {_first_avail_name}. " if _first_avail_name else "")
                                        + "Which day would you prefer?"
                                    )
                                else:
                                    _no_today = (
                                        "Nu mai avem locuri disponibile azi. "
                                        + (f"Prima zi disponibilă este {_first_avail_name}. " if _first_avail_name else "")
                                        + "Ce zi preferi?"
                                    )
                            _clean_state = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                            await session_svc.save_messages(session_id, request.message, _no_today, booking_state=_clean_state)
                            await usage_svc.increment_messages(client_id)
                            await client_svc.update_last_activity(client_id)
                            _diag(f"[TODAY-SC] No slots today (weekday={_today_wd}) → Python message")
                            return ChatResponse(success=True, message=_no_today, session_id=session_id, bot_name=client.bot_name)

                        # "Mâine" short-circuit — ziua de mâine nu e în available_days
                        if (phase == "collecting"
                                and not booking_state.get("day")
                                and not _EMAIL_RE.search(msg)
                                and booking_state.get("awaiting_field") != "email"
                                and re.search(r'\bmâine\b|\bmaini\b|\bm[aâ]ine\b|\btomorrow\b', msg.lower())):
                            _first_avail = available_days[0] if available_days else None
                            _first_avail_name = (
                                f"{_first_avail.get('day_name', '').upper()} {_first_avail.get('day', '')} {_first_avail.get('month', '')}"
                                if _first_avail else ""
                            )
                            if language == "en":
                                _no_tmrw = (
                                    "No slots available for tomorrow. "
                                    + (f"The first available day is {_first_avail_name}. " if _first_avail_name else "")
                                    + "Which day would you prefer?"
                                )
                            else:
                                _no_tmrw = (
                                    "Nu avem disponibilitate mâine. "
                                    + (f"Prima zi disponibilă este {_first_avail_name}. " if _first_avail_name else "")
                                    + "Ce zi preferi?"
                                )
                            _clean_state = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                            await session_svc.save_messages(session_id, request.message, _no_tmrw, booking_state=_clean_state)
                            await usage_svc.increment_messages(client_id)
                            await client_svc.update_last_activity(client_id)
                            _diag(f"[TOMORROW-SC] No slots tomorrow → Python message")
                            return ChatResponse(success=True, message=_no_tmrw, session_id=session_id, bot_name=client.bot_name)

                        # "Poimâine" short-circuit — ziua de poimâine nu e în available_days
                        if (phase == "collecting"
                                and not booking_state.get("day")
                                and not _EMAIL_RE.search(msg)
                                and booking_state.get("awaiting_field") != "email"
                                and re.search(r'\bpoimâine\b|\bpoimaine\b|\bday after tomorrow\b', msg.lower())):
                            _first_avail = available_days[0] if available_days else None
                            _first_avail_name = (
                                f"{_first_avail.get('day_name', '').upper()} {_first_avail.get('day', '')} {_first_avail.get('month', '')}"
                                if _first_avail else ""
                            )
                            if language == "en":
                                _no_dat = (
                                    "No slots available for the day after tomorrow. "
                                    + (f"The first available day is {_first_avail_name}. " if _first_avail_name else "")
                                    + "Which day would you prefer?"
                                )
                            else:
                                _no_dat = (
                                    "Nu avem disponibilitate poimâine. "
                                    + (f"Prima zi disponibilă este {_first_avail_name}. " if _first_avail_name else "")
                                    + "Ce zi preferi?"
                                )
                            _clean_state = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                            await session_svc.save_messages(session_id, request.message, _no_dat, booking_state=_clean_state)
                            await usage_svc.increment_messages(client_id)
                            await client_svc.update_last_activity(client_id)
                            _diag(f"[DAT-SC] No slots day-after-tomorrow → Python message")
                            return ChatResponse(success=True, message=_no_dat, session_id=session_id, bot_name=client.bot_name)

                        # "Răspoimâine" short-circuit — azi + 3 zile
                        if (phase == "collecting"
                                and not booking_state.get("day")
                                and not _EMAIL_RE.search(msg)
                                and booking_state.get("awaiting_field") != "email"
                                and re.search(r'\br[aă]spoimâine\b|\braspoimaine\b', msg.lower())):
                            _raspo_date = _date_cls.today() + __import__("datetime").timedelta(days=3)
                            _raspo_str = _raspo_date.strftime("%Y-%m-%d")
                            _raspo_in_avail = any(d.get("date") == _raspo_str for d in (available_days or []))
                            if not _raspo_in_avail:
                                _first_avail = available_days[0] if available_days else None
                                _first_avail_name = (
                                    f"{_first_avail.get('day_name', '').upper()} {_first_avail.get('day', '')} {_first_avail.get('month', '')}"
                                    if _first_avail else ""
                                )
                                if language == "en":
                                    _no_raspo = (
                                        "No slots available for that day. "
                                        + (f"The first available day is {_first_avail_name}. " if _first_avail_name else "")
                                        + "Which day would you prefer?"
                                    )
                                else:
                                    _no_raspo = (
                                        "Nu avem disponibilitate răspoimâine. "
                                        + (f"Prima zi disponibilă este {_first_avail_name}. " if _first_avail_name else "")
                                        + "Ce zi preferi?"
                                    )
                                _clean_state = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                                await session_svc.save_messages(session_id, request.message, _no_raspo, booking_state=_clean_state)
                                await usage_svc.increment_messages(client_id)
                                await client_svc.update_last_activity(client_id)
                                _diag(f"[RASPO-SC] No slots răspoimâine → Python message")
                                return ChatResponse(success=True, message=_no_raspo, session_id=session_id, bot_name=client.bot_name)

                        # T0.6d: day request that could not be honoured — classify WHY
                        # instead of silently re-rendering the current selection (the
                        # live defect: "cealalta sambata"/"pe 30"/"30 august" all got
                        # the unchanged day/time question back with no explanation).
                        # Gated on a date signal being present at all, so this never
                        # fires for an unrelated message (a name, filler text, etc.)
                        # — those still reach T0.10's classifier below unchanged.
                        # While awaiting time, a message that parses as an actual
                        # time ("09:15") must stay a time request, not a day request —
                        # _has_date_signal() alone can't tell "09" (an hour) from "9"
                        # (a day of month) apart; _extract_time() already can.
                        # T0.6f Defect 1: a date signal can also appear inside a
                        # genuine question ("asta e sambata viitoare nu?") — D20's
                        # question-signal check excludes that case too, same as the
                        # revert above, so a day-outcome message is never shown in
                        # place of an answer to the actual question asked.
                        if (booking_state.get("awaiting_field") in ("day", "time")
                                and not _is_negation(msg)
                                and _has_date_signal(msg)
                                and not is_question_signal(msg, language)
                                and not (booking_state.get("awaiting_field") == "time" and _extract_time(msg))):
                            _do_matched, _do_outcome, _do_candidate = resolve_day_outcome(
                                msg, available_days or [], client.schedule,
                                booking_state_day=_old_day_before_extract,
                                awaiting_field=booking_state.get("awaiting_field"),
                            )
                            if _do_outcome != "matched":
                                _do_lang = "en" if language == "en" else "ro"
                                _do_phone = (client.contact or {}).get("phone", "")
                                _do_msg = build_day_outcome_message(
                                    _do_outcome, _do_lang, available_days or [],
                                    requested_date=_do_candidate, phone=_do_phone,
                                )
                                _do_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                                await session_svc.save_messages(session_id, request.message, _do_msg, booking_state=_do_clean)
                                await usage_svc.increment_messages(client_id)
                                await client_svc.update_last_activity(client_id)
                                _diag(f"[DAY-OUTCOME-SC] outcome={_do_outcome!r} → Python message, no GPT")
                                return ChatResponse(success=True, message=_do_msg, session_id=session_id, bot_name=client.bot_name)

                    else:
                        _diag(f"[TURN] Skipped extract_all_fields: is_affirmation={_is_simple_affirmation(msg)} has_question_mark={'?' in msg}")

                    _diag(f"[TURN] Extracted fields: {extracted}")

                    # Negation on proposed_time → clear proposed slot, re-ask time with slots
                    if (_is_negation(msg)
                            and booking_state.get("proposed_time")
                            and not booking_state.get("time")):
                        booking_state.pop("proposed_time", None)
                        booking_state["awaiting_field"] = "time"
                        _neg_pt_is_en = language == "en"
                        _neg_pt_dn = _day_phrase_from_state(booking_state, available_days, _neg_pt_is_en, capitalize=False) or "ziua selectată"
                        _neg_pt_slots = booking_state.get("day_slots", [])
                        _neg_pt_slots_str = _format_times(_neg_pt_slots, _neg_pt_is_en)
                        if language == "en":
                            _neg_pt_msg = f"No problem. What time would you prefer on {_neg_pt_dn}?"
                            if _neg_pt_slots_str:
                                _neg_pt_msg += f" Available: {_neg_pt_slots_str}."
                        else:
                            _neg_pt_msg = f"Nicio problemă. Ce oră preferi pe {_neg_pt_dn}?"
                            if _neg_pt_slots_str:
                                _neg_pt_msg += f" Disponibil: {_neg_pt_slots_str}."
                        _neg_pt_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                        await session_svc.save_messages(session_id, request.message, _neg_pt_msg, booking_state=_neg_pt_clean)
                        await usage_svc.increment_messages(client_id)
                        await client_svc.update_last_activity(client_id)
                        _diag(f"[NEG-PROPOSED-TIME] negation on proposed_time → cleared, re-asking time")
                        return ChatResponse(success=True, message=_neg_pt_msg, session_id=session_id, bot_name=client.bot_name)

                    # Short-circuit: nearest-slot proposed — ask user to confirm, NO GPT
                    # T0.6d Part B site 1: approved TIME_REQUESTED_TAKEN wording.
                    if booking_state.get("proposed_time") and not booking_state.get("time"):
                        _pt = booking_state["proposed_time"]
                        _pt_requested = booking_state.get("_requested_time", "")
                        _pt_lang = "en" if language == "en" else "ro"
                        _pt_msg = get_message("TIME_REQUESTED_TAKEN", _pt_lang).format(
                            time=_pt_requested, nearest=_pt
                        )
                        _pt_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                        await session_svc.save_messages(session_id, request.message, _pt_msg, booking_state=_pt_clean)
                        await usage_svc.increment_messages(client_id)
                        await client_svc.update_last_activity(client_id)
                        _diag(f"[SC-PROPOSED-TIME] proposed_time={_pt!r} → returning proposal, no GPT")
                        return ChatResponse(success=True, message=_pt_msg, session_id=session_id, bot_name=client.bot_name)

                    # Check if all required fields complete → advance to scheduling
                    if all(booking_state.get(f) for f in ("service", "name", "email", "day", "time")):
                        booking_state["phase"] = "scheduling"
                        phase = "scheduling"
                        logger.info(f"[booking] All fields complete → scheduling")

                # FIX A2: scheduling affirmation → set awaiting_booking_confirm in Python
                # When all fields are collected and user says "da"/"yes"/"ok", we just
                # transitioned to scheduling. Mark awaiting_booking_confirm so GPT
                # writes [PROGRAMARE:] immediately on the NEXT turn (the current turn's
                # instruction becomes "Write IMMEDIATELY [PROGRAMARE:]").
                if phase == "scheduling" and _is_simple_affirmation(msg):
                    booking_state["awaiting_booking_confirm"] = True
                    logger.info("[booking] Scheduling affirmation → awaiting_booking_confirm=True")
                    _diag("[FIX A2] scheduling + affirmation → awaiting_booking_confirm=True")

            # FIX A2b: scheduling phase, user affirmation on a previous turn
            # (user already in scheduling, says "da" to the confirmation question)
            if phase == "scheduling" and _is_simple_affirmation(msg) and not booking_state.get("awaiting_booking_confirm"):
                booking_state["awaiting_booking_confirm"] = True
                logger.info("[booking] Scheduling affirmation (existing) → awaiting_booking_confirm=True")
                _diag("[FIX A2b] scheduling phase + affirmation → awaiting_booking_confirm=True")

            _diag(f"[STATE AFTER] phase={booking_state.get('phase')!r} | service={booking_state.get('service')!r} | name={booking_state.get('name')!r} | email={booking_state.get('email')!r} | day={booking_state.get('day')!r} | time={booking_state.get('time')!r} | awaiting_field={booking_state.get('awaiting_field')!r} | _rejected_time={booking_state.get('_rejected_time')!r}")

        # Populate day_slots so generate_booking_message can show available times in the "what time?" question
        if booking_state.get("day") and available_days:
            _ds_match = next((d for d in available_days if d["date"] == booking_state["day"]), None)
            booking_state["day_slots"] = _ds_match["slots"] if _ds_match else []

        # Day change short-circuit — fires when user changes day while time is still missing.
        # GPT would echo the old day from history; Python intercepts and confirms the new day + asks for time.
        if (is_professional
                and booking_state.get("phase") == "collecting"
                and extracted.get("day")
                and extracted["day"] != _old_day_before_extract
                and _old_day_before_extract is not None
                and booking_state.get("time") is None):
            # T0.6d Part B site 2: formal DAY_CHANGED_ACK + the approved TIME
            # wording (day-phrase rendered, slots through _format_times()).
            _dc_is_en = language == "en"
            _dc_lang = "en" if _dc_is_en else "ro"
            _dc_slots = booking_state.get("day_slots", [])
            _dc_times_str = _format_times(_dc_slots, _dc_is_en)
            if _dc_times_str:
                # ASK_TIME_WITH_SLOTS opens with "{day}" — a new sentence
                # after DAY_CHANGED_ACK's own period, so it's capitalized
                # (D-Manual-1 #6), unlike ASK_TIME_NO_SLOTS below where
                # "{day}" sits mid-sentence.
                _dc_day_phrase = _day_phrase_from_state(booking_state, available_days, _dc_is_en, capitalize=True)
                _dc_ask = get_message("ASK_TIME_WITH_SLOTS", _dc_lang).format(day=_dc_day_phrase, times=_dc_times_str)
            else:
                _dc_day_phrase = _day_phrase_from_state(booking_state, available_days, _dc_is_en, capitalize=False)
                _dc_ask = get_message("ASK_TIME_NO_SLOTS", _dc_lang).format(day=_dc_day_phrase)
            _dc_msg = get_message("DAY_CHANGED_ACK", _dc_lang) + " " + _dc_ask
            _dc_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
            await session_svc.save_messages(session_id, request.message, _dc_msg, booking_state=_dc_clean)
            await usage_svc.increment_messages(client_id)
            await client_svc.update_last_activity(client_id)
            _diag(f"[DAY-CHANGE-SC] {_old_day_before_extract!r} → {extracted['day']!r} → Python msg, no GPT")
            return ChatResponse(success=True, message=_dc_msg, session_id=session_id, bot_name=client.bot_name)

        # Capture expected field BEFORE building prompt (for mismatch detection after GPT call)
        _expected_field: Optional[str] = None
        if is_professional:
            _ph = booking_state.get("phase", "idle")
            if _ph == "collecting":
                if not booking_state.get("service"):   _expected_field = "service"
                elif not booking_state.get("name"):    _expected_field = "name"
                elif not booking_state.get("email"):   _expected_field = "email"
                elif not booking_state.get("day"):     _expected_field = "day"
                elif not booking_state.get("time"):    _expected_field = "time"
            elif _ph == "scheduling":
                _expected_field = "confirmation"
            _diag(f"[INSTRUCTION] Expected GPT to ask for: {_expected_field!r}")

        ai_service = get_ai_service()

        # Build system prompt with current booking state
        system_prompt = ai_service.build_system_prompt(
            client,
            booking_state if is_professional else None,
            available_days if is_professional else None,
            is_first_turn=not chat_history,
        )

        if is_professional:
            # Log full system prompt for debugging
            _diag(f"[SYSTEM_PROMPT FULL]:\n{system_prompt}")
            logger.info(f"[SYSTEM_PROMPT] {client_id} phase={booking_state.get('phase')} prompt_len={len(system_prompt)} | booking_instr: {system_prompt[system_prompt.rfind('PROGRAMARE:'):system_prompt.rfind('PROGRAMARE:')+400] or system_prompt[system_prompt.rfind('BOOKING:'):system_prompt.rfind('BOOKING:')+400]}")

        # ── Short-circuit: rejected time → Python response, no OpenAI call ──
        # T0.6d Part B site 3: TIME_REQUESTED_TAKEN (nearest here is the closest
        # slot that day by raw clock distance — the >3h business-rule cutoff
        # only gates auto-proposing a slot, it doesn't apply to naming one in
        # this acknowledgment sentence) followed by the approved TIME wording
        # with the full list through _format_times(), so the customer isn't
        # steered only toward that one far-off suggestion.
        _diag(f"[SC-CHECK] is_professional={is_professional} | _rejected_time={booking_state.get('_rejected_time')}")
        if is_professional and booking_state.get("_rejected_time"):
            _rt = booking_state["_rejected_time"]
            _rt_is_en = language == "en"
            _rt_lang = "en" if _rt_is_en else "ro"
            _slots: list = []
            if available_days and booking_state.get("day"):
                _day_entry = next((d for d in available_days if d["date"] == booking_state["day"]), None)
                if _day_entry:
                    _slots = _day_entry.get("slots", [])
            if _slots:
                _rt_nearest = min(_slots, key=lambda s: abs(_parse_hhmm(s) - _parse_hhmm(_rt)))
                _rejection_msg = get_message("TIME_REQUESTED_TAKEN", _rt_lang).format(time=_rt, nearest=_rt_nearest)
                _times_str = _format_times(_slots, _rt_is_en)
                # ASK_TIME_WITH_SLOTS opens a new sentence after
                # TIME_REQUESTED_TAKEN's own question mark — capitalized
                # (D-Manual-1 #6), unlike the no-slots branch below where
                # "{day}" sits mid-sentence.
                _day_phrase_rt = _day_phrase_from_state(booking_state, available_days, _rt_is_en, capitalize=True)
                _rejection_msg += " " + get_message("ASK_TIME_WITH_SLOTS", _rt_lang).format(
                    day=_day_phrase_rt, times=_times_str
                )
            else:
                _day_phrase_rt = _day_phrase_from_state(booking_state, available_days, _rt_is_en, capitalize=False)
                _rejection_msg = get_message("ASK_TIME_NO_SLOTS", _rt_lang).format(day=_day_phrase_rt)
            # Strip _rejected_time before saving (it's transient)
            _clean_state = {k: v for k, v in booking_state.items() if not k.startswith("_")}
            await session_svc.save_messages(
                session_id, request.message, _rejection_msg,
                booking_state=_clean_state
            )
            await usage_svc.increment_messages(client_id)
            await client_svc.update_last_activity(client_id)
            return ChatResponse(
                success=True, message=_rejection_msg,
                session_id=session_id, bot_name=client.bot_name
            )

        # ── Standalone: scheduling + negation → reset time, ask again (BEFORE SC1/SC2) ──
        if (is_professional
                and booking_state.get("phase") == "scheduling"
                and _is_negation(request.message)):
            booking_state["time"] = None
            booking_state.pop("proposed_time", None)
            booking_state["phase"] = "collecting"
            booking_state["awaiting_field"] = "time"
            _sneg_new_day = None
            if len(request.message.split()) > 1:
                _sneg_new_day = find_matching_day(
                    request.message, available_days or [], awaiting_field="day"
                )
                if _sneg_new_day and _sneg_new_day.get("date") != booking_state.get("day"):
                    booking_state["day"] = _sneg_new_day["date"]
                    booking_state["day_name"] = (
                        _sneg_new_day.get("day_name", "").upper()
                        + " " + str(_sneg_new_day.get("day", ""))
                        + " " + _sneg_new_day.get("month", "").upper()
                    ).strip()
                    booking_state["day_slots"] = _sneg_new_day.get("slots", [])
            _sneg_is_en = language == "en"
            _sneg_dn = _day_phrase_from_state(booking_state, available_days, _sneg_is_en, capitalize=False) or "ziua selectată"
            _sneg_slots = []
            if booking_state.get("day") and available_days:
                _sneg_match = next((d for d in available_days if d["date"] == booking_state["day"]), None)
                if _sneg_match:
                    _sneg_slots = _sneg_match.get("slots", [])
            _sneg_slots_str = _format_times(_sneg_slots, _sneg_is_en)
            if language == "en":
                _sneg_msg = f"What time would you like on {_sneg_dn}?"
                if _sneg_slots_str:
                    _sneg_msg += f" Available times: {_sneg_slots_str}."
            else:
                _sneg_msg = f"La ce oră vrei pe {_sneg_dn}?"
                if _sneg_slots_str:
                    _sneg_msg += f" Ore disponibile: {_sneg_slots_str}."
            _sneg_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
            await session_svc.save_messages(session_id, request.message, _sneg_msg, booking_state=_sneg_clean)
            await usage_svc.increment_messages(client_id)
            await client_svc.update_last_activity(client_id)
            _diag(f"[SC-NEG-STANDALONE] negation in scheduling → reset time, back to collecting")
            return ChatResponse(success=True, message=_sneg_msg, session_id=session_id, bot_name=client.bot_name)

        # ── Short-circuit: scheduling + affirmation → Python creates appointment, NO GPT ──
        # When all fields are collected (phase=scheduling) and user confirms with "da"/"ok"/etc.,
        # Python creates the appointment directly. GPT is not involved — zero false-confirmation risk.
        if (is_professional
                and booking_state.get("phase") == "scheduling"
                and _is_simple_affirmation(request.message)
                and not booking_state.get("_rejected_time")):

            # T0.6d Part C.2: an affirmation carrying a CORRECTED email must not
            # book under the old address. SC-CONFIRM fires before SC2, so SC2's
            # own T0.7 email check (chat.py ~line 819) never sees this message —
            # same check, same EMAIL_CHANGED_MID_FLOW wording, applied here too.
            _scc_lang = "en" if language == "en" else "ro"
            _scc_email_match = _EMAIL_RE.search(request.message)
            if _scc_email_match and _scc_email_match.group(0) != booking_state.get("email"):
                booking_state["email"] = _scc_email_match.group(0)
                _scc_email_ack = get_message("EMAIL_CHANGED_MID_FLOW", _scc_lang).format(
                    email=booking_state["email"]
                ) + " "
                _scc_reconfirm = build_final_confirmation_message(
                    booking_state, available_days, _scc_lang, prefix=_scc_email_ack
                )
                _scc_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                await session_svc.save_messages(session_id, request.message, _scc_reconfirm, booking_state=_scc_clean)
                await usage_svc.increment_messages(client_id)
                await client_svc.update_last_activity(client_id)
                _diag(f"[SC-CONFIRM-EMAIL-CHANGE] corrected email mid-affirmation → re-showing confirmation, not booking")
                return ChatResponse(success=True, message=_scc_reconfirm, session_id=session_id, bot_name=client.bot_name)

            _apt_data = {
                "customer_name": booking_state.get("name", ""),
                "customer_phone": None,
                "customer_email": booking_state.get("email", ""),
                "service": booking_state.get("service", ""),
                "date": booking_state.get("day", ""),
                "time": booking_state.get("time", ""),
                # T3e.5 (D41): the day's known slots, so a lost double-booking
                # race can render TIME_REQUESTED_TAKEN with a real nearest
                # alternative instead of a generic "slot taken" message.
                "day_slots": booking_state.get("day_slots", []),
            }
            _diag(f"[SC-CONFIRM] Scheduling affirmation → creating appointment: {_apt_data}")
            try:
                _apt_svc = AppointmentService(db)
                _appointment, _apt_msg = await _apt_svc.create_appointment(
                    client=client, appointment_data=_apt_data, session_id=session_id
                )
            except Exception as e:
                logger.error(f"[SC-CONFIRM] EXCEPTION in create_appointment: {e}", exc_info=True)
                _appointment = None
                _ace_phone = (client.contact or {}).get("phone", "")
                _apt_msg = get_message("APPOINTMENT_CREATE_EXCEPTION", language if language == "en" else "ro").format(phone=_ace_phone)
            if _appointment:
                _ab_is_en = language == "en"
                _ab_lang = "en" if _ab_is_en else "ro"
                _svc = booking_state.get("service", "")
                _dn  = _day_phrase_from_state(booking_state, available_days, _ab_is_en, capitalize=False)
                _tv  = booking_state.get("time", "")
                _nm  = capitalize_name(booking_state.get("name", ""))
                _em  = booking_state.get("email", "")
                _phone = (client.contact or {}).get("phone", "")

                # Build confirmation message from widget config template.
                # T0.6d Part C.1: D10 requires the business phone regardless of
                # which template renders — a client's own configured template
                # currently has no {phone} placeholder at all, so it's appended
                # rather than silently dropped.
                _widget = client.widget_config or {}
                _conf_raw_tmpl = _widget.get("confirmation_message", "")
                if not _conf_raw_tmpl:
                    _conf_tmpl = get_message("AFTER_BOOKING_DEFAULT", _ab_lang).format(
                        business_name=client.business_name, service=_svc, day=_dn,
                        time=_tv, email=_em, phone=_phone,
                    )
                else:
                    _conf_tmpl = (
                        _conf_raw_tmpl
                        .replace("{name}", _nm)
                        .replace("{service}", _svc)
                        .replace("{date}", _dn)
                        .replace("{time}", _tv)
                        .replace("{email}", _em)
                    )
                    if "{phone}" in _conf_raw_tmpl:
                        _conf_tmpl = _conf_tmpl.replace("{phone}", _phone)
                    else:
                        _conf_tmpl = _conf_tmpl.rstrip() + " " + get_message(
                            "AFTER_BOOKING_PHONE_LINE", _ab_lang
                        ).format(phone=_phone)

                _apt_details = _appointment.to_dict()
                _appointment_created_this_turn = True  # D53 Layer 2: the real fact
                booking_state = dict(DEFAULT_BOOKING_STATE)
                booking_state["phase"] = "done"

                await session_svc.save_messages(
                    session_id, request.message, _conf_tmpl,
                    booking_state=booking_state
                )
                await usage_svc.increment_messages(client_id)
                await client_svc.update_last_activity(client_id)
                _diag(f"[SC-CONFIRM] Appointment created: {_apt_details.get('id')}")
                return ChatResponse(
                    success=True, message=_conf_tmpl,
                    session_id=session_id, bot_name=client.bot_name,
                    appointment_created=True, appointment_details=_apt_details
                )
            else:
                # Appointment creation failed (e.g. slot already taken)
                _diag(f"[SC-CONFIRM] Appointment creation FAILED: {_apt_msg}")
                await session_svc.save_messages(
                    session_id, request.message, _apt_msg,
                    booking_state=booking_state
                )
                await usage_svc.increment_messages(client_id)
                await client_svc.update_last_activity(client_id)
                return ChatResponse(
                    success=True, message=_apt_msg,
                    session_id=session_id, bot_name=client.bot_name
                )

        # ── Short-circuit: just transitioned to scheduling (non-affirmation) → Python asks confirmation, NO GPT ──
        # Fired when all fields just became complete this turn (phase=scheduling, user message was NOT "da").
        # Python builds the confirmation question directly. GPT never called → zero false-confirmation risk.
        if (is_professional
                and booking_state.get("phase") == "scheduling"
                and not _is_simple_affirmation(request.message)
                and not booking_state.get("_rejected_time")):
            logger.debug(f"[SC2-ENTRY] msg={repr(request.message)} | is_negation={_is_negation(request.message)} | phase={booking_state.get('phase')} | rejected_time={booking_state.get('_rejected_time')}")
            # Email correction at the confirmation screen (D3/D8) — extract_all_fields()
            # is gated to phase=="collecting" (chat.py:257), so this is the only place
            # a corrected email can be captured once phase reaches "scheduling". Checked
            # before the negation/day/time sub-checks below so a corrected email isn't
            # mis-parsed as one of those.
            _sc2_email_match = _EMAIL_RE.search(request.message)
            _sc2_email_ack = ""
            if _sc2_email_match and _sc2_email_match.group(0) != booking_state.get("email"):
                booking_state["email"] = _sc2_email_match.group(0)
                _sc2_email_ack = get_message(
                    "EMAIL_CHANGED_MID_FLOW", language if language == "en" else "ro"
                ).format(email=booking_state["email"]) + " "

            # D-Manual-1 #8: two-message email correction. A human announces
            # first ("am alt email"), then sends only the address next turn —
            # the one-message case just above (address given right away)
            # already works. Checked before negation/day/time below so the
            # follow-up address isn't mis-parsed as one of those (a syntactically
            # invalid address like "dobrebogdan696@" contains digits that would
            # otherwise look like a day-of-month to the checks further down).
            _sc2_lang = "en" if language == "en" else "ro"
            if booking_state.get("_awaiting_email_correction"):
                if _sc2_email_match:
                    booking_state.pop("_awaiting_email_correction", None)
                    _sc2_ec_reconfirm = build_final_confirmation_message(
                        booking_state, available_days, _sc2_lang, prefix=_sc2_email_ack
                    )
                    _sc2_ec_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                    await session_svc.save_messages(session_id, request.message, _sc2_ec_reconfirm, booking_state=_sc2_ec_clean)
                    await usage_svc.increment_messages(client_id)
                    await client_svc.update_last_activity(client_id)
                    _diag(f"[SC2-EMAIL-CORRECTION] new address captured after announcement → re-showing confirmation")
                    return ChatResponse(success=True, message=_sc2_ec_reconfirm, session_id=session_id, bot_name=client.bot_name)
                else:
                    # Doesn't look like an address — keep the flag so the NEXT
                    # message is still read as an email attempt, not a fresh
                    # day/time/other classification.
                    _sc2_ec_inv_msg = get_message("INVALID_EMAIL", _sc2_lang)
                    _sc2_ec_inv_state = dict(booking_state)
                    await session_svc.save_messages(session_id, request.message, _sc2_ec_inv_msg, booking_state=_sc2_ec_inv_state)
                    await usage_svc.increment_messages(client_id)
                    await client_svc.update_last_activity(client_id)
                    _diag(f"[SC2-EMAIL-CORRECTION] awaiting new address, message doesn't look like one → INVALID_EMAIL")
                    return ChatResponse(success=True, message=_sc2_ec_inv_msg, session_id=session_id, bot_name=client.bot_name)

            if not _sc2_email_match and _is_email_change_intent(request.message):
                booking_state["_awaiting_email_correction"] = True
                _sc2_ei_msg = get_message("ASK_EMAIL", _sc2_lang)
                _sc2_ei_state = dict(booking_state)
                await session_svc.save_messages(session_id, request.message, _sc2_ei_msg, booking_state=_sc2_ei_state)
                await usage_svc.increment_messages(client_id)
                await client_svc.update_last_activity(client_id)
                _diag(f"[SC2-EMAIL-CORRECTION] intent announced, no address yet → asking for it")
                return ChatResponse(success=True, message=_sc2_ei_msg, session_id=session_id, bot_name=client.bot_name)

            # Dacă user neagă explicit → resetează time și re-întreabă ora (PRIMUL check)
            if booking_state.get("phase") == "scheduling" and _is_negation(request.message):
                booking_state["time"] = None
                booking_state.pop("proposed_time", None)
                booking_state["phase"] = "collecting"
                booking_state["awaiting_field"] = "time"
                # Dacă mesajul conține și o zi nouă, actualizează ziua
                _neg_new_day = None
                _neg_day_word_present = any(
                    w in request.message.lower()
                    for w in ["luni","marți","marti","miercuri","joi","vineri",
                               "sâmbătă","sambata","duminică","duminica",
                               "lunea","marțea","martea","miercurea","joia",
                               "vinerea","sâmbăta","sambata"]
                )
                if len(request.message.split()) > 1:
                    _neg_new_day = find_matching_day(
                        request.message, available_days or [],
                        awaiting_field="day"
                    )
                    if _neg_new_day and _neg_new_day.get("date") != booking_state.get("day"):
                        booking_state["day"] = _neg_new_day["date"]
                        booking_state["day_name"] = (
                            _neg_new_day.get("day_name", "").upper()
                            + " " + str(_neg_new_day.get("day", ""))
                            + " " + _neg_new_day.get("month", "").upper()
                        ).strip()
                        booking_state["day_slots"] = _neg_new_day.get("slots", [])
                _neg_day_unavailable = _neg_day_word_present and _neg_new_day is None
                _neg_is_en = language == "en"
                _neg_dn = _day_phrase_from_state(booking_state, available_days, _neg_is_en, capitalize=False) or "ziua selectată"
                _neg_slots = []
                if booking_state.get("day") and available_days:
                    _neg_match = next((d for d in available_days if d["date"] == booking_state["day"]), None)
                    if _neg_match:
                        _neg_slots = _neg_match.get("slots", [])
                _neg_slots_str = _format_times(_neg_slots, _neg_is_en)
                if language == "en":
                    _neg_prefix = "That day is not available. " if _neg_day_unavailable else ""
                    _neg_msg = _neg_prefix + f"What time would you like on {_neg_dn}?"
                    if _neg_slots_str:
                        _neg_msg += f" Available times: {_neg_slots_str}."
                else:
                    _neg_prefix = "Nu avem disponibilitate pentru ziua cerută. " if _neg_day_unavailable else ""
                    _neg_msg = _neg_prefix + f"La ce oră vrei pe {_neg_dn}?"
                    if _neg_slots_str:
                        _neg_msg += f" Ore disponibile: {_neg_slots_str}."
                _neg_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                await session_svc.save_messages(session_id, request.message, _neg_msg, booking_state=_neg_clean)
                await usage_svc.increment_messages(client_id)
                await client_svc.update_last_activity(client_id)
                _diag(f"[SC2-NEGATION] User denied → reset time, back to collecting, asking for time")
                return ChatResponse(success=True, message=_neg_msg, session_id=session_id, bot_name=client.bot_name)

            # ── Zi schimbată/nerezolvată în scheduling → T0.6e Defect 1: resolve
            # through the same resolve_day_outcome() path Part A (T0.6d) built for
            # the collecting phase, so a day request here never falls silently
            # through to the unchanged confirmation re-render below (the live
            # defect: "cealalta sambata de fapt" / "pe 30 august" both got the
            # identical confirmation back). Gated on a date signal being present
            # and the message not already parsing as a time — same reasoning as
            # Part A's own gate, so "10:00" (a real time answer) still falls
            # through to the time-update check further down, not here.
            # T0.6f Defect 1: a question — even one naming a weekday/date —
            # is not a day-change request. D20's question-signal check runs
            # before day resolution here too, same as the collecting-phase
            # site above; the answer follows D20's own services/schedule/
            # other boundary (a symptom question deflects per D23), and the
            # selection is left untouched either way.
            if (_has_date_signal(request.message)
                    and not _extract_time(request.message)
                    and not is_question_signal(request.message, language)):
                _sc2_do_matched, _sc2_do_outcome, _sc2_do_candidate = resolve_day_outcome(
                    request.message, available_days or [], client.schedule,
                    booking_state_day=booking_state.get("day"),
                    awaiting_field=booking_state.get("awaiting_field"),
                )
                if _sc2_do_outcome == "matched" and _sc2_do_matched["date"] != booking_state.get("day"):
                    _sc2_nd_slots = _sc2_do_matched.get("slots", [])
                    booking_state["day"] = _sc2_do_matched["date"]
                    booking_state["day_name"] = (
                        _sc2_do_matched.get("day_name", "").upper()
                        + " " + str(_sc2_do_matched.get("day", ""))
                        + " " + _sc2_do_matched.get("month", "").upper()
                    ).strip()
                    booking_state["time"] = None
                    booking_state.pop("proposed_time", None)
                    booking_state["phase"] = "collecting"
                    booking_state["awaiting_field"] = "time"
                    booking_state["day_slots"] = _sc2_nd_slots
                    _sc2_nd_is_en = language == "en"
                    _sc2_nd_lang = "en" if _sc2_nd_is_en else "ro"
                    _sc2_slots_str = _format_times(_sc2_nd_slots, _sc2_nd_is_en)
                    if _sc2_slots_str:
                        # Same reasoning as the DAY-CHANGE-SC site above —
                        # ASK_TIME_WITH_SLOTS opens a new sentence after
                        # DAY_CHANGED_ACK's period (D-Manual-1 #6).
                        _sc2_nd_dn = _day_phrase_from_state(booking_state, available_days, _sc2_nd_is_en, capitalize=True)
                        _sc2_nd_ask = get_message("ASK_TIME_WITH_SLOTS", _sc2_nd_lang).format(day=_sc2_nd_dn, times=_sc2_slots_str)
                    else:
                        _sc2_nd_dn = _day_phrase_from_state(booking_state, available_days, _sc2_nd_is_en, capitalize=False)
                        _sc2_nd_ask = get_message("ASK_TIME_NO_SLOTS", _sc2_nd_lang).format(day=_sc2_nd_dn)
                    _sc2_nd_msg = get_message("DAY_CHANGED_ACK", _sc2_nd_lang) + " " + _sc2_nd_ask
                    _sc2_nd_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                    await session_svc.save_messages(session_id, request.message, _sc2_nd_msg, booking_state=_sc2_nd_clean)
                    await usage_svc.increment_messages(client_id)
                    await client_svc.update_last_activity(client_id)
                    _diag(f"[SC2-DAY-CHANGE] scheduling → day changed to {_sc2_do_matched['date']!r}, reset to collecting+time")
                    return ChatResponse(success=True, message=_sc2_nd_msg, session_id=session_id, bot_name=client.bot_name)
                elif _sc2_do_outcome not in ("matched",):
                    # Non-matching outcome — emit its approved message and leave the
                    # existing selection intact so the customer can still confirm it.
                    _sc2_do_lang = "en" if language == "en" else "ro"
                    _sc2_do_phone = (client.contact or {}).get("phone", "")
                    _sc2_do_msg = build_day_outcome_message(
                        _sc2_do_outcome, _sc2_do_lang, available_days or [],
                        requested_date=_sc2_do_candidate, phone=_sc2_do_phone,
                    )
                    _sc2_do_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                    await session_svc.save_messages(session_id, request.message, _sc2_do_msg, booking_state=_sc2_do_clean)
                    await usage_svc.increment_messages(client_id)
                    await client_svc.update_last_activity(client_id)
                    _diag(f"[SC2-DAY-OUTCOME] outcome={_sc2_do_outcome!r} → Python msg, selection kept, no GPT")
                    return ChatResponse(success=True, message=_sc2_do_msg, session_id=session_id, bot_name=client.bot_name)
                # outcome == "matched" and it's the already-selected day — nothing
                # to change; fall through to the confirmation re-render below.
            elif (is_question_signal(request.message, language)
                    and not _extract_time(request.message)):
                # T0.6f Defect 1 (date-bearing question) + T3d.5 (S24, D38):
                # any question that isn't a time answer, date-bearing or
                # not — widened from T0.6f's original gate, which required
                # a date signal and left a plain "cât durează?" falling
                # through to the unchanged confirmation re-render below
                # with no answer at all (D25's own "Revisit if"). The
                # day-resolution branch above already excludes questions
                # (`not is_question_signal`), so there is no overlap to
                # resolve — every question reaches exactly one of the two
                # branches, same firing order as before this widening.
                # Answer per D20's own boundary — a symptom deflects (D23),
                # services/schedule are direct Python lookups, anything
                # else escalates to GPT once — then re-show the
                # confirmation exactly as it already was.
                _sc2q_lang = "en" if language == "en" else "ro"
                if is_health_vertical(client.vertical) and is_medical_advice_request(request.message):
                    _sc2q_phone = (client.contact or {}).get("phone", "")
                    _sc2q_answer = get_message("MEDICAL_ADVICE_DEFLECTION", _sc2q_lang).format(phone=_sc2q_phone)
                elif is_professional_advice_request(request.message):
                    # D42: mid-booking (S22b shape) - deflect, then the
                    # unchanged confirmation re-render below stands in for
                    # the pending-field re-ask every other branch here uses.
                    _sc2q_answer = get_message("ADVICE_DEFLECTION_MIDFLOW", _sc2q_lang)
                else:
                    _sc2q_topic = classify_question_topic(request.message)
                    if _sc2q_topic == "services":
                        _sc2q_svc_str = ", ".join(client.service_durations.keys()) if client.service_durations else ""
                        _sc2q_answer = get_message("SERVICES_LIST", _sc2q_lang).format(services=_sc2q_svc_str)
                    elif _sc2q_topic == "schedule":
                        _sc2q_summary = _build_schedule_summary(client.schedule, language == "en")
                        _sc2q_phone = (client.contact or {}).get("phone", "")
                        _sc2q_answer = (
                            get_message("SCHEDULE_INFO", _sc2q_lang).format(schedule_summary=_sc2q_summary)
                            if _sc2q_summary else get_message("SCHEDULE_INFO_NO_DATA", _sc2q_lang).format(phone=_sc2q_phone)
                        )
                    else:
                        _sc2q_system_prompt = ai_service.build_system_prompt(
                            client, booking_state, available_days, answering_question=True,
                            is_first_turn=not chat_history,
                        )
                        _sc2q_messages = [{"role": "system", "content": _sc2q_system_prompt}]
                        for m in chat_history[-20:]:
                            _sc2q_messages.append(m)
                        _sc2q_messages.append({"role": "user", "content": request.message})
                        try:
                            _sc2q_answer, _ = await ai_service.chat(
                                messages=_sc2q_messages,
                                max_tokens=client.token_limit,
                                client_id=client_id,
                                language=language,
                            )
                            _sc2q_answer = _apply_confirmation_guard(
                                _sc2q_answer, language, _appointment_created_this_turn,
                                client_id, session_id, booking_state.get("phase"),
                            )
                        except Exception as e:
                            logger.error(f"[{client_id}] GPT escalation failed (SC2 question): {e}")
                            _sc2q_answer = get_message("OPENAI_GENERIC_ERROR", _sc2q_lang)
                _sc2q_confirm = build_final_confirmation_message(booking_state, available_days, _sc2q_lang, prefix=_sc2_email_ack)
                _sc2q_reply = f"{_sc2q_answer} {_sc2q_confirm}"
                _sc2q_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                await session_svc.save_messages(session_id, request.message, _sc2q_reply, booking_state=_sc2q_clean)
                await usage_svc.increment_messages(client_id)
                await client_svc.update_last_activity(client_id)
                _diag(f"[SC2-QUESTION] answered in scheduling, selection unchanged, confirmation re-shown")
                return ChatResponse(success=True, message=_sc2q_reply, session_id=session_id, bot_name=client.bot_name)

            # Dacă user a trimis o oră nouă în scheduling, extrage și actualizează
            _sc2_new_time = _extract_time(request.message)
            if _sc2_new_time:
                _sc2_slots = booking_state.get("day_slots", [])
                if not _sc2_slots and booking_state.get("day") and available_days:
                    _sc2_match = next((d for d in available_days if d["date"] == booking_state["day"]), None)
                    if _sc2_match:
                        _sc2_slots = _sc2_match.get("slots", [])
                if _sc2_slots and _sc2_new_time in _sc2_slots:
                    booking_state["time"] = _sc2_new_time
                    booking_state.pop("proposed_time", None)
                    booking_state["phase"] = "scheduling"
                    booking_state["awaiting_booking_confirm"] = True
                    _diag(f"[SC2-TIME-UPDATE] New valid time {_sc2_new_time!r} → updated, staying in scheduling")
                elif _sc2_slots and _sc2_new_time not in _sc2_slots:
                    _sc2_near = _nearest_slot(_sc2_new_time, _sc2_slots)
                    if _sc2_near:
                        booking_state["proposed_time"] = _sc2_near
                        booking_state["time"] = None
                        # Keep phase=scheduling so SC1 fires on next "da"
                        _diag(f"[SC2-TIME-UPDATE] Time {_sc2_new_time!r} not in slots → nearest={_sc2_near!r}, proposing")
                        _near_msg = (
                            f"That exact time isn't available. The nearest free slot is {_sc2_near}. Shall I book that?"
                            if language == "en" else
                            f"Ora exactă nu e disponibilă. Cel mai apropiat slot liber este {_sc2_near}. Confirmi?"
                        )
                        _clean_state = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                        await session_svc.save_messages(
                            session_id, request.message, _near_msg,
                            booking_state=_clean_state
                        )
                        await usage_svc.increment_messages(client_id)
                        await client_svc.update_last_activity(client_id)
                        return ChatResponse(
                            success=True, message=_near_msg,
                            session_id=session_id, bot_name=client.bot_name
                        )

            _sc2_skip = (booking_state.get("phase") != "scheduling")
            logger.debug(
                f"[SC2-CONFIRM] day_name='{booking_state.get('day_name')}' "
                f"day='{booking_state.get('day')}' "
                f"time='{booking_state.get('time')}' "
                f"phase='{booking_state.get('phase')}'"
            )
            # T0.6d Part B site 4: approved FINAL_CONFIRMATION + its email line.
            _sc2_conf_lang = "en" if language == "en" else "ro"
            _confirm_ask = build_final_confirmation_message(
                booking_state, available_days, _sc2_conf_lang, prefix=_sc2_email_ack
            )
            if not _sc2_skip:
                _clean_state = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                await session_svc.save_messages(
                    session_id, request.message, _confirm_ask,
                    booking_state=_clean_state
                )
                await usage_svc.increment_messages(client_id)
                await client_svc.update_last_activity(client_id)
                _diag(f"[SC-CONFIRM-ASK] All fields complete → asking confirmation (no GPT)")
                return ChatResponse(
                    success=True, message=_confirm_ask,
                    session_id=session_id, bot_name=client.bot_name
                )
            _diag(f"[SC2-SKIP] phase reset to collecting after time update → falling through to GPT")

        # ── Short-circuit: scheduling + _rejected_time → re-ask or confirm, NO GPT ──
        # Closes the gap where both scheduling short-circuits are skipped due to _rejected_time.
        if (is_professional
                and booking_state.get("phase") == "scheduling"
                and booking_state.get("_rejected_time")):
            booking_state.pop("_rejected_time", None)
            # Dacă user neagă → tratează la fel ca SC2-negation, indiferent de _rejected_time
            if _is_negation(request.message):
                booking_state["time"] = None
                booking_state.pop("proposed_time", None)
                booking_state["phase"] = "collecting"
                booking_state["awaiting_field"] = "time"
                _sc3_neg_is_en = language == "en"
                _sc3_neg_dn = _day_phrase_from_state(booking_state, available_days, _sc3_neg_is_en, capitalize=False) or "ziua selectată"
                _sc3_neg_slots = []
                if booking_state.get("day") and available_days:
                    _sc3_neg_match = next((d for d in available_days if d["date"] == booking_state["day"]), None)
                    if _sc3_neg_match:
                        _sc3_neg_slots = _sc3_neg_match.get("slots", [])
                _sc3_neg_slots_str = _format_times(_sc3_neg_slots, _sc3_neg_is_en)
                if language == "en":
                    _sc3_neg_msg = f"What time would you like on {_sc3_neg_dn}?"
                    if _sc3_neg_slots_str:
                        _sc3_neg_msg += f" Available times: {_sc3_neg_slots_str}."
                else:
                    _sc3_neg_msg = f"La ce oră vrei pe {_sc3_neg_dn}?"
                    if _sc3_neg_slots_str:
                        _sc3_neg_msg += f" Ore disponibile: {_sc3_neg_slots_str}."
                _sc3_neg_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                await session_svc.save_messages(session_id, request.message, _sc3_neg_msg, booking_state=_sc3_neg_clean)
                await usage_svc.increment_messages(client_id)
                await client_svc.update_last_activity(client_id)
                _diag(f"[SC3-NEGATION] negation in SC3 → reset time, back to collecting")
                return ChatResponse(success=True, message=_sc3_neg_msg, session_id=session_id, bot_name=client.bot_name)
            _sc3_time = booking_state.get("time")
            _sc3_day = booking_state.get("day")
            _sc3_valid = False
            if _sc3_time and available_days and _sc3_day:
                _sc3_entry = next((d for d in available_days if d["date"] == _sc3_day), None)
                if _sc3_entry:
                    _sc3_slots = _sc3_entry.get("slots", [])
                    _sc3_valid = not _sc3_slots or _sc3_time in _sc3_slots
                else:
                    _sc3_valid = True
            elif _sc3_time:
                _sc3_valid = True
            _sc3_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
            _sc3_is_en = language == "en"
            _sc3_lang = "en" if _sc3_is_en else "ro"
            if _sc3_valid:
                # T0.6d Part B: same FINAL_CONFIRMATION duplicate Session 9 found
                # at this second live site.
                _sc3_msg = build_final_confirmation_message(booking_state, available_days, _sc3_lang)
            else:
                _sc3_dn = _day_phrase_from_state(booking_state, available_days, _sc3_is_en, capitalize=False)
                _sc3_slots_list: list = []
                if available_days and _sc3_day:
                    _sc3_entry2 = next((d for d in available_days if d["date"] == _sc3_day), None)
                    if _sc3_entry2:
                        _sc3_slots_list = _sc3_entry2.get("slots", [])
                _sc3_times_str = _format_times(_sc3_slots_list, _sc3_is_en)
                if language == "en":
                    _sc3_msg = (
                        f"That time isn't available for {_sc3_dn}. "
                        + (f"Available: {_sc3_times_str}. " if _sc3_times_str else "")
                        + "Which time would you prefer?"
                    )
                else:
                    _sc3_msg = (
                        f"Acea oră nu este disponibilă pentru {_sc3_dn}. "
                        + (f"Disponibil: {_sc3_times_str}. " if _sc3_times_str else "")
                        + "Ce oră preferi?"
                    )
            await session_svc.save_messages(session_id, request.message, _sc3_msg, booking_state=_sc3_clean)
            await usage_svc.increment_messages(client_id)
            await client_svc.update_last_activity(client_id)
            _diag(f"[SC3-SCHED-RT] _rejected_time cleared | valid_time={_sc3_valid} | msg={_sc3_msg[:80]}")
            return ChatResponse(success=True, message=_sc3_msg, session_id=session_id, bot_name=client.bot_name)

        # ── Universal name re-ask — all plans (Starter + Professional) ──
        # Fires when awaiting name but extraction failed (noise word, too short, digit, etc.).
        # Prevents Starter clients from reaching GPT with invalid name input.
        # T0.6d Part C.3: a question asked here used to never reach D20's
        # classifier — this early return intercepted first and always returned
        # the generic re-ask regardless of what was actually asked. Starter
        # clients never reach the classifier block at all (it's gated on
        # is_professional), so their behavior is unchanged; a Professional
        # client's question-signal message now falls through to it instead,
        # preserving D20's own order and escalation boundary exactly.
        # T2.5 (D32): also must not fire on the SAME turn that just
        # transitioned idle -> collecting with awaiting_field landing on
        # "name" immediately (a bare service-name opening message, S3) —
        # `_fresh_booking_start` already exists for exactly this turn and is
        # already consulted by the classifier block below
        # (`chat.py:1442-1452`), which renders the approved wording; this
        # short-circuit used to win the race and return the old hardcoded
        # literal first. `_fresh_booking_start` is only ever assigned inside
        # `if is_professional:` above, so it is read here behind
        # `is_professional and` — Starter clients (where that variable is
        # never assigned) short-circuit before it is evaluated, same
        # defensive pattern already used one line below for
        # `is_question_signal`.
        if (booking_state.get("phase") == "collecting"
                and booking_state.get("awaiting_field") == "name"
                and not extracted.get("name")
                and not _is_simple_affirmation(msg)
                and not (is_professional and is_question_signal(msg, language))
                and not (is_professional and _fresh_booking_start)):
            _univ_lang = "en" if language == "en" else "ro"
            _univ_name_ask = get_message("UNIVERSAL_NAME_ASK", _univ_lang)
            _univ_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
            await session_svc.save_messages(session_id, request.message, _univ_name_ask, booking_state=_univ_clean)
            await usage_svc.increment_messages(client_id)
            await client_svc.update_last_activity(client_id)
            return ChatResponse(success=True, message=_univ_name_ask, session_id=session_id, bot_name=client.bot_name)

        # ── Collecting + time + negation → re-ask time (breaks SC4 loop after SC2-NEGATION) ──
        if (is_professional
                and booking_state.get("phase") == "collecting"
                and booking_state.get("awaiting_field") == "time"
                and _is_negation(msg)):
            _neg_re_is_en = language == "en"
            _neg_dn = _day_phrase_from_state(booking_state, available_days, _neg_re_is_en, capitalize=False) or "ziua selectată"
            _neg_slots = booking_state.get("day_slots", [])
            _neg_slots_str = _format_times(_neg_slots, _neg_re_is_en)
            if language == "en":
                _neg_re_msg = f"What time would you like on {_neg_dn}?"
                if _neg_slots_str:
                    _neg_re_msg += f" Available times: {_neg_slots_str}."
            else:
                _neg_re_msg = f"La ce oră vrei pe {_neg_dn}?"
                if _neg_slots_str:
                    _neg_re_msg += f" Ore disponibile: {_neg_slots_str}."
            _neg_re_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
            await session_svc.save_messages(session_id, msg, _neg_re_msg, booking_state=_neg_re_clean)
            await usage_svc.increment_messages(client_id)
            await client_svc.update_last_activity(client_id)
            return ChatResponse(success=True, message=_neg_re_msg, session_id=session_id, bot_name=client.bot_name)

        # ── Invalid email short-circuit ──
        # Fires whenever email is pending and nothing valid was extracted this
        # turn: a malformed/typo'd address ("gmail.cmm"), or T0.6e's own
        # widening — a reply with no "@" at all ("pula mea"). The customer is
        # answering the question just not with an address, so INVALID_EMAIL is
        # the right response, not an off-topic redirect (which is for a
        # message that isn't attempting to answer at all). A genuine question
        # ("cât costă?") is excluded — that still reaches D20's classifier and
        # its own services/schedule/other question handling, unchanged.
        if (booking_state.get("phase") == "collecting"
                and booking_state.get("awaiting_field") == "email"
                and ("@" in msg or not extracted.get("email"))
                and not is_question_signal(msg, language)):
            _email_match = _EMAIL_RE.search(msg)
            _email_is_typo = bool(_email_match) and looks_like_email_typo(_email_match.group(0))
            if not _email_match or _email_is_typo:
                if _email_is_typo:
                    # Extraction already saved this turn's typo'd address — revert
                    # to the pre-turn value so it's never persisted.
                    booking_state["email"] = _old_email_before_extract
                    _inv_email_msg = get_message("EMAIL_LOOKS_LIKE_TYPO", language if language == "en" else "ro")
                else:
                    _inv_email_msg = get_message("INVALID_EMAIL", language if language == "en" else "ro")
                _inv_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                await session_svc.save_messages(session_id, request.message, _inv_email_msg, booking_state=_inv_clean)
                await usage_svc.increment_messages(client_id)
                await client_svc.update_last_activity(client_id)
                return ChatResponse(success=True, message=_inv_email_msg, session_id=session_id, bot_name=client.bot_name)

        # ── T0.10: turn classification — what kind of turn is this, before Python-vs-GPT ──
        # Order: INVALID_NAME → (re-derive awaiting_field) → FRESH_INTENT → AMBIGUOUS_SERVICE
        # → question-signal split (services/schedule are direct Python lookups; "other"
        # questions — price first among them — escalate to GPT). Any field extracted this
        # turn was already committed to booking_state above (extract_all_fields, ~line 299),
        # so a GPT failure below never loses it — only the quality of the answer degrades.
        if is_professional and booking_state.get("phase") in ("collecting", "scheduling"):
            _cls_lang = "en" if language == "en" else "ro"

            def _cls_field_prompt() -> str:
                return generate_booking_message(
                    booking_state, language,
                    available_days=available_days,
                    service_list=list(client.service_durations.keys()) if client.service_durations else None,
                    schedule=client.schedule,
                )

            # T0.6e: pending disambiguation — a reply to the bot's own
            # AMBIGUOUS_SERVICE question from last turn, resolved first,
            # before any other classification (including the medical-advice
            # check just below). The bot itself supplied the candidate set
            # one turn ago, so this is the most confident possible plain
            # answer — checked before D20's own steps, not folded into them.
            _pending_disambig = booking_state.get("pending_disambiguation")
            if _pending_disambig:
                _disambig_matches = match_disambiguation_reply(_pending_disambig, msg)
                if len(_disambig_matches) == 1:
                    booking_state["service"] = _disambig_matches[0]
                    booking_state["pending_disambiguation"] = None
                    if not booking_state.get("name"):        booking_state["awaiting_field"] = "name"
                    elif not booking_state.get("email"):     booking_state["awaiting_field"] = "email"
                    elif not booking_state.get("day"):       booking_state["awaiting_field"] = "day"
                    elif not booking_state.get("time"):       booking_state["awaiting_field"] = "time"
                    else:                                     booking_state["awaiting_field"] = None
                    _disambig_msg = _cls_field_prompt()
                    _disambig_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                    await session_svc.save_messages(session_id, request.message, _disambig_msg, booking_state=_disambig_clean)
                    await usage_svc.increment_messages(client_id)
                    await client_svc.update_last_activity(client_id)
                    _diag(f"[CLASSIFY] DISAMBIGUATION resolved → {_disambig_matches[0]!r}, Python msg, NO GPT")
                    return ChatResponse(success=True, message=_disambig_msg, session_id=session_id, bot_name=client.bot_name)
                elif len(_disambig_matches) >= 2:
                    booking_state["pending_disambiguation"] = _disambig_matches
                    _redisambig_head = ", ".join(_disambig_matches[:-1])
                    _redisambig_msg = get_message("AMBIGUOUS_SERVICE", _cls_lang).format(a=_redisambig_head, b=_disambig_matches[-1])
                    _redisambig_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                    await session_svc.save_messages(session_id, request.message, _redisambig_msg, booking_state=_redisambig_clean)
                    await usage_svc.increment_messages(client_id)
                    await client_svc.update_last_activity(client_id)
                    _diag(f"[CLASSIFY] DISAMBIGUATION narrowed → {_disambig_matches!r}, Python msg, NO GPT")
                    return ChatResponse(success=True, message=_redisambig_msg, session_id=session_id, bot_name=client.bot_name)
                else:
                    # No candidate matched — never trap the customer; clear the
                    # pending state and fall through to normal classification.
                    booking_state["pending_disambiguation"] = None
                    _diag(f"[CLASSIFY] DISAMBIGUATION no match for {msg!r} against {_pending_disambig!r} → cleared, falling through")

            # T0.6e: medical-advice guardrail — checked before any of D20's own
            # classification steps (INVALID_NAME, AMBIGUOUS_SERVICE, the
            # question-signal split), so a symptom message can never reach the
            # "other"-topic GPT escalation below, and is never misread as a
            # plain field answer either. This is a new pre-check ahead of
            # D20's step 0 — it does not reorder or remove any of D20's five
            # existing steps.
            if is_health_vertical(client.vertical) and is_medical_advice_request(msg):
                _med_phone = (client.contact or {}).get("phone", "")
                _med_msg = get_message("MEDICAL_ADVICE_DEFLECTION", _cls_lang).format(phone=_med_phone)
                _med_field_q = _cls_field_prompt()
                _med_reply = f"{_med_msg} {_med_field_q}" if _med_field_q else _med_msg
                _med_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                await session_svc.save_messages(session_id, request.message, _med_reply, booking_state=_med_clean)
                await usage_svc.increment_messages(client_id)
                await client_svc.update_last_activity(client_id)
                _diag(f"[CLASSIFY] MEDICAL_ADVICE → Python msg, NO GPT: {_med_reply[:80]!r}")
                return ChatResponse(success=True, message=_med_reply, session_id=session_id, bot_name=client.bot_name)

            # D42 (S22): professional-advice deflection - every vertical,
            # checked right after D23 so a health-vertical symptom message
            # (caught above) never double-fires this too. 22a: this same
            # message also just started the booking (_fresh_booking_start) -
            # the field prompt below is whatever field is ACTUALLY pending
            # (may not be "service" - the message can also have named a
            # real configured service), never a hardcoded re-ask. 22b: the
            # booking was already in progress - shorter deflection, same
            # pending-field re-ask pattern every other branch here uses.
            if is_professional_advice_request(msg):
                _adv_key = "ADVICE_DEFLECTION_FRESH_BOOKING" if _fresh_booking_start else "ADVICE_DEFLECTION_MIDFLOW"
                _adv_msg = get_message(_adv_key, _cls_lang)
                if booking_state.get("phase") == "collecting":
                    if not booking_state.get("service"):    booking_state["awaiting_field"] = "service"
                    elif not booking_state.get("name"):     booking_state["awaiting_field"] = "name"
                    elif not booking_state.get("email"):    booking_state["awaiting_field"] = "email"
                    elif not booking_state.get("day"):      booking_state["awaiting_field"] = "day"
                    elif not booking_state.get("time"):     booking_state["awaiting_field"] = "time"
                    else:                                    booking_state["awaiting_field"] = None
                _adv_field_q = _cls_field_prompt()
                _adv_reply = f"{_adv_msg} {_adv_field_q}" if _adv_field_q else _adv_msg
                _adv_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                await session_svc.save_messages(session_id, request.message, _adv_reply, booking_state=_adv_clean)
                await usage_svc.increment_messages(client_id)
                await client_svc.update_last_activity(client_id)
                _diag(f"[CLASSIFY] ADVICE_REQUEST → Python msg, NO GPT: {_adv_reply[:80]!r}")
                return ChatResponse(success=True, message=_adv_reply, session_id=session_id, bot_name=client.bot_name)

            _has_question = is_question_signal(msg, language)

            # A message that reads as a question and also yielded a service this
            # turn can drag in a garbage "name" via extract_all_fields' composite
            # mode (it strips the service/question text and treats whatever text
            # is left over as a name candidate — fine for "Ion Popescu, vreau
            # detartraj", not fine for "cât costă detartrajul? vreau detartraj").
            # Only revert when service was extracted THIS turn alongside it — a
            # genuine name-plus-service turn with no question is untouched.
            if _has_question and "service" in extracted and "name" in extracted:
                _diag(f"[CLASSIFY] reverted spurious composite name extraction: {extracted['name']!r}")
                booking_state["name"] = None

            # INVALID_NAME — a name was just extracted this turn but either matches
            # the small obscenity blocklist or fails T0.6e's structural floor (under
            # two characters, or no vowel at all — "plm"). T0.6f Defect 2: the
            # first two rejections use the generic re-ask; the third explains why
            # a full name is needed instead of accepting silently (the live
            # consequence of accepting on the third attempt: "plm" written into
            # the clinic's calendar as the customer's name). The customer is
            # still never trapped — whatever is supplied on the FOURTH attempt is
            # accepted. Sequence: reject, reject, explain, accept. Runs before the
            # awaiting_field re-derive below so a rejected name doesn't leave
            # awaiting_field pointing past "name".
            _new_name = extracted.get("name") if booking_state.get("phase") == "collecting" else None
            if _new_name and (contains_obscenity(_new_name) or is_structurally_invalid_name(_new_name)):
                _reject_count = booking_state.get("name_reject_count", 0) + 1
                if _reject_count <= 3:
                    booking_state["name"] = None
                    booking_state["name_reject_count"] = _reject_count
                    booking_state["awaiting_field"] = "name"
                    _inv_name_key = "NAME_REQUIRED_EXPLANATION" if _reject_count == 3 else "INVALID_NAME"
                    _inv_name_msg = get_message(_inv_name_key, _cls_lang)
                    _inv_name_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                    await session_svc.save_messages(session_id, request.message, _inv_name_msg, booking_state=_inv_name_clean)
                    await usage_svc.increment_messages(client_id)
                    await client_svc.update_last_activity(client_id)
                    _diag(f"[CLASSIFY] INVALID_NAME reject_count={_reject_count} → Python msg ({_inv_name_key}), NO GPT")
                    return ChatResponse(success=True, message=_inv_name_msg, session_id=session_id, bot_name=client.bot_name)
                _diag(f"[CLASSIFY] INVALID_NAME reject_count={_reject_count} → accepting after 3 rejections")

            # Ensure awaiting_field is correct before classifying/rendering/saving
            if booking_state.get("phase") == "collecting":
                if not booking_state.get("service"):    booking_state["awaiting_field"] = "service"
                elif not booking_state.get("name"):     booking_state["awaiting_field"] = "name"
                elif not booking_state.get("email"):    booking_state["awaiting_field"] = "email"
                elif not booking_state.get("day"):      booking_state["awaiting_field"] = "day"
                elif not booking_state.get("time"):     booking_state["awaiting_field"] = "time"
                else:                                   booking_state["awaiting_field"] = None

            if _fresh_booking_start:
                # This message already triggered the booking (idle→collecting, above) —
                # render the next missing field directly, don't reclassify its own content.
                _py_msg = _cls_field_prompt()
                if _email_changed_mid_collecting_ack:
                    _py_msg = _email_changed_mid_collecting_ack + _py_msg
                _diag(f"[CLASSIFY] FRESH_INTENT → Python msg, NO GPT: {_py_msg[:80]!r}")
                if _py_msg:
                    _sc4_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                    await session_svc.save_messages(session_id, request.message, _py_msg, booking_state=_sc4_clean)
                    await usage_svc.increment_messages(client_id)
                    await client_svc.update_last_activity(client_id)
                    return ChatResponse(success=True, message=_py_msg, session_id=session_id, bot_name=client.bot_name)

            # AMBIGUOUS_SERVICE — pending field is service, nothing extracted this turn,
            # but a partial match hits ≥2 candidates. Python asks which, zero GPT.
            _svc_candidates: list = []
            _svc_guard = (booking_state.get("phase") == "collecting"
                    and not booking_state.get("service")
                    and "service" not in extracted
                    and not _is_simple_affirmation(msg))
            if _svc_guard:
                _svc_candidates = find_service_candidates(msg, client.service_durations, client.knowledge_base or "")
            if len(_svc_candidates) >= 2:
                # T0.6e: record the candidate set so the NEXT turn's reply
                # ("simpla") is resolved against it first, before any other
                # classification — see the pending-disambiguation block above.
                booking_state["pending_disambiguation"] = _svc_candidates
                _amb_head = ", ".join(_svc_candidates[:-1])
                _amb_msg = get_message("AMBIGUOUS_SERVICE", _cls_lang).format(a=_amb_head, b=_svc_candidates[-1])
                _amb_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                await session_svc.save_messages(session_id, request.message, _amb_msg, booking_state=_amb_clean)
                await usage_svc.increment_messages(client_id)
                await client_svc.update_last_activity(client_id)
                _diag(f"[CLASSIFY] AMBIGUOUS_SERVICE candidates={_svc_candidates} → Python msg, NO GPT")
                return ChatResponse(success=True, message=_amb_msg, session_id=session_id, bot_name=client.bot_name)

            # T3c.5 (S16, D36): no exact/prefix match at all — try a fuzzy
            # guess (edit distance, see find_fuzzy_service_guess) before
            # falling through to the generic redirect/list. Same guard as
            # the exact-tier check above (only runs when that tier found
            # nothing — never competes with an exact/prefix match).
            elif _svc_guard:
                _fuzzy_candidates = find_fuzzy_service_guess(msg, client.service_durations)
                if len(_fuzzy_candidates) == 1:
                    # Reuse pending_disambiguation (T0.6e/D24, T3a.5/D33) —
                    # match_disambiguation_reply() resolves a single-item
                    # list by affirmation (D36), so the NEXT turn's "da" is
                    # picked up by the existing pending-disambiguation block
                    # above with zero further changes there.
                    booking_state["pending_disambiguation"] = _fuzzy_candidates
                    _guess_msg = get_message("SERVICE_GUESS_CONFIRM", _cls_lang).format(service=_fuzzy_candidates[0])
                    _guess_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                    await session_svc.save_messages(session_id, request.message, _guess_msg, booking_state=_guess_clean)
                    await usage_svc.increment_messages(client_id)
                    await client_svc.update_last_activity(client_id)
                    _diag(f"[CLASSIFY] SERVICE_GUESS candidate={_fuzzy_candidates[0]!r} → Python msg, NO GPT")
                    return ChatResponse(success=True, message=_guess_msg, session_id=session_id, bot_name=client.bot_name)
                elif len(_fuzzy_candidates) >= 2:
                    # Two or more services tied at the same best distance —
                    # ask which, same existing AMBIGUOUS_SERVICE wording and
                    # pending_disambiguation mechanism as the exact-tier
                    # ambiguity above, no new resolution code needed.
                    booking_state["pending_disambiguation"] = _fuzzy_candidates
                    _fuzzy_head = ", ".join(_fuzzy_candidates[:-1])
                    _fuzzy_msg = get_message("AMBIGUOUS_SERVICE", _cls_lang).format(a=_fuzzy_head, b=_fuzzy_candidates[-1])
                    _fuzzy_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                    await session_svc.save_messages(session_id, request.message, _fuzzy_msg, booking_state=_fuzzy_clean)
                    await usage_svc.increment_messages(client_id)
                    await client_svc.update_last_activity(client_id)
                    _diag(f"[CLASSIFY] SERVICE_GUESS tied candidates={_fuzzy_candidates!r} → Python msg, NO GPT")
                    return ChatResponse(success=True, message=_fuzzy_msg, session_id=session_id, bot_name=client.bot_name)

            if not _has_question:
                _offtopic = _is_offtopic_collecting(msg, booking_state) and not extracted
                if not _offtopic:
                    # PLAIN_ANSWER — Python renders the next-field prompt directly, zero GPT.
                    _py_msg = _cls_field_prompt()
                    if _email_changed_mid_collecting_ack:
                        _py_msg = _email_changed_mid_collecting_ack + _py_msg
                    _diag(f"[CLASSIFY] PLAIN_ANSWER → Python msg, NO GPT: {_py_msg[:80]!r}")
                    if _py_msg:
                        _sc4_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                        await session_svc.save_messages(session_id, request.message, _py_msg, booking_state=_sc4_clean)
                        await usage_svc.increment_messages(client_id)
                        await client_svc.update_last_activity(client_id)
                        return ChatResponse(
                            success=True, message=_py_msg,
                            session_id=session_id, bot_name=client.bot_name,
                        )
                else:
                    # NONE_OF_THESE — no structural signal at all. Canned Python redirect,
                    # zero GPT (approved: escalation is for answer/question uncertainty, not
                    # for no-signal content — that's the abuse surface).
                    _field_q = _cls_field_prompt()
                    _redirect = (
                        "Please let's finish your booking first, then I'll be happy to help with anything else."
                        if language == "en" else
                        "Vă rog să finalizăm programarea mai întâi, după care vă stau la dispoziție pentru orice întrebare."
                    )
                    _offtopic_msg = f"{_redirect} {_field_q}" if _field_q else _redirect
                    _diag(f"[CLASSIFY] NONE_OF_THESE → Python redirect, NO GPT: {_offtopic_msg[:80]!r}")
                    _ot_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                    await session_svc.save_messages(session_id, request.message, _offtopic_msg, booking_state=_ot_clean)
                    await usage_svc.increment_messages(client_id)
                    await client_svc.update_last_activity(client_id)
                    return ChatResponse(success=True, message=_offtopic_msg, session_id=session_id, bot_name=client.bot_name)
            else:
                _topic = classify_question_topic(msg)

                if _topic == "services":
                    # QUESTION(services) — direct field lookup, same data ASK_SERVICE
                    # already renders. Zero GPT.
                    _svc_str = ", ".join(client.service_durations.keys()) if client.service_durations else ""
                    _answer = get_message("SERVICES_LIST", _cls_lang).format(services=_svc_str)
                    # T0.6f Wording 3: the full list was just given above — the
                    # pending field's own "Avem: {list}" clause would repeat it
                    # immediately after. Ask only the short question when the
                    # pending field is service; any other pending field (name,
                    # email, day, time) asks its own, unrelated question as
                    # usual. ASK_SERVICE itself is unchanged everywhere else.
                    if not booking_state.get("service"):
                        _field_q = get_message("ASK_SERVICE_NO_LIST", _cls_lang)
                    else:
                        _field_q = _cls_field_prompt()
                    _q_reply = f"{_answer} {_field_q}" if _field_q else _answer
                    _svcq_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                    await session_svc.save_messages(session_id, request.message, _q_reply, booking_state=_svcq_clean)
                    await usage_svc.increment_messages(client_id)
                    await client_svc.update_last_activity(client_id)
                    _diag(f"[CLASSIFY] QUESTION(services) → Python msg, NO GPT: {_q_reply[:80]!r}")
                    return ChatResponse(success=True, message=_q_reply, session_id=session_id, bot_name=client.bot_name)

                elif _topic == "schedule":
                    # QUESTION(schedule) — direct field lookup via client.schedule, same
                    # helper ASK_DAY_WITH_SCHEDULE already uses. Zero GPT.
                    _summary = _build_schedule_summary(client.schedule, language == "en")
                    _sino_phone = (client.contact or {}).get("phone", "")
                    _answer = (
                        get_message("SCHEDULE_INFO", _cls_lang).format(schedule_summary=_summary)
                        if _summary else get_message("SCHEDULE_INFO_NO_DATA", _cls_lang).format(phone=_sino_phone)
                    )
                    _field_q = _cls_field_prompt()
                    _q_reply = f"{_answer} {_field_q}" if _field_q else _answer
                    _schq_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                    await session_svc.save_messages(session_id, request.message, _q_reply, booking_state=_schq_clean)
                    await usage_svc.increment_messages(client_id)
                    await client_svc.update_last_activity(client_id)
                    _diag(f"[CLASSIFY] QUESTION(schedule) → Python msg, NO GPT: {_q_reply[:80]!r}")
                    return ChatResponse(success=True, message=_q_reply, session_id=session_id, bot_name=client.bot_name)

                else:
                    # QUESTION / QUESTION_AND_ANSWER, topic "other" (price first among
                    # them) — no direct Python field behind it. Escalate to GPT. The
                    # answering_question=True prompt tells GPT to answer only, never
                    # invent, and not ask for the next field — Python appends that below
                    # regardless of whether the GPT call below succeeds or fails.
                    _q_system_prompt = ai_service.build_system_prompt(
                        client, booking_state, available_days, answering_question=True,
                        is_first_turn=not chat_history,
                    )
                    _q_messages = [{"role": "system", "content": _q_system_prompt}]
                    for m in chat_history[-20:]:
                        _q_messages.append(m)
                    _q_messages.append({"role": "user", "content": request.message})
                    try:
                        _q_answer, _ = await ai_service.chat(
                            messages=_q_messages,
                            max_tokens=client.token_limit,
                            client_id=client_id,
                            language=language,
                        )
                        _q_answer = _apply_confirmation_guard(
                            _q_answer, language, _appointment_created_this_turn,
                            client_id, session_id, booking_state.get("phase"),
                        )
                    except Exception as e:
                        logger.error(f"[{client_id}] GPT escalation failed (turn classification QUESTION): {e}")
                        _q_answer = get_message("OPENAI_GENERIC_ERROR", _cls_lang)
                    _field_q = _cls_field_prompt()
                    # D-Manual-1 #9: the answering_question=True prompt tells GPT
                    # not to ask for the next field itself, but GPT doesn't always
                    # follow that — when it asks anyway, appending Python's own
                    # re-ask below would ask the SAME field twice in one reply
                    # ("Cum vă numiți?" ... "cum vă numiți?"). Suppress only the
                    # append, not the GPT answer itself.
                    if _field_q and gpt_reply_already_asks_field(_q_answer, _expected_field):
                        _diag(f"[CLASSIFY] QUESTION(other) → GPT already asked for {_expected_field!r}, suppressing Python re-ask")
                        _field_q = ""
                    _q_reply = f"{_q_answer} {_field_q}" if _field_q else _q_answer
                    _qgpt_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
                    await session_svc.save_messages(session_id, request.message, _q_reply, booking_state=_qgpt_clean)
                    await usage_svc.increment_messages(client_id)
                    await client_svc.update_last_activity(client_id)
                    _diag(f"[CLASSIFY] QUESTION(other) → GPT called, reply: {_q_reply[:80]!r}")
                    return ChatResponse(success=True, message=_q_reply, session_id=session_id, bot_name=client.bot_name)

        # T0.6e: medical-advice guardrail — general/idle-phase path. Covers
        # Starter-plan clients (no booking state machine at all) and
        # Professional clients in genuine idle-phase chat, neither of which
        # reaches the classifier block above (which already guards its own
        # GPT escalation the same way). No pending field exists on this path
        # to re-ask, so the deflection is returned alone.
        if is_health_vertical(client.vertical) and is_medical_advice_request(request.message):
            _med2_lang = "en" if language == "en" else "ro"
            _med2_phone = (client.contact or {}).get("phone", "")
            _med2_msg = get_message("MEDICAL_ADVICE_DEFLECTION", _med2_lang).format(phone=_med2_phone)
            _med2_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
            await session_svc.save_messages(session_id, request.message, _med2_msg, booking_state=_med2_clean)
            await usage_svc.increment_messages(client_id)
            await client_svc.update_last_activity(client_id)
            _diag(f"[MEDICAL_ADVICE] general path → Python msg, NO GPT: {_med2_msg[:80]!r}")
            return ChatResponse(success=True, message=_med2_msg, session_id=session_id, bot_name=client.bot_name)

        # D42 (S22c): professional-advice deflection, standalone - no booking
        # in progress on this path (Starter clients, or a Professional
        # client still in idle phase), so both exits are offered: book, or
        # call. Checked after D23 above, same reasoning as the classifier
        # block's own ordering (a health-vertical symptom message is caught
        # there first and never reaches this check).
        if is_professional_advice_request(request.message):
            _adv2_lang = "en" if language == "en" else "ro"
            _adv2_phone = (client.contact or {}).get("phone", "")
            _adv2_msg = get_message("ADVICE_DEFLECTION_STANDALONE", _adv2_lang).format(phone=_adv2_phone)
            _adv2_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
            await session_svc.save_messages(session_id, request.message, _adv2_msg, booking_state=_adv2_clean)
            await usage_svc.increment_messages(client_id)
            await client_svc.update_last_activity(client_id)
            _diag(f"[ADVICE_REQUEST] general path → Python msg, NO GPT: {_adv2_msg[:80]!r}")
            return ChatResponse(success=True, message=_adv2_msg, session_id=session_id, bot_name=client.bot_name)

        # T0.6f Wording 2: a repeated greeting mid-conversation (no booking in
        # progress) must not echo the same greeting sentence a second time —
        # GPT's own greeting instruction has no memory of what it already
        # said this conversation. Same shared general path as the
        # medical-advice guardrail above (checked after it, so a message that
        # happens to combine both never loses the higher-priority deflection).
        # chat_history is empty on the very first turn, so a customer's
        # opening "salut" still reaches GPT and gets the real greeting_template
        # text, unaffected.
        if (chat_history
                and (not is_professional or booking_state.get("phase") == "idle")
                and is_greeting_message(request.message)):
            _greet_lang = "en" if language == "en" else "ro"
            _greet_msg = get_message("REPEATED_GREETING", _greet_lang)
            _greet_clean = {k: v for k, v in booking_state.items() if not k.startswith("_")}
            await session_svc.save_messages(session_id, request.message, _greet_msg, booking_state=_greet_clean)
            await usage_svc.increment_messages(client_id)
            await client_svc.update_last_activity(client_id)
            _diag(f"[REPEATED_GREETING] general path → Python msg, NO GPT")
            return ChatResponse(success=True, message=_greet_msg, session_id=session_id, bot_name=client.bot_name)

        # Build messages for OpenAI (system_state entries already filtered out)
        messages = [{"role": "system", "content": system_prompt}]
        for m in chat_history[-20:]:
            messages.append(m)
        messages.append({"role": "user", "content": request.message})

        ai_response, metadata = await ai_service.chat(
            messages=messages,
            max_tokens=client.token_limit,
            client_id=client_id,
            language=language
        )
        if "error" not in metadata:
            ai_response = _apply_confirmation_guard(
                ai_response, language, _appointment_created_this_turn,
                client_id, session_id, booking_state.get("phase"),
            )

        if is_professional:
            _diag(f"[GPT RESPONSE] {ai_response[:300]}")
            _diag(f"[GPT] Contains [PROGRAMARE:]? {'[PROGRAMARE:' in ai_response}")
            parsed_apt = ai_service.parse_appointment(ai_response)
            _diag(f"[GPT] parse_appointment → {parsed_apt}")

            # T3a.5 (Defect 3, S10): idle phase only — this GPT call is
            # unreachable for a professional client once phase leaves idle
            # (every collecting/scheduling turn is intercepted earlier by
            # the classifier block or one of the SC short-circuits; the two
            # exceptions are the already-documented unreachable dead-code
            # sites downstream, per T1/T1a's own findings). Reuses
            # `pending_disambiguation` (T0.6e) rather than a new field — the
            # next turn's resolution below is the SAME mechanism a
            # customer-driven ambiguous match already uses, just triggered
            # by a bot-driven recommendation instead. Re-set every idle-phase
            # GPT turn (not only when candidates are found) so a stale
            # recommendation from an earlier, unrelated reply can never
            # linger and be accepted by a later, unrelated "da". Capped at
            # 1-2 candidates: a reply naming 3+ services reads as a general
            # listing (e.g. echoing the knowledge base), not a specific
            # recommendation, and recording it would make an ordinary "da"
            # risk being misread as accepting one.
            if booking_state.get("phase") == "idle" and client.service_durations:
                _gpt_rec_candidates = find_recommended_services(ai_response, client.service_durations)
                booking_state["pending_disambiguation"] = (
                    _gpt_rec_candidates if 1 <= len(_gpt_rec_candidates) <= 2 else None
                )
                if booking_state["pending_disambiguation"]:
                    _diag(f"[GPT-RECOMMEND] recorded candidate(s) from GPT reply: {_gpt_rec_candidates}")

            # Mismatch detection — did GPT respond as instructed?
            if _expected_field and _DEBUG:
                _mismatch_kw: dict = {
                    "service": ["serviciu", "service", "servicii", "what service"],
                    "name":    ["cheamă", "cheama", "name", "numiți", "numiti", "cum te"],
                    "email":   ["email", "mail"],
                    "day":     ["zi ", "day", "când", "cand", "when", "ce zi"],
                    "time":    ["oră", "ora", "time", "hour", "ce oră", "la ce"],
                    "confirmation": ["confirmi", "confirm", "corect", "correct", "programare"],
                }
                _kws = _mismatch_kw.get(_expected_field, [])
                _resp_lower = ai_response.lower()
                if _kws and not any(kw in _resp_lower for kw in _kws):
                    _diag(f"⚠️ [MISMATCH] Expected GPT to ask for '{_expected_field}' (keywords: {_kws})")
                    _diag(f"⚠️ [MISMATCH] GPT said: {ai_response[:200]}")
                else:
                    _diag(f"✅ [MATCH] GPT correctly addressed field '{_expected_field}'")

            # D53 (FIX-A): the old "FIX A: False confirmation blocker" that
            # used to live here was removed — it only ever ran when
            # booking_state.get("phase") was "scheduling"/"collecting",
            # never "idle", which is exactly the phase the real
            # manual-testing transcript this session fixes stayed in (see
            # D53). It also used "[PROGRAMARE:" not in ai_response as its
            # "was this real" signal — a text inference, not a fact. Two
            # mechanisms for the same job, one of which silently never ran,
            # is how the idle-phase gap went unnoticed. Replaced by
            # _apply_confirmation_guard() above, called unconditionally
            # right after every ai_service.chat() return (all three call
            # sites in this file), keyed on the real
            # _appointment_created_this_turn fact instead of phase or tag
            # presence.

        if "error" in metadata:
            return ChatResponse(
                success=False, message=ai_response,
                session_id=session_id, bot_name=client.bot_name
            )

        appointment_created = False
        appointment_details = None

        if is_professional:
            # Track time proposed by bot so next-turn affirmation can confirm it
            if (booking_state.get("phase") == "collecting"
                    and not booking_state.get("time")
                    and not booking_state.get("proposed_time")):
                proposed = _extract_time(ai_response)
                if proposed:
                    # Validează proposed_time extras din GPT vs. slots reale
                    _pt_day = booking_state.get("day")
                    _pt_slots = []
                    if _pt_day and available_days:
                        _pt_match = next((d for d in available_days if d["date"] == _pt_day), None)
                        if _pt_match:
                            _pt_slots = _pt_match.get("slots", [])
                    if _pt_slots and proposed not in _pt_slots:
                        _diag(f"[TURN] GPT proposed_time {proposed!r} not in slots {_pt_slots} — ignored")
                        proposed = None
                if proposed:
                    booking_state["proposed_time"] = proposed
                    logger.info(f"[booking] Bot proposed time: {proposed}")
                    _diag(f"[TURN] proposed_time saved: {proposed}")

            # Pas 2: parse_appointment fallback removed.
            # Appointment creation is exclusively via SC-CONFIRM (Python short-circuit above).
            # GPT [PROGRAMARE:] tags are blocked — log a warning if GPT attempts it anyway.
            if "[PROGRAMARE:" in ai_response:
                logger.warning(
                    f"[booking] GPT attempted [PROGRAMARE:] tag — blocked. "
                    f"phase={booking_state.get('phase')} session={session_id}"
                )
                _diag(f"⚠️ [BLOCKED] GPT [PROGRAMARE:] tag detected and ignored — SC-CONFIRM is the only appointment creation path")

            # FIX 1: set awaiting_field so next turn knows what to extract
            if booking_state.get("phase") == "collecting":
                if not booking_state.get("service"):
                    booking_state["awaiting_field"] = "service"
                elif not booking_state.get("name"):
                    booking_state["awaiting_field"] = "name"
                elif not booking_state.get("email"):
                    booking_state["awaiting_field"] = "email"
                elif not booking_state.get("day"):
                    booking_state["awaiting_field"] = "day"
                elif not booking_state.get("time"):
                    booking_state["awaiting_field"] = "time"
                else:
                    booking_state["awaiting_field"] = None

        # BUG 3 FIX (S14): Post-GPT suffix — ensure bot re-asks awaiting field after off-topic
        # GPT ignores the "ask for ONE field" instruction when handling off-topic turns.
        # If GPT didn't include keywords for the expected field, append the follow-up question.
        if (is_professional
                and booking_state.get("phase") == "collecting"
                and _expected_field
                and "[PROGRAMARE:" not in ai_response):
            _suffix_kw: dict = {
                "service": ["serviciu", "service", "servicii", "what service", "ce serviciu"],
                "name":    ["cheamă", "cheama", "name", "numiți", "numiti", "cum te"],
                "email":   ["email", "mail"],
                "day":     ["zi ", "day", "când", "cand", "when", "ce zi"],
                "time":    ["oră", "ora ", "time", "hour", "la ce"],
            }
            # Build schedule string for time question
            _RO_DAYS = [("monday","Luni"),("tuesday","Marți"),("wednesday","Miercuri"),
                        ("thursday","Joi"),("friday","Vineri"),("saturday","Sâmbătă"),("sunday","Duminică")]
            _sched = client.schedule or {}
            _prog_parts = [f"{ro}: {_sched[en]['open']}–{_sched[en]['close']}"
                           for en, ro in _RO_DAYS if _sched.get(en)]
            _prog_ro = ", ".join(_prog_parts)
            _EN_DAYS = [("monday","Mon"),("tuesday","Tue"),("wednesday","Wed"),
                        ("thursday","Thu"),("friday","Fri"),("saturday","Sat"),("sunday","Sun")]
            _prog_en_parts = [f"{en_short}: {_sched[en]['open']}–{_sched[en]['close']}"
                              for en, en_short in _EN_DAYS if _sched.get(en)]
            _prog_en = ", ".join(_prog_en_parts)
            _dn = booking_state.get('day_name', '')
            _follow_up_ro = {
                "service": "Ce serviciu vrei să programezi?",
                "name":    "Cum te cheamă?",
                "email":   "Ce email ai?",
                "day":     "Ce zi preferi?",
                "time":    f"La ce oră vrei pe {_dn}?" + (f"\nProgram: {_prog_ro}." if _prog_ro else ""),
            }
            _follow_up_en = {
                "service": "What service would you like to book?",
                "name":    "What's your name?",
                "email":   "What's your email?",
                "day":     "Which day works for you?",
                "time":    f"What time would you like on {_dn}?" + (f"\nHours: {_prog_en}." if _prog_en else ""),
            }
            _kws = _suffix_kw.get(_expected_field, [])
            _resp_lower = ai_response.lower()
            if _kws and not any(kw in _resp_lower for kw in _kws):
                _fup = (_follow_up_en if language == "en" else _follow_up_ro).get(_expected_field, "")
                if _fup:
                    ai_response = ai_response.rstrip() + " " + _fup
                    logger.info(f"[booking] SUFFIX appended for field={_expected_field!r}: {_fup!r}")
                    _diag(f"[SUFFIX] GPT missed field={_expected_field!r} → appended: {_fup!r}")
            else:
                _diag(f"[SUFFIX] GPT correctly addressed field={_expected_field!r} — no suffix needed")

        # Fix 2 — dacă GPT a răspuns cu programul de lucru și așteptăm ora, adaugă orele disponibile
        if (is_professional
                and booking_state.get("phase") == "collecting"
                and booking_state.get("awaiting_field") == "time"
                and "[PROGRAMARE:" not in ai_response
                and booking_state.get("day")
                and booking_state.get("day_slots")):
            _resp_l = ai_response.lower()
            _looks_like_schedule = (
                re.search(r'\b0[89]:[0-9]|1[0-9]:[0-9]|luni|lun\b|monday|program\b|schedule\b', _resp_l)
            )
            if _looks_like_schedule:
                _suffix_is_en = language == "en"
                _avail_slots_str = _format_times(booking_state["day_slots"], _suffix_is_en)
                _dn_suffix = _day_phrase_from_state(booking_state, available_days, _suffix_is_en, capitalize=False) or "ziua selectată"
                if language == "en":
                    _slots_suffix = f"\n\nAvailable times for {_dn_suffix}: {_avail_slots_str}."
                else:
                    _slots_suffix = f"\n\nOrele disponibile pentru {_dn_suffix}: {_avail_slots_str}."
                ai_response = ai_response.rstrip() + _slots_suffix
                _diag(f"[SCHEDULE-SUFFIX] GPT gave schedule info → appended available slots for {_dn_suffix}")

        if is_professional:
            _diag(f"=== END TURN {_turn_counter} ===\n")

        await session_svc.save_messages(
            session_id, request.message, ai_response,
            booking_state=booking_state if is_professional else None
        )

        # Tag session with any email from user message (GDPR erasure support)
        email_match = _EMAIL_RE.search(request.message)
        if email_match:
            await session_svc.tag_session_email(session_id, email_match.group(0))

        await usage_svc.increment_messages(client_id)
        await client_svc.update_last_activity(client_id)

        return ChatResponse(
            success=True, message=ai_response, session_id=session_id,
            bot_name=client.bot_name, appointment_created=appointment_created,
            appointment_details=appointment_details
        )
