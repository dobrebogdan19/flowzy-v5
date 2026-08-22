# BACKEND.md — the constitution for the backend hardening work

This document governs every session in this work stream. Read it first, every
session. If something in this file contradicts your instinct, this file wins.
If something in this file is factually wrong about the code, say so out loud and
correct it here — do not silently work around it.

---

## 1. What this work stream is

Making the SomehowAI backend safe to point a paying customer at.

Three properties must be true and provable before the first client is onboarded:

1. **Tenant isolation.** A dental practice must never be able to see another
   practice's appointments. Not through the API, not through a guessable id,
   not through a shared session.
2. **Message quotas are enforced in code.** 2000 and 5000 messages/month are
   sold on a pricing page. If the code does not enforce them, they are
   decoration.
3. **Data retention is a finite, implemented number.** The privacy policy must
   state a concrete duration. If no deletion job exists, the honest answer is
   "forever", and that answer is unacceptable.

Everything in the roadmap serves one of those three, or serves the ability to
*prove* one of those three with a test.

---

## 2. What this work stream is NOT

- Not a feature stream. No new endpoints, no new plans, no new booking
  capabilities, no Business tier work.
- Not a refactor. Do not restructure services, do not rename modules, do not
  "clean up while you're in there". Ugly code that works stays.
- Not a rewrite. If a fix appears to require rewriting a service, stop and
  report; the answer is almost always a smaller fix.
- Not a performance stream. Nothing here is about speed.
- Not a frontend/widget redesign. `static/widget.js` is touched only if a task
  says so.

---

## 3. Verified system facts

These were established by a read-only recon of the repo. **Treat them as true.
Do not re-derive them.** Re-running recon burns tokens and produces the same
answers.

If you discover a fact here is wrong, correct the line, mark it `[CORRECTED
<date>]`, and note it in BACKEND-STATE.md.

### Shape

- Python / FastAPI, async, single-process monolith. Entry point `main.py`.
- `uvicorn` in dev, `gunicorn -k uvicorn.workers.UvicornWorker` in prod.
- Railway, NIXPACKS, 1 replica. No worker, no queue, no broker.
  **[CORRECTED 2026-08-17]** "Single-process" and "no worker" are wrong.
  `Procfile` and `railway.json` both run
  `gunicorn main:app -w 4 -k uvicorn.workers.UvicornWorker ...` — **4 gunicorn
  worker processes**, sharing 1 Railway replica (one container, one
  filesystem). "No queue, no broker" is still true — there is no message
  queue or task broker of any kind, just 4 independent OS processes serving
  the same app. Startup (DB init, client-folder sync, the hourly
  session-cleanup task) runs once per worker, not once total — see the
  Findings entry in BACKEND-STATE.md for what this breaks.
- Startup does: DB init, client-folder sync, hourly session-cleanup task.
- Layout: `app/config.py`, `app/database.py`, `app/auth.py`, `app/middleware.py`,
  `app/models/{client,appointment,usage,session}.py`,
  `app/routers/{chat,clients,appointments,health}.py`,
  `app/services/{ai,calendar,email,session,client,appointment}_service.py`.
- Per-tenant config lives in `clients/{client_id}/{config.json,knowledge.txt}`,
  synced into the DB on startup.

### Data stores

- SQLAlchemy async. SQLite (`sqlite+aiosqlite`) locally, PostgreSQL
  (`postgresql+asyncpg`) in prod via `DATABASE_URL`.
- **Consequence that matters:** `.with_for_update()` is a no-op on SQLite. The
  double-booking guard therefore does not exist in local tests. Any test that
  claims to prove the locking path must run on Postgres.

### External services

- **OpenAI** — `AsyncOpenAI`, model from `OPENAI_MODEL`, default `gpt-4o-mini`.
  Sends system prompt + last 20 messages + current message. No retention or
  training opt-out configured.
- **Google Calendar** — event summary `{service} - {name}`, description contains
  customer name, email and service. OAuth token in `client.google_token` (DB)
  plus a local pickle.
- **SMTP** — Gmail by default, per-client override. Credentials as plaintext
  JSON in the DB.
- No analytics, no error tracker, no SMS, no object storage, no external queue.

### Booking state machine (the real one)

`idle -> collecting -> scheduling -> done`, fixed field order
`service -> name -> email -> day -> time`.

Python short-circuits handle negation, day change, invalid email and
confirmation without calling GPT. GPT is invoked only for genuinely novel or
off-topic turns. **This is design intent, not an accident. Preserve it.**
A test that causes GPT to be called during a clean booking has found a
regression.

**[CORRECTED 2026-08-17]** The paragraph above is verified accurate, not
aspirational — checked directly against `app/routers/chat.py`'s `chat()`
handler, which implements all four named short-circuits (negation, day
change, invalid email at `chat.py:1113-1114`, confirmation), phase
transitions, and the fixed field order, calling helpers defined in
`app/services/ai_service.py` (`extract_all_fields`, `find_matching_day`,
`_is_negation`, `_is_abort`, `_is_simple_affirmation`). This is a real,
substantial implementation (~1000+ lines in `chat.py`), not unbuilt design
intent — do not describe it as such in future recon.

Two specific, narrower pieces underneath it are genuinely incomplete,
confirmed by 20 of the 26 pre-existing failures in
`tests/test_collected_hint.py` (see BACKEND-STATE.md, Session 1 correction):
- `ai_service.py::_build_booking_instruction()` really does just branch on
  phase (idle vs. collecting/scheduling) and language, returning
  near-static text — it has no per-field granularity (it doesn't instruct
  GPT to ask only for the one still-missing field), doesn't list available
  day/slot data, and doesn't include an anti-date-invention instruction.
  12 failing tests (`TestOneFieldAtATime`, `TestBugFix2AvailableDaysInInstruction`)
  target exactly this gap.
- `session_service.py::get_booking_state()` really is minimal — it reads the
  last `system_state` history entry and returns it (or the default) with no
  defensive normalization: no invalid-JSON handling, no defaults-merging
  for a partial state, no migration of an old day-dict format, no
  reset-to-idle for an unknown phase. 7 failing tests
  (`TestGetBookingState`) target exactly this gap.

Neither gap means the state machine itself is unbuilt — the field-order
transitions and all four short-circuits work today, evidenced by the
passing suites (`test_bug_fixes.py`, most of `test_api.py`). The gaps affect
prompt quality during a genuine off-topic GPT turn mid-booking, and
robustness against a malformed/legacy stored state — not whether a clean
booking calls GPT. That said, no test in the current suite yet asserts GPT
call count end-to-end (that gap is `T1`/`T2`, not this correction) — the
"clean booking must produce zero GPT calls" property is design intent
confirmed by code inspection, not yet proven by a passing test.

### Known-dead paths

- The `[PROGRAMARE:]` tag mechanism is dead code. GPT emitting it is logged as a
  warning and ignored. The only creation path is a Python confirm short-circuit
  calling `AppointmentService.create_appointment()`.
- `CLAUDE.md` describes sessions as "in-memory, 30 min TTL". False. Sessions are
  persisted to the same relational DB with a 1-hour TTL, cleaned hourly.

Both of the above are stale docs, not bugs. They get fixed in T9.

### Known defects at the start of this work stream

| # | Defect | Task |
|---|--------|------|
| 1 | `GET /api/appointments/{client_id}`, `/today`, `/upcoming` have no authentication at all | T0 |
| 2 | Google OAuth tokens and SMTP credentials stored plaintext, with a code comment falsely claiming encryption | T8 |
| 3 | Raw customer messages logged at INFO level into `logs/*.log`, no rotation, no retention | T7 | **[CORRECTED 2026-08-22]** Two of the three claims were wrong, verified directly (not assumed) in T7 (Session 44). (a) Rotation already existed before T7 — `app/utils/logger.py`'s `RotatingFileHandler`s, `LOG_MAX_SIZE=10MB`/`LOG_BACKUP_COUNT=5`, predate this work stream. (b) The "logged at INFO into `logs/*.log`" half is also wrong, for a reason nobody had checked: every module logger is created via `get_logger(__name__)` → `logging.getLogger("app.routers.chat")` etc. — a **different** logger object from `"flowzy"`, the only one `setup_logging()` attaches handlers or a level to. Root logger level defaults to WARNING and nothing in this codebase lowers it, so every module logger's *effective* level is WARNING: `.info()` calls on any `app.*` logger are dropped before `isEnabledFor()` even lets them through, never reaching any handler, file or console. Confirmed directly (`logger.getEffectiveLevel()` → 30 on `app.routers.chat`, an `.info()` call producing no output, a `.warning()` call reaching stderr only via Python's `lastResort` handler, unformatted). Practical effect: essentially no `app/services`/`app/routers` logging — not just customer messages, ALL of it, at every level except what happens to be WARNING+ and lands unformatted on stderr — reaches `logs/flowzy.log` or `logs/errors.log` today. This is a real, bigger, still-unfixed defect (see BACKEND-STATE.md Session 44 Findings) — a separate task, not fixed in T7 since it's a hierarchy change with wide blast radius. What T7 *did* fix, independent of this: the 4 call sites that put raw/truncated customer message content into a log call at all are now `.debug()`, not `.info()` — correct regardless of whether the hierarchy bug above is ever fixed. |
| 4 | Appointments never deleted. `cleanup_usage.py` only purges Usage/RateLimit rows, and it is unconfirmed whether it runs at all in prod | T7 |
| 5 | Calendar event creation can fail silently after retries; the DB appointment is kept with no calendar event and nobody is told | T6 |
| 6 | No test drives `POST /api/chat/{client_id}` end to end | T1, T2 |
| 7 | `data/*.txt` is not gitignored (`data/*.json` is) and those files contain conversation fragments | T9 |
| 8 | Phone is a stored `Appointment` field that is never collected or validated — hardcoded `None` | **[CORRECTED 2026-08-17]** closed by D10 — column is dropped, not collected; confirmation message states the business phone instead; migration parked alongside T9. **[CORRECTED 2026-08-18]** The 2026-08-17 correction's second claim is wrong — verified by reading both `AFTER_BOOKING_DEFAULT` (`app/messages.py:78-81`) and a real client's configured `widget_config.confirmation_message` (`demo_professional_ro`, byte-matches a live transcript's final line): neither contains a `{phone}` placeholder or any phone text. D10 requires it; nothing in the code delivers it. See BACKEND-STATE.md Session 10 (T0.6-INV) Findings. |

---

## 4. Prohibited

Doing any of these is a failed session, regardless of whether the code works.

- Weakening, deleting, skipping or `xfail`-ing an existing test to make a suite
  pass.
- Changing a test's assertion to match observed behaviour without first arguing,
  in writing, why the original assertion was wrong.
- `except Exception: pass`, bare `except:`, or broadening an exception handler to
  make an error stop appearing.
- `time.sleep()` / `asyncio.sleep()` as a fix for a race or a flaky test.
- Adding a real network call in a test. Every external boundary is faked.
- Logging a secret, an API key, a token, or a raw customer message at any level.
- Running a migration before showing it to me.
- Editing files outside the task's declared scope.
- Committing. I commit. You report.
- Adding a dependency that is not named in the task.
- Marking a task complete without running the acceptance checks and pasting
  their output.

---

## 5. Working discipline

**One task per session.** A session covers exactly one `Tn`. When it is done,
stop. Do not start the next one because it "looks quick".

**Scope is a fence, not a suggestion.** If the task says three endpoints, it is
three endpoints. If you notice something broken outside scope, write it into
"Findings" in BACKEND-STATE.md and keep going.

**Propose before you build, where the roadmap says so.** Some tasks require me
to approve a design decision before code is written. Those are marked
`APPROVAL GATE` in the roadmap. Stopping at a gate is correct behaviour, not
failure to finish.

**Three strikes.** If a fix does not work after three genuine attempts, stop.
Report what you tried, what you observed and what you now believe. Do not
attempt a fourth variation and do not start rewriting. Parking a problem with a
clear description is a good outcome.

**Never assume the mechanism.** Check whether this repo uses Alembic, a custom
migration runner, or raw DDL on startup, before writing a migration. Same for
test fixtures, config loading and dependency injection.

---

## 6. Token discipline

This project is paid for per token. Waste is a defect.

- **Do not re-recon.** Section 3 is your map. Use it.
- **Grep before you read.** `rg "with_for_update" app/` before opening files. Read
  the function, not the module; read the module, not the directory.
- **Do not read the whole test suite.** 314 tests exist. Open only the ones the
  task names or that your change breaks.
- **Do not paste code back at me.** Report `path:line-range` plus one sentence on
  what changed. I have the repo open. The only exceptions are migrations
  (show in full before running) and new public API surfaces.
- **Do not summarise the codebase to me.** I wrote it, and section 3 already
  covers it. Skip the preamble and start with what you did or what you need.
- **Targeted tests while iterating, full suite once at the end.**
  `pytest tests/test_x.py::TestY -q` during the loop; `pytest -q` once before
  reporting.
- **No parallel subagents** unless a task explicitly asks for them. Recon is
  done. Subagents on a narrow task duplicate work and multiply cost.
- **No plan documents.** The plan is BACKEND-ROADMAP.md. Do not write your own.

---

## 7. Debugging protocol

When something fails:

1. **Reproduce it in the smallest possible form** before changing a single line.
   A failing test, a curl, a two-line script. If you cannot reproduce it, say so
   and stop.
2. **State one hypothesis out loud** before editing. "I think X because Y."
3. **Change one thing.** Re-run. If the hypothesis was wrong, say it was wrong
   and state the next one. Do not stack speculative fixes.
4. **Distrust coincidence.** If a fix works and you do not know why, it is not
   fixed. Say so.
5. **Flaky is a bug.** A test that passes on retry is a failure, not a pass.
   Report it; never add a retry to hide it.

---

## 8. Definition of done

A task is done when all of these are true:

- Every acceptance criterion in the roadmap is met, and the verification command
  output is pasted in the report.
- `pytest -q` passes with no new failures, skips or warnings introduced.
- Nothing outside the task's declared scope was modified (`git status` output
  pasted).
- BACKEND-STATE.md has been updated: task status, findings, anything parked.
- BACKEND-DECISIONS.md has an entry for any decision that was made rather than
  followed.

---

## 9. End-of-session report format

Fixed format. Nothing else.

```
TASK: <Tn> — <name>
STATUS: done | blocked | partial

CHANGED
- path:lines — one sentence
- path:lines — one sentence

ACCEPTANCE
- <criterion>: PASS/FAIL — <command output, trimmed>

TESTS
pytest -q -> <n passed, n failed, n skipped>

GIT STATUS
<paste>

FINDINGS (out of scope, not fixed)
- ...

DECISIONS MADE
- ...

BLOCKED ON
- ...
```
