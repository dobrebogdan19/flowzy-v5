"""
FlowzyAI v5.0 - AI Service
Handles OpenAI API calls with retry logic, error handling, and prompt management.
Booking state is managed entirely by Python (chat.py). The model only generates
natural language responses — it never decides what to ask next.
"""

import re
import unicodedata
from typing import Optional, Tuple, List, Dict, Any
from datetime import datetime, date, timedelta
import dateparser
from openai import AsyncOpenAI, APIError, RateLimitError, APITimeoutError
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from app.models import Client
from app.config import get_settings
from app.messages import get_message
from app.utils.logger import get_logger
from app.utils.text import capitalize_name

logger = get_logger(__name__)
settings = get_settings()

# ─── Booking Intent Keywords ─────────────────────────────────────────────────

BOOKING_KEYWORDS_RO = [
    "programare", "programez", "programati", "programați", "rezerv", "rezervare",
    "booking", "disponibil", "liber", "slot", "vreau sa vin", "vreau să vin",
    "când pot", "cand pot", "vreau sa ma programez", "vreau să mă programez",
    "as dori o programare", "aș dori o programare",
    # T3e.5 (D41): a repeat-booking request ("mai vreau una", after the
    # first is already done) carries no other booking word at all — the
    # table's own S26 example matched none of the phrases above.
    "mai vreau", "mai doresc", "inca o programare", "încă o programare",
    # D42: S22a's own table example ("... aș vrea să vin la voi") carries no
    # other booking word either — same vocabulary-gap situation D41 already
    # found and fixed the same way (confirmed directly before adding: none
    # of the phrases above are a substring of it).
    "as vrea sa vin", "aș vrea să vin",
]
BOOKING_KEYWORDS_EN = [
    "appointment", "book", "schedule", "available", "slot",
    "when can", "i want to come", "i'd like to come",
    "another one", "one more", "another appointment",
]

# ─── Day Name → Weekday Number Mapping ────────────────────────────────────────
# Calendar service always returns day_name in Romanian

RO_NAME_TO_WEEKDAY: Dict[str, int] = {
    'luni': 0, 'marți': 1, 'marti': 1, 'miercuri': 2,
    'joi': 3, 'vineri': 4, 'sâmbătă': 5, 'sambata': 5, 'duminică': 6, 'duminica': 6,
}

USER_INPUT_TO_WEEKDAY: Dict[str, int] = {
    # Romanian
    "luni": 0, "marti": 1, "marți": 1, "miercuri": 2,
    "joi": 3, "vineri": 4, "sambata": 5, "sâmbătă": 5,
    "duminica": 6, "duminică": 6,
    # Romanian — forme articulate
    "lunea": 0, "marțea": 1, "martea": 1, "miercurea": 2,
    "joia": 3, "vinerea": 4, "sâmbăta": 5, "sambata": 5,
    # English
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
    "friday": 4, "saturday": 5, "sunday": 6,
    "mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6,
}

ALL_MONTH_NAMES: Dict[str, int] = {
    # Romanian
    "ianuarie": 1, "februarie": 2, "martie": 3, "aprilie": 4, "mai": 5, "iunie": 6,
    "iulie": 7, "august": 8, "septembrie": 9, "octombrie": 10, "noiembrie": 11, "decembrie": 12,
    # English
    "january": 1, "february": 2, "march": 3, "april": 4, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
}

_EMAIL_RE = re.compile(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}')
_TIME_RE = re.compile(r'\b(\d{1,2})(?::(\d{2}))?\b')

# Domains covering almost all real client traffic — used only to catch a
# one-character typo (e.g. "gmail.cmm"), never to reject an unfamiliar-but-
# valid domain. A full TLD/provider list would rot; this doesn't need one.
_COMMON_EMAIL_DOMAINS = (
    "gmail.com", "yahoo.com", "yahoo.ro", "outlook.com", "hotmail.com", "icloud.com",
)


def _domains_one_edit_apart(a: str, b: str) -> bool:
    """True if a and b differ by exactly one character substitution,
    insertion, deletion, or adjacent transposition (Damerau-Levenshtein
    distance == 1). a == b returns False — callers check for an exact
    match separately.

    T3c.5: transposition added (D36) — "gmial.com"/"gmail.com" differ by a
    swap of two adjacent characters, which is two substitutions under plain
    Levenshtein but a single operation under Damerau-Levenshtein, and
    adjacent-letter swaps are one of the most common real typing errors.
    The three original operations are unchanged; this only adds a fourth."""
    if a == b:
        return False
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    if la == lb:
        diff_positions = [i for i in range(la) if a[i] != b[i]]
        if len(diff_positions) == 1:
            return True
        if (len(diff_positions) == 2
                and diff_positions[1] == diff_positions[0] + 1):
            i, j = diff_positions
            return a[i] == b[j] and a[j] == b[i]
        return False
    shorter, longer = (a, b) if la < lb else (b, a)
    i = j = skipped = 0
    while i < len(shorter) and j < len(longer):
        if shorter[i] != longer[j]:
            if skipped:
                return False
            skipped = 1
            j += 1
            continue
        i += 1
        j += 1
    return True


def looks_like_email_typo(email: str) -> bool:
    """True if email's domain is a one-character typo of a common provider
    (e.g. "gmail.cmm", "gmial.com") — not merely on an unfamiliar TLD. An
    exact match to a known-good domain, or a domain more than one edit away
    from all of them, is never flagged."""
    domain = email.rsplit("@", 1)[-1].lower()
    if domain in _COMMON_EMAIL_DOMAINS:
        return False
    return any(_domains_one_edit_apart(domain, good) for good in _COMMON_EMAIL_DOMAINS)


def is_booking_intent(message: str, language: str = "ro") -> bool:
    """Detect booking intent using keyword matching. No API call needed."""
    msg_lower = message.lower()
    all_keywords = BOOKING_KEYWORDS_RO + BOOKING_KEYWORDS_EN
    return any(kw in msg_lower for kw in all_keywords)


import unicodedata as _unicodedata


def _strip_diacritics(s: str) -> str:
    """Normalize diacritics: ă→a, â→a, î→i, ș→s, ț→t etc. Lowercases result."""
    return _unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode('ascii').lower().strip()


def find_service_candidates(
    message: str,
    service_durations: Optional[dict],
    knowledge_base: str = ""
) -> List[str]:
    """
    Same two-pass matching as find_service_in_message, but returns every
    candidate instead of collapsing an ambiguous prefix match to None —
    callers that need to disambiguate ("plomba" → ["plomba simpla", "plomba
    medie"]) use this; find_service_in_message stays the single-value API.

    Two-pass matching (diacritics-insensitive):
    Pass 1 — exact substring: "vreau detartraj ultrasonic" contains "detartraj ultrasonic"
              (a substring hit is unambiguous by construction — always a single-element list)
    Pass 2 — prefix match: "implant" matches "implant dentar" (starts with "implant")
              Requires ≥4 chars to avoid spurious matches ("de", "al", etc.)
              May return multiple candidates.
    """
    if not service_durations:
        return []
    msg_norm = _strip_diacritics(message)
    # Sort by length descending — longer names matched first (prevents "detartraj" shadowing "detartraj ultrasonic")
    services = sorted(service_durations.keys(), key=len, reverse=True)

    # Pass 1: service name appears verbatim in message — both sides diacritics-normalized
    for svc in services:
        if _strip_diacritics(svc) in msg_norm:
            return [svc]

    # Pass 2: a word from the message is a prefix of a service name (diacritics-insensitive)
    # Requires ≥4 chars to avoid spurious matches ("de", "al", etc.)
    for word in msg_norm.split():
        if len(word) < 4:
            continue
        matches = [svc for svc in services if _strip_diacritics(svc).startswith(word)]
        if matches:
            return matches

    return []


def find_recommended_services(text: str, service_durations: Optional[dict]) -> List[str]:
    """
    T3a.5 (S10): every service name that appears verbatim (diacritics-
    insensitive) in a GPT reply - used to detect the bot recommending one
    or more services, so a following "da" can be resolved in Python without
    a second GPT call.

    Deliberately NOT find_service_candidates(): that function's pass 1
    returns on the FIRST exact match, which is the right call for a
    CUSTOMER's own message (naming two services by their real full names in
    one utterance is vanishingly rare, so one exact hit is unambiguous by
    construction) but wrong here - a GPT recommendation naturally hedges
    ("either X or Y") and may name two or more services by their real,
    exact names in the same reply. This collects every exact match instead
    of stopping at the first, longest names first so a shorter service name
    that is itself a substring of an already-found longer one ("Detartraj"
    inside "Detartraj ultrasonic") is not double-counted as a second,
    distinct recommendation.
    """
    if not service_durations:
        return []
    text_norm = _strip_diacritics(text)
    services = sorted(service_durations.keys(), key=len, reverse=True)
    found: List[str] = []
    for svc in services:
        svc_norm = _strip_diacritics(svc)
        if svc_norm in text_norm and not any(svc_norm in _strip_diacritics(f) for f in found):
            found.append(svc)
    return found


def find_service_in_message(
    message: str,
    service_durations: Optional[dict],
    knowledge_base: str = ""
) -> Optional[str]:
    """
    Check if any known service name appears in the user message.
    Uses service_durations keys (canonical service names from config.json).
    Returns the matched service name, or None if there is no match or the
    match is ambiguous (see find_service_candidates for the ambiguous set).
    """
    candidates = find_service_candidates(message, service_durations, knowledge_base)
    return candidates[0] if len(candidates) == 1 else None


# ─── T3c.5 (S16): fuzzy service-name guessing ───────────────────────────────
# find_service_candidates() above requires an exact substring or a ≥4-char
# prefix match - a misspelled service name ("cpnsulatia de urgenta") matches
# nothing and falls through to the generic redirect (D36). This tier only
# runs when that exact/prefix pass found nothing at all - it never competes
# with or changes an exact/prefix match.

def _levenshtein_distance(a: str, b: str) -> int:
    """Standard iterative edit distance (substitution/insertion/deletion).
    Not Damerau - a transposition costs 2 here, same as looks_like_email_typo's
    pre-T3c.5 behaviour - which is fine at the distances this is used at
    (threshold ≤2): a genuine adjacent-swap typo in a service name still
    scores within threshold for any service long enough to allow distance 2
    at all (see _fuzzy_service_threshold)."""
    if a == b:
        return 0
    la, lb = len(a), len(b)
    if la == 0:
        return lb
    if lb == 0:
        return la
    prev = list(range(lb + 1))
    for i in range(1, la + 1):
        curr = [i] + [0] * lb
        for j in range(1, lb + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[lb]


def _fuzzy_service_threshold(length: int) -> int:
    """Max edit distance allowed for a service name of this (diacritics-
    stripped) length, before comparing anything. The table's own ceiling is
    2 characters - applied only to names long enough that 2 characters is a
    minority of the name. Scaled down for shorter names for the same reason
    find_service_candidates' own prefix pass requires ≥4 characters: a fixed
    distance of 2 against a short name is a large fraction of it and would
    guess between genuinely different, short, unrelated services.
      < 4 chars: 0 (never fuzzy-guessed - matches the prefix-pass floor)
      4-7 chars: 1
      >= 8 chars: 2 (the table's ceiling)
    """
    if length < 4:
        return 0
    if length < 8:
        return 1
    return 2


def find_fuzzy_service_guess(message: str, service_durations: Optional[dict]) -> List[str]:
    """
    Services with a word within edit distance of a word in the (noise-
    stripped, diacritics-stripped) message - compared PER WORD, not whole-
    string against whole-string (D-Manual-1 #3: "coroane" vs "coroana
    ceramica" is 4 edits apart as whole strings, but "coroane" vs the word
    "coroana" is 1). Each service's score is its single closest word-pair
    distance; only services at the SINGLE BEST distance across all services
    are returned, so a service that's merely within threshold but strictly
    farther than the best match doesn't create a false ambiguity. Caller
    distinguishes: one result -> guess and ask for confirmation; two or more
    (tied at the same best distance) -> ask which, same as
    find_service_candidates' own ambiguous case; zero -> no guess, existing
    service-list fallback unchanged.

    Filler-word guard: a word shorter than 4 (diacritics-stripped) chars is
    never used as a match candidate on EITHER side - same floor
    _fuzzy_service_threshold already applied to whole names (threshold 0
    below 4 chars). Without this, a short common word like "de" (as in
    "consultatie de urgenta") would be one edit from dozens of unrelated
    short words and match almost anything the customer types. _NAME_NOISE_RE
    strips the same booking-verb filler ("vreau", "aș dori", "o",
    "programare"...) already stripped before name inference, so "vreau
    cpnsulatia de urgenta" compares as "cpnsulatia de urgenta" - "de" is then
    excluded by the length floor, not by the noise regex.

    Coverage rule (needed to keep the pinned S16/D36 tests green): if the
    message has AT LEAST as many significant words as the service name, the
    customer plausibly attempted the whole name, so every one of the
    service's words must find a match or the service is disqualified
    outright (not just penalised) - this is what keeps "cxnsyltatze de
    urgenta" (three edits into "consultatie", the wrong word entirely) from
    guessing "Consultatie de urgenta" just because "urgenta" happens to
    match exactly. If the message has FEWER significant words than the
    service name, the customer plausibly typed only part of it, so an
    unmatched service word doesn't disqualify - it's still penalised via the
    score tuple below, which is what lets a short reply guess into a
    multi-word service without that becoming a free pass for wrong replies
    once the word counts are equal.
    """
    if not service_durations:
        return []
    stripped = _NAME_NOISE_RE.sub(" ", message)
    msg_norm = _strip_diacritics(stripped).strip()
    if not msg_norm:
        return []
    msg_words = [w for w in msg_norm.split() if len(w) >= 4]
    if not msg_words:
        return []
    scored = []
    for svc in service_durations:
        svc_norm = _strip_diacritics(svc)
        svc_words = [w for w in svc_norm.split() if len(w) >= 4]
        if not svc_words:
            continue
        require_full_coverage = len(msg_words) >= len(svc_words)
        # Score = (count of this service's words with no matching message
        # word, sum of the matched words' distances). Tuple comparison ranks
        # a service whose ENTIRE name is accounted for by the message ahead
        # of one that merely shares one word with a longer name — otherwise
        # "detartraje" would tie "detartraj" against "detartraj ultrasonic"
        # (both contain the word "detartraj") instead of guessing the exact
        # one-word service alone.
        unmatched = 0
        matched_dists = []
        for svc_word in svc_words:
            threshold = _fuzzy_service_threshold(len(svc_word))
            best_for_word = None
            for msg_word in msg_words:
                dist = _levenshtein_distance(msg_word, svc_word)
                if dist <= threshold and (best_for_word is None or dist < best_for_word):
                    best_for_word = dist
            if best_for_word is None:
                unmatched += 1
            else:
                matched_dists.append(best_for_word)
        if not matched_dists:
            continue
        if require_full_coverage and unmatched:
            continue
        scored.append(((unmatched, sum(matched_dists)), svc))
    if not scored:
        return []
    best_score = min(s for s, _ in scored)
    return [svc for s, svc in scored if s == best_score]


def _extract_time(message: str) -> Optional[str]:
    """
    Extract time from natural language.
    Handles: 'la 9', 'ora 14', '09:00', '14:30', standalone '9',
             'la 3 jum' → 15:30 (PM inference + jumătate),
             'la 5' → 17:00 (PM inference for hours 1-6).
    """
    msg = message.lower().strip()

    # Detect "jumătate"/"jum"/"jumate" suffix → add 30 minutes
    has_half = bool(re.search(r'\bjum(?:ătate|atate|ate|)\b', msg))

    def _pm_infer(hour: int) -> int:
        """For dental-clinic hours (9-19): 1-6 are unambiguously PM."""
        return hour + 12 if 1 <= hour <= 6 else hour

    # Explicit patterns first: "la ora 9", "ora 14", "la 9", "la 16.30", "la 9:30"
    m = re.search(r'(?:la\s+ora\s+|ora\s+|la\s+)(\d{1,2})(?:[.:](\d{2}))?', msg)
    if m:
        hour = _pm_infer(int(m.group(1)))
        minutes = m.group(2) or ("30" if has_half else "00")
        if 7 <= hour <= 22:
            return f"{hour:02d}:{minutes}"

    # HH:MM pattern — with PM inference (e.g. "3:45" → 15:45)
    m = re.search(r'\b(\d{1,2}):(\d{2})\b', msg)
    if m:
        hour = _pm_infer(int(m.group(1)))
        mins = m.group(2)
        if 7 <= hour <= 22 and int(mins) < 60:
            return f"{hour:02d}:{mins}"

    # HH.MM pattern (FIX D) — e.g. "16.30" or "9.30"
    m = re.search(r'\b(\d{1,2})\.(\d{2})\b', msg)
    if m:
        hour = _pm_infer(int(m.group(1)))
        mins = m.group(2)
        if 7 <= hour <= 22 and int(mins) < 60:
            return f"{hour:02d}:{mins}"

    # "3 jum", "3 jumate", "3 și jumătate" — without "la" prefix (FIX 6)
    m = re.search(r'\b(\d{1,2})\s+(?:(?:și|si)\s+)?jum(?:ătate|atate|ate|)\b', msg)
    if m:
        hour = _pm_infer(int(m.group(1)))
        if 7 <= hour <= 22:
            return f"{hour:02d}:30"

    # "3 45" → 15:45 (H space MM, no separator)
    m = re.search(r'\b(\d{1,2})\s+(\d{2})\b', msg)
    if m:
        hour = _pm_infer(int(m.group(1)))
        mins = int(m.group(2))
        if 7 <= hour <= 22 and mins < 60:
            return f"{hour:02d}:{m.group(2)}"

    # Standalone number — only for short messages (user replying with just "9")
    stripped = msg.strip(" ,./")
    m = re.fullmatch(r'(\d{1,2})', stripped)
    if m:
        hour = _pm_infer(int(m.group(1)))
        if 7 <= hour <= 22:
            return f"{hour:02d}:{'30' if has_half else '00'}"

    return None


# Words/phrases to strip from message remainder before inferring name
_NAME_NOISE_RE = re.compile(
    r'\b(?:vreau|doresc|a[șs]\s+dori|as\s+dori)\b'
    r'|\bo\b'
    r'|\b(?:programare|rezervare|booking|appointment)\b'
    # Common Romanian filler words / pronouns that are never part of a name
    r'|\b(?:nup|fa|f[aă]|mi|m[aă]|tu|eu|hai|uite|iat[aă]|bun[aă]|salut|ok|okk)\b'
    # Evasion phrases — user avoiding giving their name
    r'|\bnu\s+[șs]tiu\b'                             # "nu știu" / "nu stiu"
    r'|\b[tț]i[- ]am\s+(?:zis|spus)\b'              # "ti-am zis" / "ți-am zis" / "ti am zis"
    r'|\bdeja\s+[tț]i[- ]am\b'                      # "deja ți-am" / "deja ti-am"
    r'|\bmai\s+sus\b'                                # "mai sus"
    r'|\bam\s+(?:zis|spus)\b'                       # "am zis" / "am spus"
    r'|\bai\s+totul\b'                              # "ai totul in mesajul de sus"
    r'|\buit[aă]-te\s+sus\b'                        # "uită-te sus"
    r'|\btocmai\s+[tț]i[- ]am\b'                    # "tocmai ți-am" / "tocmai ti-am"
    r'|\b(?:lunea|mar[tț]ea|miercurea|joia|vinerea|s[aâ]mb[aă]ta|duminica)\b',  # forme articulate zile
    re.IGNORECASE | re.UNICODE
)


def _nearest_slot(extracted_time: str, slots: list) -> Optional[str]:
    """Return the slot with the smallest absolute minute difference to extracted_time.
    Returns None if slots is empty or extracted_time is unparseable.
    """
    if not slots or not extracted_time:
        return None
    try:
        eh, em = map(int, extracted_time.split(":"))
        e_mins = eh * 60 + em
    except (ValueError, AttributeError):
        return None
    best = min(slots, key=lambda s: abs(int(s.split(":")[0]) * 60 + int(s.split(":")[1]) - e_mins))
    bh, bm = map(int, best.split(":"))
    diff = abs(bh * 60 + bm - e_mins)
    return best if diff <= 180 else None  # >3h apart → treat as truly wrong


def extract_all_fields(
    message: str,
    booking_state: dict,
    service_durations: Optional[dict],
    knowledge_base: str = "",
    available_days: Optional[List[dict]] = None,
) -> dict:
    """
    Extract all booking fields from a single message in one pass.
    Order: service → email → day → time → name (name last — most ambiguous).
    Returns only newly found fields; never overwrites existing values in booking_state.
    """
    found: Dict[str, Any] = {}
    msg = message.strip()

    # 1. SERVICE — only if not already collected
    if not booking_state.get("service"):
        svc = find_service_in_message(msg, service_durations, knowledge_base)
        logger.debug(f"[extract] find_service_in_message({repr(msg[:60])!r}, keys={list((service_durations or {}).keys())}) → {svc!r}")
        if svc:
            found["service"] = svc
    else:
        logger.debug(f"[extract] service already set: {booking_state.get('service')!r} — skipping")

    # 2. EMAIL — regex; override dacă user trimite un email nou (corectare)
    em = _EMAIL_RE.search(msg)
    logger.debug(f"[extract] email regex on {repr(msg[:60])!r} → {em.group(0) if em else None!r}")
    if em:
        found["email"] = em.group(0)

    # 3. DAY — match against calendar available days
    # Extract day regardless of awaiting_field: if user types "17 april" while bot asks for name,
    # the day is captured and bot continues to ask for name separately.
    if available_days:
        matched = find_matching_day(msg, available_days, awaiting_field=booking_state.get("awaiting_field"))
        logger.debug(f"[extract] find_matching_day(msg={repr(msg[:60])!r}, days={[d['date'] for d in available_days]}) → {matched['date'] if matched else None}")
        if matched:
            new_day = matched["date"]
            old_day = booking_state.get("day")
            found["day"] = new_day
            dn = matched.get("day_name", "").upper()
            dnum = matched.get("day", "")
            mon = matched.get("month", "")
            found["day_name"] = f"{dn} {dnum} {mon}".strip()
            # Day changed → reset time and proposed_time so old-day hour isn't carried over
            if old_day and old_day != new_day:
                found["time"] = None
                found["proposed_time"] = None
                logger.info(f"[extract] day override: {old_day!r} → {new_day!r}, resetting time/proposed_time")
        elif booking_state.get("day"):
            logger.debug(f"[extract] day already set: {booking_state.get('day')!r} — no new day found")

    # 4. TIME — only when day is known (existing or just found this turn)
    if not booking_state.get("time") and (booking_state.get("day") or "day" in found):
        tv = _extract_time(msg)
        logger.debug(f"[extract] _extract_time({repr(msg[:60])!r}) → {tv!r}")
        if tv:
            # Validate against available slots for the selected day
            selected_day_iso = found.get("day") or booking_state.get("day")
            if available_days and selected_day_iso:
                day_entry = next((d for d in available_days if d["date"] == selected_day_iso), None)
                if day_entry is not None:
                    _day_slots = day_entry.get("slots", [])
                    if not _day_slots:
                        found["time"] = tv
                    elif tv in _day_slots:
                        found["time"] = tv
                    else:
                        _near = _nearest_slot(tv, _day_slots)
                        if _near:
                            found["proposed_time"] = _near  # suggest nearest available slot
                            found["_requested_time"] = tv  # T0.6d: original ask, for TIME_REQUESTED_TAKEN's {time}
                            logger.debug(f"[extract] time {tv!r} not in slots → nearest proposed_time={_near!r}")
                        else:
                            found["_rejected_time"] = tv  # >3h off — reject explicitly
                else:
                    found["time"] = tv  # day not in available_days list, accept
            else:
                found["time"] = tv  # no available_days to validate against, accept

    # 5. NAME — only extract when bot explicitly asked for name (awaiting_field == "name").
    # This context-based guard eliminates false positives from booking-intent messages,
    # day names, filler text, etc. (FIX 1)
    if not booking_state.get("name"):
        _awaiting_name = (
            booking_state.get("awaiting_field") == "name"
            or "email" in found
            or "service" in found
        )
        if not _awaiting_name:
            logger.debug(f"[extract] name: skipped — awaiting_field={booking_state.get('awaiting_field')!r} (must be 'name')")
        else:
            # T2.5 (D32): this used to be an outright skip whenever
            # email/day/time were ALSO found this turn while awaiting_field
            # == "name" — which is every "everything at once" opening
            # message (S2's whole premise), not an edge case. Kept as
            # stripping, not deleted: a bare weekday/month/relative-date
            # word ("marți", "mâine") carries no digit and isn't covered by
            # the noise-word list below, so without stripping it here it
            # would leak into the name candidate whenever the message also
            # names a day — the actual garbage-name risk the old skip
            # existed to prevent. Email/service were always safe to let
            # through composite mode (email is regex-stripped below
            # unconditionally; a leaked time always carries a digit, caught
            # by the digit check further down) — only "day" ever needed the
            # skip, and only because nothing stripped the day word itself.
            _date_words = sorted(
                set(USER_INPUT_TO_WEEKDAY) | set(ALL_MONTH_NAMES) | set(_RELATIVE_DATE_PHRASES),
                key=len, reverse=True,
            )
            _date_word_re = r'\b(?:' + '|'.join(re.escape(w) for w in _date_words) + r')\b'
            _has_date_word = bool(re.search(_date_word_re, msg, flags=re.IGNORECASE | re.UNICODE))
            # In composite mode (email/service/day/time also present this
            # turn), strip known parts before extracting name.
            _composite = (
                "email" in found or "service" in found
                or "day" in found or "time" in found or _has_date_word
            )
            if _composite:
                candidate = msg
                # Remove email
                candidate = _EMAIL_RE.sub("", candidate)
                # Remove service name — from found (current message) or already in booking_state
                _svc_to_strip = found.get("service") or booking_state.get("service") or ""
                if _svc_to_strip:
                    candidate = re.sub(re.escape(_svc_to_strip), "", candidate, flags=re.IGNORECASE)
                # Remove day/date vocabulary — weekday names, month names,
                # relative-date phrases (RO+EN) — so a day mentioned
                # alongside a name never becomes part of the name candidate.
                if _has_date_word:
                    candidate = re.sub(_date_word_re, ' ', candidate, flags=re.IGNORECASE | re.UNICODE)
                # Remove the time expression itself — same patterns
                # _extract_time() matches on ("la 10", "ora 9", "10:00",
                # "9.30"). Without this, a time mentioned alongside a name
                # leaves its bare digit(s) in the candidate, which the digit
                # check below would then (correctly, for anything else)
                # reject the whole candidate for.
                if "time" in found or "_rejected_time" in found:
                    for _time_pat in (
                        r'(?:la\s+ora\s+|ora\s+|la\s+)\d{1,2}(?:[.:]\d{2})?',
                        r'\b\d{1,2}:\d{2}\b',
                        r'\b\d{1,2}\.\d{2}\b',
                    ):
                        candidate = re.sub(_time_pat, ' ', candidate, flags=re.IGNORECASE)
                # Strip noise words and common prefixes
                candidate = re.sub(r'\b(?:bun[aă]|salut|hei|hello|ma\s+cheam[aă]|m[aă]\s+cheam[aă]|sunt|numele\s+meu\s+e(?:ste)?|si|și|vreau|un|o|de|la|cu)\b', ' ', candidate, flags=re.IGNORECASE)
                # Remove leftover punctuation and collapse spaces
                candidate = re.sub(r'[,;.!?]+', ' ', candidate)
                candidate = re.sub(r'\s{2,}', ' ', candidate).strip()
            else:
                candidate = msg.strip()
            _name_fail_reason = None
            if not (3 <= len(candidate) <= 50):        _name_fail_reason = f"length {len(candidate)} not in [3,50]"
            elif "?" in candidate:                     _name_fail_reason = "contains '?'"
            elif "," in candidate:                     _name_fail_reason = "contains ','"
            elif any(c.isdigit() for c in candidate):  _name_fail_reason = "contains digit"
            elif _EMAIL_RE.search(candidate):           _name_fail_reason = "looks like email"
            elif _is_simple_affirmation(candidate):    _name_fail_reason = "is simple affirmation"
            elif _NAME_NOISE_RE.search(candidate):     _name_fail_reason = f"noise word match: {_NAME_NOISE_RE.search(candidate).group()!r}"
            elif is_booking_intent(candidate, "ro"):   _name_fail_reason = "is booking intent (ro)"
            elif is_booking_intent(candidate, "en"):   _name_fail_reason = "is booking intent (en)"
            elif find_service_in_message(candidate, service_durations, knowledge_base): _name_fail_reason = "is known service name"
            elif len(candidate.split()) > 3:           _name_fail_reason = f"too many words ({len(candidate.split())})"
            if _name_fail_reason:
                logger.debug(f"[extract] name: rejected {repr(candidate[:40])!r} — {_name_fail_reason}")
            else:
                found["name"] = candidate
                logger.debug(f"[extract] name: accepted {repr(candidate[:40])!r}")

    return found


# Relative-phrase vocabulary the restricted (RO-only) dateparser pass is already
# expected to catch — reused here to gate the permissive second pass, which has
# no language restriction and will otherwise resolve plain words like "nu" to
# RELATIVE_BASE under some non-Romanian locale's fuzzy matching.
_RELATIVE_DATE_PHRASES = (
    "azi", "astăzi", "astazi", "today",
    "mâine", "maine", "tomorrow",
    "poimâine", "poimaine", "răspoimâine", "raspoimaine",
    "viitoare", "viitor", "cealaltă", "cealalta",
    "peste", "săptămân", "saptaman", "luna", "week", "month", "next",
)


# D-Manual-1 #6: dateparser treats "+" (and other characters that never
# appear in a real date reference here) as an ad-hoc day/month separator
# just like "." or "/" — "25+7" confidently parses to 25 July, reading
# "7" as the month. None of this codebase's legitimate date shapes (RO/EN
# words, "12 iulie", "30/03", "30.03") ever contain these characters, so
# their presence means the resolver cannot confidently interpret the
# message at all. Deliberately NOT folded into _has_date_signal() below —
# that function also gates chat.py's OUTER "is this worth treating as a
# date attempt at all" check, and "25+7" should still reach that (it looks
# enough like a date attempt to a human that the customer deserves
# DAY_NOT_UNDERSTOOD, not a silent generic re-ask); only resolve_day_outcome()
# itself, which decides whether to TRUST dateparser's answer, needs this.
_NON_DATE_PUNCTUATION_RE = re.compile(r'[+*=<>^~_|\\]')


def _has_date_signal(expression: str) -> bool:
    """True if expression contains a digit, a weekday name, a month name, or a
    known relative-date phrase — the vocabulary the restricted dateparser pass
    already recognises. Used to gate the permissive (no-language-restriction)
    pass so it isn't handed bare words with no date-like content at all."""
    exp = expression.lower()
    if any(ch.isdigit() for ch in exp):
        return True
    if any(re.search(r'\b' + re.escape(name) + r'\b', exp) for name in USER_INPUT_TO_WEEKDAY):
        return True
    if any(re.search(r'\b' + re.escape(name) + r'\b', exp) for name in ALL_MONTH_NAMES):
        return True
    if any(phrase in exp for phrase in _RELATIVE_DATE_PHRASES):
        return True
    return False


def _resolve_relative_date(expression: str, today: date, allow_past: bool = False) -> Optional[date]:
    """
    Rezolvă orice expresie de dată relativă în română la o dată absolută.
    Double-pass: încearcă cu languages=["ro"], apoi fără restricție de limbă
    (mai permisiv, prinde "in 2 saptamani", "in 3 zile" etc.).
    Returnează None dacă nu poate rezolva; returnează o dată din trecut doar
    dacă allow_past=True (T0.6d: nevoie să distingem "a trecut deja" de
    "nu am înțeles" — implicit False păstrează comportamentul existent
    pentru toate apelurile deja existente).
    Zero hardcoding de expresii sau cuvinte.
    """
    _settings = {
        "PREFER_DATES_FROM": "future",
        "RELATIVE_BASE": datetime(today.year, today.month, today.day),
        "RETURN_AS_TIMEZONE_AWARE": False,
    }
    # Pass 1: Romanian locale
    parsed = dateparser.parse(expression, languages=["ro"], settings=_settings)
    # Pass 2: no language restriction (catches "in 2 saptamani", "in 3 zile" etc.)
    # Guarded — without a date-like token present, this permissive pass has
    # resolved bare words (e.g. "nu") to today's date under fuzzy locale matching.
    if parsed is None and _has_date_signal(expression):
        parsed = dateparser.parse(expression, settings=_settings)
    if parsed is None:
        return None
    resolved = parsed.date()
    if resolved < today and not allow_past:
        return None
    return resolved


def find_matching_day(user_input: str, available_days: List[dict], awaiting_field: Optional[str] = None) -> Optional[dict]:
    """
    Match user's free-text day input to an available day dict.

    Handles:
    - Romanian day names: "luni", "marți", "miercuri", etc.
    - English day names: "monday", "tuesday", etc.
    - Specific dates: "31 martie", "pe 27 martie", "1 aprilie", "March 31"
    - Numeric dates: "30/03", "30.03"
    - Vague: "cât mai curând", "as soon as possible" → first available

    IMPORTANT: Month names are checked BEFORE day names to prevent "marti"
    from matching inside "martie".
    """
    inp = user_input.lower().strip()

    if not available_days:
        return None

    # Guard: bare number 7-22 when bot is waiting for time → it's an hour, not a day
    if awaiting_field == "time" and re.fullmatch(r'\d{1,2}', user_input.strip()):
        n = int(user_input.strip())
        if 7 <= n <= 22:
            return None

    # 1a. Relative days: azi, mâine, poimâine (FIX 4)
    _today = date.today()
    _relative_target: Optional[date] = None
    if re.search(r'\bazi\b|\bastăzi\b|\bastazi\b|\btoday\b', inp):
        _relative_target = _today
    elif re.search(r'\bmâine\b|\bmaini\b|\bm[aâ]ine\b|\btomorrow\b', inp):
        _relative_target = _today + timedelta(days=1)
    elif re.search(r'\bpoimâine\b|\bpoimaine\b|\bday after tomorrow\b', inp):
        _relative_target = _today + timedelta(days=2)
    if _relative_target is not None:
        _target_str = _relative_target.strftime("%Y-%m-%d")
        for day in available_days:
            if day["date"] == _target_str:
                return day
        return None  # relative day has no available slots

    # 1b. Vague expressions → first available day
    # Guard: if vague phrase is combined with a specific weekday name (e.g. "săptămâna viitoare joi"),
    # skip vague so that step 4 (day name matching) returns the correct weekday instead.
    vague = [
        "cât mai curând", "cat mai curand", "cât mai repede", "cat mai repede",
        "cât mai devreme", "cat mai devreme", "cel mai devreme", "cel mai curand",
        "oricând", "orican", "nu contează",
        "nu conteaza", "cel mai rapid", "as soon as possible", "asap",
        "earliest", "any day", "whenever", "doesn't matter", "first available",
        "săptămâna viitoare", "saptamana viitoare", "next week",
    ]
    if any(v in inp for v in vague):
        _has_weekday = any(
            re.search(r'(?<!\w)' + re.escape(dn) + r'(?!\w)', inp, re.UNICODE)
            for dn in USER_INPUT_TO_WEEKDAY
        )
        if not _has_weekday:
            return available_days[0]
        # Has weekday → fall through to step 4 so correct weekday is matched

    # 2. Specific date with month name — checked BEFORE day names
    #    so "marti" doesn't match inside "martie"
    for month_name, month_num in ALL_MONTH_NAMES.items():
        if month_name in inp:
            # Extract day number positioned near the month name, not just the first digit.
            # Handles: "27 martie", "pe 27 martie", "27 de martie", "martie 27"
            day_match = (
                re.search(r'pe\s+(\d{1,2})\s+(?:de\s+)?' + re.escape(month_name), inp) or
                re.search(r'(\d{1,2})\s+(?:de\s+)?' + re.escape(month_name), inp) or
                re.search(re.escape(month_name) + r'\s+(\d{1,2})', inp)
            )
            if day_match:
                day_num = int(day_match.group(1))
                for day in available_days:
                    try:
                        d = datetime.strptime(day["date"], "%Y-%m-%d")
                        if d.month == month_num and d.day == day_num:
                            return day
                    except (KeyError, ValueError):
                        pass
            # Month found but no matching available date
            return None

    # 3. Numeric date: "30/03" or "30.03"
    date_match = re.search(r'\b(\d{1,2})[./](\d{1,2})\b', inp)
    if date_match:
        day_num = int(date_match.group(1))
        month_num = int(date_match.group(2))
        for day in available_days:
            try:
                d = datetime.strptime(day["date"], "%Y-%m-%d")
                if d.month == month_num and d.day == day_num:
                    return day
            except (KeyError, ValueError):
                pass
        return None

    # 4. Day name matching (RO or EN) — word boundary aware
    #    Use (?<!\w) / (?!\w) so "marti" doesn't match inside "martie"
    for user_day_name, weekday_num in USER_INPUT_TO_WEEKDAY.items():
        if re.search(r'(?<!\w)' + re.escape(user_day_name) + r'(?!\w)', inp, re.UNICODE):
            for day in available_days:
                day_weekday = RO_NAME_TO_WEEKDAY.get(day.get("day_name", "").lower())
                if day_weekday == weekday_num:
                    return day
            # Day name recognized but no available slot for that weekday
            return None

    # 5. Bare day number — only when awaiting a day field (not time/name/email).
    # Guard prevents "la 10" (time intent) from overriding previously set day.
    # Step 6 (dateparser) still runs even when this step is skipped.
    if awaiting_field in (None, "day"):
        bare_num_match = re.search(r'(?:^|pe\s+)(\d{1,2})(?:\s|$)', inp)
        if bare_num_match:
            day_num = int(bare_num_match.group(1))
            if 1 <= day_num <= 31:
                for day in available_days:
                    try:
                        d = datetime.strptime(day["date"], "%Y-%m-%d")
                        if d.day == day_num:
                            return day
                    except (KeyError, ValueError):
                        pass

    # 6. Fallback — dateparser pentru orice expresie relativă neprinsă de pașii anteriori.
    #    Acoperă: "vinerea cealaltă", "săptămâna viitoare joi", "luna viitoare luni",
    #    "peste 2 săptămâni", "next week Thursday", și orice altă expresie naturală.
    #    Guard: fraze cu "ora/oră" (ex: "la ora 22") nu sunt date calendaristice.
    _today = date.today()
    if re.search(r'\bor[aă]\b', user_input.lower()):
        resolved = None
    else:
        resolved = _resolve_relative_date(user_input, _today)
    if resolved is not None:
        iso = resolved.strftime("%Y-%m-%d")
        for day in available_days:
            if day["date"] == iso:
                return day
        logger.debug(f"[find_matching_day] dateparser resolved {user_input!r} → {iso} but not in available_days window")
        return None  # data rezolvată nu e în fereastra de 14 zile

    return None


# ─── New Booking Flow Helpers ─────────────────────────────────────────────────

def extract_single_field(
    message: str,
    awaiting_field: str,
    booking_state: dict,
    service_durations: Optional[dict] = None,
    knowledge_base: str = "",
) -> Optional[str]:
    """
    Extract ONLY the current awaiting field from user message.
    For 'day': handled externally in chat.py (requires async calendar fetch).
    Returns extracted value string or None.
    """
    msg = message.strip()

    if awaiting_field == "service":
        return find_service_in_message(msg, service_durations, knowledge_base)

    if awaiting_field == "name":
        candidate = msg.strip()
        if not (3 <= len(candidate) <= 50):
            return None
        if "?" in candidate or "," in candidate:
            return None
        if any(c.isdigit() for c in candidate):
            return None
        if _EMAIL_RE.search(candidate):
            return None
        if _is_simple_affirmation(candidate):
            return None
        if _NAME_NOISE_RE.search(candidate):
            return None
        if is_booking_intent(candidate, "ro") or is_booking_intent(candidate, "en"):
            return None
        return candidate

    if awaiting_field == "email":
        m = _EMAIL_RE.search(msg)
        return m.group(0) if m else None

    if awaiting_field == "time":
        return _extract_time(msg)

    return None


def _day_phrase_from_entry(
    entry: Optional[dict],
    is_english: bool,
    capitalize: bool = True,
) -> str:
    """
    Build a clean day phrase ("Luni, 30 martie" / "Monday 30 March") from an
    available_days-shaped dict ({date, day_name, day, month}). Used both for
    booking_state's own selected day (via _day_phrase_from_state) and, since
    T0.6d, for day-outcome messages that reference a day NOT in booking_state
    (the next available day, the last day of the window, a requested-but-
    unavailable day) — any day dict in this shape renders identically.
    """
    if not entry:
        return ""
    day_name = (entry.get("day_name") or "").lower()
    day_num = entry.get("day", "")
    month = entry.get("month", "") or ""
    if is_english:
        eng_day = _RO_TO_EN_WEEKDAY.get(day_name, day_name.capitalize())
        eng_month = _RO_TO_EN_MONTH.get(month.lower(), month)
        return f"{eng_day} {day_num} {eng_month}".strip()
    ro_day = day_name.capitalize() if capitalize else day_name
    return f"{ro_day}, {day_num} {month}".strip()


def _day_phrase_from_state(
    booking_state: dict,
    available_days: Optional[List[dict]],
    is_english: bool,
    capitalize: bool = True,
) -> str:
    """
    Build a clean day phrase ("Luni, 30 martie" / "Monday 30 March") for
    customer-facing text. booking_state["day_name"] is stored fully
    upper-cased by chat.py (e.g. "LUNI 30 MARTIE") for internal matching —
    never render that directly. Prefer a fresh lookup in available_days for
    clean casing and separate day/month fields; fall back to a best-effort
    capitalization of booking_state's own value if no match is found.
    """
    day = booking_state.get("day")
    entry = next((d for d in (available_days or []) if d.get("date") == day), None)
    if entry:
        return _day_phrase_from_entry(entry, is_english, capitalize)
    raw = (booking_state.get("day_name") or "").strip()
    if not raw:
        return raw
    return raw.capitalize() if capitalize else raw.lower()


# ─── T0.6d: day-request outcome resolution ────────────────────────────────────
# find_matching_day() itself is left untouched below — 24 pre-existing tests
# (test_bug_fixes.py, test_collected_hint.py) pin its bare dict-or-None
# contract, and BACKEND.md §4/D6 forbid breaking them without a defect
# argument, which doesn't apply here (the contract isn't wrong, it's just not
# enough for this task). resolve_day_outcome() wraps it and adds the reason
# code the wording table needs, reusing the same dateparser-backed resolver
# find_matching_day already trusts for its own step-6 fallback.

DAY_OUTCOME_MATCHED = "matched"
DAY_OUTCOME_NOT_UNDERSTOOD = "not_understood"
DAY_OUTCOME_PAST = "past"
DAY_OUTCOME_CLOSED_WEEKDAY = "closed_weekday"
DAY_OUTCOME_FULL = "full"
DAY_OUTCOME_BEYOND_WINDOW = "beyond_window"
# D-Manual-1 #5: a bare day number ("12") with no month, resolved into the
# past — ambiguous (which month did they mean?), not a deliberate past date.
DAY_OUTCOME_BARE_DAY_NEEDS_MONTH = "bare_day_needs_month"
# D-Manual-1 #7: a bare month name ("august") — an incomplete date, not a
# request beyond the booking window.
DAY_OUTCOME_MONTH_NEEDS_DAY = "month_needs_day"

_ANOTHER_DAY_SIGNAL_WORDS = ("cealalt", "altă", "alta", "another", "different")

_RO_MONTH_NAMES = [
    "", "ianuarie", "februarie", "martie", "aprilie", "mai", "iunie",
    "iulie", "august", "septembrie", "octombrie", "noiembrie", "decembrie",
]
_RO_DAY_NAMES_BY_WEEKDAY = ["luni", "marți", "miercuri", "joi", "vineri", "sâmbătă", "duminică"]


def _synthetic_day_entry(d: date) -> dict:
    """Build an available_days-shaped dict for a date that ISN'T necessarily
    in available_days (full/closed/past/beyond-window days never appear
    there) so _day_phrase_from_entry() can still render it."""
    return {
        "date": d.strftime("%Y-%m-%d"),
        "day_name": _RO_DAY_NAMES_BY_WEEKDAY[d.weekday()],
        "day": d.day,
        "month": _RO_MONTH_NAMES[d.month],
    }


def _contains_weekday_word(text: str) -> bool:
    inp = text.lower()
    return any(
        re.search(r'(?<!\w)' + re.escape(name) + r'(?!\w)', inp, re.UNICODE)
        for name in USER_INPUT_TO_WEEKDAY
    )


def _extract_explicit_calendar_date(user_input: str, today: date) -> Optional[date]:
    """Literal month+day or numeric dd/mm reference, constructed directly
    with NO future-rollover — mirrors find_matching_day()'s own step 2/3
    extraction (kept independent rather than shared, since find_matching_day's
    contract is pinned by 24 pre-existing tests, see the module note above).

    Needed because _resolve_relative_date()'s PREFER_DATES_FROM="future"
    setting means dateparser itself can never report a past date for a
    month+day phrase — asked for "10 august" on the 18th, it silently rolls
    to next year rather than saying the date has passed. An explicit
    calendar reference in this domain (a short booking window) is meant
    literally: "10 august" after the 18th means the 10th already happened,
    not "in a year". A bare weekday/relative phrase has no such literal
    reading — those still resolve via the future-biased path below.
    """
    inp = user_input.lower().strip()
    for month_name, month_num in ALL_MONTH_NAMES.items():
        if month_name in inp:
            day_match = (
                re.search(r'pe\s+(\d{1,2})\s+(?:de\s+)?' + re.escape(month_name), inp) or
                re.search(r'(\d{1,2})\s+(?:de\s+)?' + re.escape(month_name), inp) or
                re.search(re.escape(month_name) + r'\s+(\d{1,2})', inp)
            )
            if day_match:
                try:
                    return date(today.year, month_num, int(day_match.group(1)))
                except ValueError:
                    return None
            return None
    date_match = re.search(r'\b(\d{1,2})[./](\d{1,2})\b', inp)
    if date_match:
        try:
            return date(today.year, int(date_match.group(2)), int(date_match.group(1)))
        except ValueError:
            return None
    return None


_BARE_DAY_NUMBER_RE = re.compile(r'(?:pe\s+)?(\d{1,2})')


def _is_bare_day_number(user_input: str) -> bool:
    """True only for a day number with nothing else in the message — no
    month, no weekday, no relative phrase. Distinguishes an ambiguous "12"
    (which month?) from an explicit "12 iulie" naming a past month on
    purpose (that one keeps DAY_IN_THE_PAST — the customer WAS explicit)."""
    return bool(_BARE_DAY_NUMBER_RE.fullmatch(user_input.strip().lower()))


def _bare_month_name(user_input: str) -> Optional[str]:
    """The matched key from ALL_MONTH_NAMES if the ENTIRE message is just a
    month name, else None — "august" qualifies, "12 august" and "prin
    august" do not (those aren't ambiguous about the day, or aren't a date
    reference this literal at all)."""
    inp = user_input.strip().lower()
    return inp if inp in ALL_MONTH_NAMES else None


def resolve_day_outcome(
    user_input: str,
    available_days: List[dict],
    schedule: Optional[dict],
    booking_state_day: Optional[str] = None,
    awaiting_field: Optional[str] = None,
    today: Optional[date] = None,
) -> Tuple[Optional[dict], str, Optional[date]]:
    """
    Resolve a day request to (matched_day_or_None, outcome, candidate_date).

    outcome is one of the DAY_OUTCOME_* constants above. matched_day is only
    non-None when outcome == DAY_OUTCOME_MATCHED. candidate_date is the
    absolute date resolved outside the window (full/closed/past cases need it
    to render {day}); None when it doesn't apply (not_understood, matched,
    beyond_window — the wording table's {last_day} comes from available_days
    itself, not from the request).

    Decision order (approved): not_understood → past → closed_weekday →
    full (working day, inside the scanned range, but absent from
    available_days because get_next_available_days() never returns full
    days) → beyond_window (past available_days[-1], or a weekday match that
    only resolves back to the already-selected day when the customer signals
    they want a different one — "cealaltă sâmbătă" when the window has only
    one Saturday left IS the answer "no later Saturday exists", not a no-op).
    """
    today = today or date.today()
    matched = find_matching_day(user_input, available_days, awaiting_field)

    if matched is not None:
        _has_another_signal = any(w in user_input.lower() for w in _ANOTHER_DAY_SIGNAL_WORDS)
        if (
            _has_another_signal
            and booking_state_day
            and matched["date"] == booking_state_day
            and _contains_weekday_word(user_input)
        ):
            return None, DAY_OUTCOME_BEYOND_WINDOW, None
        return matched, DAY_OUTCOME_MATCHED, None

    # D-Manual-1 #6: a message containing a character that never appears in
    # a real date reference here ("25+7") cannot be confidently interpreted,
    # no matter what dateparser (which treats "+" as an ad-hoc separator,
    # same as "." or "/") reports below — not_understood, not a silently
    # wrong date. Checked before the bare-month/dateparser paths below, but
    # after find_matching_day() above so an already-correct exact/prefix/
    # weekday match is never second-guessed by this.
    if _NON_DATE_PUNCTUATION_RE.search(user_input):
        return None, DAY_OUTCOME_NOT_UNDERSTOOD, None

    # D-Manual-1 #7: a bare month name is an incomplete date, not a request
    # beyond the window — ask which day, before the dateparser fallback
    # below rolls it (via PREFER_DATES_FROM="future") to next year and
    # reports it as beyond_window.
    _bare_month = _bare_month_name(user_input)
    if _bare_month is not None:
        month_date = date(today.year, ALL_MONTH_NAMES[_bare_month], 1)
        return None, DAY_OUTCOME_MONTH_NEEDS_DAY, month_date

    if not _has_date_signal(user_input):
        return None, DAY_OUTCOME_NOT_UNDERSTOOD, None

    explicit = _extract_explicit_calendar_date(user_input, today)
    candidate = explicit if explicit is not None else _resolve_relative_date(user_input, today, allow_past=True)
    if candidate is None:
        return None, DAY_OUTCOME_NOT_UNDERSTOOD, None
    if candidate < today:
        # D-Manual-1 #5: a bare day number with no month is ambiguous about
        # WHICH month once it resolves into the past — ask, don't reject.
        # An explicit month+day ("12 iulie") is a deliberate past reference
        # and keeps the existing DAY_IN_THE_PAST wording.
        if _is_bare_day_number(user_input):
            return None, DAY_OUTCOME_BARE_DAY_NEEDS_MONTH, candidate
        return None, DAY_OUTCOME_PAST, candidate

    weekday_key = _WEEKDAY_ORDER[candidate.weekday()]
    if schedule and _schedule_day_hours(schedule.get(weekday_key)) is None:
        return None, DAY_OUTCOME_CLOSED_WEEKDAY, candidate

    last_available = available_days[-1]["date"] if available_days else None
    if last_available and candidate.strftime("%Y-%m-%d") <= last_available:
        return None, DAY_OUTCOME_FULL, candidate
    return None, DAY_OUTCOME_BEYOND_WINDOW, candidate


def build_day_outcome_message(
    outcome: str,
    language: str,
    available_days: Optional[List[dict]] = None,
    requested_date: Optional[date] = None,
    phone: str = "",
) -> str:
    """Render one of the five T0.6d day-outcome messages from app/messages.py.
    language must be exactly "ro" or "en" (callers already normalize this)."""
    is_en = language == "en"
    available_days = available_days or []

    if outcome == DAY_OUTCOME_NOT_UNDERSTOOD:
        return get_message("DAY_NOT_UNDERSTOOD", language)

    if outcome == DAY_OUTCOME_BEYOND_WINDOW:
        last_entry = available_days[-1] if available_days else None
        last_day = _day_phrase_from_entry(last_entry, is_en, capitalize=False)
        return get_message("DAY_BEYOND_WINDOW", language).format(last_day=last_day, phone=phone)

    if outcome == DAY_OUTCOME_PAST:
        first_entry = available_days[0] if available_days else None
        next_day = _day_phrase_from_entry(first_entry, is_en, capitalize=False)
        return get_message("DAY_IN_THE_PAST", language).format(next_day=next_day)

    if outcome == DAY_OUTCOME_BARE_DAY_NEEDS_MONTH:
        return get_message("ASK_WHICH_MONTH", language)

    if outcome == DAY_OUTCOME_MONTH_NEEDS_DAY:
        month_num = requested_date.month if requested_date else 1
        ro_month = _RO_MONTH_NAMES[month_num]
        month_name = _RO_TO_EN_MONTH.get(ro_month, ro_month) if is_en else ro_month
        return get_message("ASK_DAY_IN_MONTH", language).format(month=month_name)

    if outcome == DAY_OUTCOME_CLOSED_WEEKDAY:
        # D-Manual-1 #6: {day} opens this sentence ("{day} nu lucrăm...") —
        # must be capitalized, unlike {next_day} below which is mid-sentence.
        day_phrase = _day_phrase_from_entry(_synthetic_day_entry(requested_date), is_en, capitalize=True) if requested_date else ""
        first_entry = available_days[0] if available_days else None
        next_day = _day_phrase_from_entry(first_entry, is_en, capitalize=False)
        return get_message("DAY_OUTSIDE_WORKING_HOURS", language).format(day=day_phrase, next_day=next_day)

    if outcome == DAY_OUTCOME_FULL:
        # Same reasoning as DAY_OUTCOME_CLOSED_WEEKDAY above — {day} opens
        # DAY_REQUESTED_FULL's sentence too.
        day_phrase = _day_phrase_from_entry(_synthetic_day_entry(requested_date), is_en, capitalize=True) if requested_date else ""
        req_iso = requested_date.strftime("%Y-%m-%d") if requested_date else ""
        next_entry = next((d for d in available_days if d["date"] > req_iso), None)
        next_day = _day_phrase_from_entry(next_entry, is_en, capitalize=False)
        first_slot = (next_entry.get("slots") or [""])[0] if next_entry else ""
        return get_message("DAY_REQUESTED_FULL", language).format(
            day=day_phrase, next_day=next_day, first_slot=first_slot
        )

    raise ValueError(f"Unknown day outcome: {outcome!r}")


def build_final_confirmation_message(
    booking_state: dict,
    available_days: Optional[List[dict]],
    language: str,
    prefix: str = "",
) -> str:
    """Render the approved FINAL_CONFIRMATION wording plus its email line
    (T0.6d Part B site 4 and its SC3 duplicate, and the SC-CONFIRM
    email-correction re-ask which shows the same confirmation). language
    must be exactly "ro" or "en"."""
    is_en = language == "en"
    day_phrase = _day_phrase_from_state(booking_state, available_days, is_en, capitalize=False)
    confirmation = get_message("FINAL_CONFIRMATION", language).format(
        service=booking_state.get("service", ""),
        day=day_phrase,
        time=booking_state.get("time", ""),
        name=capitalize_name(booking_state.get("name", "")),
    )
    email_line = get_message("FINAL_CONFIRMATION_EMAIL_LINE", language).format(
        email=booking_state.get("email", "")
    )
    return f"{prefix}{confirmation} {email_line}"


def generate_booking_message(
    booking_state: dict,
    language: str = "ro",
    available_days: Optional[List[dict]] = None,
    service_list: Optional[List[str]] = None,
    schedule: Optional[dict] = None,
) -> str:
    """
    Generate the next Python-controlled booking question or confirmation.
    Python always generates booking messages — GPT is never called for this.
    Wording approved by the business owner (T0.6b) — do not paraphrase.
    Reuses T0.6's _build_schedule_summary()/_format_times() so the
    anti-invention guarantees (never state a slot outside day_slots, never
    name a day the client doesn't work) hold here too.

    Args:
        booking_state: current FSM state dict
        language: "ro" or "en"
        available_days: list of {date, day_name, day, month, slots} dicts from calendar
        service_list: canonical service names from client.service_durations.keys()
    """
    phase = booking_state.get("phase", "idle")
    en = language == "en"

    if phase == "scheduling":
        svc = booking_state.get("service", "")
        time_val = booking_state.get("time", "")
        name = booking_state.get("name", "")
        day_phrase = _day_phrase_from_state(booking_state, available_days, en, capitalize=False)
        if en:
            return f"I will book {svc} on {day_phrase} at {time_val}, under {name}. Shall I confirm?"
        return f"Vă rezerv {svc} {day_phrase} la {time_val}, pe numele {name}. Confirmați?"

    if phase != "collecting":
        return ""

    _lang = "en" if en else "ro"

    if not booking_state.get("service"):
        svc_str = ", ".join(service_list) if service_list else ""
        if svc_str:
            return get_message("ASK_SERVICE", _lang).format(services=svc_str)
        return get_message("ASK_SERVICE_NO_LIST", _lang)

    if not booking_state.get("name"):
        svc = booking_state.get("service", "")
        return get_message("ASK_NAME", _lang).format(service=svc)

    if not booking_state.get("email"):
        return get_message("ASK_EMAIL", _lang)

    if not booking_state.get("day"):
        summary = _build_schedule_summary(schedule, en)
        if summary:
            return get_message("ASK_DAY_WITH_SCHEDULE", _lang).format(schedule_summary=summary)
        return get_message("ASK_DAY_NO_SCHEDULE", _lang)

    # Day set, time missing — prefer day_slots from booking_state (set by chat.py line ~412),
    # fall back to available_days lookup if not populated yet.
    slots: list = booking_state.get("day_slots") or []
    if not slots and available_days and booking_state.get("day"):
        _match = next((d for d in available_days if d["date"] == booking_state["day"]), None)
        if _match:
            slots = _match.get("slots", [])
    day_phrase = _day_phrase_from_state(booking_state, available_days, en, capitalize=True)
    times_str = _format_times(slots, en)
    if times_str:
        return get_message("ASK_TIME_WITH_SLOTS", _lang).format(day=day_phrase, times=times_str)
    return get_message("ASK_TIME_NO_SLOTS", _lang).format(day=day_phrase)


def get_field_suffix(
    booking_state: dict,
    language: str = "ro",
    available_days: Optional[List[dict]] = None,
    service_list: Optional[List[str]] = None,
) -> str:
    """Return the suffix to append after a GPT response when in collecting phase."""
    return generate_booking_message(booking_state, language, available_days, service_list)


_AFFIRMATION_FIRST_WORDS = frozenset([
    "da", "dap", "ok", "okay", "bine", "sigur", "desigur", "bineînțeles", "bineinteles",
    "confirm", "corect", "exact", "merge",
    "yes", "sure", "correct", "alright", "yep", "yup", "yeah", "perfect", "go",
    "super", "bun", "gata", "hai", "merg", "în regulă", "in regula", "înțeles", "inteles",
])


def _normalize_input(text: str) -> str:
    return unicodedata.normalize('NFKC', text.strip().lower())


def _is_simple_affirmation(message: str) -> bool:
    """
    Returns True if the message starts with an affirmation word and is ≤4 words.
    Handles: "da", "ok!", "da bine", "da merge", "ok sigur", "yes sure" etc.
    (FIX 5)
    """
    words = _normalize_input(message).split()
    if not words or len(words) > 4:
        return False
    return words[0].rstrip("!.,?") in _AFFIRMATION_FIRST_WORDS


_NEGATION_WORDS = {"nu", "nope", "ba", "nicidecum", "negativ", "refuz"}


def _is_negation(text: str) -> bool:
    words = _normalize_input(text).split()
    if not words:
        return False
    first = re.split(r'[.,!?]', words[0])[0]
    return first in _NEGATION_WORDS


def _is_abort(message: str) -> bool:
    """Check if user wants to cancel or restart booking."""
    msg_lower = message.lower()
    abort_phrases = [
        "schimb", "alt serviciu", "altul", "anulează", "anulez", "anulati", "anulați",
        "cancel", "restart", "de la capăt", "de la inceput", "de la început",
        "nu mai vreau programare", "nu mai vreau", "renunt", "renunț",
        "vreau altceva", "alt tratament", "schimb serviciul",
        "anulare", "lasă baltă", "las baltă",
        "actually", "change service", "different service", "never mind",
    ]
    return any(p in msg_lower for p in abort_phrases)


# D-Manual-1 #8: announced intent to correct the email at confirmation
# ("am alt email") with no address yet — distinct from _is_abort() above,
# which cancels the WHOLE booking. Deliberately excludes "schimb"/"altul"/
# "alt serviciu" (already claimed by _is_abort's own phrase list, checked
# earlier in chat.py) so the two never compete for the same message.
_EMAIL_CHANGE_INTENT_WORDS = (
    "alt", "altă", "alta", "corectez", "corectare", "greșit", "gresit", "diferit",
)


def _is_email_change_intent(message: str) -> bool:
    """True if the message announces wanting to change the email address but
    doesn't (by itself) contain one — the announcement turn of the two-
    message pattern. Caller is responsible for checking no email is present
    in the same message first (that's the one-message case, handled
    separately and already correct)."""
    msg = message.lower()
    if "email" not in msg and "mail" not in msg:
        return False
    return any(re.search(r'\b' + re.escape(w) + r'\b', msg) for w in _EMAIL_CHANGE_INTENT_WORDS)


def _is_offtopic_collecting(message: str, booking_state: dict) -> bool:
    """
    Returns True if message is clearly off-topic relative to the booking flow.
    No hardcoded word lists — checks only structural signals:
      - affirmation / negation / abort  → booking-related, not off-topic
      - email pattern                   → booking-related, not off-topic
      - any digit (potential time/date) → booking-related, not off-topic
    Anything else is treated as probably off-topic.

    NOTE (T0.10): the caller in chat.py's turn classifier only reaches this
    function for turns with no question signal (see is_question_signal) —
    it guards with `or extracted` so that messages where extract_all_fields
    found something (service name, day, etc.) are never treated as off-topic
    even if they contain no digits or email.
    """
    msg = message.strip()
    if _is_simple_affirmation(msg) or _is_negation(msg) or _is_abort(msg):
        return False
    if _EMAIL_RE.search(msg):
        return False
    if re.search(r'\d', msg):
        return False
    # When waiting for name: SC4 must handle it (not GPT) so name extraction can run
    if booking_state.get("awaiting_field") == "name":
        return False
    # Day-related words → not off-topic (might be a day with no slots; Python must respond)
    _day_pattern = re.compile(
        r'\bmâine\b|\bmaini\b|\bpoimâine\b|\bpoimaine\b|\br[aă]spoimâine\b|\braspoimaine\b'
        r'|\bluni\b|\bmarți\b|\bmarti\b|\bmiercuri\b|\bjoi\b|\bvineri\b|\bsâmbătă\b|\bsambata\b|\bduminică\b|\bduminica\b'
        r'|\blunea\b|\bmar[tț]ea\b|\bmiercurea\b|\bjoia\b|\bvinerea\b|\bs[aâ]mb[aă]ta\b|\bduminica\b'
        r'|\bpeste\s+\d+\s+zile\b|\bîn\s+\d+\s+zile\b|\bin\s+\d+\s+zile\b',
        re.IGNORECASE | re.UNICODE,
    )
    if _day_pattern.search(msg):
        return False
    return True


# D-Manual-1 #9: keyword sets a GPT reply is checked against before Python
# appends its own deterministic re-ask of the same field — reused from the
# BUG 3 FIX / S14 SUFFIX mechanism (app/routers/chat.py), which already
# proved this exact keyword-substring approach for "did GPT address the
# field" during collecting-phase off-topic turns. Generalized into one
# table so the QUESTION(other) escalation (chat.py, T0.10's classifier)
# can reuse it instead of defining its own near-duplicate dict.
_FIELD_ASK_KEYWORDS: Dict[str, tuple] = {
    "service": ("serviciu", "service", "servicii", "what service", "ce serviciu"),
    "name": ("cheamă", "cheama", "name", "numiți", "numiti", "cum te", "cum vă"),
    "email": ("email", "mail"),
    "day": ("zi ", "day", "când", "cand", "when", "ce zi"),
    "time": ("oră", "ora", "time", "hour", "la ce"),
}


def gpt_reply_already_asks_field(reply: str, field: Optional[str]) -> bool:
    """True if `reply`'s text already contains the keyword(s) associated
    with `field` — used to decide whether Python's own next-field prompt
    would duplicate a question GPT already asked in the same reply (the
    manual-testing transcript's "Cum vă numiți?" appearing twice in one
    message). Keyword substring matching, deliberately the same style
    already used by the SUFFIX mechanism this generalizes rather than a
    heavier NLP check: GPT's own booking questions are drawn from a small,
    predictable vocabulary (the wording table), so the same keyword
    approach that already gates the SUFFIX append is sufficient here, and
    keeps this in the same auditable, deterministic style as the rest of
    T0.10's classification steps instead of introducing a new technique
    for one call site. A field with no entry in the table (unknown or
    "confirmation") is never treated as already-asked, since a generic
    "confirm"/"correct" match there is far more likely to be a false
    positive than a real field name is."""
    if not field:
        return False
    kws = _FIELD_ASK_KEYWORDS.get(field, ())
    if not kws:
        return False
    reply_lower = reply.lower()
    return any(kw in reply_lower for kw in kws)


# ─── T0.10: turn classification ─────────────────────────────────────────────

_QUESTION_WORDS_RO = frozenset(["cat", "ce", "care", "cum", "cand", "unde"])
_QUESTION_WORDS_EN = frozenset(["what", "when", "where", "how", "which", "why"])
_QUESTION_PHRASES_RO = ["de ce"]
_QUESTION_PHRASES_EN = ["do you", "does it", "can i", "is there", "are there"]

# Price/detail phrasing — kept in both accented and unaccented form, matching
# the equivalent guard chat.py already uses for the idle-phase intent check.
_INFO_QUESTION_KEYWORDS = [
    "cât costă", "cat costa", "preț", "pret", "durează", "dureaza",
    "detalii", "informații", "informatii", "info", "ce include",
    "how much", "price", "cost", "details", "duration", "what is",
]


def is_question_signal(message: str, language: str = "ro") -> bool:
    """
    Structural "is this turn a question" detector — no GPT involved.
    True on a literal '?', a RO/EN interrogative pronoun/phrase as a whole
    word, or a price/detail phrase. Language-independent '?' check first;
    the word lists are language-specific because "cat"/"ce"/"care" etc. are
    not meaningful signals in English text and vice versa.
    """
    if "?" in message:
        return True
    msg_norm = _strip_diacritics(message)
    words = set(msg_norm.split())
    word_list = _QUESTION_WORDS_EN if language == "en" else _QUESTION_WORDS_RO
    phrase_list = _QUESTION_PHRASES_EN if language == "en" else _QUESTION_PHRASES_RO
    if words & word_list:
        return True
    if any(p in msg_norm for p in phrase_list):
        return True
    if any(_strip_diacritics(kw) in msg_norm for kw in _INFO_QUESTION_KEYWORDS):
        return True
    return False


# T3d.5 (D38): Romanian attaches the definite article as a noun suffix
# ("servicii" -> "serviciile", "program" -> "programul"), so a plain
# \bword\b regex misses the articled form outright — the word boundary
# right after the bare form never occurs inside the longer, suffixed one.
# Each noun below gets its own small, explicit suffix alternation
# (definite article "-ul"/"-le", plural "-e"/"-ele") rather than a
# trailing `\w*` wildcard: "program" in particular shares its root with
# the *booking* verb family ("programare", "programez", "programați" -
# BOOKING_KEYWORDS_RO), and a wildcard suffix would misclassify a genuine
# booking-intent message as a schedule question. Verbs ("oferiti"/"oferi"
# /"deschideti"/"inchideti"/"lucrati") and adjectives ("deschis") are left
# as bare forms - Romanian conjugation/agreement is a different
# phenomenon from noun+article and out of this audit's scope (D38).
_SERVICES_QUESTION_RE = re.compile(
    r'\bservicii(?:le)?\b|\bservices\b|\boferiti\b|\boferi\b|\btratamente(?:le)?\b|\boffer\b',
    re.IGNORECASE,
)
_SCHEDULE_QUESTION_RE = re.compile(
    r'\bprogram(?:ul|e|ele)?\b|\borar(?:ul|e|ele)?\b|\bdeschis\b|\bdeschideti\b|\binchideti\b|\blucrati\b'
    r'|\bhours\b|\bopen\b|\bclosed\b|\bschedule\b',
    re.IGNORECASE,
)


def classify_question_topic(message: str) -> str:
    """
    For a turn that already passed is_question_signal: does it have a direct,
    deterministic field behind it (Python answers, zero GPT) or not (escalate)?
    "services"/"schedule" are direct field lookups (client.service_durations,
    client.schedule). Everything else — price first among them — has no such
    field and returns "other", meaning GPT-escalation territory.
    """
    msg_norm = _strip_diacritics(message)
    if _SERVICES_QUESTION_RE.search(msg_norm):
        return "services"
    if _SCHEDULE_QUESTION_RE.search(msg_norm):
        return "schedule"
    return "other"


# Small, explicit, unambiguous obscenity blocklist — whole-word match only
# (never substring), so it can't reject a legitimate name that happens to
# contain a blocked fragment. Deliberately short per D-approved scope: the
# bar is "clearly not a name", not "not on a list".
_NAME_OBSCENITY_BLOCKLIST = frozenset([
    # RO
    "pula", "pizda", "muie", "cacat", "fut", "fute", "coaie", "labagiu", "prost",
    # EN
    "fuck", "shit", "bitch", "asshole", "cunt", "bastard",
])


def contains_obscenity(candidate: str) -> bool:
    """Whole-word (diacritics/case-insensitive) match against the blocklist above."""
    words = _strip_diacritics(candidate).split()
    return any(w.strip(".,!?") in _NAME_OBSCENITY_BLOCKLIST for w in words)


def is_structurally_invalid_name(candidate: str) -> bool:
    """
    Structural floor beneath the obscenity blocklist above: "clearly not a
    name" — under two characters, or containing no vowel at all ("plm").
    Deliberately narrow: does NOT require two words or capitalization, so a
    legitimate uncommon name is never rejected on this basis alone.
    """
    stripped = candidate.strip()
    if len(stripped) < 2:
        return True
    norm = _strip_diacritics(stripped)
    return not any(ch in "aeiou" for ch in norm)


# ─── T0.6e: disambiguation-reply resolution ─────────────────────────────────
# A reply to the bot's own AMBIGUOUS_SERVICE question ("simpla" answering
# "plomba simpla sau plomba medie?") is the most confident possible plain
# answer — the bot itself supplied the option set one turn earlier. Matched
# against each candidate's own distinguishing part, not the full string, so
# the customer never has to repeat the words the candidates share.

def _distinguishing_words(candidates: List[str]) -> Dict[str, set]:
    """
    For each candidate, the set of its own (diacritics-stripped) words that
    are NOT shared by every other candidate — "plomba simpla" vs "plomba
    medie" distinguishes on {"simpla"} / {"medie"}, not on the shared
    "plomba". A candidate sharing no word with any other keeps its full
    word set.
    """
    word_sets = [set(_strip_diacritics(c).split()) for c in candidates]
    common = set.intersection(*word_sets) if word_sets else set()
    return {candidates[i]: word_sets[i] - common for i in range(len(candidates))}


def match_disambiguation_reply(candidates: List[str], reply: str) -> List[str]:
    """
    Match a reply against the candidate list an earlier AMBIGUOUS_SERVICE
    turn offered, using each candidate's distinguishing part (see
    _distinguishing_words above). Returns the subset of candidates whose
    distinguishing words appear in the reply: empty if none match (caller
    falls through to normal classification and clears the pending state so
    the customer isn't trapped), one element if the reply is unambiguous
    (caller commits it), more than one if the reply narrows but doesn't
    resolve the set (caller re-asks with just those).

    T3c.5 (D36): a single-candidate list — find_fuzzy_service_guess()'s own
    single-guess case — has nothing to distinguish (the word-set-minus-
    common computation in _distinguishing_words is always empty for exactly
    one candidate), and the bot's own question at that point is a yes/no
    confirmation ("Ați vrut X?"), not a "which one". Resolved by affirmation
    instead: an affirmative reply confirms the guess, anything else clears
    it (same "never trap the customer" fallthrough as the empty-match case
    below), never by trying to match distinguishing words against a set
    that doesn't exist.
    """
    if len(candidates) == 1:
        return candidates if _is_simple_affirmation(reply) else []
    reply_words = set(_strip_diacritics(reply).split())
    distinguishing = _distinguishing_words(candidates)
    return [c for c in candidates if distinguishing[c] & reply_words]


# ─── T0.6e: medical-advice guardrail ────────────────────────────────────────
# A booking assistant for a medical clinic must never evaluate symptoms or
# advise on treatment — see BACKEND-DECISIONS.md D23. Checked in Python,
# before any GPT call, so GPT is never even asked (a model instructed not to
# give medical advice still sometimes does).

_MEDICAL_SYMPTOM_WORDS = frozenset([
    # RO — symptom words and common colloquial forms (diacritics-stripped)
    "durere", "dureri", "doare", "dor", "sange", "sangereaza", "sangerare",
    "umflatura", "umflaturi", "umflat", "umflata", "umflare",
    "febra", "infectie", "infectat", "infectata", "inflamatie", "inflamat",
    "inflamata", "puroi", "abces", "ameteala", "ametesc", "greata", "voma",
    "vomita", "vomit",
    # EN — symptom words and common colloquial forms
    "pain", "hurts", "hurt", "hurting", "ache", "aches", "aching",
    "bleeding", "bleed", "blood", "swelling", "swollen", "swell",
    "fever", "infection", "infected", "inflammation", "inflamed",
    "pus", "abscess", "dizzy", "dizziness", "nausea", "nauseous", "vomiting",
])

# Advice-seeking phrasings about a bodily complaint that don't necessarily
# contain one of the single words above.
_MEDICAL_ADVICE_PHRASES = [
    "e grav", "e periculos", "ma ingrijoreaza",
    "trebuie sa merg la urgente", "sa merg la spital",
    "is this serious", "is this dangerous", "is this normal",
    "should i be worried", "should i see a doctor",
]


def is_medical_advice_request(message: str) -> bool:
    """
    Python-only, zero-GPT detector for a symptom or medical-advice request.
    Checks RO+EN vocabulary together, regardless of the client's configured
    language, since a message's own language isn't guaranteed to match it.

    Deliberately biased toward false positives: a missed deflection means the
    bot practising medicine without a license, not just an awkward reply.

    Does NOT fire on a plain service/price question that names a treatment
    ("cât costă un tratament de canal") — "tratament"/"canal"/"cost" are not
    symptom words, so the keyword list simply never matches; the two
    categories don't share vocabulary, so no separate carve-out is needed.
    """
    norm = _strip_diacritics(message)
    words = set(re.findall(r"[a-z]+", norm))
    if words & _MEDICAL_SYMPTOM_WORDS:
        return True
    return any(phrase in norm for phrase in _MEDICAL_ADVICE_PHRASES)


# ─── D42: professional-advice deflection (S22) ──────────────────────────────
# D23's guardrail above is symptom-vocabulary-based and was built for medical
# clinics; it does not (and should not) generalize to "mi s-a stricat
# ambreiajul, e grav?" from an auto-service client, or "ce clauză să pun în
# contract?" from a notary. See BACKEND-DECISIONS.md D42: the client's
# `vertical` decides whether D23 applies (health verticals only, fail-safe
# default when the field is missing); every vertical, including health,
# additionally gets this general deflection for a request that is shaped
# like "give me a professional recommendation" regardless of subject matter.

# Non-health verticals are an explicit allowlist, not a guess: anything not
# named here — including a missing/None vertical — is treated as
# health-sensitive, so D23 keeps firing for it. This is the fail-safe
# direction D23 itself already argues for a missed deflection over a false
# one (BACKEND-DECISIONS.md D23's "Consequence" section).
_NON_HEALTH_VERTICALS = frozenset([
    "auto", "automotive", "notary", "legal",
    "real_estate", "beauty", "aesthetics", "saas",
])


def is_health_vertical(vertical: Optional[str]) -> bool:
    """
    True unless `vertical` is one of the explicitly known non-health values.
    A missing/None vertical, or an unrecognized one, fails safe toward
    health-sensitive — see D42.
    """
    if not vertical:
        return True
    return vertical.strip().lower() not in _NON_HEALTH_VERTICALS


# Structural "asking for a professional recommendation" patterns — the noun
# varies (a molar, a clutch, a contract clause), the shape doesn't, so this
# is keyed by language rather than by subject-matter vocabulary. Keyed the
# same way app/messages.py keys its own wording table, so a future language
# (Dobre expects German clients eventually) is filling in one more dict
# entry, not untangling logic (D42).
_ADVICE_REQUEST_PHRASES: Dict[str, list] = {
    "ro": [
        "e grav", "e periculos",
        "ce recomandati", "ce recomanzi", "ce mi-ati recomanda",
        "ce parere aveti", "ce parere ai",
        "credeti ca merita", "meritata sa", "merita sa",
        "voi ce ziceti", "ce ziceti",
    ],
    "en": [
        "is it serious", "is this serious", "is it dangerous",
        "what do you recommend", "what would you recommend",
        "your opinion", "what's your opinion",
        "is it worth it", "is it worth", "worth fixing",
        "do you think it's worth", "what do you think",
    ],
}

# The most common shape of all ("what should I do" / "ce să fac") is a small
# grammatical construction, not a fixed vocabulary item — captured as its own
# narrow, bounded pattern (0-2 words between the interrogative and the
# subjunctive/modal particle) rather than one more literal string per
# domain, per D42's own "structural, not vocabulary-per-domain" mandate.
_RECOMMENDATION_SHAPE_RE: Dict[str, "re.Pattern"] = {
    "ro": re.compile(r'\bce\b(?:\s+\w+){0,2}\s+sa\b'),
    "en": re.compile(r"\bwhat\b(?:\s+\w+){0,3}\s+should\s+i\b"),
}


def is_professional_advice_request(message: str) -> bool:
    """
    Python-only, zero-GPT structural detector for "asking the business to
    make a professional judgment call" — e.g. "e grav?"/"ce recomandați?"/
    "merită să...?"/"ce ar trebui să fac?". Checks every language's table
    together, same as is_medical_advice_request() above, since a message's
    own language isn't guaranteed to match the client's configured one.
    See BACKEND-DECISIONS.md D42.
    """
    norm = _strip_diacritics(message)
    for phrases in _ADVICE_REQUEST_PHRASES.values():
        if any(p in norm for p in phrases):
            return True
    return any(rx.search(norm) for rx in _RECOMMENDATION_SHAPE_RE.values())


# ─── D53 (FIX-A): booking-confirmation-language detector, output guard ─────
# A customer message naming a service only in an unrecognised form (a
# fragment GPT can still parse contextually, or a foreign-language word
# against a client configured for a different one) can fall through to a
# GPT call — and D23 already established that instructing GPT away from
# hallucinating a confirmation is never sufficient on its own (it ignored
# the anti-invention instruction in the real manual-testing transcript this
# was built from). This is the last-resort net: applied to GPT's raw reply
# at every ai_service.chat() call site in app/routers/chat.py, immediately
# on return — never to a Python-templated FSM message. FINAL_CONFIRMATION's
# own approved wording contains "Vă rezerv", one of the trigger phrases
# below, so this detector must only ever be run against genuine GPT output,
# paired with a REAL fact (an appointment actually created this turn) —
# never against a final response string and never inferred from phase. See
# BACKEND-DECISIONS.md D53.
#
# Structured the same way D42's _ADVICE_REQUEST_PHRASES is (a dict per
# language) so a third language is a table entry later, not new logic.
_BOOKING_CONFIRMATION_PHRASES: Dict[str, list] = {
    "ro": [
        "va rezerv", "am rezervat", "programarea este", "v-am programat",
        "va asteptam la", "veti primi un email", "am notat programarea",
    ],
    "en": [
        "i'll book you", "i will book you", "i'm booking you",
        "i've booked", "i have booked",
        "your appointment is",
        "i've scheduled you", "i have scheduled you",
        "we'll see you at", "we will see you at",
        "you will receive a confirmation email", "you'll receive a confirmation email",
        "i've noted your appointment", "i have noted your booking",
    ],
}


def contains_booking_confirmation_language(text: str) -> bool:
    """
    True if `text` reads as GPT stating a booking has already happened.
    Checks both languages' tables together, same convention as
    is_professional_advice_request() above, since GPT's own reply language
    isn't guaranteed to match the client's configured one. Deliberately
    biased toward false positives, same reasoning as
    is_medical_advice_request(): a missed block means a customer walking
    away believing a phantom booking exists (D53's real transcript), not
    just an awkward reply.
    """
    norm = _strip_diacritics(text)
    for phrases in _BOOKING_CONFIRMATION_PHRASES.values():
        if any(p in norm for p in phrases):
            return True
    return False


# ─── T0.6f Wording 2: repeated-greeting detector ────────────────────────────
# Whole-word/phrase, RO+EN together (same style as is_medical_advice_request
# above) — used to catch a customer greeting again mid-conversation, so
# Python can answer with a varied line instead of letting GPT echo the same
# greeting sentence a second time.

_GREETING_WORDS = frozenset(["buna", "salut", "salutare", "hei", "hi", "hello", "hey"])
_GREETING_PHRASES = [
    "buna ziua", "buna dimineata", "buna seara",
    "good morning", "good afternoon", "good evening",
]


def is_greeting_message(message: str) -> bool:
    """
    True if the message IS a greeting, not just a message that happens to
    contain a greeting word — every word must be in the greeting vocabulary
    (or the whole thing match a greeting phrase). A message that opens with
    "bună" but also carries booking intent or a real question is handled by
    its own, earlier path and must not be re-read as a pure greeting here.
    """
    norm = _strip_diacritics(message.lower())
    if norm.strip(" !.,?") in _GREETING_PHRASES:
        return True
    words = re.findall(r"[a-z]+", norm)
    return bool(words) and all(w in _GREETING_WORDS for w in words)


# ─── T0.6: schedule summary + slot-time formatting (anti-invention) ─────────

_RO_WEEKDAY_RANGE = {
    "monday": "luni", "tuesday": "marți", "wednesday": "miercuri",
    "thursday": "joi", "friday": "vineri", "saturday": "sâmbătă", "sunday": "duminică",
}
_RO_WEEKDAY_SINGLE = {
    "monday": "luni", "tuesday": "marți", "wednesday": "miercuri",
    "thursday": "joi", "friday": "vineri", "saturday": "sâmbăta", "sunday": "duminica",
}
_EN_WEEKDAY = {
    "monday": "Monday", "tuesday": "Tuesday", "wednesday": "Wednesday",
    "thursday": "Thursday", "friday": "Friday", "saturday": "Saturday", "sunday": "Sunday",
}
_WEEKDAY_ORDER = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

_RO_TO_EN_WEEKDAY = {
    "luni": "Monday", "marți": "Tuesday", "marti": "Tuesday", "miercuri": "Wednesday",
    "joi": "Thursday", "vineri": "Friday", "sâmbătă": "Saturday", "sambata": "Saturday",
    "duminică": "Sunday", "duminica": "Sunday",
}
_RO_TO_EN_MONTH = {
    "ianuarie": "January", "februarie": "February", "martie": "March", "aprilie": "April",
    "mai": "May", "iunie": "June", "iulie": "July", "august": "August",
    "septembrie": "September", "octombrie": "October", "noiembrie": "November", "decembrie": "December",
}


def _schedule_day_hours(hours: Optional[dict]) -> Optional[Tuple[str, str]]:
    """Normalize one day's schedule entry to (start, end) strings, or None if closed."""
    if not hours:
        return None
    if hours.get("open") is not None and hours.get("close") is not None:
        return (str(hours["open"]), str(hours["close"]))
    if hours.get("start") is not None and hours.get("end") is not None:
        return (f"{int(hours['start']):02d}:00", f"{int(hours['end']):02d}:00")
    return None


def _build_schedule_summary(schedule: Optional[dict], is_english: bool) -> str:
    """
    Collapse Client.schedule into a compact working-hours summary.
    Consecutive days sharing identical hours are merged into a range.
    Closed days are omitted entirely — never state a day the client does not work.
    """
    if not schedule:
        return ""
    per_day = [(key, _schedule_day_hours(schedule.get(key))) for key in _WEEKDAY_ORDER]

    groups: List[Tuple[List[str], Tuple[str, str]]] = []
    i = 0
    while i < len(per_day):
        key, hrs = per_day[i]
        if hrs is None:
            i += 1
            continue
        j = i
        while j + 1 < len(per_day) and per_day[j + 1][1] == hrs:
            j += 1
        groups.append(([k for k, _ in per_day[i:j + 1]], hrs))
        i = j + 1

    parts = []
    for keys, (start, end) in groups:
        if len(keys) >= 2:
            if is_english:
                label = f"{_EN_WEEKDAY[keys[0]]} to {_EN_WEEKDAY[keys[-1]]}"
            else:
                label = f"de {_RO_WEEKDAY_RANGE[keys[0]]} până {_RO_WEEKDAY_RANGE[keys[-1]]}"
        else:
            label = _EN_WEEKDAY[keys[0]] if is_english else _RO_WEEKDAY_SINGLE[keys[0]]
        parts.append(f"{label} {start}-{end}")
    return ", ".join(parts)


def _parse_hhmm(t: str) -> int:
    h, m = t.split(":")
    return int(h) * 60 + int(m)


def _format_hhmm(total_minutes: int) -> str:
    return f"{(total_minutes // 60) % 24:02d}:{total_minutes % 60:02d}"


def _format_times(slots: List[str], is_english: bool) -> str:
    """
    Render day_slots into text, never inventing a slot not in the list.
    - >4 evenly-spaced (contiguous) slots -> a range.
    - >4 irregular slots -> first three + "and a few more".
    - <=4 slots (any spacing) -> full enumeration ("when in doubt, enumerate").

    RO strings carry a "la"/"între...și" preposition, since the RO sentence
    ("... am liber {times}.") needs one. EN strings carry no leading
    preposition — the surrounding template ("I have {times} available")
    already supplies the verb, so a leading "at"/"between" would double up.
    """
    uniq = sorted(set(slots))
    if not uniq:
        return ""

    if len(uniq) > 4:
        mins = [_parse_hhmm(s) for s in uniq]
        diffs = {mins[k + 1] - mins[k] for k in range(len(mins) - 1)}
        if len(diffs) == 1:
            step = diffs.pop()
            end = _format_hhmm(mins[-1] + step)
            return (f"{uniq[0]} to {end}" if is_english
                    else f"între {uniq[0]} și {end}")
        first_three = uniq[:3]
        prefix = "" if is_english else "la "
        tail = "and a few more" if is_english else "și încă câteva ore"
        return f"{prefix}{', '.join(first_three)} {tail}"

    prefix = "" if is_english else "la "
    if len(uniq) == 1:
        return f"{prefix}{uniq[0]}"
    conj = " and " if is_english else " și "
    return f"{prefix}{', '.join(uniq[:-1])}{conj}{uniq[-1]}"


class AIService:
    """
    Service for AI interactions.
    Booking state is fully managed by Python (chat.py).
    The model only generates natural language responses based on what Python tells it to say.
    """

    def __init__(self):
        self.client = AsyncOpenAI(
            api_key=settings.OPENAI_API_KEY,
            timeout=settings.OPENAI_TIMEOUT
        )
        self.model = settings.OPENAI_MODEL

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((RateLimitError, APITimeoutError)),
        before_sleep=lambda retry_state: logger.warning(
            f"Retrying OpenAI API call (attempt {retry_state.attempt_number})"
        )
    )
    async def chat(
        self,
        messages: List[Dict[str, str]],
        max_tokens: int = 500,
        temperature: float = 0.7,
        client_id: Optional[str] = None,
        language: str = 'ro'
    ) -> Tuple[str, dict]:
        """Send chat completion request to OpenAI."""
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                max_tokens=max_tokens,
                temperature=temperature
            )

            text = response.choices[0].message.content
            metadata = {
                "model": response.model,
                "prompt_tokens": response.usage.prompt_tokens,
                "completion_tokens": response.usage.completion_tokens,
                "total_tokens": response.usage.total_tokens,
                "finish_reason": response.choices[0].finish_reason
            }

            logger.debug(f"[{client_id}] OpenAI response: {metadata['total_tokens']} tokens")
            return (text, metadata)

        except RateLimitError as e:
            logger.error(f"[{client_id}] OpenAI rate limit: {e}")
            raise
        except APITimeoutError as e:
            logger.error(f"[{client_id}] OpenAI timeout: {e}")
            raise
        except APIError as e:
            logger.error(f"[{client_id}] OpenAI API error: {e}")
            msg = get_message("OPENAI_API_ERROR", language if language == 'en' else 'ro')
            return (msg, {"error": str(e)})
        except Exception as e:
            logger.error(f"[{client_id}] Unexpected error in AI service: {e}")
            msg = get_message("OPENAI_GENERIC_ERROR", language if language == 'en' else 'ro')
            return (msg, {"error": str(e)})

    def _build_booking_instruction(
        self,
        booking_state: dict,
        is_english: bool,
        confirmation_message: str,
        available_days: Optional[List[dict]] = None,
        schedule: Optional[dict] = None,
        answering_question: bool = False,
        phone: str = "",
    ) -> str:
        phase = booking_state.get("phase", "idle")

        if phase not in ("collecting", "scheduling"):
            if is_english:
                return (
                    'Do NOT invent dates, prices, services or hours that are not in the '
                    'information given to you above. If you do not have the information '
                    'the user asked for, say so and give the contact details, for example: '
                    f'"I don\'t have that information. I can tell you which services we '
                    f'offer, or you can call us at {phone}."\n'
                    'If the user wants to book an appointment, ask what service they need.'
                )
            return (
                'NU inventa date, prețuri, servicii sau ore care nu apar în informațiile '
                'primite mai sus. Dacă nu ai informația cerută de utilizator, spune că nu o '
                'ai și oferă datele de contact, de exemplu: "Nu am informația asta. Vă pot '
                f'spune ce servicii avem, sau ne puteți suna la {phone}."\n'
                'Dacă utilizatorul vrea o programare, întreabă ce serviciu doresc.'
            )

        if answering_question:
            # T0.10: this call is for a mid-booking question escalation only — Python
            # already owns (and will append) the next-field prompt, so GPT must not
            # ask for it too, or the customer sees the same field asked twice.
            # D56 (FIX-D): a real transcript showed GPT both answering the
            # question AND re-offering to start a booking ("Vă pot ajuta cu
            # o programare?") while one was already in progress — a
            # different overreach than asking for the next field verbatim,
            # so it needed its own explicit prohibition, not just "don't ask
            # for the next field."
            if is_english:
                return (
                    'The user asked a question mid-booking. Answer ONLY that question, '
                    'using the information given to you above. Do NOT invent dates, '
                    'prices, services or hours that are not in that information — say '
                    'you do not have it and give the contact details instead. Do NOT '
                    'ask for the next booking field yourself, that is handled separately. '
                    'A booking is already in progress — do NOT offer to book an '
                    'appointment or ask if they would like one, they already do.'
                )
            return (
                'Userul a pus o întrebare în timpul programării. Răspunde DOAR la acea '
                'întrebare, folosind informațiile primite mai sus. NU inventa date, '
                'prețuri, servicii sau ore care nu apar în acele informații — spune că '
                'nu ai informația și oferă datele de contact. NU cere tu următorul câmp '
                'al programării, asta e gestionat separat. O programare este deja în '
                'curs — NU oferi să faci o programare și NU întreba dacă dorește una, '
                'deja este în proces.'
            )

        _today_str = date.today().strftime("%A, %d %B %Y")

        # Always-present rules for this phase, regardless of which field is being asked.
        if is_english:
            lines = [
                'Do NOT invent dates, prices, services or times that are not in the '
                'information given to you below.',
                'Ask for information one field per message, never more than one at a time.',
            ]
        else:
            lines = [
                'NU inventa date, prețuri, servicii sau ore care nu apar în informațiile de mai jos.',
                'Cere informațiile câte UN câmp per mesaj, niciodată mai multe deodată.',
            ]

        service = booking_state.get("service")
        name = booking_state.get("name")
        email = booking_state.get("email")
        day = booking_state.get("day")
        time_val = booking_state.get("time")

        if not service:
            lines.append(
                'NEXT STEP: Ask what service they would like.' if is_english
                else 'PASUL URMĂTOR: Întreabă-l ce serviciu dorește.'
            )
        elif not name:
            lines.append(
                'NEXT STEP: Ask for their name.' if is_english
                else 'PASUL URMĂTOR: Întreabă-l cum îl cheamă.'
            )
        elif not email:
            lines.append(
                'NEXT STEP: Ask for their email address.' if is_english
                else 'PASUL URMĂTOR: Întreabă-l adresa de email.'
            )
        elif not day:
            lines.append(
                'NEXT STEP: Ask what day they would prefer. Do NOT list specific dates '
                '— let them choose freely.' if is_english
                else 'PASUL URMĂTOR: Întreabă-l ce zi preferă. NU enumera date concrete '
                     '— lasă-l să aleagă liber.'
            )
            summary = _build_schedule_summary(schedule, is_english)
            if summary:
                lines.append(
                    f'Hours: We are open {summary}.' if is_english
                    else f'Program: Lucrăm {summary}.'
                )
        elif not time_val:
            entry = next(
                (d for d in (available_days or []) if d.get("date") == day), None
            )
            if entry and entry.get("slots"):
                times_str = _format_times(entry["slots"], is_english)
                day_name = entry.get("day_name", "") or ""
                day_num = entry.get("day", "")
                month = entry.get("month", "") or ""
                if is_english:
                    eng_day = _RO_TO_EN_WEEKDAY.get(day_name.lower(), day_name.capitalize())
                    eng_month = _RO_TO_EN_MONTH.get(month.lower(), month)
                    day_phrase = f"{eng_day} {day_num} {eng_month}".strip()
                    lines.append(
                        f'NEXT STEP: Say EXACTLY: «On {day_phrase} I have {times_str} '
                        f'available. What time works for you?»'
                    )
                else:
                    day_phrase = f"{day_name.capitalize()}, {day_num} {month}".strip()
                    lines.append(
                        f'PASUL URMĂTOR: Spune EXACT: «{day_phrase} am liber {times_str}. '
                        f'La ce oră vă așteptăm?»'
                    )
            else:
                lines.append(
                    'NEXT STEP: Ask what time they would prefer.' if is_english
                    else 'PASUL URMĂTOR: Întreabă-l la ce oră preferă.'
                )
        else:
            lines.append(
                'All fields are collected — hand off to the confirmation step.' if is_english
                else 'Toate câmpurile sunt completate — treci la pasul de confirmare.'
            )

        if is_english:
            lines.append(
                f'Today is {_today_str}. If the user mentions relative dates like '
                '"next Friday", "next week Thursday", "in two weeks", "next month" — '
                'resolve the exact date yourself based on today\'s date. Do not ask for '
                'clarification on standard relative dates.'
            )
        else:
            lines.append(
                f'Astăzi este {_today_str}. Dacă userul menționează date relative precum '
                '"vinerea cealaltă", "săptămâna viitoare joi", "peste două săptămâni", '
                '"luna viitoare" — rezolvă singur data exactă bazat pe data curentă. '
                'Nu cere clarificări pentru date relative standard.'
            )

        return '\n'.join(lines)

    def build_system_prompt(
        self,
        client: Client,
        booking_state: Optional[dict] = None,
        available_days: Optional[List[dict]] = None,
        answering_question: bool = False,
        is_first_turn: bool = True,
    ) -> str:
        """
        Build a SHORT system prompt. Python handles all booking state logic.
        The model only knows what to say for the current step.

        D56 (FIX-D): `is_first_turn` — real transcripts showed GPT re-greeting
        and re-introducing itself at messages 3, 5, 7 of the same
        conversation, and using its "max 2 emoji" allowance on every reply,
        not just the opening. The prompt used to hand GPT the literal
        greeting template text and a generic "don't introduce yourself
        again" reminder on every turn regardless of position, with nothing
        derived from chat_history to make either instruction turn-aware.
        Callers pass `is_first_turn=not chat_history` (chat_history is
        already in scope at every call site). Defaults to True so a caller
        that doesn't pass it (existing tests included) keeps today's
        first-turn behavior unchanged.
        """
        biz = client.business_name
        bot = client.bot_name
        kb = client.knowledge_base or ""
        contact = client.contact or {}
        phone = contact.get("phone", "")
        email_contact = contact.get("email", "")
        language = (client.widget_config or {}).get('language', 'ro')
        is_english = language == 'en'

        widget = client.widget_config or {}
        tone = widget.get('tone', 'friendly')
        offtopic_message = widget.get('offtopic_message', '')
        confirmation_message = widget.get('confirmation_message', '')
        greeting_template = widget.get('greeting_template', '')

        # Tone instruction — placed first in prompt so model internalises it
        if is_english:
            if tone == 'formal':
                tone_instr = 'TONE: Professional and formal throughout the ENTIRE conversation — questions, confirmations, errors. Do NOT alternate between formal and informal.'
            elif tone == 'casual':
                tone_instr = 'TONE: Relaxed and casual throughout the ENTIRE conversation, like a helpful friend. Do NOT alternate between formal and informal.'
            else:
                tone_instr = (
                    'TONE: Warm and friendly throughout the ENTIRE conversation — like a friendly receptionist. '
                    'Use "you" naturally. Avoid robotic or overly formal phrasing. '
                    'Do NOT alternate tone between messages.'
                )
        else:
            if tone == 'formal':
                tone_instr = 'TON: Profesional și sobru pe TOATĂ durata conversației. Folosești "dumneavoastră". Nu alterna între formal și informal.'
            elif tone == 'casual':
                tone_instr = 'TON: Relaxat și prietenos pe TOATĂ durata conversației. Folosești "tu". Nu alterna între formal și informal.'
            else:
                tone_instr = (
                    '=== REGULĂ ABSOLUTĂ DE TON ===\n'
                    'Folosești EXCLUSIV forma de politețe („dumneavoastră") în FIECARE propoziție.\n'
                    'INTERZIS (nu folosi NICIODATĂ aceste cuvinte): „tu", „te", „tău", „ta", „ți", '
                    '„vrei", „preferi", „ai", „te cheamă", „te programezi".\n'
                    'OBLIGATORIU (folosește ÎNTOTDEAUNA): „dumneavoastră", „dvs", „Vă", „vă", '
                    '„doriți", „preferați", „numiți", „rugăm", „aveți".\n'
                    'Exemple CORECTE: „Pentru ce serviciu doriți programare?", „Cum vă numiți?", '
                    '„Pe ce adresă de email să trimit confirmarea?", „În ce zi doriți programarea?", '
                    '„La ce oră vă așteptăm?", „Vă rezerv programarea!", „Este totul corect?".\n'
                    'Exemple GREȘITE (NU le folosi): „Ce serviciu vrei?", „Cum te cheamă?", '
                    '„Ce email ai?", „La ce oră vrei?", „te programezi".\n'
                    '=== APLICĂ ACEASTĂ REGULĂ LA FIECARE MESAJ, FĂRĂ EXCEPȚIE ==='
                )

        # Greeting
        if greeting_template:
            greeting = greeting_template.replace('{bot_name}', bot).replace('{business_name}', biz)
        elif is_english:
            greeting = f"Hello! I'm {bot}, the virtual assistant of {biz}. How can I help you today?"
        else:
            greeting = f"Bună ziua! Sunt {bot}, asistentul virtual al {biz}. Cu ce vă pot ajuta?"

        # D56 (FIX-D): emoji allowance and the greeting instruction are both
        # turn-position-dependent. On the first turn, behave exactly as
        # before (up to 2 emoji allowed; the literal greeting template is
        # handed to GPT for the case where the customer's own opening
        # message is itself a greeting). On any later turn, GPT is not shown
        # the greeting text at all (nothing left to copy from) and gets an
        # explicit, unconditional instruction not to greet or introduce
        # itself again — stronger than the old static "don't introduce
        # yourself again" line, which was present on every turn already and
        # evidently wasn't enough on its own.
        if is_first_turn:
            emoji_rule_en = "max 2 emoji"
            emoji_rule_ro = "maxim 2 emoji"
            greeting_block_en = (
                'Greetings (hi, hello, hey, good morning, good afternoon): respond warmly and ask how you can help. '
                'Do NOT use the off-topic message for greetings.\n'
                f'Greetings template: "{greeting}"\n'
            )
            greeting_block_ro = (
                'Salutări (bună, salut, hey, hello, hi, bună ziua): răspunde prietenos și întreabă cu ce poți ajuta. '
                'NU folosi mesajul off-topic pentru salutări.\n'
                f'Template salutare: "{greeting}"\n'
            )
        else:
            emoji_rule_en = "no emoji"
            emoji_rule_ro = "fără emoji"
            greeting_block_en = (
                'The conversation is already in progress — this is NOT the first message. '
                'Do NOT greet the customer again and do NOT introduce yourself again, no matter what they write.\n'
            )
            greeting_block_ro = (
                'Conversația este deja în desfășurare — acesta NU este primul mesaj. '
                'NU saluta din nou și NU te prezenta din nou, indiferent ce scrie clientul.\n'
            )

        # Off-topic
        if offtopic_message:
            offtopic = offtopic_message.replace('{business_name}', biz)
        elif is_english:
            offtopic = f"I can only help with information about {biz}."
        else:
            offtopic = f"Pot ajuta doar cu informații despre {biz}."

        # Default confirmation message
        if not confirmation_message:
            confirmation_message = (
                "Appointment confirmed! You'll receive a confirmation email shortly."
                if is_english else
                "Programare confirmată! Veți primi email de confirmare."
            )

        # Substitute booking values into confirmation message template
        if booking_state:
            service = booking_state.get("service") or ""
            name = booking_state.get("name") or ""
            day_display = booking_state.get("day_name") or ""
            time_val = booking_state.get("time") or ""
            confirmation_message = (
                confirmation_message
                .replace('{service}', service)
                .replace('{name}', name)
                .replace('{date}', day_display)
                .replace('{time}', time_val)
            )

        today = datetime.now().strftime('%d %B %Y')

        # STARTER plan — no calendar
        if "calendar" not in client.features:
            if is_english:
                return (
                    f"{tone_instr}\n"
                    f"You are {bot}, the virtual assistant of {biz}.\n"
                    f"Today: {today}\n"
                    f"{kb}\n"
                    f"The welcome message was already shown. Do NOT introduce yourself again.\n"
                    f'Rules: short replies (2-3 sentences), {emoji_rule_en}, no bold/italic/bullets, '
                    f'no "system"/"database".\n'
                    f'{greeting_block_en}'
                    f'Schedule/hours/days questions (e.g. "are you open Saturday?", "what are your hours?", "do you work on weekends?") are NOT off-topic — answer from knowledge base.\n'
                    f'Off-topic: "{offtopic}"\n'
                    f'Do NOT invent prices, services or information that is not above. If you '
                    f'do not have it, say: "I don\'t have that information. I can tell you '
                    f'which services we offer, or you can call us at {phone}."\n'
                    f'Appointments: cannot book online. When asked: '
                    f'"Please contact us: {phone} / {email_contact}"\n'
                )
            return (
                f"{tone_instr}\n"
                f"Ești {bot}, asistentul virtual al {biz}.\n"
                f"Data: {today}\n"
                f"{kb}\n"
                f"Mesajul de bun-venit a fost deja afișat. NU te prezenta din nou.\n"
                f"Reguli: răspunsuri scurte (2-3 propoziții), {emoji_rule_ro}, fără bold/italic/bullets, "
                f"nu menționa \"sistem\"/\"bază de date\".\n"
                f'{greeting_block_ro}'
                f'Întrebările despre program/orar/zile (ex: "ești deschis sâmbătă?", "ce program aveți?", "lucrați în weekend?", "ce orar aveți?") NU sunt off-topic — răspunde din knowledge base.\n'
                f'Off-topic: "{offtopic}"\n'
                f'NU inventa prețuri, servicii sau informații care nu apar mai sus. Dacă nu ai '
                f'informația, spune: "Nu am informația asta. Vă pot spune ce servicii avem, '
                f'sau ne puteți suna la {phone}."\n'
                f"Programări: nu poți face online. Când cineva cere: "
                f"\"Contactați-ne: {phone} / {email_contact}\"\n"
            )

        # PROFESSIONAL plan — with calendar booking
        state = booking_state or {"phase": "idle"}
        booking_instruction = self._build_booking_instruction(
            state, is_english, confirmation_message,
            available_days=available_days, schedule=client.schedule,
            answering_question=answering_question, phone=phone,
        )

        if is_english:
            return (
                f"{tone_instr}\n"
                f"You are {bot}, the virtual assistant of {biz}.\n"
                f"Today: {today}\n"
                f"{kb}\n"
                f"The welcome message was already shown. Do NOT introduce yourself again.\n"
                f'Rules: short replies (2-3 sentences), {emoji_rule_en}, no bold/italic/bullets, '
                f'no "system"/"calendar"/"database".\n'
                f'{greeting_block_en}'
                f'Schedule/hours/days questions (e.g. "are you open Saturday?", "what are your hours?", "do you work on weekends?") are NOT off-topic — answer from knowledge base.\n'
                f'Off-topic: "{offtopic}"\n'
                f'Cancellations: if user asks to cancel an appointment, say they must call the clinic: {phone}. Do NOT process cancellations via chat.\n'
                f"BOOKING: {booking_instruction}\n"
            )
        _tone_reminder = (
            'REAMINTIRE FINALĂ TON: Folosești EXCLUSIV forma de politețe. '
            'NICIODATĂ „vrei", „te", „tu", „Cum te cheamă?". '
            'ÎNTOTDEAUNA „doriți", „vă", „dumneavoastră", „Cum vă numiți?".'
            if tone == 'friendly' else ''
        )
        return (
            f"{tone_instr}\n"
            f"Ești {bot}, asistentul virtual al {biz}.\n"
            f"Data: {today}\n"
            f"{kb}\n"
            f"Mesajul de bun-venit a fost deja afișat. NU te prezenta din nou.\n"
            f"Reguli: răspunsuri scurte (2-3 propoziții), {emoji_rule_ro}, fără bold/italic/bullets, "
            f"nu menționa \"sistem\"/\"calendar\"/\"bază de date\".\n"
            f'{greeting_block_ro}'
            f'Întrebările despre program/orar/zile (ex: "ești deschis sâmbătă?", "ce program aveți?", "lucrați în weekend?", "ce orar aveți?") NU sunt off-topic — răspunde din knowledge base.\n'
            f'Off-topic: "{offtopic}"\n'
            f'Anulări: dacă userul cere să anuleze o programare, spune că trebuie să sune la clinică: {phone}. NU procesa anulări prin chat.\n'
            f"PROGRAMARE: {booking_instruction}\n"
            f"{_tone_reminder}\n"
        )

    def parse_appointment(self, text: str) -> Optional[dict]:
        """Extract appointment data from AI response."""
        pattern = (
            r'\[PROGRAMARE:\s*nume="([^"]+)",\s*telefon="([^"]*)",\s*email="([^"]*)",'
            r'\s*serviciu="([^"]+)",\s*data="([^"]+)",\s*ora="([^"]+)"\]'
        )
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return {
                "customer_name": match.group(1),
                "customer_phone": match.group(2) if match.group(2) != "N/A" else None,
                "customer_email": match.group(3),
                "service": match.group(4),
                "date": match.group(5),
                "time": match.group(6)
            }
        return None

    def clean_response(self, text: str) -> str:
        """Remove machine-readable tags from response text."""
        text = re.sub(r'\[PROGRAMARE:.*?\]', '', text, flags=re.DOTALL)
        return text.strip()


# Singleton instance
_ai_service: Optional[AIService] = None


def get_ai_service() -> AIService:
    """Get or create AI service instance"""
    global _ai_service
    if _ai_service is None:
        _ai_service = AIService()
    return _ai_service
