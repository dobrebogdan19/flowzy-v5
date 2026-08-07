# BACKEND-ROADMAP.md

Ten tasks. Ordered by what hurts a paying customer first, with one exception:
the test harness (T1) comes early because everything after it is unprovable
without it.

Do not reorder. Do not merge tasks. Do not start a task before its predecessor
is marked done in BACKEND-STATE.md.

---

## T0 — Authenticate the appointment read endpoints

**Why first.** `client_id` is a public slug printed in the widget embed HTML on
every client's own website. Three GET endpoints accept it with no credentials
and return the full appointment list: names, emails, phones, times. For a dental
or aesthetic clinic, "this person has an appointment here" is itself health
data. This is a reportable breach, not a bug, and nothing else in this roadmap
matters while it is open.

**In scope**
- `app/models/client.py` — new `api_key` column
- migration (check the repo's actual mechanism first)
- `app/auth.py` — new `verify_client_key` dependency
- `app/routers/appointments.py` — the three GET endpoints
- client-folder sync on startup — key generation for keyless clients
- tests

**Out of scope**
- `POST /api/chat/{client_id}` and `/api/widget-config/{client_id}` stay public;
  the browser calls them
- the existing cross-tenant guard on cancel/complete — add alongside, never
  replace
- any other router
- key rotation, key revocation, a UI for keys

**Acceptance**
- `curl` without header → 401
- unknown `client_id` → 401
- client A's key against client B's path → 403
- correct key → 200, returns only that client's rows
- global admin key → 200 (override preserved)
- comparison uses `secrets.compare_digest`, not `==`
- key never appears in any log line or any response except the client-creation
  response, once
- tests exist that fail if the dependency is removed from any of the three
  endpoints
- `pytest -q` green

**Verify**
```
rg "verify_client_key" app/routers/appointments.py
rg -n "api_key" app/ --type py | rg -i "log|print"   # must return nothing
pytest tests/ -q
```

---

## T1 — End-to-end test harness

**Why.** 314 tests pass and not one drives a message through
`POST /api/chat/{client_id}`. The closest calls
`AppointmentService.create_appointment()` directly, skipping the router, the
state machine, the availability check, the calendar write and the email. The
untested part is exactly the part being sold.

**In scope**
- `tests/harness/` (or the repo's existing conventions if they differ)
- fakes for OpenAI, Google Calendar, SMTP
- a `conversation()` helper for multi-turn tests
- two-tenant fixtures with real `clients/` folder config
- Postgres-capable test database
- exactly one proof test (happy path)

**Out of scope**
- writing the scenario suites — that is T2 onward
- changing application code, unless a boundary genuinely cannot be injected, in
  which case: stop and ask

**Design requirements**
- The OpenAI fake replaces the `AsyncOpenAI` client, **not** `ai_service`. It is
  scriptable with an ordered list of canned completions, records every request,
  and **fails loudly if the code asks for more completions than the script
  provides**. This is what makes "GPT was never called during this booking"
  assertable.
- The calendar fake is switchable per test: slots available, no slots, timeout,
  auth failure, generic 500.
- The SMTP fake never opens a socket.
- The DB backend is selectable. Row-locking tests are marked Postgres-only.
  SQLite ignores `.with_for_update()`, so a SQLite-only suite cannot prove the
  double-booking guard.

**APPROVAL GATE.** Show me the harness API surface — the helpers a test author
would call — before writing the rest. Also tell me which boundaries you patched
by monkeypatching versus dependency injection.

**Acceptance**
- one test books end to end over HTTP and asserts: one row in `appointments`,
  one recorded calendar event, one recorded email, correct field values
- the same test asserts the OpenAI fake was called zero times
- the harness runs on both SQLite and Postgres; the selection mechanism is
  documented in one paragraph in BACKEND-STATE.md
- no existing test modified or deleted
- no real network call anywhere in the suite

**Verify**
```
pytest tests/ -q
DB_BACKEND=postgres pytest tests/harness -q     # adjust to whatever T1 defines
git diff --stat                                  # existing tests untouched
```

---

## T2 — Happy path, fully asserted

**In scope.** One clean booking, every turn asserted: `service -> name -> email
-> day -> time -> confirm`.

**Out of scope.** Anything that deviates from the script. That is T3.

**Acceptance**
- each state transition is asserted, not just the end state
- the appointment row has correct `client_id`, `customer_name`,
  `customer_email`, `service`, date, time, `session_id`, `calendar_event_id`
- the calendar event title and description match the documented format
- exactly one email sent, to the right address, once
- GPT call count is zero
- re-sending the confirmation message does not create a second appointment

---

## T3 — Dirty scenarios

The real reason this work stream exists. Each of these gets a defined,
documented behaviour and a test. "Defined" means written down before the test is
written — not observed after.

**Scenarios**
1. Day changed mid-flow ("de fapt marți")
2. "no" at confirmation
3. Invalid email three times in a row
4. Date in the past
5. Malformed date format
6. Off-topic question mid-booking, then return to booking
7. Requested slot already taken
8. Two concurrent requests for the same slot (**Postgres only**)
9. Empty message, whitespace-only message, 10k-character message
10. Same customer books twice in one session
11. Session expires mid-booking (1h TTL) and the user sends another message
12. User abandons at each state and returns later

**APPROVAL GATE.** Send me the expected-behaviour table for all twelve before
writing any test. Where current behaviour is wrong, say so — do not encode a bug
into a test as if it were the spec.

**Acceptance**
- twelve scenarios, twelve tests, all passing
- scenario 8 is marked Postgres-only and actually exercises `.with_for_update()`
- for each scenario, GPT call count is asserted (expected zero for 1–5 and 7–12;
  6 is the only one where GPT should legitimately fire)
- no scenario leaves a partial appointment row behind

---

## T4 — Isolation proven over HTTP

Existing isolation tests call services directly. Real attackers call routes.

**In scope**
- two tenants, both booking simultaneously
- same `session_id` reused across tenants
- same customer email at both tenants
- cross-tenant read, cancel and complete attempted through every real route
- `client_id` values that are similar (`demo`, `demo2`, `demo-2`) and edge cases
  (path traversal characters, casing, trailing whitespace, very long values)
- knowledge base isolation: tenant A's `knowledge.txt` must never reach tenant
  B's system prompt — assert against the recorded OpenAI request

**Acceptance**
- every cross-tenant attempt returns 401/403/404, never data
- no test can produce a row whose `client_id` differs from the route's
- the recorded OpenAI system prompt for tenant B contains no string unique to
  tenant A's knowledge base
- an enumeration attempt over plausible `client_id` values yields nothing
  without a key

---

## T5 — Message quota

Quota enforcement exists (`check_message_limit` runs before GPT). What is not
defined is what happens at the boundary, and that is what a customer
experiences.

**APPROVAL GATE.** Answer these in writing before touching code:
- what the user sees when the limit is hit — a normal-looking reply, an error, a
  silent stop?
- does the business owner get told, and how?
- does the reset happen on the calendar month or the billing anniversary?
- do failed messages, retries and short-circuited (non-GPT) turns count?
- what happens to a booking that is mid-flow when the quota runs out?

**Acceptance**
- message 2000 succeeds, 2001 hits the defined behaviour, on the Starter limit
- the same for 5000/5001 on Professional
- the counter does not increment on requests that error before reaching GPT
- reset semantics are tested with a clock the test controls, not a real date
- quota is per `client_id` and cannot be exhausted by one tenant on behalf of
  another
- the defined behaviour is written into BACKEND-DECISIONS.md and matches what
  the pricing page says

---

## T6 — Calendar failure modes

The quiet killer. The bot confirms, the DB row is written, the calendar write
fails after retries, the row is kept, nobody is told. The realistic trigger is a
revoked or expired Google token — at which point every booking silently vanishes
from the client's calendar while the bot keeps confirming.

**In scope**
- revoked/expired token
- timeout on availability fetch (8s) and on event creation
- generic 500 from Google
- token refresh failure

**APPROVAL GATE.** Propose the surfacing mechanism before building it. Options
worth weighing: fail the booking outright, keep the row but mark it
`calendar_sync_failed` and email the business, or a health flag on the client
record. Argue for one. Cheapest thing that a business owner actually notices
wins.

**Acceptance**
- in no failure mode does a customer receive a confident confirmation for a
  booking that reached neither calendar nor a visible failure signal
- availability-fetch failure falls back to "no slots" without crashing (existing
  behaviour, keep it) and is logged distinguishably from "genuinely no slots"
- a revoked token produces something the business owner sees
- retry count and backoff are asserted, not assumed

---

## T7 — Retention and log hygiene

This task produces the numbers the privacy policy will state. **No legal text is
written before this task is done.** Publishing "12 months" before the deletion
job exists is a promise broken on day one.

**In scope**
- confirm whether `cleanup_usage.py` runs in production at all, or is a file that
  merely exists
- a deletion job covering `Appointment` and `ChatSession` rows, with a concrete
  retention period
- log rotation and a retention period for `logs/*.log`
- stop logging raw customer messages at INFO; gate behind DEBUG or redact
- Railway log retention — find out what it is, record it

**APPROVAL GATE.** Propose retention periods before implementing. Note that an
appointment has an operational life (the business may want history) and a legal
life (we are a processor and should not keep it longer than needed). Those may
be different numbers. Bring both.

**Acceptance**
- the job runs on a schedule, and there is a test proving rows past the cutoff
  are deleted and rows inside it are not
- a test proves a raw customer message does not appear in log output at default
  level
- log files rotate with a size or age cap
- BACKEND-FACTS.md is updated with the final numbers
- the manual GDPR-erasure endpoint still works and now covers sessions too

---

## T8 — Encryption at rest for tokens and SMTP credentials

The code comment says "encrypted in production!". It is not true. Either make it
true or delete the comment — but a DB leak currently exposes every connected
client's calendar access and the ability to send email as them.

**In scope**
- `client.google_token`, SMTP credentials
- key management: where the encryption key lives, how it is rotated, what
  happens on Railway restart
- migration that encrypts existing rows

**APPROVAL GATE.** Propose the key-management approach before implementing. An
encryption key sitting in the same env as the DB URL is theatre; say so if that
is what is proposed and explain what it does and does not protect against.

**Acceptance**
- new writes are encrypted
- existing rows migrated
- decryption failure is handled explicitly, never silently returning a broken
  credential
- the false comment is gone
- no key material in logs, in the repo, or in `.env.example` as a real value

---

## T9 — Repo and doc truth-up

Small, last, cheap.

**In scope**
- `data/*.txt` added to `.gitignore`
- delete untracked debug artifacts: `debug_cal_load.txt`, `diagnostic_full.py`,
  `test_flow.py`, `test_msg.json`, `test_name_fix.py`, `test_scenarios.py`
- `BOOKING_MEMORY_FIX.md` — keep as history, add a header noting the
  `[PROGRAMARE:]` mechanism it describes is now dead
- `CLAUDE.md` — fix the two false claims: sessions are DB-persisted with a 1h
  TTL, not in-memory 30 min; appointments are not created via `[PROGRAMARE:]`
- confirm `CORS_ORIGINS` has a real production value

**Acceptance**
- `git status` clean of debug artifacts
- `git check-ignore data/whatever.txt` returns the path
- every statement in `CLAUDE.md` is verifiable against current code
- `pytest -q` green

---

## Parked, deliberately

| Item | Why parked |
|------|------------|
| Drop `customer_phone` column | Decided (D10): field is dropped, not collected — confirmation message states the business phone instead. Needs a migration to drop the column; do NOT write it yet — do it alongside T9. |
| Stripe integration | Launch blocker, different work stream |
| Railway EU region migration | Ops task, not code |
| OpenAI DPA / zero-data-retention | Procurement, blocks the legal text but not this roadmap |
| Reminder emails | Not sold, not promised, not built |
| Business tier / multi-calendar | Product, not hardening |
| Provision `credentials/credentials.json` onto the server out of band on every fresh deploy | Deploy-time task, not code — the file is `.gitignore`d and must be manually placed on the server, or Google Calendar auth fails entirely at startup. See BACKEND-FACTS.md §7. |
