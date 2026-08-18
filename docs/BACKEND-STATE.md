# BACKEND-STATE.md

Memory between sessions. Claude Code updates this at the end of every session,
before writing the report. If this file is stale, the next session starts blind.

Append. Do not rewrite history. Do not delete entries.

---

## Current position

**Active task:** T0.7 — Three observed conversation defects (blocked on
Dobre's Romanian wording table for the specific T0.7 lines: repeated
greeting, silent email-change confirmation, business-phone-in-confirmation).
T0.6, T0.6b and T0.6c are done as of Session 9 **in this repository** —
Session 10 (T0.6-INV) found the live `dentplus` widget does not run this
repository's code at any commit (local `main` is 6 commits ahead of
`origin/main`, unpushed, and the live transcript doesn't match either
version). **Before any further wording/T0.7 work is worth doing, the
deployment gap needs resolving — otherwise it will land in this same
unverified state.** See Session 10's log entry and Findings for the full
account. T0.6d (deciding which of the divergent wordings T0.6c catalogued
wins, and rewiring them) is not started — it needs its own approval-gate
wording table, same as T0.6/T0.7.
**Last session:** Session 10 — 2026-08-18 — T0.6-INV (read-only transcript
provenance trace; found the production/repo deploy gap — see its own log
entry and Findings for the full account).
**Previous session:** Session 9 — 2026-08-18 — T0.6c (Phase 1: full inventory
of every customer-facing string in the repo, read-only; Phase 2, same
session: created `app/messages.py` and rewired the 28 single-site strings
into it). See the Session 9 log entry below for the full breakdown,
including the corrected/expanded Phase 1 inventory in Findings.
**Previous session:** Session 8 — 2026-08-18 — T0.6b (moved the approved
customer-facing wording into `generate_booking_message()`, the function
real customers actually read). See the Session 8 log entry below for the
full breakdown.
**Previous session:** Session 7 — 2026-08-18 — T0.6 (per-field booking
instruction text) plus its closeout pass (D5 verification, negative-control
tests, EN phrasing fix, session-numbering reconciliation). See the Session 7
log entry below for the full breakdown.
**Session-numbering note (resolved this session, see Session 7 log for the
full evidence trail):** the Task status table's T0.10 row said "Session 6
(added)" while Current position and the Session log both stopped at Session
5 — a real gap, not a typo. Git evidence (`git log --format="%h %ad %s"
-- docs/BACKEND-STATE.md docs/BACKEND-ROADMAP.md`) shows exactly one commit
(`ac8c4b6`, authored 2026-08-18 00:05:53, message "T0.5 green suite, docs
corrections, and T0.10 planning") touching both files since 2026-08-07 —
its three-part message is consistent with several distinct sessions' output
being batched into one commit (Dobre commits, Claude Code reports — BACKEND.md
§4), which supports a real Session 6 (docs-only, added T0.10) having
happened after Session 5, whose session-log block was never written before
the next session began — the same failure mode that cut off this session's
own T0.6 work before its report. A placeholder Session 6 entry is added
below rather than fabricating a Did/Did not narrative for a session this
one has no direct evidence of beyond the Task status table row and
`BACKEND-ROADMAP.md`'s T0.10 section. This session is numbered **7**.
**Baseline (established Session 5, T0.5; re-measured Session 7 T0.6,
Session 8 T0.6b, and again this session, Session 9, T0.6c):** `pytest -q`
→ **2 failed, 361 passed, 3 skipped, 0 xfailed** (single `pytest -q` run
at the very end of this session, output in `/tmp/pytest_t06c_final.txt`;
summary line: "2 failed, 361 passed, 3 skipped, 78 warnings in 53.73s").
Reconciliation: Session 8's baseline was 345. This session added 16 new
tests (`tests/test_messages.py`) — 4 covering `app/messages.py` itself
(every key has ro+en, missing key raises, missing language raises, no key
resolves to an empty string) and 12 pinning the exact before-this-task
output of every rewired call site: 345 + 16 = 361. The 2 named failures
are unchanged —
`test_production_ready.py::TestRateLimiting::test_rate_limit_headers` and
`test_api.py::TestGDPREndpoints::test_delete_customer_data` — confirming no
regression. Every later task's "no new failures introduced" (BACKEND.md §8)
is now measured against **2 failed, 361 passed, 3 skipped, 0 xfailed.**
**Blocked on:** nothing for T0, T0.5, T0.6, T0.6b or T0.6c (all done). T0.7
blocked on Dobre's Romanian wording table for its three specific lines
(repeated greeting, silent email-change confirmation, business phone in
confirmation) — none of which T0.6b or T0.6c touched. T0.6d (not yet on
the roadmap as a numbered task — referenced by T0.6c's own instructions as
"T0.6d's job") is blocked on Dobre approving which wording wins among the
divergent sites T0.6c catalogued (four "time taken" wordings, seven
"what time on {day}" constructions, three "final confirmation" sites, five
"Cum te cheamă?" literals, four "no slots for [relative day]"
short-circuits) — same approval-gate shape as T0.6/T0.7. T1.5 (added this
session, gated behind T1) is the structural follow-on: unifying the
*control flow* that produces this duplication, not just the strings. T1 is
still blocked behind T0.8 (Postgres-capable migration chain).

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
| T0.6 | done | Session 4 (added), Session 7 (implemented) | `_build_booking_instruction()` rewritten with per-field granularity, day/slot listing, anti-invention constraint, schedule summary; all 12 `xfail(strict=True)` marks from D9 removed (now real passes); 6 new tests added for T0.6's own acceptance criteria; EN slot-time phrasing fixed mid-session (removed a stray leading "at"/"between" that made the rendered EN sentence ungrammatical) |
| T0.6b | done | Session 8 (added + implemented) | not a BACKEND-ROADMAP.md task — an ad hoc follow-up on T0.6's own finding that `generate_booking_message()`, not `_build_booking_instruction()`, is what real customers read; moved the approved wording there for the 6 reachable steps (service/name/email/day/time-ask, final-confirmation-ask); reused `_build_schedule_summary()`/`_format_times()` unchanged; 16 new tests; INVALID EMAIL, DAY FULL/OUTSIDE/PAST/NOT-UNDERSTOOD, TIME TAKEN, AFTER BOOKING, CANCELLED MID-FLOW remain unimplemented — each lives in `chat.py` or `appointment_service.py`, out of this task's declared scope, see Session 8 Findings |
| T0.6c | done | Session 9 (added + implemented) | not a BACKEND-ROADMAP.md task — mechanical follow-up on T0.6b's own finding that its approved FINAL_CONFIRMATION text is also unreachable; Phase 1 (read-only) inventoried every customer-facing string in the repo (29 chat.py return sites plus appointment_service.py/ai_service.py/email_service.py/usage_service.py/main.py); Phase 2 created `app/messages.py` (35 keys) and rewired the 28 single-reachable-site strings into it, byte-identical (verified by script + 16 new tests); left the ~27 divergent/duplicated sites and the dead/unreachable sites untouched, listed in Findings for T0.6d and T1.5 |
| T0.7 | not started | Session 4 (added) | approval gate on Romanian wording table, shared with T0.6; note per T0.6b/T0.6c — the silent-email-change and business-phone lines T0.7 needs are in `chat.py`, still untouched |
| T0.6d | not started | Session 9 (referenced, not yet added as a numbered roadmap task) | approval gate on which of T0.6c's divergent wordings wins for: TIME REQUESTED TAKEN (4 sites), "ask time on {day}" (7 sites), FINAL CONFIRMATION (3 sites incl. the dead `generate_booking_message()` branch), "Cum te cheamă?" (5 sites), "no slots for [relative day]" (4 sites) |
| T0.8b | not started | Session 9 (added) | first step is a cost report, not implementation — see BACKEND-ROADMAP.md |
| T1.5 | not started | Session 9 (added) | gated behind T1; APPROVAL GATE on restructuring approach; rewrite of `chat.py`'s 29 return sites once T1's harness exists to prove it safe |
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
- 2026-08-18, T0.6 (Session 7): `_build_booking_instruction()`'s
  collecting/scheduling per-field instruction text — the whole point of this
  task — is currently unreachable in the live request path for a
  professional-plan client. `chat.py`'s SC4 short-circuit
  (`chat.py:1125-1179`) intercepts and returns early for every turn where
  `is_professional and phase in ("collecting","scheduling")`, in both its
  on-topic and off-topic branches, and `generate_booking_message()` (the
  function SC4 actually calls) never returns an empty string for either
  phase — so the code never falls through to the GPT call at `chat.py:1187`
  while phase is collecting/scheduling. `build_system_prompt()` (and
  therefore `_build_booking_instruction()`) is still called unconditionally
  every turn (`chat.py:641`), so the string is built and then discarded.
  Not a T0.6 defect — chat.py's routing is out of T0.6's scope — but worth
  knowing before investing further in this function's live-traffic
  behaviour: today it only matters for the unit tests that exercise it
  directly, and for whatever future turn-classification work (T0.10) might
  route a genuinely novel/off-topic mid-flow turn through GPT instead of
  SC4's Python redirect.
- 2026-08-18, T0.6 (Session 7): `generate_booking_message()`
  (`app/services/ai_service.py:584-695`) — not `_build_booking_instruction()`
  — is the function that actually produces every field-ask message a real
  customer sees (see the Finding directly above). It still uses informal,
  placeholder wording ("Cum te cheamă?", "Ce email ai?", "Ce serviciu vrei
  să programezi?") that predates and does not match the formal wording
  table Dobre supplied at T0.6's approval gate ("Cum vă numiți?", "Pe ce
  adresă de email să trimit confirmarea?", "Pentru ce serviciu doriți
  programare?"). T0.6's declared scope was `_build_booking_instruction()`
  in `ai_service.py` only; `generate_booking_message()` was not touched.
  Whichever task next updates real customer-facing booking text should
  start here, not at `_build_booking_instruction()`.
  **[RESOLVED 2026-08-18, Session 8, T0.6b]** Moved the approved wording
  into `generate_booking_message()` for the 6 reachable steps. The
  remaining, still-unresolved half of this Finding is filed fresh below.
- 2026-08-18, T0.6b (Session 8): six of the wording table's categories
  could not be implemented in `generate_booking_message()` because
  `chat.py` never routes those scenarios through it — each is built by a
  separate, already-existing short-circuit or service call, hardcoded
  inline, and T0.6b's scope forbade touching `chat.py` or adding a new
  short-circuit. Precise locations, verified by reading each one this
  session:
  - **INVALID EMAIL** — `chat.py:1107-1114`, the "Invalid email
    short-circuit": `"Invalid email. What's your email?" if language ==
    "en" else "Email invalid. Ce email ai?"`. English-only-correct RO
    string is itself an old placeholder ("Ce email ai?"), same family as
    the ones T0.6b just replaced elsewhere.
  - **TIME REQUESTED, TAKEN** — two separate hardcoded RO/EN sites,
    `chat.py:552-560` (`SC-PROPOSED-TIME`: EN `"That exact time isn't
    available. The nearest open slot is {pt} on {day}. Shall I book
    that?"` / RO `"Ora exactă nu este disponibilă. Cel mai apropiat slot
    liber este {pt} pe {day}. Confirmi?"`) and `chat.py:919-930`
    (`SC2-TIME-UPDATE`, same pattern, slightly different wording). Neither
    matches the approved "{time} este ocupat. Cel mai apropiat liber este
    {nearest}. Vă convine?" / "{time} is taken. The nearest available is
    {nearest}. Does that work?" — both are pre-existing, both-language,
    but off-template text, and both duplicate the same message with
    slightly different phrasing at two different call sites.
  - **AFTER BOOKING** (the D10 post-confirmation success message) — not in
    `ai_service.py` at all. Built in
    `app/services/appointment_service.py::create_appointment()`
    (`appointment_service.py:26+`), a different file, not in T0.6b's
    declared scope (`ai_service.py` only).
  - **CANCELLED MID-FLOW** — `chat.py:142-150`, the abort short-circuit:
    `"Alright! If you'd like to make a new appointment, just let me know."`
    / `"Am înțeles! Dacă vrei o nouă programare, îmi poți spune oricând."`
    — note this existing text doesn't match the approved
    "Am anulat programarea. Dacă vă răzgândiți, îmi spuneți." either.
  - **DAY REQUESTED, FULL / OUTSIDE WORKING HOURS / IN THE PAST / NOT
    UNDERSTOOD** — no dedicated message-construction site was found for
    any of these four at all, hardcoded or otherwise; they don't appear to
    be distinguished as separate cases anywhere in the current code (a day
    that doesn't match `available_days` currently falls through to the
    generic day-ask, not a specific "that day is full/past/outside hours"
    reply). Implementing these would mean chat.py detecting which of the
    four applies and setting some new signal for a rendering function to
    read — new short-circuit behaviour, explicitly forbidden by both T0.6b
    and T0.6's scope lines ("Do NOT... add any new short-circuit").
  All six are real gaps between the approved wording table and what a
  customer currently sees. None were fixed here. A future task scoped to
  touch `chat.py` (and, for AFTER BOOKING, `appointment_service.py`) is
  needed — possibly T0.7 (which already covers CANCELLED-adjacent and
  AFTER-BOOKING-adjacent ground per its own roadmap entry) or a new task.
- 2026-08-18, T0.6c (Session 9): **full Phase 1 inventory of every
  customer-facing string in the repo.** This is the only complete map that
  exists; it previously lived only in a chat transcript. Read
  `chat.py` end to end (all 29 `ChatResponse(` return sites),
  `appointment_service.py`, `ai_service.py`, `email_service.py`,
  `usage_service.py`, `calendar_service.py`, `client_service.py`, and
  `main.py`.

  **Correction to Session 8's Finding.** Session 8 stated AFTER BOOKING
  (D10) "is built in `app/services/appointment_service.py::create_appointment()`."
  That is wrong. `create_appointment()`'s success-path return string
  (`"Appointment confirmed!"` / `"Programare confirmată cu succes!"`,
  originally `appointment_service.py:132`) is constructed but **discarded
  unread** — `chat.py:757` checks `if _appointment:` and builds a
  completely separate string (`_conf_tmpl`), never touching the value
  `create_appointment()` returned on success. The real, live AFTER BOOKING
  site was `chat.py:764-772` (now `AFTER_BOOKING_DEFAULT` in
  `app/messages.py`) — the default fallback used when
  `client.widget_config.confirmation_message` is empty. `create_appointment()`'s
  own message is only read on the *failure* path.

  **Headline finding: T0.6b's own approved FINAL_CONFIRMATION text is also
  unreachable**, for the same structural reason Session 7 found for
  `_build_booking_instruction()`. Traced the control flow precisely:
  whenever `phase == "scheduling"`, one of three earlier short-circuits
  always intercepts and `return`s before the code can reach
  `generate_booking_message()`'s `scheduling` branch (the one T0.6b wrote
  with the approved "Vă rezerv..." wording) — `chat.py:732-811` (SC-CONFIRM,
  user affirmed → create the appointment), `chat.py:816-978` (SC-CONFIRM-ASK,
  ends in an unconditional `return`), `chat.py:980-1069` (SC3,
  `_rejected_time`, also unconditional `return`). All three build their
  own hardcoded confirmation-ask text, none of it the approved wording.
  Going one step further: tracing whether `phase` can ever be
  `"collecting"`/`"scheduling"` at the point GPT is actually called
  (`chat.py:1187`) — it cannot, for either plan type. Professional clients:
  SC4 (`chat.py:1121-1179`) unconditionally intercepts every
  collecting/scheduling turn before the GPT call, in both its on-topic and
  off-topic branches (`generate_booking_message()` never returns `""` for
  either phase, so the `if _py_msg:` guard at `chat.py:1144` can never fall
  through). Starter clients: `is_professional` (`chat.py:123,128`) gates
  the entire state machine, so `phase` never leaves `"idle"`. Consequence:
  the post-GPT-call blocks that check `phase in ("scheduling","collecting")`
  — the "false confirmation blocker" (`chat.py:1218-1269`, containing its
  own "Să confirm..."/"Just to confirm..." text plus a `_fc_fup_ro`/`_fc_fup_en`
  dict of per-field fallback asks) and the "suffix" blocks
  (`chat.py:1327-1398`, containing a `_follow_up_ro`/`_follow_up_en` dict) —
  are **also unreachable**. Not fixed this session (T0.6c's scope is
  moving single-site *reachable* strings; leaving unreachable code alone
  is explicit instruction) — listed here and left in place.

  **Duplication found, by approved message** (site count, live/dead,
  whether the approved wording is used):
  | Approved message | Reachable site(s) | Approved wording used? |
  |---|---|---|
  | SERVICE, NAME, EMAIL, DAY, DAY/TIME-AVAILABLE (5 msgs) | `generate_booking_message()`, one branch each | Yes — now via `app/messages.py`, T0.6c |
  | INVALID EMAIL | `chat.py:1107-1119` | No (old placeholder) — now via `app/messages.py`, T0.6c |
  | DAY REQUESTED FULL | partial only — the "azi" workday-no-slots branch (`chat.py:395-407` before this session's line shifts) | No, and only covers "today" |
  | DAY OUTSIDE WORKING HOURS | partial only — the "azi" weekend branch (`chat.py:395-401`) | No, and only covers "today" |
  | DAY IN THE PAST | none — `ai_service.py`'s relative-date resolver returns `None` for a past date, indistinguishable from "not understood" | — |
  | DAY NOT UNDERSTOOD | none — same `None` collapse as above | — |
  | TIME REQUESTED TAKEN | **4 divergent sites**, all different wording: `chat.py:552-560`, `chat.py:664-672`, `chat.py:919-930`, `chat.py:1053-1064` | No, and they don't match each other |
  | FINAL CONFIRMATION | **2 live sites** (`chat.py:955-964`, `chat.py:1039-1044`) + **2 dead** (`chat.py:1236-1246`, `generate_booking_message()`'s own `scheduling` branch) | No live site uses it; the dead `generate_booking_message()` branch does (T0.6b's work, unreachable) |
  | AFTER BOOKING | `chat.py:764-781` (`_conf_tmpl` default) — see correction above | No (simpler fallback, no business_name/phone) — now via `app/messages.py`, T0.6c |
  | CANCELLED MID-FLOW | `chat.py:142-150` | No — now via `app/messages.py`, T0.6c |
  | EMAIL CHANGED MID-FLOW | none — confirmed still silent, matches T0.7's own framing | — |

  **Duplicated non-approved text** (no approved equivalent, but the same
  scenario built independently, with drift, at multiple sites):
  - **"Cum te cheamă?" — 5 separate literal occurrences**, only one of
    which (`generate_booking_message()`) uses the approved "cum vă
    numiți?" wording as of T0.6b: `chat.py:288` (service-change-ack dict,
    now `SERVICE_CHANGE_ACK_NAME` in `app/messages.py`), `chat.py:1078`
    (universal name re-ask), `chat.py:1255` (false-confirmation-blocker
    dict, unreachable), `chat.py:1356` (suffix dict, unreachable).
  - **"ask for time on {day}" — at least 7 near-duplicate constructions**,
    each hand-rolling `", ".join(slots)` instead of reusing
    `_format_times()`: `chat.py:536-543`, `:609-616`, `:714-721`,
    `:857-866`, `:890-897`, `:999-1006`, `:1094-1100`. None get the
    anti-invention range/truncation treatment T0.6 built for
    `_format_times()` — they dump every slot regardless of count.
  - **"no slots for [relative day]" — 4 near-duplicate short-circuits**
    with independently-drifted wording: `chat.py:395-420` (azi/today),
    `:439-456` (mâine/tomorrow), `:469-486` (poimâine/day-after), `:503-514`
    (răspoimâine/+3 days).
  - Service-change acknowledgment (`chat.py:274-307`) and day+weekday
    mismatch (`chat.py:334-376`) — each a single reachable site, no
    approved equivalent (the wording table never covered either scenario)
    — both moved into `app/messages.py` this session (`SERVICE_CHANGE_ACK_*`,
    `DAY_WEEKDAY_MISMATCH`).

  **Single-language strings** (customer-visible in only one language):
  - **The confirmation email is Romanian-only, unconditionally.**
    `email_service.py:71-83` (default body) and `:125-128` (default
    subject) — no `if language == "en"` branch exists anywhere in
    `EmailService`. `send_reminder()` (`:142-159`) is the same, but is
    dead code (nothing calls it — reminder emails are parked, not built).
    Filed as T0.8b in BACKEND-ROADMAP.md. **Not moved into
    `app/messages.py` this session** — the module's contract requires
    both `ro` and `en` per key (enforced by a test), and these strings
    genuinely have no English version to put there without inventing text,
    which T0.6c's zero-behaviour-change constraint forbids. T0.8b needs to
    decide the English text (and the per-client `email_template` override
    shape) before this can move.
  - Rate-limit message (`usage_service.py:166,176`) and spam-detection
    message (`usage_service.py:279`) are English-only, reachable via
    `chat.py:90-96`. Global 500 handler (`main.py:504-515`) is
    English-only, app-wide (`@app.exception_handler(Exception)`), so it
    applies to `/api/chat` too. All three recorded in BACKEND-ROADMAP.md's
    Parked table as a lower-priority follow-on, per this task's
    instructions — not moved this session.

  **Reachable-but-dead value found in passing.** `ai_service.py::build_system_prompt()`
  builds a default `confirmation_message` ("Appointment confirmed! You'll
  receive a confirmation email shortly.") and passes it into
  `_build_booking_instruction()` as the `confirmation_message` parameter —
  which, per Session 7's rewrite, is accepted but never referenced in the
  function body. Constructed every request, consumed nowhere. Not one of
  the 16 approved messages. Left untouched — `_build_booking_instruction()`
  is explicitly out of scope for T0.6/T0.6c both.

  **Reachability not fully confirmed by reading.** `ai_service.py::AIService.chat()`'s
  own OpenAI-error fallback (moved to `OPENAI_API_ERROR`/`OPENAI_GENERIC_ERROR`
  in `app/messages.py` this session regardless, since it's a single site) is
  reachable for Starter-plan clients (who skip the whole state machine and
  go straight to GPT) and for Professional clients during genuine
  idle-phase/off-topic chat — not exhaustively traced through every
  Starter-plan path, but moving it doesn't change its behavior either way.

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

### Session 6 — 2026-08-17 (placeholder — reconstructed, not witnessed)
**This entry did not exist before Session 7.** It is added retroactively as
part of Session 7's closeout pass, to fill a gap discovered while resolving
a session-numbering discrepancy (Task status table said "T0.10 | ... |
Session 6 (added)" while Current position and the Session log both stopped
at Session 5). Evidence for what this session did is indirect: the Task
status table row above, and `BACKEND-ROADMAP.md`'s T0.10 section (which
exists in the current tree and is written in the same voice/format as the
rest of the roadmap). Evidence that some session did this work separately
from Session 5: `git log --format="%h %ad %s" -- docs/BACKEND-STATE.md
docs/BACKEND-ROADMAP.md` shows one commit, `ac8c4b6` (2026-08-18 00:05:53),
titled "T0.5 green suite, docs corrections, and T0.10 planning" — a
three-part message consistent with multiple sessions' work being batched
into a single commit (BACKEND.md §4: "Committing. I commit. You report.").
Session 5's own "Did" section above makes no mention of T0.10, which is
further evidence T0.10's addition was not part of Session 5.
Did: (reconstructed) added T0.10 ("Turn classification: questions,
retractions, language coverage") to `BACKEND-ROADMAP.md`, and added the
"T0.10 | not started | Session 6 (added)" row to this file's Task status
table.
Did not: (unknown — no direct evidence). Likely nothing else, since no other
Session-6-dated change is visible anywhere else in the docs.
Broke and fixed: unknown.
Open questions: this placeholder should be replaced with a real entry if
whoever ran the original Session 6 (if it was a human copy-pasting from a
different Claude Code session, or a session that itself got cut off before
logging — the same failure mode Session 7 hit) can supply the actual
Did/Did not detail. Until then, treat this block as a documented gap, not a
verified history.

### Session 7 — 2026-08-18 — T0.6 (per-field booking instruction text) + closeout
**Continuity note.** This session's first pass implemented T0.6 in full and
ran the full suite once (2 failed, 327 passed, 3 skipped, 0 xfailed at that
point), but was interrupted before writing this log entry or the §9 report.
A second, closeout pass then ran verification and fixes that were skipped or
wrong in the first pass. Both passes are reported together here since they
are one continuous piece of work on one task.

Did (implementation pass): rewrote `_build_booking_instruction()`
(`app/services/ai_service.py`) with per-field granularity (service → name →
email → day → time, matching the order already implemented in `chat.py` and
in the pre-existing tests — see "Did not" below for a wording-table
discrepancy on this point); added the anti-invention instruction (always
present in collecting/scheduling phase, RO "NU inventa..." / EN "Do NOT
invent..."); added day/slot listing for the time-ask step using a
`"PASUL URMĂTOR: Spune EXACT: «...»"` / `"NEXT STEP: Say EXACTLY: «...»"`
verbatim-quote pattern specifically so slot times can never be paraphrased
away from `day_slots`; added `_build_schedule_summary()`,
`_format_times()`, `_schedule_day_hours()`, `_parse_hhmm()`,
`_format_hhmm()` and four lookup tables (`_RO_WEEKDAY_RANGE`,
`_RO_WEEKDAY_SINGLE`, `_EN_WEEKDAY`, `_RO_TO_EN_WEEKDAY`,
`_RO_TO_EN_MONTH`) as module-level helpers in the same file; threaded
`client.schedule` into `build_system_prompt()`'s existing call to
`_build_booking_instruction()` (one new line, `schedule=client.schedule`).
Removed all 12 `xfail(strict=True)` marks from `tests/test_collected_hint.py`
(`TestOneFieldAtATime` ×8, `TestBugFix2AvailableDaysInInstruction` ×4) —
all 12 now pass for real. Added 4 new tests in `TestT06AntiInvention` for
T0.6's own acceptance criteria (a regex-based check that no HH:MM token
in the instruction is absent from the selected day's `day_slots`, run
parametrized RO/EN; an exact-match check that `_build_schedule_summary()`
reproduces the wording table's own worked example verbatim; a check that
a closed day never appears in the day-ask instruction).

Did (closeout pass, this session's second half — the six items requested):
(1) Verified D5 by reading code, not grepping: `generate_booking_message()`
(chat.py's SC4 short-circuit, `chat.py:1136` and `:1161`) emits every
field-ask message directly in Python, with zero GPT calls, for any
professional-plan client with `phase` in `("collecting","scheduling")` —
confirmed both branches of SC4 (on-topic and off-topic) always `return`
before reaching the GPT call at `chat.py:1187`, and confirmed
`generate_booking_message()` never returns an empty string for those two
phases (so the `if _py_msg:` guard at `chat.py:1144` can never fall
through). The `"...Spune EXACT: «...»"` line built by
`_build_booking_instruction()` is embedded into `system_prompt` at
`chat.py:641` on every turn, but is only ever transmitted to GPT if
execution reaches `chat.py:1187` — which, for a professional client with
phase in collecting/scheduling, it structurally cannot, because SC4
intercepts first. Net finding: **D5 holds for a clean five-field booking —
zero GPT calls — but T0.6's per-field instruction text is currently
unreachable dead weight on that exact path** (it is built every turn and
discarded). It is not dead in general: it's exercised directly by the unit
tests, and would be the live text sent to GPT for a genuinely novel/
off-topic turn *if* one ever reached the GPT call while phase is
collecting/scheduling — which, per this same reading, none currently can
for professional clients. This is a real finding, filed below, not
something T0.6 is scoped to fix (chat.py is out of scope). No existing test
asserts GPT call count on any booking turn — confirmed by
`grep -rn "call_count\|assert_not_called\|assert_called" tests/` (no
matches) and by `pytest -q -k "gpt_call or zero_gpt or call_count or
gpt_zero"` (332 deselected, 0 selected) — this remains T1/T2's job per
BACKEND-STATE.md's prior note, unchanged by this session.
(2) Fixed a real bug in the first pass's own anti-invention test: the
extraction regex `r'\b([01]\d|2[0-3]):[0-5]\d\b'` had a capturing group
around only the hour digits, so `re.findall` returned truncated fragments
("09") instead of full HH:MM tokens ("09:00"), which happened to still fail
loudly (caught immediately when first run) rather than silently passing.
Fixed to `r'\b(?:[01]\d|2[0-3]):[0-5]\d\b'` (non-capturing group) — matches
the identical character span, only changes what `findall` returns for it.
Added two negative-control tests proving the checkers actually catch a
violation rather than trivially passing on any input: `test_time_invention_
checker_catches_a_planted_bad_time` (plants "10:15" next to a real "09:00"
in a fabricated instruction string and asserts the checker isolates exactly
the planted one) and `test_schedule_summary_checker_catches_a_planted_
closed_day` (plants "duminică" into a fabricated summary and asserts the
real test's own assertion raises `AssertionError` against it).
(3) Pasted the verbatim RO/EN text inline in this session's chat transcript
for Dobre to compare against the approved wording table (not reproduced
again here — see the transcript, or read `app/services/ai_service.py`
lines 987–1083 directly, which is the same text).
(4) Fixed the EN slot-time phrasing bug: `_format_times()`'s EN branch
carried a leading "at "/"between " that duplicated the verb already present
in the surrounding "I have {times} available" template, producing
"I have at 09:00, 09:30 and 10:00 available." Removed the leading
preposition for EN only (RO untouched — RO's template has no verb of its
own, so RO's "la"/"între...și" prefix is load-bearing there) and changed
the EN range word from "between X and Y" to "X to Y" to match the
requested target output exactly. Verified against all three target forms
(enumerated, range, truncated) via direct `_format_times()` calls — outputs
matched character-for-character.
(5) Resolved the session-numbering discrepancy (see the note above Session
6's placeholder entry, and Current position at the top of this file) and
numbered this session 7. Updated the Task status table (T0.6 → done) and
Current position (active task → T0.7). Updated the baseline — see the note
inline in Current position explaining why the closeout instructions'
specified "327" was superseded by "329" (the two negative-control tests
from item (2) above were added after 327 was measured but before the
baseline line was written; 329 is what the final, single, end-of-session
`pytest -q` run actually reports).

Did not: touch `app/routers/chat.py`, the state machine, or any
short-circuit (verified via `git diff --stat`, below) — matches T0.6's
declared scope exactly. Did not fix the dead-instruction-text finding from
item (1) above — out of scope, filed as a Finding. Did not silently accept
the closeout instructions' "327" baseline number once it was known to be
stale — flagged and corrected instead (see Current position note).

Broke and fixed: the regex bug described in item (2) above was introduced
and fixed within this same session, before it was ever reported as done —
not a regression against the prior baseline. No other breakage; full-suite
diff against the prior baseline is +18 passed (12 formerly-xfailed + 6 new),
0 change to the 2 named failures, 0 change to skips.

Open questions:
- Session 6's placeholder entry above needs a real author if one exists —
  see its own "Open questions" line.
- FIELD ORDER discrepancy: the approval-gate message that unblocked T0.6
  this session stated "FIELD ORDER: name -> service -> email -> day ->
  time. This matches the current implementation." That is factually wrong —
  BACKEND.md §3 states the fixed order as "service -> name -> email -> day
  -> time," `chat.py`'s own `awaiting_field` assignment chains (e.g.
  `chat.py:1130-1135`) check `service` before `name` in every instance
  grepped, and the pre-existing (non-xfail) tests in
  `TestOneFieldAtATime`/`TestBugFix2AvailableDaysInInstruction` are written
  service-first (e.g. `test_name_missing_asks_only_name_ro` sets
  `service="detartraj"` and expects the NAME step next). This session
  implemented service-first, per BACKEND.md §3 and the code/tests, and did
  not change field order anywhere. Flagging per BACKEND.md's own instruction
  ("if you believe one of them is wrong, say so... rather than re-deriving
  the whole map") rather than silently reconciling it.
- `generate_booking_message()` (`app/services/ai_service.py:584-695`) is the
  function that actually produces every customer-facing field-ask message
  during a real booking (see D5 finding above) — but it still uses old,
  informal-tone placeholder text ("Cum te cheamă?", "Ce email ai?") that
  does not match the formal wording table supplied at this session's
  approval gate ("Cum vă numiți?", "Pe ce adresă de email să trimit
  confirmarea?"). T0.6's declared scope was `_build_booking_instruction()`
  only, so this was not touched. Filed as a Finding below — whichever task
  updates real customer-facing booking text next (T0.7, or a new task)
  needs to know the wording table's text has not yet reached the function
  customers actually see.
  **[RESOLVED 2026-08-18, Session 8, T0.6b]** — see the Session 8 log entry.

### Session 8 — 2026-08-18 — T0.6b (move approved wording into generate_booking_message())

**Continuity check (required by this task's own instructions before
starting).** Session 7's log entry was present and complete before this
session began — verified by `grep -n "^### Session 7" docs/BACKEND-STATE.md`
(found at what was then line 606) and reading it in full: it has Did / Did
not / Broke and fixed / Open questions, matching the standard format. Not
missing or cut off. Proceeded without needing to reconstruct anything.

Did: rewrote `generate_booking_message()` (`app/services/ai_service.py:584-`,
now longer) to use the approved wording for every step it can actually
reach: SERVICE ask (with the service-first field order confirmed correct in
Session 7 — the two-line reword Dobre supplied this session, "Pentru ce
serviciu doriți programare?"/service-first NAME "Mulțumesc. Pentru
{service}, cum vă numiți?", supersede T0.6's original table entries per
this session's own instructions), NAME ask, EMAIL ask, DAY ask, TIME ask
(day known), and the FINAL CONFIRMATION ask (the function's `phase ==
"scheduling"` branch). Added a new small helper,
`_day_phrase_from_state()`, to render a clean capitalized day phrase
("Luni, 30 martie" / "Monday 30 March") from `available_days`, since
`booking_state["day_name"]` is stored fully upper-cased by `chat.py`
or in the day templates directly. Reused T0.6's `_build_schedule_summary()`
and `_format_times()` unchanged, as instructed — the DAY-ask step now calls
`_build_schedule_summary()` instead of the old inline schedule-string
builder (which also fixes a real pre-existing bug: the old code listed up
to 5 specific calendar dates when asking which day, inventing/pre-empting
choices the same way T0.6's anti-invention work in
`_build_booking_instruction()` was built to prevent — the new version never
lists specific dates, only the recurring weekly schedule). Did NOT touch
`_build_booking_instruction()`, `app/routers/chat.py`, or the state
machine — verified via `git diff --stat` (below).

Caught and fixed one bug of my own before reporting: the FINAL CONFIRMATION
branch initially passed `capitalize=not en` to `_day_phrase_from_state()`,
which is backwards for the RO case (`en=False` → `not False = True` →
capitalized "Luni" mid-sentence, when the approved template's lowercase
`{day}` placeholder wants "luni" there). Caught by directly executing the
function and reading the output character-by-character against the
approved template before writing tests against it, not by a test failure —
fixed to `capitalize=False` (the flag has no effect on the EN branch
regardless, since `_EN_WEEKDAY` capitalization is unconditional there).

Investigated the required scope boundary before assuming the whole wording
table applied here: read every one of the six categories this session's
task listed beyond the field-order asks (INVALID EMAIL, DAY REQUESTED
FULL/OUTSIDE/PAST/NOT-UNDERSTOOD, TIME REQUESTED TAKEN, AFTER BOOKING,
CANCELLED MID-FLOW) against the actual `chat.py` control flow, and found
none of them are ever routed through `generate_booking_message()` — each is
built by a separate, already-existing hardcoded short-circuit in `chat.py`
(or, for AFTER BOOKING, in `appointment_service.py`). Implementing them
here would have been unreachable dead code, the same class of problem
Session 7 found for `_build_booking_instruction()`'s per-field text. Did
not implement any of the six; filed each with an exact file:line citation
as a Finding (see below) instead of silently skipping or silently
overstepping scope to wire them up.

Investigated the "argue the test conflict before touching anything"
requirement and found there was no conflict to argue:
`grep -rn "generate_booking_message" tests/` returned zero matches before
this session (confirmed no test calls the function directly), and a
follow-up grep for every old placeholder string
(`"Cum te cheamă"`/`"Ce email ai"`/`"Ce serviciu vrei"`/etc.) across
`tests/` also returned zero matches, including at the HTTP-response level.
Recorded as D18 rather than fabricating a resolution to pre-existing tests
that don't exist — see D18 for the full three-search argument.

Did not: touch `_build_booking_instruction()`, `app/routers/chat.py`, or
`app/services/appointment_service.py`. Did not implement INVALID EMAIL, DAY
FULL/OUTSIDE/PAST/NOT-UNDERSTOOD, TIME TAKEN, AFTER BOOKING, or CANCELLED
MID-FLOW (out of reach within this task's declared scope — see Findings).
Did not weaken, delete, or reinterpret any existing test.

Broke and fixed: the `capitalize=not en` bug described above — introduced
and caught within this same session, before being reported as done; not a
regression against the prior baseline. Ran the full booking-adjacent test
files individually (`test_collected_hint.py`, `test_bug_fixes.py`,
`test_api.py`, `test_production_ready.py`, `test_isolation.py`) plus one
final whole-suite `pytest -q` — same 2 pre-existing named failures, no
others, no skips changed.

Open questions:
- The six unreachable wording categories (Finding above) all need
  `chat.py` changes to become reachable — either as part of T0.7 (which
  already covers CANCELLED-mid-flow-adjacent and AFTER-BOOKING-adjacent
  ground per its own roadmap entry, business phone in confirmation) or a
  new task. Not resolved here.
- DAY REQUESTED FULL/OUTSIDE/PAST/NOT-UNDERSTOOD appear not to be
  distinguished as separate cases anywhere in the current code at all —
  worth confirming with a dedicated read of the day-handling short-circuits
  before scoping whatever task picks this up, since "add the message" and
  "add the classification that decides which message" are different sizes
  of work.

### Session 9 — 2026-08-18 — T0.6c (customer-facing string inventory + app/messages.py)

**Continuity check.** Session 8's log entry was present and complete
before this session began (verified by reading it directly — Did / Did
not / Broke and fixed / Open questions, all present). Not missing or cut
off.

**Phase 1 (read-only inventory)** ran as a separate turn within this same
session, per the task's explicit "stop and wait for Dobre's go" instruction
between phases. Its full output is filed in Findings above (including the
correction to Session 8's AFTER BOOKING claim and the headline finding that
T0.6b's own approved FINAL_CONFIRMATION text is unreachable). No code was
touched in Phase 1.

**Phase 2 (this turn) did:** created `app/messages.py` — 35 keys, each
`{"ro": ..., "en": ...}`, plus `get_message(key, language)` which raises
`MessageKeyError`/`MessageLanguageError` rather than returning `""`.
Rewired the 28 keys that correspond to a single reachable call site:
8 sub-templates in `generate_booking_message()` (`ai_service.py`, the
approved SERVICE/NAME/EMAIL/DAY/TIME-ask wording from T0.6b — the
`scheduling`/FINAL_CONFIRMATION branch was left untouched, since Phase 1
established it's unreachable), 12 in `chat.py` (message-limit-exceeded,
session-already-done, cancelled-mid-flow, 5 service-change-ack variants,
day-weekday-mismatch, the appointment-creation try/except fallback,
after-booking-default, invalid-email), 6 in `appointment_service.py`
(the create_appointment failure reasons — left the dead, discarded
success-string at its original call site untouched), and 2 in
`ai_service.py::AIService.chat()`'s OpenAI-error fallbacks. Added 5 keys
for approved messages with no call site at all (DAY_REQUESTED_FULL,
DAY_OUTSIDE_WORKING_HOURS, DAY_IN_THE_PAST, DAY_NOT_UNDERSTOOD,
EMAIL_CHANGED_MID_FLOW) — unused, as instructed. Added 2 keys for T0.6d
(TIME_REQUESTED_TAKEN, FINAL_CONFIRMATION) populated with the approved
wording but wired to nothing.

Did NOT add separate new keys for the "ask time on {day}" (7 sites),
"Cum te cheamă?" (5 sites), or "no slots for relative day" (4 sites)
categories the task asked for keys on — traced each and found their
eventual target is one of the keys already created (ASK_TIME_WITH_SLOTS/
ASK_TIME_NO_SLOTS for the first, ASK_NAME for the second,
DAY_REQUESTED_FULL/DAY_OUTSIDE_WORKING_HOURS for the third), so a
separate key would just be a same-content duplicate. Documented the
site→key mapping in `app/messages.py`'s module docstring and in Findings
above instead of creating redundant keys. Flagging this as a deliberate
deviation from a literal reading of the task's instruction, not an
oversight — happy to add the separate keys if Dobre wants them kept
distinct regardless of the overlap.

Verified every rewired site byte-identical two ways: (1) a standalone
script (`verify_t06c.py`, scratchpad) computing before/after for all 20
non-`generate_booking_message()` keys × 2 languages = 40 checks, 0
mismatches; (2) re-running all 132 of T0.6/T0.6b's existing pinned-string
tests in `test_collected_hint.py` unchanged — all still pass, which is
exactly what proves `generate_booking_message()`'s 8 rewired sub-templates
render identically post-rewrite. Added `tests/test_messages.py` (16 new
tests): module-level tests (every key has ro+en, missing key raises,
missing language raises, no key resolves to empty), byte-identical pins
for all 12 non-generate_booking_message/non-appointment_service.py/
non-ai_service.py sites moved this session grouped into fewer test
functions, the appointment_service.py failure-reason pins, the OpenAI
fallback pins, and two "actually wired, not just correct" tests
(`inspect.getsource()` asserting `get_message(` appears and the specific
old literal doesn't, for both `appointment_service.py` and
`generate_booking_message()`).

Left untouched, per the task's explicit "do not rewire yet" list: the 4
TIME-TAKEN sites, ~7 ask-time-on-day sites, 3 live FINAL-CONFIRMATION-ish
sites (2 live + the dead `generate_booking_message()` branch), 5
"Cum te cheamă?" sites, 4 relative-day sites — 23 sites total. Left
untouched, per "unreachable, do not rewire": `chat.py:1218-1269` (false
confirmation blocker), `chat.py:1327-1398` (suffix blocks),
`generate_booking_message()`'s own `scheduling` branch, the discarded
success string in `appointment_service.py::create_appointment()`, and
`ai_service.py::build_system_prompt()`'s dead default `confirmation_message`
— 5 more. 23 + 5 = 28 sites from the Phase 1 inventory remain unmoved.

Did NOT move the confirmation-email templates (`email_service.py`) into
`app/messages.py` — they're Romanian-only with no English text to pair
them with, and `app/messages.py`'s own contract (every key needs both
languages, enforced by a test written this session) can't be satisfied
without either inventing English text (forbidden — zero behaviour change)
or weakening that contract. Filed as T0.8b instead. Did NOT move the
rate-limit/spam/500-handler strings — explicitly deferred to the roadmap
per the task's own instructions, not my judgment call.

Did NOT touch `_build_booking_instruction()`, `_format_times()`,
`_build_schedule_summary()`, the field order, or any short-circuit's
decision logic. Did NOT implement any of the four day cases. Did NOT
delete or weaken any existing test — none of T0.6/T0.6b's pre-existing
tests needed an argued-conflict resolution (all still pass unchanged
against the rewired code), so no new D-decision was needed for that
specific concern (D6/D18-style).

Broke and fixed: none — every rewired site was verified byte-identical
before being reported as done (see verification method above), so nothing
shipped broken this session.

**Counts** (as requested):

| Metric | Count |
|---|---|
| Total keys in `app/messages.py` | 35 |
| Wired to a live, reachable call site | 28 |
| Wired but the site is unreachable | 0 (unreachable sites were left as literals, not moved) |
| Unused (approved message, no call site) | 5 |
| Added for T0.6d, deliberately left unwired | 2 |
| Sites from the Phase 1 inventory remaining unmoved | 28 (23 deferred-to-T0.6d divergent sites + 5 dead/unreachable sites) |

Open questions:
- Whether Dobre wants separate T0.6d keys for the 3 categories where I
  mapped onto an existing key instead of creating a new one (see "Did
  NOT add separate new keys" above) — easy to add if the overlap isn't
  wanted.
- T0.6d itself needs its own approval-gate wording table before any of
  the 23 divergent sites get rewired — not scheduled, no wording
  requested yet.
- T1.5 (chat.py rewrite) is now on the roadmap but explicitly gated
  behind T1, which is itself gated behind T0.8. Sequencing unchanged by
  this session.

### Session 10 — 2026-08-18 — T0.6-INV (transcript provenance trace, read-only)

Did: traced every bot line in the live `dentplus` transcript to a source
(file:line, or instrumentation where reading alone was insufficient — see
the Findings entry immediately below for the full account and exact
citations). Discovered, via `git log`/`git diff --stat`/`git cat-file`
against `origin/main`, that local `main` has never been pushed and
`origin/main` contains a structurally different, pre-state-machine
implementation. Built and ran an instrumented replay
(`scratchpad/replay_transcript.py`, outside the repo) of the transcript's
14 user turns against current local code, using `DEBUG=true`'s
pre-existing `_diag()` hooks (no code edited) plus one runtime-only
monkeypatch of `AIService.chat`, against a scratch copy of `data/flowzy.db`
(real dev DB untouched). Confirmed empirically that `generate_booking_message()`
is live and reachable in current local code, and equally empirically that
current local code does not reproduce two structurally significant parts
of the transcript (SERVICE wording, TIME slot-list formatting) — narrowing
the likely deployed state to somewhere between Session 7 (T0.6, when
`generate_booking_message()`/SC4 first existed with informal placeholder
wording) and Session 8 (T0.6b, which reworded it). Answered Q3 (field-order
bug, `chat.py:219-232`) and Q4 (email regex/reachability/D8) by direct
reading, corroborated by the same replay. Corrected BACKEND.md §3's
Known-defects row 8 (business phone claim) and annotated Session 9's Phase
1 inventory as correct-for-this-repo-but-not-for-production, per this
task's explicit instruction not to edit prior findings silently.

Did not: propose or make any fix, wording change, short-circuit change, or
test change (explicitly out of scope). Did not determine the exact
deployed commit/build — that requires Railway's dashboard, not accessible
from this repository. Did not modify any tracked file other than this
documentation and (with authorization from BACKEND.md's own rules) the
one `[CORRECTED]` line in BACKEND.md §3.

Broke and fixed: nothing — read-only investigation; `git status` clean
throughout and at close (pasted below the Findings entry).

Open questions:
- Which exact commit/build Railway is currently serving for `dentplus` —
  needs the Railway dashboard, not derivable from this repo.
- Whether the deploy gap found here also explains other clients'
  live-vs-reported divergence, or is specific to when `dentplus` was last
  (re)deployed.
- Whether Dobre deploys via GitHub-integration or `railway up` CLI — the
  two would need different fixes (push to `origin/main` vs. redeploy from
  local) and this investigation could not distinguish them from the repo
  alone.

- 2026-08-18, T0.6-INV (Session 10): **headline finding — the live widget
  is not running the code in this repository, at any commit.** Read-only
  git investigation: local `main` (HEAD `2c3af6c`, this work stream's own
  T0–T0.6c work) is **6 commits ahead of `origin/main`** (`git rev-list
  --left-right --count origin/main...main` → `0  6`); the only configured
  remote is `origin` = `https://github.com/dobrebogdan19/flowzy-v5.git`.
  `origin/main` (HEAD `097f27e5`, dated 2026-02-08, "add dobre_starter
  client") has a **135-line `chat.py`** with no `booking_state`, no
  phases, no short-circuits — appointment creation there is entirely
  GPT-driven via a `[PROGRAMARE:]` tag regex (`parse_appointment()`,
  verified by reading `git cat-file -p origin/main:app/routers/chat.py`
  in full) — and `app/messages.py` **does not exist there at all**
  (`git cat-file -e origin/main:app/messages.py` fails). `git diff --stat
  origin/main main -- app/routers/chat.py app/services/ai_service.py
  app/messages.py` → +2714/−198 across those three files alone. None of
  this work stream's sessions have ever pushed to GitHub, and no session
  report in this file has ever included a push/deploy step — every
  "done" status here (T0 through T0.6c) was measured against local
  `pytest` runs and, once, a manual local-widget smoke test (Session 5),
  never against what Railway actually serves.

  That alone would suggest production is running `origin/main`'s
  primitive GPT-only version — but the live transcript contradicts that
  too. `dentplus` does not exist in the local DB; `demo_professional_ro`
  is the local client whose config is the actual match (verified by
  direct DB query): `bot_name="Ana"`, `business_name="DentPlus Clinic"`,
  `widget_config.welcome_message` = "Bună! 😊 Sunt Ana, asistentul
  virtual DentPlus. Cu ce te pot ajuta?" (byte-identical to the
  transcript's first line) and `widget_config.greeting_template` =
  "Bună! 😊 Sunt {bot_name} de la {business_name}. Cu ce te pot ajuta
  azi?" (formats to a byte-identical match of the transcript's second
  line) and `widget_config.confirmation_message` = "✅ Gata, {name}! Te
  așteptăm pentru {service} pe {date} la ora {time}. Vei primi un email
  cu detaliile!" (byte-identical to the transcript's final line).
  `greeting_template`-based greetings and per-client `confirmation_message`
  templating exist **only** in the current local code
  (`ai_service.py:1107,1141-1142`; `chat.py:736-750`) — `origin/main`'s
  `build_system_prompt()` has no such mechanism, it's a hardcoded example
  string. So the live app is not `origin/main` either.

  Built an instrumented replay (`scratchpad/replay_transcript.py`, run
  from the OS scratch temp dir, never inside this repo) to settle
  whether it's the *current* local HEAD: ran against a **scratch copy**
  of `data/flowzy.db` (real dev DB never touched — verified `git status`
  clean, below), `DEBUG=true` (uses chat.py's own pre-existing `_diag()`
  hooks — zero lines of the repo edited to get this signal),
  `AIService.chat` monkeypatched at runtime only (never in source) to a
  stub returning a `[[GPT WAS CALLED]]` marker so GPT-reached turns are
  unambiguous, driving all 14 of the transcript's user turns against
  `client_id=demo_professional_ro` over a real ASGI `httpx` client. Full
  output: `scratchpad/replay_output2.txt` (2998 lines). Result:
  **current local code does NOT reproduce the transcript either** —
  concretely, turn 3 ("dobre bogdan") on current code returns
  `generate_booking_message()`'s real, live, T0.6b-approved
  `ASK_SERVICE` text — "Pentru ce serviciu doriți programare? Avem:
  ..." — formal register, sourced from `app/messages.py`. The
  transcript's actual bot line for the equivalent turn is "Ce serviciu
  vrei să programezi? Avem: ..." — informal register, same service list.
  Turn 8 ("miercuri", first time-ask) on current code returns
  `_format_times()`'s truncated form ("...am liber la 09:00, 09:30,
  10:00 și încă câteva ore...", `ai_service.py:867-900`); the transcript
  shows a raw, untruncated 19-slot enumeration, twice. Both mismatches
  are structurally significant (different code paths / different
  helper-function usage), not just cosmetic.

  **Reconciling all three data points:** `app/messages.py`'s own module
  docstring and Session 7's own Findings entry (this file, "Session 7 —
  ... T0.6", Findings) record, verbatim, that `generate_booking_message()`
  used the literal string "Ce serviciu vrei să programezi?" **before**
  T0.6b (Session 8) reworded it to the current formal text — and Session
  8's own log records that the DAY-ask step used "the old inline
  schedule-string builder" before that same session wired in
  `_build_schedule_summary()`/`_format_times()`. The transcript's wording
  and raw-slot-dump behavior match that **pre-T0.6b** state of this same
  function, not any commit reachable in this repository (05e196d, the
  first commit, already bundles "in-progress booking state machine
  rewrite (uncommitted from prior sessions)" — meaning
  `generate_booking_message()` and its pre-T0.6b wording predate this
  entire work stream's first commit and were never captured standalone).
  This is a reconstruction from string-matching evidence, not a
  certainty — the exact intermediate state cannot be checked out, since
  Sessions 1–9's work is squashed into `05e196d`/`ac8c4b6`/`0bb49c6`/
  `5fae5fe`/`a9d0fd2`/`2c3af6c`, six commits with no finer-grained
  history.

  **Answering Q2 directly: yes, `generate_booking_message()` is real,
  reachable, tested code in this repository today** — the replay proves
  it empirically, not just by reading — but that fact has no bearing on
  what `dentplus`'s customers see, because **this repository's code has
  never been verified to reach production.** T0.6b's "6 steps delivered"
  and this session's own Phase 1 "5 messages reachable and correct" were
  both true statements about local code, checked with local tests,
  against a target (production) that was never checked. That gap —  not
  any single string — is the mechanism behind four consecutive sessions'
  reported-delivery-vs-live-behaviour divergence. Cannot be resolved
  further from this repository; needs Railway's dashboard (deployed
  commit/build hash) directly, which is not accessible from here.

  Findings from reading the current live-reachable code (independent of
  the deploy-version question, all confirmed either by direct reading or
  by the replay above — see the full Q1–Q5 report filed alongside this
  entry for exact wording/citations per bot line):
  - **FIELD ORDER bug, confirmed by reading and reproduced by replay**
    (Turn 2 → "Cum te cheamă?"): the idle→collecting transition
    (`chat.py:219-232`) computes `awaiting_field` from a chain that
    checks `name → email → day → time` and **never checks `service`
    first** — every other `awaiting_field` computation in the file (SC4
    itself at `chat.py:1098-1104`, the post-GPT `FIX 1` block at
    `chat.py:1282-1294`) does check service first. Since `booking_state`
    is freshly reset to `DEFAULT_BOOKING_STATE` at this exact point
    (`chat.py:220`), `name` is always empty, so `awaiting_field` is
    unconditionally set to `"name"` on turn 1 of every booking,
    regardless of whether a service was pre-filled. This is why the
    transcript (and the replay) ask for the name before the service —
    the fixed order (`service → name → email → day → time`, BACKEND.md
    §3) holds everywhere else in the file; this one site is the sole
    exception, and it fires on literally every booking's first turn.
    Corrects Session 8's approval-gate claim that the current
    implementation is service-first throughout — it is, except here.
  - **Email regex has no real TLD validation**
    (`_EMAIL_RE`, `chat.py:23`): `[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}`
    accepts any 2+-letter string after the final dot — "cmm" satisfies
    `[a-zA-Z]{2,}` exactly like "com" would. No TLD allow-list exists
    anywhere in the codebase.
  - **Field extraction is gated to `phase == "collecting"` only**
    (`chat.py:256`, `extracted = {}` / `if phase == "collecting":`):
    once phase flips to `"scheduling"` (`chat.py:542-545`),
    `extract_all_fields()` — the only code that can overwrite
    `booking_state["email"]` — is never called again for that booking.
    Every scheduling-phase short-circuit (SC-CONFIRM `chat.py:705`, SC2
    `chat.py:785`, SC3 `chat.py:951`, standalone negation-reset
    `chat.py:660-700`) only inspects the message for negation, a day
    match, or a time value — never for an email pattern — so a new email
    typed at the confirmation screen is silently dropped, and SC2
    (`chat.py:934-946`) re-renders the identical confirmation from
    unchanged state. Saying "nu" doesn't reach it either: the negation
    short-circuit (`chat.py:660-700`) resets only `time`/`phase`/
    `awaiting_field`, never `email`. **D8's email-overwrite correction
    mechanism is real but is structurally unreachable at the one moment
    a customer would use it** (looking at the confirmation screen,
    phase already `"scheduling"`).
  - **`_is_offtopic_collecting()`** (`ai_service.py:747-780`) has no
    carve-out for an on-topic clarifying question ("ai alte servicii?")
    — it whitelists only affirmation/negation/abort/email/digit/
    awaiting-name/day-words as "not off-topic," so a genuine service
    question falls through to the generic redirect
    (`chat.py:1137-1141`, itself hardcoded, formal register, in no
    wording table). Reproduced identically by the replay (Turn 4).
  - **`_format_times()` (`ai_service.py:867-900`) is real and is used by
    `generate_booking_message()`** (`ai_service.py:682`, confirmed live
    by the replay) — but at least 5 other hand-rolled sites build
    `", ".join(slots)` directly and never call it: the standalone
    scheduling-negation reset (`chat.py:686`), SC2-negation
    (`chat.py:825`), SC3-negation (`chat.py:967`), the "collecting + time
    + negation" re-ask (`chat.py:1060-1061`), the day-change
    short-circuit (`chat.py:580-581`). None of these truncate or
    range-collapse a long slot list.
  - **`booking_state["day_name"]` is stored upper-cased for internal
    matching** (documented at `ai_service.py:592-597`, "never render
    that directly") — every hand-rolled short-circuit that reads
    `day_name` straight into a customer-facing string (SC2/SC3
    confirmation text `chat.py:920,999-1003`, the day-change
    short-circuits `chat.py:579,674-678,812-816,848-852`) renders the
    raw upper-cased form. Only `generate_booking_message()`'s calls to
    `_day_phrase_from_state()` (T0.6b) produce clean casing.
  - **No business phone in the confirmation message, contra BACKEND.md
    §3's defect table.** Neither `AFTER_BOOKING_DEFAULT`
    (`app/messages.py:78-81`) nor `demo_professional_ro`'s own configured
    `widget_config.confirmation_message` (verified — this is what
    actually renders, and it byte-matches the transcript's final line)
    contains a `{phone}` placeholder or any phone text. D10
    (`BACKEND-DECISIONS.md:127-148`) requires it. BACKEND.md §3's
    Known-defects row 8 claims this is "closed by D10 ... confirmation
    message states the business phone instead" — **that claim is
    factually wrong**, corrected below with a `[CORRECTED]` tag per
    BACKEND.md's own rule (§0: "If something in this file is factually
    wrong... say so out loud and correct it here").
  - **tu/dumneavoastră mixing is structural, not incidental.**
    `app/messages.py`'s templates and every hardcoded chat.py
    short-circuit literal are fixed strings with no tone parameter —
    `generate_booking_message()`'s signature
    (`ai_service.py:617-623`) has no `tone` argument at all. GPT-driven
    replies do follow `client.widget_config.tone` via `tone_instr`
    (`ai_service.py:1109-1138`), which for a "friendly"-tone client
    (`demo_professional_ro`'s configured tone, matching the transcript's
    entirely-informal register) explicitly forbids "dumneavoastră"/"vă"/
    "doriți". Python-authored text (formal) and GPT-authored text
    (tone-following, informal) are therefore guaranteed to clash inside
    one conversation whenever both appear — which they do on every
    booking. The SC4 redirect literal (`chat.py:1140`) is itself always
    formal regardless of what it's concatenated with, compounding this.

  **Corrections to the Phase 1 inventory (Session 9) and to BACKEND.md
  §3, made explicitly per this task's instructions — not silent edits:**
  - Session 9's Duplication table marked SERVICE/NAME/EMAIL/DAY/
    DAY-TIME-AVAILABLE as "Yes — now via `app/messages.py`" for approved
    wording. **This is correct for the current local repository** (the
    replay proves it) **but is not what a live customer sees**, because
    of the deploy gap documented above. Not a wording-table error on
    Session 9's part — their scope was explicitly "does this repo's code
    call the approved text," which it does. Filing the distinction here
    since the live transcript makes it load-bearing for the first time.
  - BACKEND.md §3's Known-defects table, row 8, is corrected below
    (`[CORRECTED 2026-08-18]`) — the confirmation message does not, in
    fact, state the business phone.

  Instrumentation used: `DEBUG=true` (pre-existing, zero code changed)
  plus one runtime-only monkeypatch of `AIService.chat` in a standalone
  script outside the repo — never written to any tracked file. Verified
  removed/never-present: `git status` → "nothing to commit, working tree
  clean"; `git diff --stat` → empty. No repo file was read-then-modified
  this session; the DB touched was a scratch copy
  (`scratchpad/dentplus_repro.db`), never `data/flowzy.db`.

  Did not: propose or make any fix, wording change, or test change (task
  scope forbade it). Did not resolve which exact deployed
  commit/build Railway is serving — needs Dobre to check the Railway
  dashboard directly.
