# BACKEND-STATE.md

Memory between sessions. Claude Code updates this at the end of every session,
before writing the report. If this file is stale, the next session starts blind.

Append. Do not rewrite history. Do not delete entries.

---

## Current position

**Active task:** T0 — Authenticate the appointment read endpoints
**Last session:** Session 1 — 2026-08-07
**Blocked on:** migration 007 has not been run — awaiting Dobre's go-ahead per
BACKEND.md §4 ("running a migration before showing it to me" is prohibited)

---

## Task status

| Task | Status | Session | Notes |
|------|--------|---------|-------|
| T0 | awaiting approval | Session 1 | code + tests done, migration 007 not yet run — see below |
| T1 | not started | — | approval gate on harness API surface |
| T2 | not started | — | |
| T3 | not started | — | approval gate on the 12-scenario behaviour table |
| T4 | not started | — | |
| T5 | not started | — | approval gate on quota boundary behaviour |
| T6 | not started | — | approval gate on failure surfacing mechanism |
| T7 | not started | — | approval gate on retention periods; produces the legal numbers |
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
- 2026-08-07, T0: the task prompt's constraint "print the api_key ... in the
  client-creation endpoint response, once, at creation time" assumes a
  client-creation HTTP endpoint that does not exist in this codebase (clients
  are only ever created via folder sync). `app/routers/clients.py` is not in
  T0's declared scope, so no endpoint was added or changed to surface a key.
  Today the only way to read a newly-generated `api_key` is a direct DB
  query. See DECISIONS MADE below.

---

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
