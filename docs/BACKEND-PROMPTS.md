# BACKEND-PROMPTS.md

Paste these into Claude Code as written. English on purpose — Claude Code reads
the repo in English.

---

## Session opener — every session, no exceptions

```
Read docs/BACKEND.md, docs/BACKEND-ROADMAP.md and docs/BACKEND-STATE.md before
doing anything else. Read only those three.

Do not re-recon the repository. Section 3 of BACKEND.md contains the verified
system facts. If you believe one of them is wrong, say so before proceeding
rather than re-deriving the whole map.

Then tell me, in under ten lines:
- which task you are about to work on
- what its scope and out-of-scope boundaries are
- whether it has an APPROVAL GATE and what you will bring me at that gate
- anything in BACKEND-STATE.md that blocks it

Do not write code yet. Wait for my go.
```

---

## Session closer — every session

```
Stop making changes.

Update docs/BACKEND-STATE.md: task status, session log entry, anything you
noticed that was out of scope, anything parked.

If you made a decision rather than followed one, add an entry to
docs/BACKEND-DECISIONS.md using the template at the bottom of that file.

Then give me the end-of-session report in the exact format from section 9 of
docs/BACKEND.md. Nothing before it, nothing after it. Do not commit.
```

---

## T0 — Authenticate the appointment read endpoints

```
CONTEXT
This is the SomehowAI backend (FastAPI, async SQLAlchemy, multi-tenant).
Tenant identity is `client_id`, a public slug that appears in the widget
embed HTML on every client's public website. It is not a secret.

PROBLEM
GET /api/appointments/{client_id}, /api/appointments/{client_id}/today and
/api/appointments/{client_id}/upcoming currently have no authentication.
Anyone who reads a client's page source can retrieve that business's full
appointment list including customer names, emails, phones and times.
By contrast, app/routers/clients.py correctly gates equivalent endpoints
behind verify_admin_key.

TASK
Add per-client API key authentication to the appointment read endpoints.

1. Add an `api_key` column to the Client model: string, unique, indexed,
   nullable=False. Generate with secrets.token_urlsafe(32).
2. Write a migration that adds the column and backfills a unique key for
   every existing row. Check the repo's actual migration mechanism first -
   do not assume Alembic.
3. Ensure the client-folder sync on startup generates a key for any client
   that lacks one, and never overwrites an existing key.
4. Add a FastAPI dependency `verify_client_key` that reads an
   `X-Client-Key` header, looks up the Client by the path `client_id`, and:
   - returns 401 if the header is missing or malformed
   - returns 401 if no client matches the path client_id
   - returns 403 if the header value does not match that client's api_key
   - compares using secrets.compare_digest, not ==
5. Apply it to the three appointment read endpoints. The existing global
   admin key must continue to work as an override on these endpoints.
6. Do NOT change the cancel/complete endpoints' existing cross-tenant
   guard. Add the new dependency alongside it, do not replace it.
7. Do NOT touch /api/chat/{client_id} or /api/widget-config/{client_id} -
   those are called from the browser and must stay public.

TESTS
Add tests that fail if this protection is ever removed:
- no header -> 401
- unknown client_id -> 401
- valid key belonging to client A used against client B's path -> 403
- correct key -> 200 and returns only that client's appointments
- global admin key -> 200

CONSTRAINTS
Never log the api_key value. Do not print it in responses except in the
client-creation endpoint response, once, at creation time.
Run the full existing test suite and report anything that breaks.

OUTPUT
List every file you changed and why. Show me the migration before running it.
```

---

## T0.5 — Green suite

```
CONTEXT
SomehowAI backend. `pytest -q` currently reports 26 failed, 299 passed, 3
skipped — this is the current baseline, not a new regression. Per
docs/BACKEND.md §8, "no new failures introduced" is the definition of done
for every task after this one, which is unprovable while the baseline itself
is red.

PROBLEM
The 26 failures break into three groups:
1. 7 in tests/test_collected_hint.py::TestGetBookingState — testing
   behaviour app/services/session_service.py::get_booking_state() does not
   implement: invalid-JSON handling, defaults-merging for a partial state,
   migration of an old day-dict-format row, reset-to-idle for an unknown
   phase. The contract for what it should do is in BOOKING_MEMORY_FIX.md.
2. 12 in tests/test_collected_hint.py (TestOneFieldAtATime,
   TestBugFix2AvailableDaysInInstruction) — testing per-field instruction
   text that app/services/ai_service.py::_build_booking_instruction() does
   not yet produce. Writing that text is T0.6, not this task — Romanian
   wording is supplied by Dobre, not invented by you.
3. 1 stale test
   (TestExtractAllFields::test_does_not_overwrite_existing_email) and 6
   failures that are old or simply asserting the wrong thing: 3 expect 403
   where app/routers/appointments.py:115-117 deliberately returns 404 on
   cross-tenant cancel/complete; 1 calls GET /api/usage/{client_id} without
   the X-Admin-Key it has required since before T0; 1 rate-limit-headers
   test; 1 test_delete_customer_data failing with a KeyError, not yet
   investigated by anyone.

TASK
1. Implement get_booking_state() per the BOOKING_MEMORY_FIX.md contract.
   Clears group 1.
2. For group 2, do NOT write the instruction text. Mark each of the 12
   tests xfail(strict=True), with a reason string that names T0.6 (e.g.
   "unimplemented until T0.6 — per-field booking instruction text").
   strict=True means the mark itself fails the moment the test starts
   passing, so it can't silently rot once T0.6 lands.
3. For the stale email-overwrite test: read what it asserts and what the
   code does, and write down, in your own words, why the original assertion
   is wrong, before changing it. This written argument becomes decision D8
   in docs/BACKEND-DECISIONS.md — it does not exist yet; you are creating
   it.
4. For each of the 6 old-or-wrong failures: investigate and write down
   whether the test or the application code is wrong, with your reasoning.
   Where the code is what's wrong, do NOT fix it — write it into the
   Findings section of docs/BACKEND-STATE.md instead and leave the test
   failing or xfail'd, referencing that finding. Only change tests you've
   concluded are themselves wrong.

CONSTRAINTS
Per docs/BACKEND.md §4: no deleting or skipping a test, no weakening an
assertion without the written argument above, no touching chat.py, no
change to application behaviour. The suite takes over 5 minutes and the
process does not exit on its own when it's done (known, pre-existing,
documented in BACKEND-STATE.md Findings) — that's expected, not something to
chase.

OUTPUT
pytest -q output with xfails counted. For each of the 26 original failures,
say whether it became xfail, was fixed, or was flagged as a code-side
finding, and why. List the BACKEND-DECISIONS.md entries you added (D8 at
minimum; D9 for the xfail-strict policy).
```

---

## T0.6 — Per-field booking instruction text

Not written yet, on purpose. The Romanian customer-facing wording table has
to come from Dobre before this prompt can say what the bot actually says —
writing it now would either leave the wording blank (useless) or invite
Claude Code to invent Romanian text, which T0.6's own approval gate forbids.
Ask for this prompt once that table exists.

---

## T0.7 — Three observed conversation defects

Same reason as T0.6: two of its three items (the silent-email-change
acknowledgement, the business-phone confirmation line) need Dobre's Romanian
wording at the same approval gate. Ask for this prompt once that table
exists.

---

## T0.8 — Repair migration 006

```
CONTEXT
SomehowAI backend, Alembic migrations 001-007. alembic_version.version_num
is VARCHAR(32). Revision id "006_add_service_durations_to_clients" is 36
characters — 4 over the column width. SQLite does not enforce VARCHAR length
so the chain runs locally without complaint; PostgreSQL does enforce it, so
the same chain cannot apply to any Postgres database, local Docker Postgres
included.

PROBLEM
T1 requires a Postgres-capable test harness — .with_for_update() is a no-op
on SQLite, so the double-booking guard (D2 in docs/BACKEND-DECISIONS.md)
cannot be proven any other way. Right now the migration chain itself blocks
standing up that Postgres database at all.

TASK
Make the full 001 through 007 chain apply cleanly to an empty local Postgres
database. The likely fix is renaming migration 006's revision id to
something under 32 characters and updating the down_revision references
that point to it in 006 and 007 — but confirm the actual chain and dependent
references before changing anything, don't assume.

CONSTRAINTS
This is local-only. Do not touch Railway, the production database, or the
EU-region migration question. Per docs/BACKEND.md §4, show me the migration
changes in full before running anything against any database, local
Postgres included.

OUTPUT
The diff for whichever migration file(s) changed. `alembic current` output
against the local Postgres showing `007` as head. Confirmation that the
existing local SQLite chain still applies cleanly too (a revision-id rename
must not break the already-applied SQLite chain).
```

---

## T0.9 — Out-of-flow language audit

Not written yet, on purpose. T0.9 is a read-and-report task — its output is
a list of gaps in the general system prompt (register, symptom questions,
invented prices/slots, the D10 modify/cancel claim), not a fix. Whether any
of those gaps need new Romanian wording, and what that wording is, is only
known after the audit reports which gaps are real. Writing a prompt now
would be prescribing a fix before the audit exists to say one is needed. Ask
for this prompt once T0.9's report is in.

---

## T0.10 — Turn classification: questions, retractions, language coverage

Not written yet, on purpose. T0.10 has its own approval gate — the
classification order, the item 2/3/5 behaviour tables, and the RO/EN
language-coverage table — and any Romanian customer-facing wording it needs
comes from Dobre, same gate as T0.6. Ask for this prompt once that gate is
cleared.

---

## T1 — End-to-end test harness

```
CONTEXT
SomehowAI backend, FastAPI + async SQLAlchemy. 314 tests currently pass but
none of them drive a chat message through the real HTTP route. The closest
test calls AppointmentService.create_appointment() directly, bypassing the
router, the booking state machine, the availability check, the calendar
write and the email send. The booking state machine is
idle -> collecting -> scheduling -> done, with field order
service -> name -> email -> day -> time.

TASK
Build a reusable end-to-end test harness that exercises
POST /api/chat/{client_id} over real HTTP (httpx AsyncClient against the
ASGI app), with all external services replaced at their boundaries.

REQUIREMENTS

1. Fake OpenAI. Replace the AsyncOpenAI client, not the service that wraps
   it. The fake must be scriptable: a test provides an ordered list of
   canned completions, and the fake returns them in order and records every
   request it received (model, system prompt, message count, last message).
   If the code requests more completions than the script provides, fail the
   test loudly rather than returning a default. This matters because the
   design intent is that Python short-circuits handle most turns and GPT is
   only called for genuinely novel input - I want tests that can assert
   "GPT was never called during this booking".

2. Fake Google Calendar. Injectable object with controllable behaviour per
   test: available slots, empty slots, timeout, auth failure, generic 500.
   Records created events.

3. Fake SMTP. Records sent messages, never opens a socket.

4. A `conversation()` helper that lets a test write a whole exchange
   readably, e.g. send a message, assert on the reply text, assert on DB
   state, repeat. Returns the response and keeps the session across turns
   the same way a real widget does.

5. Fixtures that create two isolated tenants with their own clients/
   folder config and knowledge base, so isolation tests can reuse this.

6. Database: the harness must be able to run against PostgreSQL, not only
   SQLite. Production uses Postgres and the double-booking guard relies on
   .with_for_update(), which SQLite ignores - so SQLite-only tests cannot
   exercise the real locking path. Use testcontainers or a
   docker-compose-provided Postgres, whichever is simpler in this repo, and
   make the DB backend selectable. Mark any test that requires row locking
   as Postgres-only.

7. One proof test using the harness: a full happy-path booking from first
   message to a row in the appointments table, a recorded calendar event and
   a recorded email.

CONSTRAINTS
Do not modify application code to make it testable unless there is no
alternative. If a boundary is not injectable and you need to change
production code, stop and explain the specific change you need and why,
before making it.
Do not weaken or delete any existing test.

OUTPUT
Show me the harness API surface (the helpers a test author would use)
before you write the rest, and tell me which boundaries you had to patch
by monkeypatching versus dependency injection.
```

---

## T2 through T9

Not written yet, on purpose. Their exact shape depends on the harness API that
comes out of T1 — writing them now would produce prompts that reference helpers
that do not exist. Ask me for the next prompt when the previous task is marked
done in BACKEND-STATE.md.

---

## Approval-gate prompt

Use this when Claude Code reaches a gate and you want the decision framed
properly rather than a wall of options.

```
This is an APPROVAL GATE. Do not write implementation code.

Give me:
- the two or three genuinely different options, not variations of one
- what each costs, in complexity and in things that can go wrong later
- which one you recommend and why
- what would have to be true for your recommendation to be wrong

Under 400 words. I will pick, and then you build exactly what I picked.
```

---

## When a session goes sideways

```
Stop. Do not make further changes.

Tell me: what you changed, what is currently broken, and what you believe the
cause is. Then propose the smallest possible revert or fix.

Do not attempt a rewrite. Do not touch files outside the current task. Do not
"try one more thing".
```

---

## When something fails three times

```
That is three attempts. Per section 7 of docs/BACKEND.md, stop here.

Write me: the symptom, each hypothesis you tried and what actually happened,
and what you now believe is true. Then add it to Findings in
docs/BACKEND-STATE.md and revert to the last working state.

Parking this with a clear description is the correct outcome. Do not attempt
a fourth variation.
```

---

## When Claude Code proposes scope creep

```
That is out of scope for <Tn>. Write it into the Findings section of
docs/BACKEND-STATE.md and continue with the task exactly as specified.
```

---

## When a test suddenly passes and you do not trust it

```
Prove it.

Break the thing the test is supposed to catch - deliberately, temporarily -
and show me the test failing. Then restore and show it passing. If the test
passes in both states, it tests nothing and you will rewrite it.
```

---

## Mid-task drift check

Use when a session has run long and you can feel it wandering.

```
Re-read the scope and out-of-scope lists for <Tn> in docs/BACKEND-ROADMAP.md.

Then list every file you have touched this session and mark each one IN SCOPE
or OUT OF SCOPE. Revert everything marked out of scope. Be honest - I would
rather know now than find it in a diff.
```

---

## Final audit, after T9

```
Read docs/BACKEND.md section 1 - the three properties that must be true and
provable.

For each one, point me at the specific test that proves it. Not the code that
implements it - the test that would fail if it stopped being true.

If any of the three has no such test, say so plainly. Do not write a new test
right now; I want the honest inventory first.
```
