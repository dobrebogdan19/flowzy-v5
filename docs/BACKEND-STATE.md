# BACKEND-STATE.md

Memory between sessions. Claude Code updates this at the end of every session,
before writing the report. If this file is stale, the next session starts blind.

Append. Do not rewrite history. Do not delete entries.

---

## Current position

**Active task:** T0.6 — Per-field booking instruction text (blocked on
Dobre's Romanian wording table, the strongest approval gate in the roadmap).
T0.5 is done as of this session.
**Last session:** Session 5 — 2026-08-17 — T0.5 (green suite). See the
Session 5 log entry below for the full breakdown.
**Baseline (established Session 5, T0.5):** `pytest -q` → **2 failed, 311
passed, 3 skipped, 12 xfailed.** The 2 failures are expected and named —
`test_production_ready.py::TestRateLimiting::test_rate_limit_headers` and
`test_api.py::TestGDPREndpoints::test_delete_customer_data` — both are code
defects argued and left red per BACKEND.md §4 (see Findings below and D9's
neighbours D15/D16 for the tests that *were* fixed this session). Every later
task's "no new failures introduced" (BACKEND.md §8) is measured against
these exact numbers, not against zero. If a future `pytest -q` shows failures
beyond these two named ones, that is a regression; if it shows fewer (i.e.
one of these two gets fixed by a task scoped to touch that code), update this
line.
**Blocked on:** nothing for T0 or T0.5 (both done). T0.6/T0.7 blocked on
Dobre's Romanian wording table. T1 is still blocked behind T0.8
(Postgres-capable migration chain).

**T0 — done.** Migration 007 has been run against the **local dev database
only** (`alembic current` → `007_add_api_key_to_clients (head)`, verified
this session) — **it has not been run in production.** Per-client key auth
verified working locally: 8 clients in `data/flowzy.db`, 8 distinct
`api_key` values (verified this session by querying the `clients` table
directly). Production still needs migration 007 run and the same
verification repeated there before this is truly done end-to-end.

---

## Task status

| Task | Status | Session | Notes |
|------|--------|---------|-------|
| T0 | done | Session 1 (code), Session 3 (verified done) | migration 007 run on local dev DB only, NOT production; 8/8 local clients have distinct api_keys, verified Session 3 |
| T0.5 | done (2 tests intentionally left red — code defects, not test bugs; see Findings) | Session 5 | `get_booking_state()` implemented (JSON parse/dump, defaults-merge, day-dict migration, unknown-phase reset); 12 ai_service tests marked xfail(strict=True) citing T0.6 (D9); email-overwrite test fixed (D8); 403->404 x3 fixed (D15); missing admin-key header fixed (D16); rate-limit-headers and GDPR-message-KeyError left red per BACKEND.md §4 (no fixing code to pass a test) |
| T0.6 | not started | Session 4 (added) | approval gate on Romanian wording table (strongest gate in the roadmap) — Dobre supplies the text |
| T0.7 | not started | Session 4 (added) | approval gate on Romanian wording table, shared with T0.6 |
| T0.8 | not started | Session 4 (added) | blocks T1; local-only, migration 006's revision id is 36 chars against a VARCHAR(32) column, verified Session 4 |
| T0.9 | not started | Session 5 (added) | read-and-report only, no rewrite; audits the general system prompt outside the booking flow (register, symptom questions, invented prices/slots, D10 modify/cancel claim) |
| T0.10 | not started | Session 6 (added) | approval gate on classification order, item 2/3/5 behaviour tables, RO/EN language-coverage table, and regression list; sequenced after T0.6 and T0.9, before T1 |
| T1 | not started | — | approval gate on harness API surface; also now blocked on T0.5 (green baseline) and T0.8 (Postgres-capable migration chain) |
| T2 | not started | — | |
| T3 | not started | — | approval gate on the 12-scenario behaviour table |
| T4 | not started | — | |
| T5 | not started | — | approval gate on quota boundary behaviour |
| T6 | not started | — | approval gate on failure surfacing mechanism |
| T7 | not started | — | approval gate on retention periods; produces the legal numbers. Scope expanded per D13: must implement/enforce 30-day `ChatSession` retention, not just propose it |
| T7.5 | not started | — | approval gate on scheduling mechanism; strictly after Postgres migration — see D14 |
| T7.6 | not started | — | Professional tier only; independent of T7.5 — see D13 and the open questions logged in T7.6's roadmap entry |
| T8 | not started | — | approval gate on key management |
| T9 | not started | — | |

Statuses: `not started` / `in progress` / `awaiting approval` / `done` /
`parked` / `blocked`.

---

## Environment facts still unknown

These are not in the repo. They block the legal text, not the code. Fill them
in as they are answered.

| Question | Answer | Answered by |
|----------|--------|-------------|
| Railway region for the app | ? | Dobre, dashboard |
| Railway region for Postgres | ? | Dobre, dashboard |
| Backups: none exist today (see FACTS section 7). Postgres backup retention becomes a question only after the paid-plan migration. | — | BACKEND-FACTS.md §7 |
| Production DB is SQLite on an ephemeral filesystem — data is lost on every redeploy. | — | BACKEND-FACTS.md §7 |
| Railway log retention | ? | Dobre, dashboard |
| Real production value of `CORS_ORIGINS` | **`*`** | env investigation, see BACKEND-FACTS.md §7 |
| Does `cleanup_usage.py` actually run in prod? | ? | T7 |
| OpenAI DPA signed? | ? | Dobre |
| OpenAI zero-data-retention eligible? | ? | Dobre |
| OpenAI EU data residency available on this account? | ? | Dobre |
| SMTP: one shared Gmail or per-client credentials in practice? | **Decided (D11): per-client credentials required going forward; a shared fallback is a documented exception, not the default.** Not yet audited whether any client is still on a legacy shared mailbox today. | D11 |
| Can Railway region be changed on the current plan? | **No — free plan does not allow region selection; EU migration requires a paid plan. Launch blocker: blocks the EU-data-residency claim until the plan is upgraded.** | Dobre |

---

## Findings — noticed, out of scope, not fixed

Anything spotted mid-task that does not belong to the current task goes here
instead of being fixed. Format: date, task it was noticed during, what it is,
why it matters.

- 2026-08-07, T0: `pytest -q` (or any subset) finishes and prints its summary,
  but the Python process does not exit on its own afterward — it hangs until
  externally killed. Reproduces on an unmodified subset of tests too, so it
  predates T0. Not investigated (out of scope). Matters because CI or any
  timeout-less runner will hang indefinitely after a green run. Worth a
  five-minute look with `python -X importtime` / thread-dump before T1 builds
  the harness on top of it.
  **[RECONFIRMED 2026-08-17, Session 5]** Not stale, not intermittent —
  reproduced again on a plain `pytest -q`, well past its printed summary. See
  the "Process-exit check" note in the Session 5 log for the exact method and
  timing.
- 2026-08-07, T0: 26 pre-existing test failures found while running the full
  suite, all unrelated to T0 (verified by reading the code paths — none touch
  `app/auth.py`, `app/models/client.py`, `app/routers/appointments.py`, or
  `app/services/client_service.py`):
  - `test_api.py::test_cancel_appointment_wrong_owner` and
    `test_isolation.py::test_cancel_cross_tenant_returns_403` /
    `test_complete_cross_tenant_returns_403` assert 403 but the route
    deliberately returns 404 on cross-tenant cancel/complete (see the comment
    at `app/routers/appointments.py:115-117`) — stale assertions, not a T0
    concern.
  - `test_isolation.py::test_usage_stats_scoped_to_correct_tenant` calls
    `GET /api/usage/{client_id}` with no `X-Admin-Key` header; that endpoint
    has required `verify_admin_key` since before this session.
  - `test_production_ready.py::test_rate_limit_headers` and all 20 failures
    in `test_collected_hint.py` are unrelated to appointments/auth entirely
    (rate-limit headers, AI booking-state hint parsing) and sit under files
    already showing as modified in `git status` before this session started.
  - None of these were introduced by T0. Not fixed — out of scope.
  - **[CORRECTED 2026-08-17, Session 3]** The "20 failures in
    `test_collected_hint.py`, unrelated" line above is too coarse. Re-ran
    `pytest -q` this session (26 failed, 299 passed, 3 skipped — same total
    as Session 1) and read every failure name. The accurate breakdown of all
    26, reconciled against the actual failing-test list:
    - **13 in `ai_service.py`** — 12 for genuinely unwritten logic in
      `_build_booking_instruction()` (no per-field granularity, no day/slot
      listing, no anti-invention instruction): `TestOneFieldAtATime` (8
      tests) + `TestBugFix2AvailableDaysInInstruction` (4 tests). Plus 1
      stale test about email overwrite:
      `TestExtractAllFields::test_does_not_overwrite_existing_email`.
    - **7 in `session_service.py`** — all `TestGetBookingState::*`, testing
      behavior `get_booking_state()` does not implement: invalid-JSON
      handling, defaults-merging for partial state, migration of an old
      day-dict format, reset-to-idle for an unknown phase. See the
      [CORRECTED 2026-08-17] note on BACKEND.md §3 — the underlying state
      machine control flow works; these two functions specifically have
      real, confirmed gaps.
    - **6 old or wrong**: 3 assert 403 where the route deliberately returns
      404 (`test_api.py::test_cancel_appointment_wrong_owner`,
      `test_isolation.py::test_cancel_cross_tenant_returns_403`,
      `test_isolation.py::test_complete_cross_tenant_returns_403`); 1 missing
      `X-Admin-Key` (`test_isolation.py::test_usage_stats_scoped_to_correct_tenant`);
      1 `test_production_ready.py::test_rate_limit_headers`; 1
      `test_api.py::TestGDPREndpoints::test_delete_customer_data` (KeyError),
      still uninvestigated.
    - 13 + 7 + 6 = 26, matching the current failure count exactly. Both
      Session 1's and this session's characterizations agree these are all
      pre-existing and unrelated to T0 — this correction only sharpens which
      file/function each failure actually points at.
- 2026-08-07, T0: the task prompt's constraint "print the api_key ... in the
  client-creation endpoint response, once, at creation time" assumes a
  client-creation HTTP endpoint that does not exist in this codebase (clients
  are only ever created via folder sync). `app/routers/clients.py` is not in
  T0's declared scope, so no endpoint was added or changed to surface a key.
  Today the only way to read a newly-generated `api_key` is a direct DB
  query. See DECISIONS MADE below.
- 2026-08-17, Session 4 (docs, worker-count investigation, read-only): the
  app runs as **4 gunicorn worker processes, 1 Railway replica** (confirmed
  via `Procfile` and `railway.json`, both `gunicorn -w 4`; see the
  [CORRECTED 2026-08-17] note on BACKEND.md §3). Checked every module-level
  mutable in `app/` for what that breaks:
  - **(a) Message quota (`UsageService.check_message_limit` /
    `increment_messages`) — survives 4 workers correctly.** Both read and
    write go through the DB (`Usage` table) on every call, no in-process
    caching layer anywhere in the path (`app/services/usage_service.py`,
    `app/routers/chat.py:98`). The sold 2000/5000 limits are **not**
    multiplied by worker count. One caveat found, not fixed: the
    check-then-increment is not atomic across the two DB round-trips, so
    two concurrent requests for the same client in two different workers
    could both pass the check before either's increment lands — a narrow
    race, not a 4x multiplication. Worth a look whenever T5 (message quota
    task) is worked.
  - **(b) IP-based rate limiting (`RateLimitMiddleware`,
    `app/middleware.py`) — does NOT survive 4 workers.** `self.requests` is
    a plain `defaultdict(list)` on the middleware instance, one instance per
    worker process, nothing shared between them. The configured 30/min and
    500/hour per-IP limits are each **effectively up to 4x the configured
    number** in production, since a given IP's requests land on whichever
    of the 4 workers the OS/uvicorn happens to route them to, and each
    worker counts independently. (`UsageService.check_rate_limit`, the
    separate per-client DB-backed limiter used in `chat.py`, is unaffected —
    same DB-backed pattern as (a).)
  - **(c) Google OAuth token (`client.google_token` + pickle fallback,
    `app/services/calendar_service.py`) — partially survives, with a real
    staleness window.** Token read/write is DB-first
    (`_authenticate()`/`_save_token_to_db()`), so a refresh in one worker
    does reach the shared DB, and the pickle-file fallback also happens to
    be on shared storage (1 replica = 1 container = 1 filesystem, not 4
    separate ones). But `get_calendar_service()` (the actual call site used
    everywhere — `chat.py:171,256`, `appointment_service.py:72,108`) caches
    the whole constructed `CalendarService` instance, creds included, in a
    module-level `_calendar_cache` dict keyed by `client_id`, TTL 3600s.
    That cache is per-worker. So: if worker A refreshes/rotates the token,
    workers B/C/D keep using their own already-cached `CalendarService`
    (old creds) for up to their own remaining hour before they'd re-read
    the DB. Up to a 1-hour, 4-way inconsistency window on calendar auth
    state.
  - **(d) Other module-level mutables found in `app/`, via grep for
    module-level dict/list/set assignments and `global` statements:**
    - `app/services/calendar_service.py`: `_calendar_cache` (built
      `CalendarService` objects, 1h TTL, per-worker — see (c)) and
      `_slots_cache` (available-day/slot query cache, 5 min TTL,
      per-worker) — two different visitors hitting different workers within
      that 5-minute window can see different available slots for the same
      client.
    - `app/routers/chat.py`: `global _turn_counter` — an int incremented
      per chat turn, used only for `DEBUG`-gated log correlation
      (`_diag()`). Cosmetic: turn numbers aren't unique across workers in
      the logs, no business-logic effect.
    - `app/services/ai_service.py`: `global _ai_service` — a per-worker
      singleton `AIService` instance via `get_ai_service()`. Expected
      pattern for a stateless API-client wrapper; not investigated further
      as a correctness risk, just noted as a fourth per-worker instance
      like everything else here.
    - Everything else module-level in `app/` (keyword lists, weekday/month
      name lookup tables, `DEFAULT_BOOKING_STATE`) is a read-only constant,
      never mutated at runtime — not a per-worker state concern.
  - **Bottom line for BACKEND.md §1's "message quotas enforced in code"
    property: it holds.** The quota mechanism itself is DB-backed and
    correctly shared across all 4 workers. What does NOT hold as configured
    is the IP-based rate-limiting middleware (b) — a genuinely different
    property (abuse throttling, not the sold per-plan message quota) — and
    there's a real, if narrower, staleness window on calendar auth (c) and
    on slot-availability freshness (d). None of this was fixed — read-only
    investigation, as instructed.

---

- 2026-08-17, T0.5: `test_production_ready.py::TestRateLimiting::test_rate_limit_headers`
  left red, deliberately. **The test is right; the code has a real gap.**
  `RateLimitMiddleware.dispatch()` (`app/middleware.py:30-32`) has
  `if os.getenv("ENVIRONMENT") == "testing": return await call_next(request)`
  — an unconditional bypass that skips the entire middleware body, including
  the two lines that set `X-RateLimit-Limit` / `X-RateLimit-Remaining`
  (`app/middleware.py:75-78`), for every request made under the test suite.
  This makes the header-setting behaviour permanently unexercisable by any
  test. It also makes a second, more configurable mechanism dead code:
  `conftest.py:22-23` sets `RATE_LIMIT_REQUESTS_PER_MINUTE=10000` and
  `RATE_LIMIT_REQUESTS_PER_HOUR=100000` specifically so requests during tests
  wouldn't trip 429s, and `main.py:102-104` wires those settings into the
  middleware's constructor — but the blanket `ENVIRONMENT == "testing"`
  bypass short-circuits before either configured limit is ever consulted, so
  the settings-based mechanism can never be exercised either. Two different
  fixes for the same problem (don't rate-limit test traffic) coexist, and the
  coarser one (full bypass) silences the finer one (generous limits) along
  with the header behaviour a real client relies on. Not fixed here —
  changing `middleware.py` is an application-behaviour change, out of T0.5's
  scope per BACKEND.md §4. Recommend a future task delete the blanket bypass
  and rely solely on the settings-based generous limits, which would restore
  header testability without reintroducing 429-flakiness in the suite.
- 2026-08-17, T0.5: `test_api.py::TestGDPREndpoints::test_delete_customer_data`
  investigated (previously never looked at, per Session-1 Findings). **Likely
  a real, if minor, contract gap in the code — left red, not fixed.** The
  route (`main.py:469-501`, `gdpr_delete_customer`) does correctly delete the
  right rows — verified by reading `AppointmentService.delete_customer_data`
  (`app/services/appointment_service.py:215-222`, a straightforward
  `DELETE ... WHERE client_id AND customer_email`) and
  `SessionService.delete_customer_sessions`
  (`app/services/session_service.py:104-130`, correctly scans and deletes
  sessions whose message content contains the target email). The erasure
  itself is not the bug. The bug is the response shape: the route returns
  `{"success": True, "deleted": {"appointments": N, "chat_sessions": N},
  "note": "..."}` — there is no `"message"` key, so
  `data["message"]` raises `KeyError`. What makes this look like a code
  defect rather than a stale test: the route's own log line, one statement
  above the response
  (`f"🗑️ GDPR deletion for {email}: {deleted_appointments} appointments,
  {deleted_sessions} sessions deleted"`), uses exactly the phrasing the test
  expects to find in `data["message"]` ("N appointments... deleted"). That
  strongly suggests a human-readable confirmation string was intended to be
  part of the response and either got dropped or renamed to the static
  `"note"` field during a refactor, without updating the test alongside it.
  Because this is the GDPR erasure endpoint, changing the response shape to
  add back a `message` field is an application-behaviour change and out of
  T0.5's scope (BACKEND.md §4) even though the fix looks small — flagging for
  a future task rather than taking it here. Test intentionally left failing.

## Ideas parked

Things worth doing that would derail this work stream if done now.

- Phone collection in the booking flow (see D4)
- Rate limiting per `client_id` at the middleware layer, not only in
  `UsageService`
- Structured logging / an error tracker
- Admin dashboard for the business owner to see their own appointments (would
  make T0's per-client key genuinely useful rather than internal-only)
- Calendar-side double-booking check (currently only the DB is locked)

---

## Session log

One block per session. Newest at the bottom.

```
### Session N — <date> — <Tn>
Did:
Did not:
Broke and fixed:
Open questions:
```

### Session 1 — 2026-08-07 — T0
Did: added `Client.api_key` (unique, nullable=False, Python-side default via
`secrets.token_urlsafe(32)`); wrote Alembic migration 007 (add nullable ->
backfill unique keys -> enforce NOT NULL + unique index, via
`batch_alter_table` for SQLite compatibility); added `verify_client_key` to
`app/auth.py` (401 missing header, 401 unknown client, 403 mismatched key,
`secrets.compare_digest`, admin-key override); applied it to the three GET
appointment endpoints only; added key backfill for keyless clients in
`ClientService.sync_from_folders`; added `tests/test_client_key_auth.py`
(14 tests, all pass).
Did not: run migration 007 (blocked on approval per BACKEND.md §4); touch
`app/routers/clients.py`, cancel/complete endpoints, or any other router.
Broke and fixed: nothing broken by this session's changes — see Findings for
26 pre-existing failures confirmed unrelated (traced to code paths this
session never touched).
Open questions: none blocking T0. Noted for later — process hang after
`pytest` finishes (Findings), and D7 (no key-reveal path since no
client-creation endpoint exists).

### Session 2 — 2026-08-17 — Docs
Did: appended D13 (30-day conversation retention) and D14 (job scheduler is a
prerequisite) to BACKEND-DECISIONS.md; added T7.5 (job scheduler) and T7.6
(missed-lead alert) to BACKEND-ROADMAP.md; added three rows to the existing
"Parked, deliberately" table (frequent-questions report, multi-calendar
routing, one-click confirmation); expanded T7's scope note in
BACKEND-ROADMAP.md and its status-table row here to cover D13's 30-day
retention requirement; added T7.5/T7.6 rows to the Task status table.
Did not: write or run any code, migration, or test. Did not resolve either
open question raised during this pass — recorded both as OPEN QUESTION lines
inside T7.6's entry in BACKEND-ROADMAP.md instead of answering them here.
Broke and fixed: nothing — docs only, no code touched.
Open questions: (a) T7.6 needs a way to record "already alerted" per session
once D13's 30-day retention lands, or the hourly cleanup pass will re-match
the same expired-and-unconverted session on every run for up to 30 days —
this is a schema question for T7.6's own design, not something this pass
resolves. (b) Checked directly: `cleanup_expired_sessions`
(`main.py:70-73`, `app/routers/chat.py:62-71`) is a genuine periodic asyncio
background task (`asyncio.create_task()` at startup running an infinite
`while True` loop with `asyncio.sleep(3600)`), not something invoked lazily
on incoming requests. `main.py`'s "TODO: Add scheduler" comment refers to a
separate, general-purpose scheduler that doesn't exist yet (T7.5's gap) — it
does not mean this hourly loop is fake or request-driven. T7.6's premise that
it is independent of T7.5 therefore holds.

### Session 3 — 2026-08-17 — Docs
Did: corrected BACKEND.md §3 ("Booking state machine") — verified against
`app/routers/chat.py` and `app/services/ai_service.py` that the state machine
control flow (phases, field order, all four named short-circuits) is
genuinely implemented, not design intent; added a `[CORRECTED 2026-08-17]`
note documenting that finding plus two real, confirmed gaps in
`_build_booking_instruction()` and `get_booking_state()`. Propagated D13 into
BACKEND-FACTS.md §3 (`customer_email` and "Full conversation JSON" rows) and
§6 (new `[x]` line for conversation retention, `[ ]` line for Appointment
retention still open). Marked T0 done in the Task status table and Current
position, having independently verified both underlying claims: `alembic
current` shows `007_add_api_key_to_clients (head)` on the local dev DB only,
and a direct query of `data/flowzy.db` shows 8 clients with 8 distinct
`api_key` values. Reconciled the two conflicting accounts of the 26
pre-existing failures by re-running `pytest -q` (26 failed, 299 passed, 3
skipped, unchanged from Session 1) and matching every failing test name
against both claimed breakdowns — see the correction appended to the Session
1 Findings entry above; the 13/7/6 breakdown is the accurate one. Found
`Procfile` and `railway.json` both set `gunicorn -w 4` (4 workers, 1
replica) and added that as OPEN QUESTION (c) on T7.6 in BACKEND-ROADMAP.md.
Did not: modify any code, test, migration, or config — despite verifying T0
via direct DB/alembic queries, no write operations were performed against
`data/flowzy.db` beyond a read-only `SELECT`. Did not resolve the T7.6 open
questions (a)/(b)/(c) — recorded, not solved.
Broke and fixed: nothing — docs and read-only verification only.
Open questions: my investigation contradicted this session's initial task
framing, which described `_build_booking_instruction()` and
`get_booking_state()` as evidence the *entire* state machine is
unimplemented design intent. That premise was wrong — the control flow is
real and working. What is real is narrower: those two specific functions
have confirmed gaps (per-field instruction granularity; state-normalization
robustness), evidenced by 20 of the 26 failing tests. See BACKEND.md §3's
[CORRECTED] note for the full distinction.

### Session 4 — 2026-08-17 — Docs
Did: corrected BACKEND.md §3 "Shape" — verified `Procfile` and
`railway.json` both run `gunicorn -w 4`, so "single-process" / "no worker"
was wrong; 4 workers, 1 replica, "no queue, no broker" stays true.
Investigated (read-only) what 4 independent worker processes break: message
quota survives (DB-backed, no in-process cache); the IP rate-limiting
middleware does not (in-memory `defaultdict` per worker, real limit ~4x
configured); the Google OAuth token mostly survives via the DB but
`get_calendar_service()`'s `_calendar_cache` gives up to a 1-hour per-worker
staleness window; `_slots_cache` similarly gives a 5-minute per-worker
availability-inconsistency window; `_turn_counter` and `_ai_service` are
per-worker but low-impact (debug logging, stateless singleton). Full
breakdown filed in Findings above. Added T0.5 (green suite), T0.6 (per-field
instruction text), T0.7 (three observed defects), T0.8 (repair migration
006) to BACKEND-ROADMAP.md, between T0 and T1; updated the roadmap's "Ten
tasks" opening line, now stale. Added matching prompts for T0.5 and T0.8 to
BACKEND-PROMPTS.md; added placeholders for T0.6/T0.7 explaining why their
prompts wait on Dobre's Romanian wording table. Verified T0.8's factual
claim directly: `006_add_service_durations_to_clients` is 36 characters
against the local `alembic_version.version_num VARCHAR(32)` column — SQLite
doesn't enforce the bound (why it works locally), Postgres does. Cleaned two
stale lines: BACKEND.md §3 known-defects row 8 (phone — closed by D10) and
T0's acceptance criterion referencing a client-creation endpoint that
doesn't exist (closed by D7). Updated Task status table (T0.5-T0.8 rows,
active task set to T0.5) and Current position.
Did not: modify code, tests, migrations, or config. Did not create D8 or D9
in BACKEND-DECISIONS.md — those don't exist yet, and per the roadmap
instructions T0.5's own execution is what creates them (the written
argument for the email-overwrite test becomes D8; the xfail-strict policy
becomes D9). Writing them now, without having actually done that
investigation, would have been fabricating decisions rather than
documenting ones made.
Broke and fixed: nothing — docs and read-only verification only.
Open questions: none new. Flagging for visibility: this session's Step 2
findings mean T7.6 (missed-lead alert, added Session 2/3) already has a
confirmed instance of the exact per-worker duplication problem raised there
as OPEN QUESTION (c) — the rate-limiting middleware in (b) above is a live
example of the same class of bug already shipped, not just a future risk
for a task that doesn't exist yet.

### Session 5 — 2026-08-17 — T0.5
Did: ran `pytest -q` once at the start (26 failed, 299 passed, 3 skipped —
matches the Session 3 baseline exactly) and once at the end (2 failed, 311
passed, 3 skipped, 12 xfailed — this is now the baseline other tasks measure
"no new failures" against, see Current position above). Group 1: implemented
`get_booking_state()`/`save_messages()` in `app/services/session_service.py`
per `BOOKING_MEMORY_FIX.md` — JSON parse on read with a default-on-failure
guard, `json.dumps` on write, defaults-merging for partial state, migration
of the old day-dict format to the flat date-string + `day_name` shape,
unknown-phase reset to the full default state; verified against
`app/routers/chat.py`'s valid-phase set (`idle`/`collecting`/`scheduling`/
`done`) before writing it, and re-ran `test_bug_fixes.py` +
`test_production_ready.py` + `test_api.py` + `test_client_key_auth.py` (155
tests) afterward to confirm no regression in the chat flow that round-trips
booking state through these two functions every turn. Group 2: marked
exactly the 12 actually-failing tests in `TestOneFieldAtATime` (8) and
`TestBugFix2AvailableDaysInInstruction` (4) `xfail(strict=True)`, each reason
naming T0.6; left the other 2 tests in `TestBugFix2AvailableDaysInInstruction`
untouched since they already passed (coincidentally, via generic words like
"zi"/"day" appearing in today's static instruction text) — marking a passing
test `xfail(strict=True)` would itself fail the suite. Recorded D9. Group 3:
read `extract_all_fields()`'s email-extraction step and its own comment
("override dacă user trimite un email nou — corectare"), concluded the code
is right and the test was stale, fixed the test, recorded D8. Group 4:
investigated and argued all six individually — 403-vs-404 (x3): code right
(comment at `appointments.py:120-121` already explains the info-leak
reasoning), tests fixed, recorded D15; missing `X-Admin-Key`: test stale,
fixed, recorded D16; rate-limit headers: code has a real gap (test-environment
bypass in `middleware.py` silences both the header-setting code and the
settings-based rate-limit mechanism `conftest.py`/`main.py` wire in for
exactly this scenario) — left red, filed as a Finding; GDPR delete message
KeyError: erasure logic itself verified correct in both
`AppointmentService.delete_customer_data` and
`SessionService.delete_customer_sessions`, but the response shape is missing
a `message` key the route's own log line implies was intended — left red,
filed as a Finding, flagged as higher-priority since it's GDPR-adjacent.
Did not: touch `chat.py` (per T0.5's explicit out-of-scope line); touch
`app/middleware.py` or the GDPR response shape in `main.py` — both are
application-behaviour changes forbidden by BACKEND.md §4 even though the
fixes look small; write the per-field instruction text itself (T0.6's job,
gated on Dobre's wording table).
Broke and fixed: nothing broken by this session — the `test_bug_fixes.py` /
`test_production_ready.py` / `test_api.py` / `test_client_key_auth.py` rerun
after the session_service.py change came back clean except for the two
findings above, which were already red in the Session 3/4 baseline and are
unrelated to this session's session_service.py edit (traced to
`middleware.py` and `main.py`, neither touched this session).
Open questions: none new. `pytest -q` is not fully green — 2 of the 26
original failures remain, intentionally, because the triage in Group 4
concluded the code (not the test) is wrong for both. That is a departure
from T0.5's acceptance line "`pytest -q` reports 0 failed," but follows
directly from BACKEND.md §4's explicit, repeated instruction for this task:
"Where the code is wrong, change nothing... leave the test failing." The two
prohibitions are irreconcilable for these two tests; §4 was treated as
controlling since BACKEND.md states elsewhere that it wins over conflicting
instructions.

**Post-session verification (manual, by Dobre).** After this session's
`get_booking_state()`/`save_messages()` changes landed, Dobre re-ran the
three manual widget scenarios from earlier sessions' observed defects (T0.7)
and, separately, a full booking end to end through the live widget: service
→ name → email → day → time → confirmation, with an appointment actually
created. This is currently the *only* evidence the session-state round-trip
change didn't break the live `POST /api/chat` path — no automated test
drives that endpoint yet (T1's job). Treat as manual smoke-test evidence,
not a substitute for T1/T2's automated coverage.

**Process-exit check (re: the Session-1 Findings hang).** Re-verified this
session, isolated from any test-content change: ran a plain `pytest -q`
(no flags beyond what Session 1's original finding used) in the background,
redirected to a file, with an `echo "EXIT_CODE:$?"` chained after it in the
same shell invocation so the echo can only run once pytest actually returns
control. The summary line printed at 21.97s ("2 failed, 311 passed, 3
skipped, 12 xfailed"). The `EXIT_CODE:` line never appeared — waited over
100s past the printed summary (roughly 5x the run's own duration) with no
natural task-completion notification — before the process was killed
manually. **The hang still happens.** The Session-1 Findings entry is not
stale; this session reproduces it cleanly, unrelated to any content this
session changed (same behaviour on an unmodified `pytest -q` invocation).
Still not investigated (out of scope for T0.5) — the "five-minute look with
`python -X importtime` / thread-dump" recommendation from Session 1 remains
open and is worth doing before T1 builds a harness on top of this.
