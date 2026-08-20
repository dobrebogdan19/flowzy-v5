# BACKEND-ROADMAP.md

Ordered by what hurts a paying customer first, with one exception: the test
harness (T1) comes early because everything after it is unprovable without
it. **[CORRECTED 2026-08-17]** "Ten tasks" is stale — T0.5-T0.8 and T7.5-T7.6
were added later; count the headings, don't trust this line.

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
- key never appears in any log line or any HTTP response. **[CORRECTED
  2026-08-17]** the original wording ("...except the client-creation
  response, once") referenced an endpoint that does not exist in this
  codebase — closed by D7: clients are only ever created via folder sync,
  never surfaced over HTTP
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

## T0.5 — Green suite

**Why.** 26 pre-existing failures make "no new failures introduced"
(BACKEND.md §8, definition of done) unverifiable as a baseline. Everything
after this is unprovable while the baseline is red.

**In scope**
- `session_service.py::get_booking_state()`: implement properly — JSON
  handling on read, `json.dumps` on write, partial-state defaults-merging,
  migration of an old day-dict-format row, unknown-phase reset to idle. The
  contract is in `BOOKING_MEMORY_FIX.md`. Clears the 7 `TestGetBookingState`
  failures.
- The stale email-overwrite test
  (`TestExtractAllFields::test_does_not_overwrite_existing_email`): update
  the assertion. Per BACKEND.md §4, argue in writing why the original
  assertion was wrong before changing it — that written argument is what
  becomes D8 in BACKEND-DECISIONS.md; D8 does not exist yet, this task is
  what creates it.
- The 12 `ai_service.py` failures for unwritten per-field instruction text
  (`TestOneFieldAtATime`, `TestBugFix2AvailableDaysInInstruction`): mark
  `xfail(strict=True)`, each with a reason string naming T0.6. `strict=True`
  is what makes them fail loudly the moment T0.6 makes them pass, forcing
  the mark's removal rather than letting it rot silently. This policy is
  recorded as D9 in BACKEND-DECISIONS.md — D9 does not exist yet either;
  this task is what creates it.
- The 6 old-or-wrong failures: 3 assert 403 where the route deliberately
  returns 404 (`app/routers/appointments.py:115-117`); 1 missing
  `X-Admin-Key`; 1 rate-limit headers; 1 `test_delete_customer_data`
  (KeyError), still uninvestigated. For each, argue in writing whether the
  test or the code is wrong.

**Out of scope**
- writing the per-field instruction text itself — that is T0.6
- any change to `chat.py`
- any change to application behaviour — if a "6 old-or-wrong" investigation
  concludes the *code* is wrong, that is a finding for BACKEND-STATE.md, not
  a fix made in this task

**Note.** The suite currently takes over 5 minutes and the process does not
exit on its own after finishing (Session 1 Findings, BACKEND-STATE.md). Not
T0.5's job to fix — budget for it.

**Acceptance**
- `pytest -q` green, with xfails counted and listed
- every assertion change has a written justification in
  BACKEND-DECISIONS.md (D8 at minimum)
- no test deleted or skipped
- the `xfail` marks name T0.6 in their reason strings

**Verify**
```
pytest -q
pytest -q -rX     # list xfails explicitly
```

---

## T0.6 — Per-field booking instruction text

**Why.** `_build_booking_instruction()` branches on phase and language but
contains no per-field text, so GPT phrases each question itself. That is why
the greeting repeats identically and why an email change happens silently
(see T0.7). The state machine underneath is implemented and correct
(BACKEND.md §3) — this task is about what the bot says, not how it decides.

**APPROVAL GATE, and it is the strongest one in this roadmap.** The Romanian
wording is supplied by Dobre. Do not write, invent, translate or improve
Romanian customer-facing text. Wait for the table.

**In scope**
- per-field instruction text for service, name, email, day, time
- day and slot listing format
- the anti-invention constraint: the bot must never state a slot that is not
  in `day_slots`
- English equivalents, mirroring the supplied Romanian

**Out of scope**
- `chat.py`, the state machine, the short-circuits, any new short-circuit

**Acceptance**
- the 12 `xfail(strict=True)` tests from T0.5 now pass, and their marks are
  removed in the same session
- zero GPT calls on a clean booking (D5) still holds
- no wording appears in the code that was not supplied at the approval gate

---

### T0.6's ad hoc follow-ups (T0.6b/c/d/e)

None of these four were originally roadmap rows — each was added mid-stream
as a direct, same-numbering-family follow-on to what the previous one found.
Recorded here so this file stops being a map with four done tasks missing
from it.

- **T0.6b** (Session 8, DONE) — moved the approved wording table into
  `generate_booking_message()`, the function customers actually read (T0.6
  itself only touched the unreachable `_build_booking_instruction()`).
- **T0.6c** (Session 9, DONE) — full customer-facing string inventory across
  the repo, plus creation of `app/messages.py` as the single source of truth;
  rewired the 28 single-reachable-site strings into it.
- **T0.6d** (Session 14, DONE) — five day-request outcomes
  (`resolve_day_outcome()`/`build_day_outcome_message()`) replacing the
  silent day/time re-ask in the collecting phase; text-unified four divergent
  wording sites T0.6c catalogued; AFTER_BOOKING phone (D10); SC-CONFIRM's own
  email-correction gap. See D21/D22.
- **T0.6e** (Session 15, DONE) — day resolution now also runs in the
  scheduling phase (not just collecting); a reply to the bot's own
  AMBIGUOUS_SERVICE question is recognised via a pending-disambiguation
  state; a structural name floor (vowel + length) and a widened
  non-address-while-email-pending routing; a Python-only medical-advice
  deflection checked ahead of both GPT call sites. See D23/D24.
- **T0.6f** (Session 16, DONE) — a question naming a weekday/date is no
  longer misread as a day-change request, in both the collecting-phase
  day/time short-circuits and SC2's scheduling-phase day resolution; the
  name-rejection loop now explains on the third attempt before accepting on
  the fourth (reject, reject, explain, accept); the widget-config endpoint
  now prefers `greeting_template` over `welcome_message`; a repeated
  greeting mid-conversation uses a varied Python line; a services-question
  follow-up drops the redundant "Avem:" clause; the confirmation's email
  line reworded. See D25.

---

## T0.7 — Three observed conversation defects

Found by Dobre in manual runs through the real widget. Each needs a defined
behaviour before a fix.

1. Repeated greeting: greeting twice produces an identical reply. Locate
   where a greeting is handled and report whether this is a short-circuit or
   GPT.
2. Silent email change: when the visitor supplies a new email mid-flow, the
   change is stored with no acknowledgement. Needs an explicit confirmation
   line.
3. Business phone in the final confirmation, per D10 — the confirmation must
   tell the customer to call the business to reschedule, since the bot
   deliberately does not modify bookings. Check whether a phone field exists
   on `Client` and report; if it does not, that is a finding, not a column
   you add here.

**APPROVAL GATE.** Same as T0.6 — Romanian wording comes from Dobre.

**Out of scope**
- adding a phone column to `Client` if one does not exist — report it as a
  finding instead

---

## T0.8 — Repair migration 006

`alembic_version.version_num` is VARCHAR(32); revision id
`006_add_service_durations_to_clients` is 36 characters. The chain therefore
cannot run on any Postgres, including a local Docker one — verified this
session: SQLite does not enforce the VARCHAR(32) bound (which is why the
chain runs locally today), Postgres does.

**Why.** Not a production task. T1 requires a Postgres-capable harness
because `.with_for_update()` is a no-op on SQLite and the double-booking
guard cannot be proven otherwise (D2). T0.8 blocks T1.

**In scope**
- making the full chain 001→007 run clean on a local Postgres

**Out of scope**
- Railway, the production database, the EU region migration

**Acceptance**
- the whole chain applies to an empty local Postgres and `alembic current`
  reports `007`
- the migration is shown in full before anything is run (BACKEND.md §4)

**Sequencing note.** Production is still SQLite on an ephemeral
filesystem — this task does not change that and does not touch production.

---

## T0.8a — Fix the test-suite process-exit hang and SQLite flakiness

**Status: done (Session 18 diagnosis, Session 20 implementation).** Not
originally a roadmap task — added retroactively here per T0.8c's own
instruction, so this map stops omitting work that actually happened.

**Why.** Two Findings open since 2026-08-07 (`pytest -q` never exits after
printing its summary; intermittent `sqlite3.OperationalError: no such
table` on full-suite runs) turned out to share one root cause: a
process-lifetime `app/database.py` engine, reached directly by three routes
that bypass the test suite's `get_db` override, never disposed because the
test client's `ASGITransport` never triggers FastAPI's lifespan. Left
un-investigated, T1's Postgres harness would have been built on a
foundation that both hangs and races, with every future failure carrying
two possible explanations.

**In scope.** Diagnosis (Session 18, read-only) then a test-infrastructure-
only fix (Session 20): `tests/conftest.py`'s `client` fixture now
monkeypatches `app.database.AsyncSessionLocal` to the test's own engine,
plus a session-teardown fixture that unconditionally disposes the
module-level engine as defence in depth. See D27 for the full argument.

**Out of scope.** Anything under `app/` or `main.py` — the underlying DI
inconsistency in those three routes is a real code smell, noted in D27, but
deliberately not touched here.

**Acceptance — met.** Proved, not assumed: `EXIT:` now appears after every
full run; 5 of 5 consecutive full runs came back clean at exactly `2
failed, 515 passed, 3 skipped`; zero leaked `pytest` processes verified
between runs.

---

## T0.8b — Confirmation email is Romanian-only

**Why.** `email_service.py:71-83` (default body) and `:125-128` (default
subject) have no `if language == "en"` branch anywhere in `EmailService` —
confirmed by reading the whole file (BACKEND-STATE.md, T0.6c Phase 1
inventory). A customer of an English-configured client books successfully,
gets an English chat confirmation, and then receives a Romanian
confirmation email. Per-client override via `client.email_template` exists
but doesn't help — a client who never set a custom template still gets the
hardcoded Romanian default regardless of `widget_config.language`.

**In scope, first step only.** Report the cost of adding an English branch
before implementing it: whether the per-client `email_template` override
mechanism needs a language-keyed shape too, whether `send_reminder()`
(currently dead code — see BACKEND-ROADMAP.md's Parked table) should be
fixed at the same time or left alone, and whether any client currently
relies on the Romanian-regardless-of-language behavior.

**Out of scope.** Implementing the English branch itself, until the cost
report is reviewed.

---

## T0.8c — Mock SMTP in the test suite

**Status: done (Session 21).**

**Why.** T0.8a Phase 2 (Session 20) found three tests send real email
through real, locally-live Gmail credentials on every full-suite run —
a determinism problem (a suite that makes network calls fails for reasons
unrelated to the code), not a credential leak (nothing was ever committed —
verified). T1's own design requirements already state the SMTP fake never
opens a socket; this task is the down payment on that requirement.

**In scope.** `tests/conftest.py` only — an `autouse=True` fake on
`smtplib.SMTP`/`SMTP_SSL` (not `EmailService`, see D28), so
`EmailService`'s own retry/exception-handling code still runs for real. A
`sent_emails` fixture records every send (`to`/`subject`/`body`) and can
simulate a failed send (`.raise_on_send`) for a future test to assert on —
built for T1 to inherit, not rewrite. Also: a clean runtime re-measurement
now that SMTP no longer hits the network.

**Out of scope.** Anything under `app/` or `main.py`. Fixing the SMTP
credential/design question itself (still a Finding, not a task). Chasing
the full-suite runtime slowdown beyond the one check the task specified —
it turned out not to be SMTP (verdict (b) — runtimes stayed at 188–209s
with SMTP faked); root cause remains open.

**Acceptance — met.** Zero real `smtplib.SMTP.connect()` calls across all
520 tests, proved with a temporary guard, not assumed. Baseline unchanged
(`2 failed, 515 passed, 3 skipped`). The three previously-real-emailing
tests pass identically. No test's assertions changed.

---

## T0.9 — Out-of-flow language audit

**Why.** T0.6 fixes what the bot says inside the booking flow. Everything
outside it — questions before a booking starts, off-topic turns mid-flow
(`_is_offtopic_collecting`), and anything no short-circuit recognises — is
governed by the general system prompt, which T0.6 does not touch. Two
registers in one conversation is a visible defect.

This is a read-and-report task, not a rewrite. The refusal behaviour already
exists and works.

**In scope**
- locate the general system prompt and report where it lives
- register check: it must address the customer as "dumneavoastră", matching
  T0.6. Report any informal phrasing found; do not change it yet
- symptom questions: the existing refusal covers questions the bot does not
  know the answer to. It does not cover a question the bot believes it can
  answer — "mă doare măseaua de trei zile, e grav?" is about the business,
  so the refusal rule does not fire, and GPT may answer from general
  knowledge. For a dental or aesthetic clinic that is medical advice from a
  chatbot. Report whether anything in the prompt prevents it
- report whether the prompt forbids: inventing prices or services absent
  from the knowledge base, promising or implying appointment slots, and
  claiming the bot can modify or cancel an existing booking (D10 — it
  cannot)

**Out of scope**
- `_build_booking_instruction()` and everything in T0.6
- `app/routers/chat.py`
- writing new Romanian text — any wording gap found is reported to Dobre,
  who supplies the text

**Acceptance**
- a written report of what the general prompt does and does not currently
  constrain
- each gap listed as a separate finding in BACKEND-STATE.md
- no text changed in this task

---

## T0.10 — Turn classification: questions, retractions, language coverage

**Why.** A message arriving mid-flow is currently assumed to be a field
value. Everything that is not — a question, a retraction, an abort — is
handled late, inconsistently, or not at all. This task fixes how a turn is
classified, once, rather than adding another special case each time one is
found.

Confirmed defect (verified in the widget by Dobre, and traced in code):
field extraction runs at `chat.py:317`; the off-topic detector runs at
`chat.py:1126`, roughly 800 lines later, and is short-circuited by
`and not extracted`. So "cat costa detartrajul?" while the bot awaits the
SERVICE field sets `service = "detartraj"` and advances, never recognising
the message as a question. The customer asked a price and got booked.

**APPROVAL GATE, before any code.** Bring:
- the classification order you propose, as a short ordered list
- for each of items 2, 3 and 5 below, the current behaviour and the
  proposed behaviour
- the language-coverage table from item 4
- what could regress, specifically: which existing short-circuits stop
  firing if classification moves earlier

Romanian customer-facing wording comes from Dobre, as in T0.6. Wait for the
table.

**In scope**
1. Ordering. Classify the turn before extracting from it. A message
   recognised as a question must not have its field value harvested as if
   it were an answer. Report the minimum change that achieves this — do
   not restructure the handler.
2. Retraction without replacement. "nu mai vreau detartraj" with no
   substitute is not an abort, not a negation of a confirmation, and not a
   new value, so nothing currently handles it. Expected behaviour: clear
   that one field, keep every other field already collected, re-ask for
   the cleared one. Do not restart the booking.
3. Service change WITH replacement. `chat.py:274-303` claims to handle
   this. Verify it actually does, end to end, and report. If it works, it
   stays untouched and gains a test.
4. Language coverage audit. Every Python detector that matches Romanian
   keywords must be checked for its English equivalent, since clients run
   in both languages. At minimum: `_is_abort`, `_is_negation`,
   `_is_simple_affirmation`, `_is_offtopic_collecting`, and the
   azi/mâine/poimâine/răspoimâine short-circuits (`chat.py:384-520`). For
   each, report which languages it covers today. Where a language is
   missing, that is a defect, not a feature request.
5. Answering from the knowledge base mid-flow. Once a question is
   correctly classified, the bot answers from that client's knowledge base
   — briefly — and re-asks the current field IN THE SAME MESSAGE, so the
   flow is never handed back empty. The bot must not invent a price, a
   service, a duration or a slot that is not in the knowledge base. For
   dental and aesthetic clients it must not answer symptom questions at
   all; those go to the phone number.

**Out of scope**
- `_build_booking_instruction()` and everything in T0.6
- the general system prompt (T0.9)
- the booking state machine's phases and transitions

**Acceptance**
- a question naming a service does not set that service
- a question mid-flow is answered and the current field is re-asked in one
  message
- `awaiting_field` is unchanged after a question is answered
- a retraction clears one field and preserves the rest
- a service change with a replacement still works
- every detector covers both RO and EN, proven per detector by test
- GPT call count is asserted in every test in this task — D5 must survive;
  a classification change that routes ordinary turns to GPT is a
  regression even if the conversation still reads well
- the three manual widget scenarios still pass

**Sequencing.** After T0.6 (so wording is settled) and T0.9 (so the general
prompt's constraints are known). Before T1 — T1's harness and T2/T3's
scenario suites both encode turn-handling behaviour, and encoding it before
this task is fixed means writing tests against a known defect.

---

## T1a — Harness API surface proposal (T1's approval gate)

**Why.** T1's own APPROVAL GATE ("show me the harness API surface... before
writing the rest") needs something concrete to approve, not an abstract
description reachable only by imagining the eventual code. This step exists
solely to produce that artifact so T1's gate can actually be cleared.

**In scope**
- reading the existing HTTP-driving tests and reporting their repeated
  boilerplate, with citations
- reporting exactly where the OpenAI and Google Calendar boundaries sit in
  the code, and whether each is reachable by monkeypatching or needs
  dependency injection
- proposing 2–3 concrete harness shapes, each with the same two example
  tests (a clean happy-path booking; a dirty mid-booking turn) written in
  full
- a recommendation, with reasoning, between the proposed shapes
- answering the backend-selection mechanism, monkeypatch-vs-DI per
  boundary, calendar-fake failure-mode surface, OpenAI fake
  script-exhaustion behaviour, and coexistence-with-existing-tests
  questions T1's design requirements imply

**Out of scope**
- writing any code — no `tests/harness/`, no fakes, no `conftest.py` change
- picking the shape — that is Dobre's decision, recorded as a D-entry when
  T1b implements it

**Acceptance**
- a written proposal Dobre can approve or redirect, per the process above
- no files changed except `docs/BACKEND-STATE.md` and this file

**Status: done, Session 23 — awaiting Dobre's shape choice.** See
`docs/BACKEND-STATE.md`'s Session 23 log entry for the full proposal.

---

## T1 — End-to-end test harness

**Why.** 314 tests pass and not one drives a message through
`POST /api/chat/{client_id}`. The closest calls
`AppointmentService.create_appointment()` directly, skipping the router, the
state machine, the availability check, the calendar write and the email. The
untested part is exactly the part being sold.

T1's own APPROVAL GATE (below) was satisfied by **T1a**, a separate
proposal-only step — see above. Dobre approved T1a's hybrid shape; T1
itself (implemented as "T1b" in conversation, Session 24) is done.

**Status: done, Session 24.** `tests/harness/` built per the hybrid shape;
one proof test; `FLOWZY_TEST_DB_BACKEND` selection verified both ways
(container up and down); zero real network calls proved. See D29 in
`docs/BACKEND-DECISIONS.md` and `docs/BACKEND-STATE.md`'s Session 24 log
entry for the full account, including two Findings (the calendar
dual-import-binding gap, and every calendar call site catching bare
`except Exception`).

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

## T1.5 — Rewrite chat.py

**Why.** `app/routers/chat.py` has 29 distinct `ChatResponse(` return sites.
T0.6c's Phase 1 inventory (BACKEND-STATE.md) found seven independent
hand-rolled constructions of "what time on {day}?", four independent and
mutually-inconsistent constructions of "that time is taken," and three
live sites all separately building "Perfect! Să confirm: ... Este totul
corect?" None of them share a canonical path. Across T0.6, T0.6b and
T0.6c, three consecutive sessions each delivered the business owner's
approved wording somewhere that turned out to be unreachable, because
there was no single place "the thing GPT — or Python — says next" lived.
`app/messages.py` (T0.6c) gives the *strings* one home; this task is what
gives the *control flow* one, so a wording fix only has to happen once.

**In scope.** A structural rewrite of the booking-turn handling in
`chat.py` — collapsing the duplicate constructions T0.6c catalogued into
single code paths, each sourcing its text from `app/messages.py`.

**Out of scope.** Changing the field order, the state machine's phases, or
any short-circuit's actual decision logic — this is a reachability and
duplication fix, not a behavior change. Wording decisions belong to
T0.6d, not this task.

**Explicitly gated behind T1.** Without T1's end-to-end harness, a
rewrite of a 1400-line file with this much conditional logic and close to
zero existing test coverage on the exact turns it handles is a gamble, not
engineering — there is currently no automated way to prove the rewrite
preserves every short-circuit's behavior turn-for-turn.

**APPROVAL GATE.** Propose the restructuring approach — e.g. a per-phase
dispatch table, an explicit turn-classification step before any
extraction (this may overlap with T0.10's work and should be sequenced
against it) — before writing code.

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

**Scope expanded per D13.** Conversation retention is now a decided number —
30 days from creation — not an open question for this task to propose. T7
must implement and enforce it, not merely propose a period for `ChatSession`
rows. See D13 in BACKEND-DECISIONS.md.

**In scope**
- confirm whether `cleanup_usage.py` runs in production at all, or is a file that
  merely exists
- a deletion job covering `Appointment` and `ChatSession` rows; `ChatSession`
  retention is fixed at 30 days from creation per D13, `Appointment` retention
  is proposed at the APPROVAL GATE below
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

## T7.5 — Job scheduler

**Why.** Blocks the 24h appointment reminder, the monthly frequent-questions
report, and later the Business-tier one-click confirmation. None of those can
be built without it. See D14 in BACKEND-DECISIONS.md.

**Sequencing.** Strictly after the Postgres migration is complete — a
scheduler that persists its state cannot run on an ephemeral SQLite file. See
D14.

**In scope**
- choosing the scheduling mechanism (see APPROVAL GATE)
- scheduled jobs must survive process restarts — a redeploy must not lose
  pending work
- scheduled jobs must not double-fire — the same job must not execute twice
  for the same target

**Out of scope**
- implementing any of the jobs themselves

**APPROVAL GATE.** The application is a single gunicorn service with no
separate worker process and no queue. Do not select an approach — enumerate
the candidate approaches with their trade-offs given that constraint,
including what each requires in terms of new infrastructure, and stop for
approval.

**Acceptance**
- a scheduled job's due state survives a process restart
- a test proves the same job does not fire twice for the same target
- the chosen mechanism is approved in writing before implementation begins

---

## T7.6 — Missed-lead alert

Professional tier only. Independent of T7.5 — it hooks onto the existing
hourly session-cleanup path rather than introducing scheduling.

**In scope**
- detecting, at cleanup time, a session that expired without producing a
  booking and had progressed far enough to have captured at least the
  service or the name
- an email to the business owner containing: which step of the booking flow
  the visitor stopped at, which fields the visitor had supplied, and the
  visitor's email address if one was given
- gating the alert on the client's plan being Professional

**Out of scope**
- everything in T7.5
- the monthly frequent-questions report

**Acceptance**
- a session that produced a booking never triggers an alert
- a session that captured nothing beyond the greeting never triggers an alert
- an alert is sent at most once per session, ever
- the alert is gated on the client's plan being Professional

**OPEN QUESTION (a).** Once D13 lands, sessions are no longer deleted at
expiry — they survive 30 days. An hourly pass over expired-and-unconverted
sessions will therefore match the same rows on every run for up to 30 days
unless something records "already alerted" per session. T7.6 needs that
marker (e.g. a flag or timestamp set at alert time) to fire once per session,
not once an hour for 30 days. This is a schema question for T7.6's design,
not something this documentation pass resolves.

**OPEN QUESTION (b).** Checked directly against the code: `main.py:70-73`
carries the comment "TODO: Add scheduler for backups, reminders, etc." and,
two lines below it, starts `cleanup_expired_sessions()`
(`app/routers/chat.py:62-71`) via `asyncio.create_task()`. That function is a
real periodic background loop — `while True: ... await asyncio.sleep(3600)` —
not something invoked lazily on incoming requests. The TODO comment refers to
a general-purpose scheduler that does not exist yet (that gap is T7.5); it
does not mean this hourly loop is fake. So T7.6's premise — that it is
independent of T7.5 — holds: this loop already runs today, unconditionally,
without T7.5 existing.

**OPEN QUESTION (c).** `Procfile` and `railway.json` both set
`gunicorn main:app -w 4 -k uvicorn.workers.UvicornWorker ...` — 4 workers,
1 Railway replica (`numReplicas: 1`), so 4 worker processes today.
`cleanup_expired_sessions()` is started with `asyncio.create_task()` inside
the application process (`main.py:72-73`), so each of the 4 workers runs its
own independent hourly loop against the same database. With no coordination
between workers, a naive T7.6 implementation would match the same expired,
unconverted session in up to 4 separate loops and send the missed-lead alert
up to 4 times for one visitor. Not solved here — this is a T7.6 design
question, alongside (a).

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
| Monthly frequent-questions report (Starter) | Blocked by T7.5 (job scheduler) and D13 (30-day conversation retention — the report needs a month of rows to summarize). |
| Multi-calendar and per-specialist routing (Business) | Blocked by a schema change — the current data model assumes exactly one calendar per client. |
| One-click confirmation 48h before the appointment (Business) | Blocked by T7.5 (job scheduler). |
| Rate-limit message (`usage_service.py:166,176`), spam-detection message (`usage_service.py:279`), and the global 500 handler (`main.py:504-515`) are English-only and customer-visible | Lower priority than T0.8b's confirmation-email gap — these are edge-case paths (rate limiting, spam, unhandled crash), not the main booking flow. Found during T0.6c's Phase 1 inventory. No task owns this yet. |
