# Booking State Machine — Arhitectură v2

## Principiu

**Python ține starea. Modelul doar formulează.**

Toate deciziile despre ce câmp se colectează și în ce ordine sunt luate 100% în Python.
GPT-4o-mini primește un system prompt scurt care îi spune EXACT ce să ceară la pasul curent.

## Fișiere modificate

| Fișier | Ce s-a schimbat |
|--------|----------------|
| `app/services/session_service.py` | `get_booking_state()` + `DEFAULT_BOOKING_STATE`. `save_messages()` persistă `booking_state` ca meta-entry `system_state` în messages. |
| `app/services/ai_service.py` | Eliminat `is_booking_relevant()`, `_get_collected_hint()`, STARE tags. Adăugat `is_booking_intent()`, `find_service_in_message()`, `extract_field()`, `find_matching_day()`, `_is_question()`, `_is_abort()`. |
| `app/routers/chat.py` | State machine Python pur. Fără synthetic reminder, fără is_booking_relevant API call. |
| `tests/test_collected_hint.py` | Rescris — testează noile funcții helper. |

## Booking State

Persitat ca `{"role": "system_state", "content": "...json..."}` — primul element din messages.
Filtrat înainte de a trimite la OpenAI.

```python
{
  "service": None | str,   # serviciul ales
  "name":    None | str,   # numele clientului
  "email":   None | str,   # emailul clientului
  "day":     None | dict,  # ziua aleasă (dict din CalendarService)
  "time":    None | str,   # ora aleasă (HH:MM)
  "phase":   str           # faza curentă
}
```

## Fazele Flow

```
idle → collecting_service → collecting_name → collecting_email
     → collecting_day → collecting_time → confirming → done
```

Shortcut: dacă serviciul e menționat în primul mesaj → skip collecting_service.

## Funcții cheie

- `is_booking_intent(msg, lang)` — keyword matching, fără API call
- `extract_field(phase, msg)` — extrage câmpul potrivit fazei curente
- `find_matching_day(user_input, available_days)` — potrivire zi RO/EN
- `find_service_in_message(msg, service_durations)` — detectare serviciu din mesaj
- `_is_question(msg)` — nu avansează faza dacă e întrebare
- `_is_abort(msg)` — resetează la idle la "anulează"/"cancel"

## Calendar Fetch

Apelat **NUMAI** la faza `collecting_day`. Zero apeluri extra.

## Ce s-a eliminat față de v1

- `is_booking_relevant()` — 1 API call economisit per mesaj
- `_get_collected_hint()` — regex complexe pe history
- Synthetic reminder injection
- STARE scratchpad tags
- Few-shot examples lungi
