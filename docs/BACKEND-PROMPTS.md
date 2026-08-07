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
