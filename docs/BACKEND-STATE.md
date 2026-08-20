# BACKEND-STATE.md

Memory between sessions. Claude Code updates this at the end of every session,
before writing the report. If this file is stale, the next session starts blind.

Append. Do not rewrite history. Do not delete entries.

---

## Current position

**Active task:** none — **T3a is done, Session 30.** Sessions 28/29 found
three defects across Grupa 2: S7 (collecting-phase email correction was
silent — `EMAIL_CHANGED_MID_FLOW` wired only for the scheduling phase) and
S10 (`extract_all_fields()` had no mechanism to resolve "da" against a
bot-recommended service, burning an unwanted second GPT call on top of
losing the service). S8 was suspected but not yet checked. **T3a.5**
(Session 30) investigated S8 first, per its own task's explicit
instruction — found it was never actually broken (its literal message
shape isn't a simple affirmation, so it never touches the code path
Session 12's original Finding was about; it already goes through SC2's own,
independent, already-correct email-correction check) — then fixed the two
real defects: `chat.py`'s FRESH_INTENT/PLAIN_ANSWER sites now prepend
`EMAIL_CHANGED_MID_FLOW` when a collecting-phase turn corrects an
already-set email; `pending_disambiguation` (T0.6e) is now recorded from
the bot's own GPT-driven service recommendation (a new
`find_recommended_services()` helper) and resolved in the idle-phase turn
handling — one candidate accepts it via the new, Dobre-approved
`SERVICE_RECOMMENDED_ACCEPTED` wording; two or more asks which one via the
existing `AMBIGUOUS_SERVICE` wording, with the follow-up turn resolved by
the pre-existing collecting-phase mechanism unchanged. All six Grupa 2
scenario tests now pass:
`tests/harness/test_s5_day_changed_mid_flow.py`,
`test_s6_service_changed_mid_flow.py`,
`test_s7_email_corrected_before_confirmation.py`,
`test_s8_email_corrected_after_confirmation.py`,
`test_s9_no_at_confirmation.py`,
`test_s10_recommended_service_accepted.py` (plus
`test_s10b_recommended_service_multi_candidate.py` for the multi-candidate
branch, not itself in the table). See D33 and Session 30's log entry for
the full account, including the by-hand D5 re-verification the task
required.

**T2 is done, Session 27.** Sessions 25/26 found S2
and S3 (of T2's own four scenarios) fail against current code — two
distinct name-handling defects, both on the path a real customer's first
message takes, both filed as Findings rather than worked around. Dobre
reviewed and opened **T2.5** to fix them in their own task rather than
recording either as known-red. Session 27 fixed both: `extract_all_fields()`'s
composite-mode name guard (`ai_service.py:371-448`) now strips day/date
vocabulary and the time expression instead of skipping name extraction
outright when other fields are found alongside it; `chat.py`'s Universal
name re-ask (`chat.py:1242-1266`) now also checks `not (is_professional and
_fresh_booking_start)`, so it no longer wins the race against the
classifier block's own correct handler on a same-turn `idle -> collecting`
transition. Dobre supplied the approved wording for the re-ask itself —
`UNIVERSAL_NAME_ASK` (RO "Cum vă numiți?" / EN "What's your name?") — now
in `app/messages.py`, replacing every reachable hardcoded
`"Cum te cheamă?"` literal T0.6c's original inventory found (the re-ask,
and `SERVICE_CHANGE_ACK_NAME`'s own RO text); two genuinely unreachable
sites were left untouched, per the task's own instruction (T1.5 owns
those). All four scenario tests now pass:
`tests/harness/test_s1_clean_five_field_booking.py`,
`test_s2_all_fields_one_message.py`,
`test_s3_service_first_no_intent_phrase.py`,
`test_s4_clean_booking_english_client.py`. See D32 and Session 27's log
entry for the full account, including the by-hand D5 re-verification the
task required.

T0.8 is done as of Session 17 (migration 006's
revision id repaired to fit `version_num`'s VARCHAR(32) column; the chain
now runs to head on real Postgres 16, not just SQLite; see D26 and Session
17's log entry). **T1's migration blocker is cleared** — T1 can now build
its Postgres test harness (D2) on a chain that actually runs there.
T0.8a (Session 18, diagnosis only) found and proved the root cause of both
the process-exit hang and the intermittent "no such table" flakiness the
Findings below had been tracking separately since 2026-08-07: they are the
**same mechanism** — `app/database.py`'s module-level `engine`/
`AsyncSessionLocal`, reached directly (bypassing the test suite's `get_db`
override) by `main.py`'s `/demo/{client_id}` and both `/gdpr/*` routes, is
never disposed under the test client (`ASGITransport` never sends ASGI
lifespan messages, so `close_db()` never runs), leaking one non-daemon
`aiosqlite` connection thread per test process. That leaked thread keeps
every `pytest` invocation alive as a zombie OS process holding an open
connection against the shared `./data/test_flowzy.db` file, and later
invocations' `db_engine` create/drop cycles race against however many such
zombies happen to be alive — reproduced directly (thread dump, and a fresh
4-test isolated run hitting "no such table" on its second test) rather than
inferred. **12 zombie `pytest` processes were found still running on this
machine, dating back to 2026-08-07** — this bug has been silently leaking a
process on every single test invocation across every session since it was
first noticed. A fix was proposed (test-infrastructure only, no `app/` code
change) — see Session 18's log entry and the Findings entry it supersedes.
**T0.8a Phase 2 (implementation) is now DONE, Session 20 — both defects are
fixed.** Session 19 was blocked at its own precondition (all 12 zombies
still alive, nothing killed between sessions); Dobre killed them, Session 20
verified zero remained, then implemented both of Dobre's approved changes in
`tests/conftest.py` **only** — (a) the `client` fixture now monkeypatches
`app.database.AsyncSessionLocal` to a session factory built on the test's
own `db_engine`, covering every current call site that bypasses `get_db`
(verified exhaustive by grepping all of `app/` + `main.py` — 4 sites, all
function-body imports, none module-level); (b) a new session-scoped,
autouse fixture disposes `app.database.engine` unconditionally at the end
of every test session, as defence in depth against a future call site
reintroducing the leak. **Proved, not assumed:** a full `pytest -q` run now
prints its summary *and* returns control (`EXIT:` appears) with zero
leaked processes afterward; five further consecutive full runs came back
**5 of 5 clean at exactly `2 failed, 515 passed, 3 skipped`**, `EXIT:`
present every time, zero leaked processes verified between each. The two
known-red failures kept their exact documented character (byte-identical
failure text, both runs checked). See D27 and Session 20's log entry for
the full breakdown, including the (unrelated, environmental — not caused by
this fix) run-time increase observed this session and the Step 0 SMTP
finding now confirmed to actually fire for three named tests.
**T0.8c (Session 21) is done — the suite no longer makes any real network
call.** `tests/conftest.py` gained an `autouse=True` fake that patches
`smtplib.SMTP`/`SMTP_SSL` to a fake socket-free class (D28) — faking
`smtplib` itself, not `EmailService`, so the real `_send_email_sync()`
code (including its retry decorator and exception-swallowing) still runs.
**Proved with zero real connections, not assumed:** a full run under a
temporary guard on the *real* `smtplib.SMTP.connect()` produced **zero**
hits across all 520 tests, at the exact baseline (`2 failed, 515 passed, 3
skipped`) — the three tests Session 20 caught actually emailing now pass
identically without ever touching a socket. **Runtime verdict: (b), not
(a).** Three clean post-fix runs came back **209.29s / 203.49s / 188.40s**
— no faster than, and if anything slightly slower than, Session 20's
pre-SMTP-mock 112–192s; `tests/test_services.py` alone (touches no SMTP
either way) ran **20.04s**, still ~2–3x Session 18's original 8.74s.
Removing the real SMTP calls did not meaningfully change runtime — the
slowdown Session 20 first noticed has a different, still-unidentified
cause. See Session 21's log entry and Findings for what was checked
(Docker's daemon was found unresponsive at check time, cause unconfirmed)
and what's worth checking next, not chased further this session per the
task's own instruction.
T0.6, T0.6b, T0.6c, T0.6d, T0.6e, T0.6f, T0.7, T0.8 and T0.10 are all done
**in this repository** — Session 10's deploy-gap finding (live `dentplus`
widget not running this repo's code at any commit) is a production/deployment
question, not something any of these tasks' own fixes could resolve from
inside the repo; still open, see Session 10's log entry and Findings.
T1.5 (unifying the *control flow* that produced the divergent-wording
duplication T0.6d rewired the text of, not just the strings) remains
gated behind T1, which is no longer gated behind T0.8.
**T0.9 is done, Session 22 — read-only audit, zero code/config changed.**
Audited `app/services/ai_service.py::build_system_prompt()` and everything
it assembles for the general/idle-path system prompt (the path outside the
booking flow that T0.6–T0.6f never touched). Found six gaps, all filed as
Findings dated 2026-08-20: a hardcoded fallback greeting that is itself
informal, contradicting D19, in the same prompt as the block that mandates
formal address (`ai_service.py:1708`); no anti-invention constraint for
prices/services on this path at all (Starter always, Professional whenever
idle); the same absence for appointment times, compounded by
`available_days` being passed into the prompt builder but never actually
rendered into text on the idle branch; D10's cancel/modify redirect line
present for Professional but missing for Starter; an asymmetric closing
tone-reminder (Professional RO only); and a register census confirming all
8 client configs currently hit the compliant default/`friendly` branch, so
the greeting bug above is the concrete violation, not the branch selection
itself. No decision was made this session — an audit that finds gaps and
files them made no decisions, per the task's own framing; no D29 was
added. See Session 22's log entry and the six Findings above for full
detail with citations.
**T1a is done, Session 23 — proposal only, per T1's own APPROVAL GATE; no
code written, `tests/harness/` not created, `tests/conftest.py` not
touched.** Read the three most recent HTTP-driving test files
(`test_t07_defects.py`, `test_t10_classification.py`,
`test_t06f_defects.py`) and reported their repeated boilerplate (identical
`_StubCalendarService`/`_fake_calendar` duplicated verbatim in all three;
`_fail_gpt`/`_stub_gpt` duplicated in two of three; a `_fetch_state` helper
duplicated in two of three and inlined ad hoc in the third). Verified both
boundaries T1 must fake are reachable without any `app/` change: OpenAI's
`AsyncOpenAI` client is a plain instance attribute (`AIService.client`,
`ai_service.py:1449`) on a process-wide singleton (`get_ai_service()`,
`ai_service.py:1855`), so a harness fixture can monkeypatch the *instance*
attribute after fetching the singleton — satisfying T1's explicit
requirement that the fake replace `AsyncOpenAI`, not `ai_service`; the
Calendar boundary is already faked the same way by all three files today
(monkeypatching `app.routers.chat.get_calendar_service`, a module-level
factory imported by name), so T1's richer fake (multiple failure modes)
needs no new seam, only a richer fake object. Proposed three harness
shapes — turn-by-turn `Conversation`/`Turn`, a declarative
`run_conversation()`, and a hybrid combining both — with the same two
example tests written in full against each, and recommended the hybrid.
Answered all five of Step 3's required points (backend-selection env var
and failure behaviour, monkeypatch-vs-DI per boundary, calendar fake
failure-mode surface, OpenAI fake's script-exhaustion exception, and
coexistence with the 515-test baseline). No boundary was found that
requires an `app/` change, so no STOP was triggered. Delivered in chat per
BACKEND.md §9; see Session 23's log entry for the full account.
**No decision was recorded this session** — a proposal awaiting approval is
not a decision; the chosen shape becomes a D-entry in T1b.
**T1 is done, Session 24 (T1b — implementation) — Dobre approved T1a's
hybrid shape and `tests/harness/` now exists.** Correction to T1a's own
report (Session 23, above): its Calendar-boundary finding said the existing
tests' seam ("monkeypatching `app.routers.chat.get_calendar_service`")
meant T1's richer fake "needs no new seam" — true for slot lookups, but
incomplete: `app/services/appointment_service.py:13` imports
`get_calendar_service` **separately**, and that binding is what
`is_slot_available()`/`create_event()` actually call at booking time. This
session's first build of the proof test caught it directly — a successful,
`appointment_created: True` booking left `calendar_fake.events_created_count
== 0`, because the real, uncredentialed `CalendarService` had handled the
write, not the fake (it degrades gracefully with no token configured,
rather than erroring, which is why 515 prior tests never surfaced this).
Fixed by patching both bindings in the `calendar_fake` fixture; filed in
full as a Finding under D29, not silently absorbed. Resolved the task's
"resolve first" instruction before building the calendar fake: read all
four calendar call sites (`chat.py:167-169`, `chat.py:255-257`,
`appointment_service.py:73-76`, `appointment_service.py:106-117`) and found
every one catches bare `except Exception` — timeout, auth failure, and a
generic 500 are therefore indistinguishable in application *behavior*,
only the call site (not the exception type) determines the outcome; see
D29 for the full per-site breakdown. Reconciled the baseline first, per
the task's own instruction: `pytest -q` → confirmed `2 failed, 515 passed,
3 skipped` (matching the Task status table's Session 20/21 number, not
T1a's carried-forward stale `513`). Built `tests/harness/` — `fakes.py`
(`OpenAIFake`, `CalendarFake`), `conversation.py` (`Conversation`/`Turn`,
hybrid `.send()`/`.run()`, mandatory `.turns`, `__repr__` transcript),
`conftest.py` (own `db_engine`/`db_session`/`client` parameterized on
`FLOWZY_TEST_DB_BACKEND`, `openai_fake`/`calendar_fake`/`two_tenant_clients`
fixtures, `postgres_only` skip hook), `README.md` (the `.run()`-for-setup /
`.send()`-for-the-turn-under-test convention), and one proof test.
**Backend selection, documented here per T1's acceptance criterion:**
`FLOWZY_TEST_DB_BACKEND` selects the harness's DB backend — unset or
`sqlite` (default) needs no Docker and uses
`sqlite+aiosqlite:///./data/test_flowzy_harness.db`; `postgres` uses
`postgresql+asyncpg://flowzy:flowzy@localhost:5433/flowzy_test` (T0.8's
verified container) and, if that connection fails at fixture setup, raises
`RuntimeError` naming the URL and the likely cause rather than falling
back to SQLite — verified directly both ways this session (container up:
harness passes on Postgres; container stopped: immediate `RuntimeError`,
not a silent pass); tests needing Postgres-only proof (row-locking, D2)
are marked `@pytest.mark.postgres_only` and are skipped, not failed, when
the backend is SQLite, via a `pytest_collection_modifyitems` hook scoped
to `tests/harness/conftest.py` alone. **Proved, not assumed:** full
`pytest -q` (SQLite) → `2 failed, 516 passed, 3 skipped` — confirmed
baseline plus exactly the one new harness test, same two known-red
failures, byte-identical; `FLOWZY_TEST_DB_BACKEND=postgres pytest
tests/harness -q` against the running container → `1 passed`; same command
with the container stopped → `1 error`, the `RuntimeError` above; a
temporary `socket.socket.connect` guard (loopback-exempted, per D28's own
prior finding that a blanket version breaks ~162 unrelated tests against
asyncio's internal wakeup sockets) around the proof test's full 7-turn flow
showed **0 real network connects**, then was deleted — not part of the
permanent suite. `tests/conftest.py` — confirmed untouched by `git diff
--stat`. Full account, per-boundary decision table, and both Findings in
D29 and Session 24's log entry.
**Last session:** Session 30 — 2026-08-20 — T3a.5 (fixed both real
name-handling/email-correction defects S7/S10 exposed; S8 investigated and
found not broken; S5-S10 all pass; T3a now done; see this session's own log
entry).
**Previous session:** Session 29 — 2026-08-20 — T3a, still blocked (S9 done and
passing; S10 confirmed as the pre-announced known defect, test written and
deleted; S7/S8 remain blocked on Dobre's fix-first decision; see its own
log entry).
**Previous session:** Session 28 — 2026-08-20 — T3a, blocked (S5/S6 done and
passing; S7 found to fail against current code, stopped before S8/S9/S10;
see its own log entry).
**Previous session:** Session 27 — 2026-08-20 — T2.5 (fixed both name-handling
defects S2/S3 exposed; S1/S2/S3/S4 all pass; T2 now done; see its own log
entry).
**Previous session:** Session 26 — 2026-08-20 — T2, still blocked (S3
implemented and found to fail against current code, a distinct defect from
S2's; S4 implemented and passing; see its own log entry).
**Previous session:** Session 25 — 2026-08-20 — T2, blocked (S1 done and
passing; S2 found to fail against current code, stopped before writing
S3/S4; see its own log entry).
**Previous session:** Session 24 — 2026-08-20 — T1/T1b (harness built per
T1a's approved hybrid shape; see D29 and its own log entry for the full
breakdown).
**Previous session:** Session 23 — 2026-08-20 — T1a (harness API surface
proposal, read-only/write-docs-only; see its own log entry for the full
breakdown).
**Previous session:** Session 22 — 2026-08-20 — T0.9 (out-of-flow language
audit, read-only; see its own log entry for the full breakdown).
**Previous session:** Session 21 — 2026-08-20 — T0.8c (mocked SMTP in
`tests/conftest.py` — autouse fake on `smtplib.SMTP`/`SMTP_SSL`, zero real
network calls proved directly; re-measured runtime, ruled SMTP out as the
cause of Session 20's slowdown — runtimes stayed at 188–209s with SMTP
faked; see D28 and its own log entry).
**Previous session:** Session 20 — 2026-08-19 — T0.8a Phase 2 (implemented and
proved: both the process-exit hang and the SQLite flakiness are fixed, via
a monkeypatch + session-teardown-dispose pair in `tests/conftest.py` only;
5 of 5 full runs clean, `EXIT:` present every time; see D27 and its own log
entry).
**Previous session:** Session 19 — 2026-08-19 — T0.8a Phase 2 (blocked at the
precondition: all 12 zombie processes Session 18 found were still alive;
stopped without running any test or touching any code, per the task's own
instruction; see its own log entry).
**Previous session:** Session 18 — 2026-08-19 — T0.8a (diagnosis, no code
changed: proved the process-exit hang and the intermittent SQLite "no such
table" flakiness share one root cause — a never-disposed module-level DB
engine leaking a non-daemon thread per test process; proposed a fix, not
applied; see its own log entry for the full breakdown).
**Previous session:** Session 17 — 2026-08-19 — T0.8 (migration 006 revision-id
repair; verified on real Postgres and fresh SQLite; see its own log entry
for the full breakdown).
**Previous session:** Session 16 — 2026-08-19 — T0.6f (question-vs-day-change
disambiguation, name-rejection explanation, widget-config greeting routing,
repeated-greeting/services-question/email-line wording; see its own log
entry for the full breakdown).
**Previous session:** Session 15 — 2026-08-19 — T0.6e (scheduling-phase day
resolution, disambiguation-reply state, name/email validation, medical-advice
guardrail; see its own log entry for the full breakdown).
**Previous session:** Session 14 — 2026-08-19 — T0.6d (day-resolution outcomes
+ text unification; see its own log entry for the full breakdown).
**Previous session:** Session 13 — 2026-08-18 — T0.10 (turn classification;
see its own log entry for the full breakdown).
**Previous session:** Session 12 — 2026-08-18 — T0.7 (five confirmed
live-booking-path defects; see its own log entry for the full breakdown).
**Previous session:** Session 11 — 2026-08-18 — T0.6-INV2 (line-marker
instrumentation against the real local widget; found the "nu"→dateparser
defect T0.7 Defect 2 fixed, and corrected T0.6-INV's deploy-gap inference
for *local* code specifically — see its own log entry).
**Previous session:** Session 10 — 2026-08-18 — T0.6-INV (read-only transcript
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
Session 8 T0.6b, Session 9 T0.6c, Session 12 T0.7, Session 13 T0.10, Session
14 T0.6d, Session 15 T0.6e, and again this session, Session 16, T0.6f):**
`pytest -q` → **2 failed, 513 passed, 3 skipped, 0 xfailed** (two consecutive
clean `pytest -q` runs, output in `/tmp/pytest_t06f_run1.txt`/
`/tmp/pytest_t06f_run2.txt`; summary lines "2 failed, 513 passed, 3 skipped,
534 warnings in 44.59s" and "... in 30.38s" — identical counts both times, no
flakiness this session). Reconciliation: Session 15's baseline was 499. This
session added 14 new tests in `tests/test_t06f_defects.py` (one per
Defect/Wording item's own acceptance criterion): 499 + 14 = 513. No test was
deleted; `tests/test_t10_classification.py`'s existing
`test_obscenity_rejected_first_two_times_then_accepted` was renamed to
`test_obscenity_rejected_reject_reject_explain_accept` and extended by one
turn in place (net zero new tests there — see D25). The 2 named failures are
unchanged — `test_production_ready.py::TestRateLimiting::test_rate_limit_headers`
and `test_api.py::TestGDPREndpoints::test_delete_customer_data` — confirming
no regression. Every later task's "no new failures introduced" (BACKEND.md
§8) is now measured against **2 failed, 513 passed, 3 skipped, 0 xfailed.**
**Baseline unchanged by Session 22 (T0.9):** read-only task, no test was
run or needed — `git diff --stat` shows only `docs/` changed.
**Baseline unchanged by Session 23 (T1a):** proposal-only task, nothing was
run and no code changed — `git diff --stat` shows only
`docs/BACKEND-STATE.md` and `docs/BACKEND-ROADMAP.md`. The baseline remains
whatever `pytest -q` last measured (see the Session 16/T0.6f baseline line
above; T1a did not re-measure it, since nothing it did could have changed
it).
**Baseline reconciled and moved, Session 24 (T1/T1b) — corrects the stale
`513` T1a carried forward.** `docs/BACKEND-STATE.md`'s own Task status
table already said `515 passed` as of Session 20/21 (Session 16's `513`
plus the 2 tests `test_t08_migrations.py` added in Session 17/T0.8) — T1a's
Current-position paragraph never got updated to match and kept citing
Session 16's `513` number. Session 24 ran `pytest -q` fresh, once, before
touching any code, per the task's explicit instruction: **`2 failed, 515
passed, 3 skipped, 0 xfailed`** — confirms `515`, not `513`, was already
correct; the Task status table needed no correction, only this
Current-position paragraph did. After adding `tests/harness/`'s one proof
test: **`2 failed, 516 passed, 3 skipped, 0 xfailed`** (515 + 1). Every
later task's "no new failures introduced" (BACKEND.md §8) is now measured
against **2 failed, 516 passed, 3 skipped, 0 xfailed.**
**Baseline moved, Session 25 (T2, S1 only).** `tests/harness/
test_s1_clean_five_field_booking.py` is the only new test that session added
(S2/S3/S4 not written yet). `pytest -q`, run after S1 was written: **`2
failed, 517 passed, 3 skipped, 0 xfailed`** (516 + 1). Both known-red
failures byte-identical to Session 24's.
**Baseline moved again, Session 26 (T2, S4 only).**
`tests/harness/test_s4_clean_booking_english_client.py` is the only new
test this session added — S3's own test was written, confirmed failing
against current code, then deleted rather than committed (same handling as
S2; see Findings and this session's log entry), so it does not appear in
the baseline. `pytest -q`, run after S4 was written: **`2 failed, 518
passed, 3 skipped, 0 xfailed`** (517 + 1). Both known-red failures
byte-identical to Session 25's.
**Baseline moved again, Session 27 (T2.5, S2 + S3).** Both defects fixed,
both scenarios' tests written for real this time —
`tests/harness/test_s2_all_fields_one_message.py` and
`test_s3_service_first_no_intent_phrase.py`. `pytest -q`, run after both
were written: **`2 failed, 520 passed, 3 skipped, 0 xfailed`** (518 + 2).
Both known-red failures byte-identical to Session 26's — confirmed
byte-identical, not just same count, since T2.5 touches `ai_service.py`/
`chat.py`, files those two failures do not depend on. `FLOWZY_TEST_DB_BACKEND=postgres
pytest tests/harness -q` → `5 passed` (proof + S1 + S2 + S3 + S4). Every
later task's "no new failures introduced" (BACKEND.md §8) is now measured
against **2 failed, 520 passed, 3 skipped, 0 xfailed.**
**Baseline moved again, Session 28 (T3a, S5 + S6).**
`tests/harness/test_s5_day_changed_mid_flow.py` and
`test_s6_service_changed_mid_flow.py` are the only new tests this session
keeps — S7's own test was written, confirmed failing, then deleted rather
than committed (same handling as S2/S3), so it does not appear in the
baseline. `pytest -q`, run after both were written: **`2 failed, 522
passed, 3 skipped, 0 xfailed`** (520 + 2). Both known-red failures
byte-identical to Session 27's. `FLOWZY_TEST_DB_BACKEND=postgres pytest
tests/harness -q` → `7 passed` (proof + S1 + S2 + S3 + S4 + S5 + S6).
Every later task's "no new failures introduced" (BACKEND.md §8) is now
measured against **2 failed, 522 passed, 3 skipped, 0 xfailed.**
**Baseline moved again, Session 29 (T3a, S9 only).**
`tests/harness/test_s9_no_at_confirmation.py` is the only new test this
session keeps — S10's own test was written, confirmed failing (the
pre-announced known defect), then deleted rather than committed, so it
does not appear in the baseline. `pytest -q`, run after S9 was written:
**`2 failed, 523 passed, 3 skipped, 0 xfailed`** (522 + 1). Both known-red
failures byte-identical to Session 28's. `FLOWZY_TEST_DB_BACKEND=postgres
pytest tests/harness -q` → `8 passed` (proof + S1-S6 + S9). Every later
task's "no new failures introduced" (BACKEND.md §8) is now measured
against **2 failed, 523 passed, 3 skipped, 0 xfailed.**
**Baseline moved again, Session 30 (T3a.5, S7 + S8 + S10 + S10-multi).**
`tests/harness/test_s7_email_corrected_before_confirmation.py`,
`test_s8_email_corrected_after_confirmation.py`,
`test_s10_recommended_service_accepted.py`, and
`test_s10b_recommended_service_multi_candidate.py` are the four new tests
this session — all four written for real and kept, none deleted, since all
three defects were fixed (S8 confirmed not broken). `pytest -q`, run after
all four were written: **`2 failed, 527 passed, 3 skipped, 0 xfailed`**
(523 + 4). Both known-red failures byte-identical to Session 29's —
confirmed byte-identical (`KeyError: 'message'`, the same
`X-RateLimit-Limit` assertion), not just same count.
`FLOWZY_TEST_DB_BACKEND=postgres pytest tests/harness -q` → `12 passed`
(proof + S1-S10 + S10-multi). Every later task's "no new failures
introduced" (BACKEND.md §8) is now measured against **2 failed, 527
passed, 3 skipped, 0 xfailed.**
**Blocked on:** nothing for T0, T0.5, T0.6, T0.6b, T0.6c, T0.6d, T0.6e,
T0.6f, T0.7, T0.10, T1a, T1, T2, T2.5, T3a or T3a.5 (all done). T1.5
(structural follow-on unifying the *control flow* that produced the
divergent-wording duplication T0.6d's text unification addressed) remains
gated behind T1 — T1 is now done, so T1.5 is unblocked on that front (still
not started). T3 (the remaining 12-scenario behaviour table, its own
approval gate) is the only open item in this family — T3a (Grupa 2, S5-S10)
is now fully done.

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
| T0.7 | done | Session 4 (added), Session 12 (implemented) | five confirmed live-booking-path defects fixed: field order (service before name, turn one), dateparser's permissive pass no longer resolves bare negation words to a date, email correction now reachable in the scheduling phase (SC2), a one-character typo of a common provider domain is caught without rejecting unfamiliar-but-valid domains, and the default/`friendly` tone block now instructs formal address instead of forbidding it (D19); 35 new tests, D5 (zero GPT calls) re-verified; repeated-greeting defect and SC-CONFIRM's own email-correction gap remain, filed as Findings |
| T0.6d | done | Session 9 (referenced), Session 14 (done) | day-resolution outcomes (5, via `resolve_day_outcome()`/`build_day_outcome_message()`) + text unification of the 4 divergent sites T0.6c catalogued (TIME REQUESTED TAKEN, day-change, rejected-time, FINAL CONFIRMATION + its SC3 duplicate) + AFTER_BOOKING phone (D10) + SC-CONFIRM email-correction gap + name-field question routed through D20's classifier; see D21/D22 and Session 14's log entry. "Cum te cheamă?" (Universal name re-ask) still has no approved equivalent — unchanged. |
| T0.6e | done | Session 15 (added + done) | four live-observed defects after T0.6d: day resolution now also runs in the scheduling phase (`resolve_day_outcome()` wired into SC2, not just the collecting-phase site T0.6d built); a `pending_disambiguation` booking_state field resolves the next turn's reply against the bot's own AMBIGUOUS_SERVICE candidate list before any other classification; `is_structurally_invalid_name()` (vowel + length floor) added alongside T0.10's obscenity blocklist; the "Invalid email" short-circuit widened to also catch a non-address reply (not just a malformed one) while staying out of D20's question-handling; a Python-only, zero-GPT medical-advice guardrail checked ahead of both GPT call sites. See D23/D24 and Session 15's log entry. |
| T0.6f | done | Session 16 (added + done) | two live-observed defects plus five approved wording changes after T0.6e: a question naming a weekday/date in either the collecting-phase day/time short-circuits or SC2's scheduling-phase day resolution no longer silently changes the selected day (D20's question-signal check now runs before day resolution at both sites); the name-rejection loop's third attempt explains before the fourth accepts (reject, reject, explain, accept — `NAME_REQUIRED_EXPLANATION`); `GET /api/widget-config/{client_id}` now prefers `greeting_template` over `welcome_message`; a repeated greeting mid-conversation (`is_greeting_message()`) uses `REPEATED_GREETING` instead of echoing GPT's own greeting; a services-question follow-up drops the redundant "Avem:" clause; `FINAL_CONFIRMATION_EMAIL_LINE`'s RO wording updated. See D25 and Session 16's log entry. |
| T0.8b | not started | Session 9 (added) | first step is a cost report, not implementation — see BACKEND-ROADMAP.md |
| T1.5 | not started | Session 9 (added) | gated behind T1; APPROVAL GATE on restructuring approach; rewrite of `chat.py`'s 29 return sites once T1's harness exists to prove it safe |
| T0.8 | done | Session 4 (added), Session 17 (done) | migration 006's revision id shortened from `006_add_service_durations_to_clients` (36 chars) to `006_add_service_durations` (25 chars), fitting Alembic's VARCHAR(32) `version_num` column (D26); verified against a real, empty Postgres 16 database (chain reaches head, `alembic current` confirms) and against a fresh SQLite database; local dev SQLite (8 clients) unaffected; **T1's migration blocker is cleared** |
| T0.8a | **done** (both phases) | Session 18 (Phase 1), Session 19 (Phase 2 blocked), Session 20 (Phase 2 done) | Phase 1: not a BACKEND-ROADMAP.md task — ad hoc investigation of the process-exit hang and SQLite flakiness Findings, both open since 2026-08-07; found and proved one shared root cause (never-disposed module-level `app.database.engine`, reached by `main.py`'s `/demo/*` and `/gdpr/*` routes, leaking a non-daemon `aiosqlite` thread per test process — see Findings); proposed a test-infrastructure-only fix, approved by Dobre with two required changes ((a) isolation monkeypatch, (b) session-teardown dispose safety net); discovered 12 zombie `pytest` processes still running on this machine from past sessions as a side effect. Phase 2 (Session 19): stopped at its own precondition check — all 12 zombies were still alive; no test run, no code touched. Phase 2 (Session 20): Dobre killed the zombies, precondition re-verified clean, both (a) and (b) implemented in `tests/conftest.py` only (D27); proved with a single full run (`EXIT:` now appears, zero leaked processes) and five further consecutive full runs, **5 of 5 clean at exactly `2 failed, 515 passed, 3 skipped`**, `EXIT:` present every time; also confirmed (deliberately, then reverted) that a raised exception in the new session-teardown fixture surfaces as a loud pytest ERROR, not a silent pass |
| T0.8c | **done** | Session 21 (added + done) | mocked SMTP in `tests/conftest.py` only — `autouse=True` fake patches `smtplib.SMTP`/`SMTP_SSL` to a fake, socket-free class (D28), so `EmailService._send_email_sync()`'s own code (retry decorator, exception handling) still runs for real, only the socket is faked; records every send (`sent_emails` fixture) and can simulate a failed send on demand (`.raise_on_send`); proved zero real connections with a temporary guard on the *real* `smtplib.SMTP.connect()` — zero hits across all 520 tests, exact baseline; the three tests Session 20 found emailing for real now pass identically without a socket. Re-measured runtime per Part 2: **verdict (b)** — SMTP was not the bulk of Session 20's slowdown; three clean runs (209.29s/203.49s/188.40s) and `test_services.py` alone (20.04s) stayed elevated versus the true Session 18 baseline; root cause still unidentified, not chased further per the task's own instruction |
| T0.9 | done | Session 5 (added), Session 22 (done) | read-only audit of `build_system_prompt()`/`_build_booking_instruction()` on the general/idle path — found 6 gaps (informal fallback greeting contradicting D19 in code, no anti-invention constraint for prices/services, none for appointment slots either and the data isn't even in context, D10's cancel/modify line missing for Starter, asymmetric tone-reminder, register branch census); zero files changed outside `docs/`; see Session 22's log entry and the 6 Findings dated 2026-08-20 |
| T0.10 | done | Session 6 (added), Session 13 (done) | turn classification (FRESH_INTENT/AMBIGUOUS_SERVICE/INVALID_NAME/question-signal split) replacing SC4; service disambiguation and name-obscenity validation; see D20 and Session 13's log entry |
| T1a | done (approved) | Session 23 (added + done) | proposal-only step created to satisfy T1's own APPROVAL GATE; no code, no `tests/harness/`, no `tests/conftest.py` change; verified OpenAI and Calendar boundaries are fakeable without an `app/` change; proposed 3 harness shapes (turn-by-turn, declarative, hybrid) with full example tests each, recommended the hybrid; answered backend-selection, monkeypatch-vs-DI, calendar-fake failure modes, and script-exhaustion questions; see Session 23's log entry. **Approved by Dobre, Session 24: hybrid shape, plus `.turns` mandatory + `.run()`/`.send()` convention doc.** |
| T1 | done | Session 24 (T1b: implemented) | `tests/harness/` built per T1a's approved hybrid shape (D29): `Conversation`/`Turn` (`.send()`/`.run()`/`.turns`/`__repr__`), `OpenAIFake` (replaces `AIService.client`, scriptable, `OpenAIScriptExhausted` on overrun), `CalendarFake` (5 modes, patched into **both** `get_calendar_service` import bindings — see D29 Finding), SMTP reused unchanged (D28), `two_tenant_clients` (real `demo_professional`/`demo_starter` folder config via `Client.from_config_dict`), `FLOWZY_TEST_DB_BACKEND` (sqlite default/postgres opt-in, loud `RuntimeError` on unreachable Postgres, `postgres_only` skip hook scoped to `tests/harness/conftest.py`); exactly one proof test (`test_proof_happy_path.py`); baseline reconciled to confirmed `515`, now `516` (+1); `tests/conftest.py` untouched; zero real network calls proved with a temporary guard, 0 hits; see D29 and Session 24's log entry |
| T2 | done | Session 25 (added, blocked), Session 26 (S3 also blocked, S4 done), Session 27 (T2.5 fixed both defects — S1/S2/S3/S4 all pass) | All four Grupa 1 scenarios pass: `tests/harness/test_s1_clean_five_field_booking.py`, `test_s2_all_fields_one_message.py`, `test_s3_service_first_no_intent_phrase.py`, `test_s4_clean_booking_english_client.py`. S2/S3's defects (name-drop in `extract_all_fields()`'s composite guard; the Universal name re-ask outrunning `_fresh_booking_start`) were fixed in T2.5, not worked around — see D32 |
| T2.5 | done | Session 27 (added + done) | Fixed the two name-handling defects T2 exposed: `extract_all_fields()`'s composite-mode name guard (`ai_service.py:371-448`) now strips day/date vocabulary and the time expression instead of skipping outright; `chat.py`'s Universal name re-ask (`chat.py:1242-1266`) now also checks `not (is_professional and _fresh_booking_start)`. Added `UNIVERSAL_NAME_ASK` to `app/messages.py` (Dobre-approved: RO "Cum vă numiți?" / EN "What's your name?") and routed both reachable hardcoded-literal sites through it (the re-ask itself, and `SERVICE_CHANGE_ACK_NAME`'s own RO text); left the two unreachable dict literals (`chat.py:1695`, `chat.py:1796`, both downstream of a GPT call that cannot happen in collecting/scheduling phase) untouched, per the task's own instruction — T1.5 owns those. One pinned test updated (`test_messages.py::test_service_change_ack`, argued in writing, not quietly adjusted) for the wording change Dobre approved this session; zero other regressions across the full suite. See D32 |
| T3a | done | Session 28 (added, blocked), Session 29 (S9 done, S10 confirmed-and-deleted known defect), Session 30 (T3a.5 fixed all three defects — S5-S10 all pass) | All six Grupa 2 scenarios pass: `tests/harness/test_s5_day_changed_mid_flow.py`, `test_s6_service_changed_mid_flow.py`, `test_s7_email_corrected_before_confirmation.py`, `test_s8_email_corrected_after_confirmation.py`, `test_s9_no_at_confirmation.py`, `test_s10_recommended_service_accepted.py` (plus `test_s10b_recommended_service_multi_candidate.py` for Dobre's multi-candidate decision, not in the table itself). S7's and S10's defects were fixed in T3a.5, not worked around; S8 was investigated and found not actually broken — see D33 |
| T3a.5 | done | Session 30 (added + done) | Fixed the two real defects T3a exposed (S8 investigated, found not broken — no fix needed): (1) collecting-phase `EMAIL_CHANGED_MID_FLOW` — `chat.py`'s FRESH_INTENT/PLAIN_ANSWER sites now prepend the ack (computed once after the extraction merge, unconditionally initialized near `_fresh_booking_start` to avoid an unbound-variable hazard on the SC2-SKIP fallthrough path) rather than staying silent; (2) `pending_disambiguation` (T0.6e) reused for a GPT-recommended service — recorded from the bot's own idle-phase GPT reply via a new `find_recommended_services()` helper (collects every exact service-name match, unlike `find_service_candidates()`'s single-match-and-stop design built for a customer's own message), resolved in the idle-phase turn handling before ordinary intent detection; 1 candidate → new `SERVICE_RECOMMENDED_ACCEPTED` key ("Am notat: {service}. Cum vă numiți?", Dobre-approved), 2+ candidates → existing `AMBIGUOUS_SERVICE` wording, resolved on the *next* turn entirely by the pre-existing collecting-phase `pending_disambiguation` block, unchanged. Zero regressions across the full suite. See D33 |
| T3 | not started | — | approval gate on the 12-scenario behaviour table; T3a (Grupa 2, S5-S10) is done |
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
  **[RECONFIRMED 2026-08-19, Session 17, T0.8]** `pytest -q 2>&1 | tail -15`
  produced zero output for 30+ minutes with the pytest process's CPU time
  flat (not progressing) — looked exactly like a hang, and cost real time to
  distinguish from one, since `tail` also cannot emit anything until its
  input reaches EOF, which independently masks this same symptom. A second
  run writing directly to a file (no `tail`) finished in 46.88s with a
  correct summary; the underlying process then still did not exit on its
  own. Confirms this is unrelated to T0.8's changes. Worth fixing before T1's
  Postgres harness makes full-suite runs routine and this becomes a tax on
  every session.
  **[DIAGNOSED 2026-08-19, Session 18, T0.8a]** Root cause found and proved,
  not guessed — and it is the same root cause as the SQLite flakiness finding
  below (2026-08-19, T0.6d, Session 14), confirming that finding's own
  hypothesis. `app/database.py:42` creates a module-level `engine` (and
  `AsyncSessionLocal`, line 54) at import time. It is disposed exactly once,
  by `close_db()` (`app/database.py:141-147`), called only from `main.py`'s
  `lifespan()` shutdown block (`main.py:90`). `tests/conftest.py`'s `client`
  fixture (`conftest.py:81-95`) builds its `AsyncClient` on
  `httpx.ASGITransport` directly, with no lifespan manager — read the
  installed httpx 0.28.1 source directly
  (`venv/Lib/site-packages/httpx/_transports/asgi.py`) to confirm
  `ASGITransport.handle_async_request` only ever builds a `"type": "http"`
  ASGI scope; it never sends `lifespan.startup`/`lifespan.shutdown`. So
  `lifespan()` — and therefore `close_db()` — never runs under any test in
  this suite. Three routes in `main.py` bypass the test suite's `Depends(get_db)`
  override entirely and call the module-level `AsyncSessionLocal` directly:
  `demo_page` (`main.py:158,161`), `gdpr_data_export` (`main.py:425,428`),
  `gdpr_delete_customer` (`main.py:476,480`) — plus one more call site not
  exercised by any current test, `calendar_service.py:116,123`. Whenever a
  test hits any of the first three, the module-level engine opens a real
  `aiosqlite` connection, which spawns its own dedicated background OS thread
  (`aiosqlite/core.py:90`, `Thread(target=_connection_worker_thread, ...)`,
  **not** created with `daemon=True`, so it inherits non-daemon status from
  the main thread — verified by reading the installed aiosqlite 0.22.1
  source directly, not from memory). That thread only stops when `.close()`
  sends it a shutdown sentinel; since `close_db()` never runs, it never does.
  Python's interpreter will not exit while a non-daemon thread is alive —
  this is the entire mechanism for "the process doesn't exit," proved
  directly (not inferred) with a temporary `pytest_sessionfinish` hook loaded
  via `pytest -p` (never touched `tests/conftest.py`; `git diff` empty for it
  throughout) that dumped `threading.enumerate()` and
  `asyncio.all_tasks()` at the exact moment of a real, reproduced hang: one
  alive, non-daemon thread (`Thread-2 (_connection_worker_thread)`) and
  **zero** pending asyncio tasks — which also directly rules out the leaked
  hourly `cleanup_expired_sessions()` background task
  (`main.py:73`) as a contributor, since `ASGITransport` never triggers the
  startup that would even create it.

  **This leak compounds across every session, and had already compounded
  badly.** Because the process never exits, every `pytest` invocation from
  every past session is a zombie OS process, still alive, still holding an
  open connection against the exact same physical file every future
  invocation also targets (`./data/test_flowzy.db` — hardcoded identically
  at `conftest.py:19` and `conftest.py:51`, and re-derived by
  `app/database.py`'s `get_database_url()` from the same env var). Checked
  directly (`Get-CimInstance Win32_Process`, PID + `CreationDate` +
  `CommandLine`): **12 zombie `python.exe -m pytest ...` processes were
  running on this machine at the end of this session**, the oldest dated
  **2026-08-07 21:56** — the same day this hang was first noticed — meaning
  it has been silently leaking one process per invocation, every session,
  for 12 days, and nothing has ever cleaned any of them up.

  This is also Defect B (the intermittent "no such table" errors,
  2026-08-19/T0.6d/Session 14 below) — not a second, coincidental bug. Every
  such zombie's connection sits in the module-level engine's pool, pointed
  at the same physical file every test's own `db_engine` fixture (function-
  scoped, 155 of 520 collected tests use it directly or transitively —
  verified via `pytest --collect-only -q --fixtures-per-test`, not counted
  by hand) repeatedly `CREATE`s and `DROP`s tables against, 155 times per
  full run. A zombie's stale, still-open connection racing one of those
  155 create/drop cycles is what produces "no such table." Proved, not just
  argued: a **freshly isolated 4-test run** (`pytest -q
  tests/test_api.py::TestGDPREndpoints`, no other tests involved) reproduced
  "no such table: appointments" on its second test — so this is not a
  full-suite-only, at-scale phenomenon, it reproduces in a tiny run once
  enough zombie contamination already exists. Five further full-suite runs
  this session (each itself leaking one more zombie, by design, to observe
  the effect): run 1 (right after two Step-2 experiments had already left
  zombies) came back **4 failed, 509 passed, 3 skipped, 7 errors** — every
  extra failure/error a "no such table" race, none overlapping with the
  isolated run's own failing test, confirming the race hits whichever test
  happens to be running when a zombie's connection is in a bad state, not a
  fixed test; runs 2–4 came back clean, matching the baseline exactly (**2
  failed, 515 passed, 3 skipped**); run 5, also clean, took **83.66s** versus
  ~47–56s for the others — consistent with lock contention from the by-then
  larger zombie population, even without tipping into an outright failure.
  No `pytest-xdist` or `pytest-randomly` is installed (checked directly, not
  assumed) — there is no parallelism and no reordering plugin in play; the
  variable is entirely how many stale zombie connections happen to be alive
  and what state they're in at the moment a given test's `create_all`/
  `drop_all` runs.

  **A fix is proposed, not applied** (test-infrastructure only — monkeypatch
  `app.database.AsyncSessionLocal` in `tests/conftest.py` to the same
  per-test session factory `db_session` already uses, so the three
  bypassing routes stop touching the module-level engine during tests at
  all) — full detail in the T0.8a report delivered to Dobre. Also found,
  adjacent to this investigation and reported but not fixed: no test in the
  suite mocks `EmailService` or `smtplib` (checked directly, zero matches),
  and `tests/conftest.py` never overrides `SMTP_USER`/`SMTP_PASS`, so
  `app/config.py`'s `env_file=".env"` load means any test that completes a
  real booking for a `professional`/`business`-plan client (`client.features`
  includes `"email"` — `app/models/client.py:96-97`) reaches
  `appointment_service.py:119-129` and attempts a **real SMTP send with the
  real Gmail credentials present in the local, untracked `.env`**, retried
  up to 3 times (`tenacity`, exponential backoff to 10s) on `SMTPException`,
  with every exception silently swallowed by the surrounding `try/except` —
  not confirmed via live network capture (out of this task's scope), but the
  code path and the absence of any mock are both verified directly. Worth a
  dedicated look before T1 makes full-suite runs routine.
  **[FIXED 2026-08-19, Session 20, T0.8a Phase 2]** Both the process-exit
  hang and the SQLite flakiness are fixed — see D27 and Session 20's log
  entry. The SMTP finding above was independently confirmed, not fixed
  (explicitly out of scope for Phase 2): `.env` is not tracked by git and
  has never appeared in git history at any commit (`git ls-files
  --error-unmatch .env` fails; `git log --all --full-history -- .env` is
  empty — only `.env.example`, a template with empty `SMTP_USER`/`SMTP_PASS`,
  was ever committed), so this is a locally-live credential, not a leaked
  one, and does not need rotation on that basis. It **is** live: three named
  tests reach the real SMTP path and log a successful send —
  `tests/test_t07_defects.py::TestD5ZeroGptCallsPreserved::test_full_clean_booking_and_a_mid_scheduling_email_correction_never_call_gpt`,
  `tests/test_t06d_day_outcomes_and_wording.py::TestAfterBookingPhone::test_default_confirmation_includes_business_phone`,
  `tests/test_t06d_day_outcomes_and_wording.py::TestAfterBookingPhone::test_clients_own_template_without_phone_placeholder_still_gets_the_phone`
  — verified with `--log-cli-level=INFO` on an isolated run, each logging
  `✅ [test_salon] Email sent to ...`. Still worth a dedicated task before
  T1 makes full-suite runs routine, but not urgent as a credential-rotation
  matter.
  **[FIXED 2026-08-20, Session 21, T0.8c]** The real send is closed. All
  three named tests now go through an `autouse=True` fake on
  `smtplib.SMTP`/`SMTP_SSL` (`tests/conftest.py`, D28) — zero real
  connections, proved directly with a temporary guard on the real
  `smtplib.SMTP.connect()` (zero hits across all 520 tests). The runtime
  question this SMTP finding raised turned out to have a different answer
  than expected — see the new Finding below (2026-08-20, T0.8c) — removing
  the real SMTP calls did not meaningfully reduce the elevated runtime
  Session 20 first observed.
- 2026-08-20, T0.8c: **the full-suite runtime slowdown Session 20 first
  observed is not caused by the real SMTP calls — verdict (b), checked
  directly, not assumed.** Session 20 measured 112–192s post-T0.8a-fix
  against a Session 18 baseline of 47–56s and correctly ruled out its own
  fix as the cause. This session removed the one other thing that had
  changed since Session 18 (real network SMTP calls, D28) and re-measured:
  three clean runs came back **209.29s / 203.49s / 188.40s** — no faster,
  arguably slightly slower, than Session 20's own pre-SMTP-mock numbers.
  `tests/test_services.py` alone (touches neither SMTP nor anything T0.8a/
  T0.8c changed) ran **20.04s**, still ~2–3x Session 18's 8.74s for the
  identical file. Root cause remains unidentified. Checked, per this task's
  own instruction, without acting further: whether the Docker Postgres
  container from T0.8 (`flowzy-pg`) is running now, and whether it was
  during Phase 1's measurements. Could not get a clean answer either way —
  `docker ps` currently returns "Docker Desktop is unable to start" (the
  engine/daemon is unresponsive at check time), so the *current* container
  state can't be queried at all; `Get-Process` shows Docker Desktop's own
  processes (`com.docker.backend`, `Docker Desktop`, `docker-agent`) have
  been continuously running since **2026-08-02 17:12**, which predates both
  Phase 1 (2026-08-07) and this session, so the Docker Desktop application
  itself was very likely running throughout — but that says nothing about
  whether the specific `flowzy-pg` *container* was started/active at any
  given moment, and no historical record of that exists to check. Not
  chased further, per the task's own instruction. Worth checking next,
  cheaply, whenever this is picked back up: (a) whether Docker's daemon
  being unresponsive right now is itself relevant or just today's
  coincidence — retry `docker ps` after a Docker Desktop restart; (b)
  whether stopping `flowzy-pg` (if it turns out to be running) changes
  runtime, isolating Docker as a variable; (c) a controlled bisection —
  run increasingly large subsets of the 520 tests to see whether the
  slowdown scales with test count (pointing at something per-test, like
  disk I/O per `create_all`/`drop_all` cycle) or is closer to a flat
  per-run cost (pointing at something like Defender scanning on process
  start); (d) whether Windows Defender has a real-time-protection exclusion
  for this repo's `data/` directory, given the 155 `create_all`/`drop_all`
  cycles per run.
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

- 2026-08-19, T0.6d (Session 14): **a `pytest -q` full-suite run is
  intermittently flaky under this project's SQLite test setup — evidenced
  directly, not assumed.** The session's first full-suite run reported "7
  failed... 14 errors" spanning files T0.6d never touched
  (`test_isolation.py`, `test_services.py`, health/widget/security tests in
  `test_production_ready.py`), every one of them a
  `sqlite3.OperationalError: no such table: appointments` (or similar) at
  fixture setup/teardown — a table-creation/drop race, not an assertion
  failure. A second, immediately-following full-suite run (same code, same
  files, nothing changed in between) was completely clean: "2 failed, 466
  passed, 3 skipped" — the same 2 long-standing named failures, nothing
  else. Per BACKEND.md §7 ("flaky is a bug... never add a retry to hide
  it"), this is reported rather than silently discarded — but per the same
  section's "distrust coincidence" and "reproduce before changing a line,"
  it was verified non-deterministic (two runs, same inputs, different
  results) before concluding it isn't a regression from this session's
  changes: every failing test in the first run's error list is in a file
  this session never edited, and the second run's clean result matches this
  session's own targeted per-file runs exactly. Root cause not
  investigated — `db_engine`'s `scope="function"` fixture
  (`tests/conftest.py:47-64`) creates and drops tables against the same
  physical file (`./data/test_flowzy.db`) once per test, hundreds of times
  in a full run; this looks like the same family of async-engine-teardown
  fragility as the already-documented "process doesn't exit after `pytest`
  finishes" finding (2026-08-07, T0, reconfirmed Session 5) rather than a
  new, separate problem — plausibly the same root cause manifesting as a
  race under load instead of a hang. Worth the same "five-minute look
  before T1 builds a harness on top of this" that finding already
  recommended. Not fixed here — `tests/conftest.py` is shared
  infrastructure, out of a text/wording task's scope, and the baseline
  this session reports (2 failed, 466 passed, 3 skipped) is taken from the
  clean, reproduced-twice-as-the-real-result run.
  **[DIAGNOSED 2026-08-19, Session 18, T0.8a]** Confirmed: this and the
  process-exit hang above are the same root cause, not two independent
  problems. Full mechanism, evidence, and a proposed (not yet applied) fix
  are recorded under the process-exit-hang Finding above (2026-08-07,
  T0) — see the `[DIAGNOSED 2026-08-19, Session 18, T0.8a]` note there.
  **[FIXED 2026-08-19, Session 20, T0.8a Phase 2]** Fixed together with the
  process-exit hang — see the `[FIXED 2026-08-19, Session 20, T0.8a Phase 2]`
  note under the 2026-08-07 process-exit-hang Finding, and D27.

- 2026-08-19, T0.6d (Session 14): two defects observed live, deferred per
  this task's own instructions — recorded, not fixed. (1) A misspelled
  service name ("cpnsulatia de urgenta") does not match any known service
  in `find_service_in_message()`/`find_service_candidates()` — no fuzzy/
  edit-distance matching exists for service names (only for email domains,
  via `looks_like_email_typo()`, T0.7 Defect 4). (2) Answering "da" to a
  service the bot itself recommended does not capture that service —
  `extract_all_fields()`'s SERVICE step only matches text the *customer's
  own message* contains; it has no mechanism to resolve an affirmation
  against a service *GPT* (or a prior Python message) proposed in the
  preceding turn, since that would require reading the bot's own last
  message back into the extraction step, which no current call site does.
  Both are real gaps, same general shape as `looks_like_email_typo()`'s
  problem space, but neither is this task's day/wording scope — flagging
  for whichever task next touches `find_service_in_message()` or the
  service-selection step generally.
- 2026-08-19, T0.6f (Session 16): `demo_professional_ro` offers **11**
  services (`clients/demo_professional_ro/config.json`'s
  `service_durations`, verified by direct read: consultatie, consultatie de
  urgenta, detartraj, detartraj ultrasonic, albire profesionala, plomba
  simpla, plomba medie, extractie simpla, tratament de canal, coroana
  ceramica, implant dentar) but `ASK_SERVICE`/`generate_booking_message()`
  only ever lists **6** (`app/services/ai_service.py`, `service_list[:6]`).
  Recorded as a Finding per this task's own instruction, not implemented:
  grouping services into categories, so the bot asks for a category before
  a specific service, is a product feature needing config structure change
  — noted for a future task, not a wording fix.
- 2026-08-19, T0.6f (Session 16): `demo_professional_ro`'s own
  `greeting_template` (`clients/demo_professional_ro/config.json`) is
  itself informal ("Cu ce **te** pot ajuta azi?"), not the formal "vă"
  wording Dobre quoted at this task's Wording 1 item. The widget-config
  endpoint now prefers `greeting_template` over `welcome_message`
  (`app/routers/clients.py`, code fix, no config edited), which closes the
  business-name-mismatch half of the defect, but the tu/vă text itself is
  config content this task was forbidden from editing — see D25 point 4.
  Dobre needs to update that one field's wording directly.
- 2026-08-20, T0.9 (Session 22, read-only audit): **the hardcoded fallback
  greeting used whenever a client has no `greeting_template` is itself
  informal, contradicting D19 in code, not just in config.**
  `app/services/ai_service.py:1708` — `build_system_prompt()`'s RO fallback:
  `f"Bună! Sunt {bot}, asistentul virtual al {biz}. Cu ce te pot ajuta?"`
  ("te" — informal). This is the literal text GPT is told to use as the
  greeting-response template (`'Template salutare: "{greeting}"'`,
  `ai_service.py:1819`/`1771`), quoted a few lines below the same prompt's
  own `=== REGULĂ ABSOLUTĂ DE TON ===` block (`ai_service.py:1687-1700`,
  reasserted at `:1803-1808`/`1824` for Professional) which explicitly
  forbids "te" ("INTERZIS ... 'te'"). Same bug, different layer, as the
  Session 16/T0.6f Finding directly above (that one is `demo_professional_ro`'s
  own configured `greeting_template` being informal; this one is the code's
  own fallback used by every client that has *no* `greeting_template` at
  all). Checked all 8 client folders directly
  (`clients/*/config.json`): only `demo_professional_ro` sets
  `greeting_template` (and it's the already-filed informal one); the other
  7 — `demo_professional`, `demo_professional_en`, `demo_starter`,
  `demo_starter_en`, `demo_starter_ro`, `derma_clinic`, `dobre_starter` —
  all hit this code fallback. Of those, 5 are RO
  (`demo_professional`, `demo_starter`, `demo_starter_ro`, `derma_clinic`,
  `dobre_starter`) and get the informal line; 2 are EN
  (`demo_professional_en`, `demo_starter_en`) and are unaffected (English
  has no T-V distinction). Net effect: **all 6 RO clients** currently have
  an informal greeting sentence available to GPT somewhere in the same
  system prompt that otherwise mandates strict formal address throughout —
  5 via this code fallback, 1 via its own config. Not fixed — no Romanian
  text was written, per this task's constraint; the fallback string is a
  plain Python literal in `ai_service.py`, not routed through
  `app/messages.py` or client config, so whoever picks this up edits code,
  not config, once Dobre supplies the corrected line. Full audit (register,
  invented-price/slot, and D10 modify/cancel coverage of the general/idle
  path) delivered as this session's report; see the six Findings below for
  the rest, ranked by customer impact.
- 2026-08-20, T0.9 (Session 22): **no anti-invention constraint exists
  anywhere on the general/idle-path system prompt** — the path Starter
  clients always use, and Professional clients use whenever
  `booking_state.phase == "idle"` (i.e. before/between bookings, which is
  where most price/service questions land, since `chat.py`'s D20
  classifier — `services`/`schedule`/`other` — only runs during
  `collecting`/`scheduling`, `chat.py:1322`). `_build_booking_instruction()`
  (`ai_service.py:1507-1521`) returns a single line for `phase not in
  ("collecting", "scheduling")` with no anti-invention wording at all —
  contrast `ai_service.py:1548-1549` (collecting/scheduling: "NU inventa
  date, prețuri, servicii sau ore...") and `:1537-1540`
  (`answering_question=True`, the mid-booking "other"-topic escalation:
  same constraint, plus "spune că nu ai informația și oferă datele de
  contact"). On the idle path the only content besides literal template
  text is `{kb}` (`ai_service.py:1749`/`1791`/`1813`, `client.knowledge_base`,
  loaded verbatim from `clients/{id}/knowledge.txt` by
  `client_service.py:138`) — nothing tells GPT to answer only from it.
  Verified the knowledge bases do contain real, specific prices
  (`clients/demo_professional/knowledge.txt`,
  `clients/demo_professional_ro/knowledge.txt`,
  `clients/derma_clinic/knowledge.txt` all have full service/price tables),
  so GPT has a correct answer available for anything actually listed — the
  gap is what stops it inventing one for anything *not* listed (a service
  variant, a price that's drifted, a discount). Affects Starter (all
  clients, always) and Professional-idle (all clients, between/before
  bookings) — items (a) and (b) of the T0.9 report's entry-path table.
  Structural, not a wording gap — the constraint sentence already exists
  twice in the same file in the same register (Romanian, an instruction to
  GPT, not customer-facing copy); mirroring it onto the idle branch needs
  no new text from Dobre, just wiring.
- 2026-08-20, T0.9 (Session 22): **same absence, for appointment slots —
  and on the idle path the data isn't even present to check against.**
  `chat.py:695` passes `available_days if is_professional else None` into
  `build_system_prompt()` regardless of phase, but
  `_build_booking_instruction()`'s idle-phase branch
  (`ai_service.py:1518-1521`) never reads it — only the
  `collecting`/`elif not time_val` branch (`ai_service.py:1592-1619`) ever
  renders `available_days`/`day_slots` into prompt text. So for a
  Professional client in idle phase, `available_days` is computed and
  passed as a parameter but never reaches the actual prompt string GPT
  sees — any specific day or time GPT states while idle is necessarily
  invented, and (per the Finding directly above) nothing forbids it either.
  Affects Professional-idle only — Starter has no calendar feature at all,
  so this data doesn't exist for it regardless. Structural, same fix shape
  as the price/service Finding above.
- 2026-08-20, T0.9 (Session 22): **D10's modify/cancel redirect line exists
  for Professional clients but has no equivalent for Starter.**
  `ai_service.py:1822` (RO) / `:1800` (EN), Professional branch only:
  "Anulări: dacă userul cere să anuleze o programare, spune că trebuie să
  sune la clinică: {phone}. NU procesa anulări prin chat." The Starter
  branch (`ai_service.py:1761-1776`) has no matching line — its only
  appointment-related instruction covers *new* booking requests ("Programări:
  nu poți face online... Contactați-ne: {phone}"), nothing addresses a
  customer asking to change or cancel an existing (phone-booked)
  appointment. Lower severity than the two Findings above — a Starter
  client never has a live chat-created booking to begin with, so the
  specific false claim D10 guards against is less likely to arise — but
  the instruction is simply absent, so GPT's behaviour on that specific ask
  is unconstrained rather than deliberately redirect-to-phone. Likely
  closable by mirroring the exact line that already exists for Professional
  (same phrasing, same register) — worth confirming with Dobre rather than
  assuming, since Starter's phone-booked-appointment scenario wasn't
  explicitly covered when that line was approved.
- 2026-08-20, T0.9 (Session 22): **the closing tone reminder is asymmetric
  between plans.** `_tone_reminder` (`ai_service.py:1803-1808`, appended at
  `:1824`) — a second, blunter restatement of the formal-address rule — is
  built and appended only inside the Professional RO branch, gated on
  `tone == 'friendly'`. The Starter RO branch has no equivalent append,
  even though it shares the identical primary `tone_instr` block
  (`ai_service.py:1687-1700`) and the identical default tone. Minor: the
  actual rule is present and identical in both branches; only this
  redundant reinforcement is missing for Starter's 3 RO clients
  (`demo_starter`, `demo_starter_ro`, `dobre_starter`). Structural, cosmetic
  — flagged for completeness, not because the register instruction is
  actually absent for Starter.
- 2026-08-20, T0.9 (Session 22): **register/tone branch census — no client
  currently exercises the explicit `formal`/`casual` branches.** Checked
  all 8 `clients/*/config.json` directly: none sets `widget_config.tone` to
  anything other than absent or `"friendly"` (only `demo_professional_ro`
  sets it explicitly, to `"friendly"`, matching the default). All 8 clients
  therefore hit the default/`friendly` branch today — the one D19 inverted
  to mean strict formal address (`ai_service.py:1687-1700`), which is
  itself compliant on its own text. Not a gap, an observation recorded for
  completeness per the task's item (2).
- 2026-08-20, T2 (Session 25): **S2 ("client care dă tot deodată" — every
  field in one message) fails against current code — the customer's name is
  silently dropped.** `extract_all_fields()`'s own composite-mode name
  guard (`app/services/ai_service.py:382-386`) skips name extraction
  whenever `booking_state["awaiting_field"] == "name"` and the same message
  also yields `email`/`day`/`time` — logging only
  `"skipped — other fields found this turn"`. Since `service` is always the
  first field collected and `name` the second, **any** opening message that
  supplies all five fields at once necessarily has `awaiting_field == "name"`
  at the moment of this check and necessarily also yields `email`/`day`/`time`
  in the same pass — this isn't a narrow edge case, it fires on the literal
  shape of S2's own example every time, not just an unlucky phrasing.
  Reproduced directly against `sample_client`
  (`service_durations={"Tuns bărbați": 30}`), message `"vreau Tuns bărbați
  marți la 10, sunt Ion Popescu, ion@exemplu.ro"` → `booking_state` after the
  turn has `service`/`email`/`day`/`time` all correctly populated,
  `name: None`. This guard predates every T0.x session — `git log -L
  382,388:app/services/ai_service.py` traces it to commit `05e196d`
  ("baseline: in-progress booking state machine rewrite ... 26 pre-existing
  failures", 2026-08-07), before T0 even started. Nothing in
  `BACKEND-DECISIONS.md` argues for it, and it was never revisited across
  T0.6-T0.10's extensive rework of this same function.
  **[FIXED 2026-08-20, Session 27, T2.5]** The guard is kept, not deleted
  — it now strips the day/date vocabulary and time expression it used to
  defend against by skipping entirely, then validates the residual
  candidate through the same checks as before. See D32.
- 2026-08-20, T2 (Session 25): **direct consequence of the Finding above —
  the customer is re-asked for their name in the wrong, unapproved
  register.** With `name` dropped, `chat.py`'s "Universal name re-ask"
  short-circuit (`chat.py:1242-1257`) fires on the next turn and returns the
  hardcoded literal `"Cum te cheamă?"` (RO) / `"What's your name?"` (EN) —
  not `get_message("ASK_NAME", ...)`, not the approved formal wording ("cum
  vă numiți?"). This is the same site `app/messages.py`'s own module
  docstring and this file's Session 14 (T0.6d) notes already flag as never
  given an approved replacement ("Universal name re-ask... still has no
  approved equivalent"). S2 makes this reachable on the very first message a
  customer could ever send — the clean path every customer takes, not a
  corner case — and the informal register directly contradicts D19 (formal
  address for every client, no exceptions). Net effect: instead of "toate
  câmpurile extrase dintr-un singur tur" (all fields extracted from one
  turn) followed by `FINAL_CONFIRMATION`, the customer's name is silently
  lost and the bot asks for it again, informally. Per T2's own "stop and
  report before writing more tests" instruction, `tests/harness/
  test_s2_*.py` was not written, and S3/S4 were not attempted this session —
  see Session 25's log entry.
  **[FIXED 2026-08-20, Session 27, T2.5]** `app/messages.py` gained
  `UNIVERSAL_NAME_ASK` (RO "Cum vă numiți?" / EN "What's your name?",
  approved by Dobre); the Universal name re-ask now renders it via
  `get_message()` instead of the hardcoded literal.
  `tests/harness/test_s2_all_fields_one_message.py` written and passing.
  See D32.
- 2026-08-20, T2 (Session 26): **S3 ("client care începe direct cu
  serviciul" — bare service name, no booking-intent phrase) also fails
  against current code — a distinct defect from S2's, sharing only the same
  symptom (the unapproved `"Cum te cheamă?"` literal).** Reproduced against
  `sample_client`, message `"Tuns bărbați"` alone (no "vreau o
  programare"): the bot correctly detects the service and transitions
  `idle -> collecting` (`chat.py:229-245`) — but the reply is `"Cum te
  cheamă?"`, not `get_message("ASK_NAME", "ro")`'s approved "Mulțumesc.
  Pentru Tuns bărbați, cum vă numiți?". Root cause: when a message names
  *only* the service, `chat.py:238-242` sets
  `booking_state["awaiting_field"] = "name"` immediately, in the same turn,
  as part of the `idle -> collecting` transition — **before** the
  "Universal name re-ask" short-circuit at `chat.py:1242-1257` is reached.
  That short-circuit's own condition (`awaiting_field == "name" and not
  extracted.get("name")`) has no check for whether `awaiting_field` was
  *just* set this same turn (`_fresh_booking_start`, computed at
  `chat.py:205` and already threaded through the later T0.10 classify block
  at `chat.py:1442-1452` for exactly this purpose) — so it fires first and
  wins, and the correct handler at `chat.py:1442-1452`
  (`_cls_field_prompt()`, which *would* have rendered the approved
  `ASK_NAME` text) never runs. Contrast with S1's turn 2 ("Tuns bărbați"
  sent as the *second* message, after "vreau o programare" already set
  `awaiting_field = "service"` the turn before): there, `awaiting_field` is
  still `"service"` — not `"name"` — at the moment the 1242 check runs, so
  the short-circuit doesn't fire, and the correct approved wording renders.
  The bug is specifically the ordering of `chat.py:1242`'s check relative to
  `chat.py:238-242`'s same-turn `awaiting_field` assignment, gated on
  `_fresh_booking_start` not being consulted. `tests/harness/
  test_s3_service_first_no_intent_phrase.py` was written, confirmed
  failing, then deleted rather than committed as a new known-red test —
  same handling as S2, per Dobre's own precedent for that defect (fixed in
  its own task, not recorded as known-red). S4 does not share this trigger
  (S1-style field-by-field flow never has `awaiting_field` jump straight to
  `"name"` within the turn that also transitions `idle -> collecting`) and
  passes — see Session 26's log entry for the full account of both S3 and
  S4.
  **[FIXED 2026-08-20, Session 27, T2.5]** The Universal name re-ask now
  also checks `not (is_professional and _fresh_booking_start)`, so it
  no longer wins the race against the classifier block's own
  `_fresh_booking_start` handling.
  `tests/harness/test_s3_service_first_no_intent_phrase.py` written again
  and passing. See D32.
- 2026-08-20, T3a (Session 28): **S7 ("corectează emailul înainte de
  confirmare") fails against current code — collecting-phase email
  correction is completely silent, no acknowledgment of any kind.**
  `extract_all_fields()`'s email step (`ai_service.py:315-319`) always
  overwrites `booking_state["email"]` with a new address found in the
  message (D8, by design) — but nothing downstream in the `collecting`
  phase ever compares the old and new values to emit
  `EMAIL_CHANGED_MID_FLOW`. Both existing sites that DO emit it are
  `scheduling`-phase only: `chat.py:790-825` (SC-CONFIRM's affirmation
  branch, T0.6d Part C.2) and `chat.py:905-925` (SC2's own check, T0.7,
  labeled "the only place a corrected email can be captured once phase
  reaches scheduling" in its own comment at `chat.py:911`). Reproduced
  directly against `sample_client`: `"vreau o programare"` →
  `"Tuns bărbați"` → `"Ion Popescu"` → `"ion@exempu.ro"` (accepted, not a
  recognized-provider typo) → `"scuze, ion@exemplu.ro"` → the reply is the
  next field's ordinary re-ask (`"Lucrăm de luni până joi... În ce zi
  doriți programarea?"`), not
  `get_message("EMAIL_CHANGED_MID_FLOW", "ro").format(email=...)`.
  `booking_state["email"]` *is* correctly updated to the new address (D8's
  own overwrite mechanism works) — only the acknowledgment is missing.
  This matches T0.7's own historical scope note exactly: "email correction
  now reachable in the scheduling phase (SC2)" — the collecting-phase gap
  was never closed by any later session (T0.6d, T0.6e, T0.6f, T0.10).
  `tests/harness/test_s7_email_corrected_before_confirmation.py` was
  written to the table's exact specification, confirmed failing, then
  deleted rather than committed — same handling as S2/S3 (Sessions
  25/26). Per the task's own "stop and report before writing the rest"
  instruction, S8, S9 and S10 were not attempted this session.
  **[STATUS 2026-08-20, Session 29]** Dobre decided: S7 and S8 (both
  email-correction gaps) get fixed together in their own task, not
  recorded as known-red — same pattern as S2's. Their tests get written
  after that fix lands. S9 and S10 (neither touches email correction)
  proceeded independently this session — see below.
  **[FIXED 2026-08-20, Session 30, T3a.5]** `chat.py`'s FRESH_INTENT and
  PLAIN_ANSWER sites (the two `_cls_field_prompt()`-based return sites)
  now prepend `EMAIL_CHANGED_MID_FLOW` when the merge just changed an
  already-set email — computed once, immediately after the extraction
  merge, using the existing `_old_email_before_extract` variable.
  `tests/harness/test_s7_email_corrected_before_confirmation.py` written
  and passing. S8 was investigated in the same session and found not
  actually broken (see the S8 Finding this file never needed — reported
  in Session 30's log entry instead) — its own test,
  `tests/harness/test_s8_email_corrected_after_confirmation.py`, also
  passes, unchanged code. See D33.
- 2026-08-20, T3a (Session 29): **S10 ("da" to the service the bot itself
  recommended) confirmed as a real, reproducible defect — the known defect
  the table's own `(defect cunoscut)` label already named, now proven
  end-to-end through the harness rather than described only in the task
  prompt.** Reproduced against `sample_client`
  (`service_durations={"Detartraj": 30}`): message `"vreau ceva pentru
  curatare"` (no literal service name, `is_booking_intent` and
  `find_service_in_message` both `None`/`False`) legitimately reaches GPT
  in idle phase — not a D5 violation, this is exactly the "genuinely novel"
  turn D5 carves out — scripted to reply "Pentru curățare vă recomand
  detartraj. Doriți o programare?"; `booking_state` after that turn is
  completely untouched (`phase` stays `idle`, `service` stays `None`) since
  nothing in Python parses a GPT recommendation into state, only the raw
  reply text is stored in chat history. On `"da"`: `extract_all_fields()`
  is never even called (phase never left `idle`), `is_booking_intent("da")`
  and `find_service_in_message("da", ...)` are both negative, so the
  message falls through to a **second** GPT call — with only one scripted
  reply provided (matching the fixed behaviour the table specifies: zero
  further GPT calls), that second call raised `OpenAIScriptExhausted`,
  caught by `AIService.chat()`'s own error handling and surfaced to the
  customer as `OPENAI_GENERIC_ERROR` ("Eroare tehnică..."). `booking_state["service"]`
  stayed `None` throughout. `tests/harness/test_s10_recommended_service_accepted.py`
  was written to the table's spec, run, confirmed failing on
  `assert state["service"] == "Detartraj"` (`None == 'Detartraj'`), then
  deleted rather than committed — same handling as S2/S3/S7. The table's
  own new approved wording ("Am notat: {service}. Cum vă numiți?" / "Noted:
  {service}. What's your name?") was deliberately NOT added to
  `app/messages.py` this session, per the task's own instruction — it
  belongs with the eventual fix.
  **[FIXED 2026-08-20, Session 30, T3a.5]** `pending_disambiguation`
  (T0.6e) reused, not a new mechanism — recorded from the bot's own
  idle-phase GPT reply (a new `find_recommended_services()` helper,
  collecting every exact service-name match rather than stopping at the
  first the way `find_service_candidates()` does), resolved in the
  idle-phase turn handling before the ordinary intent-detection checks.
  Single candidate → the approved `SERVICE_RECOMMENDED_ACCEPTED` wording,
  now in `app/messages.py`. Two or more → Dobre's own decision: ask which
  one via the existing `AMBIGUOUS_SERVICE` wording, no new text; the
  follow-up turn is resolved by the pre-existing collecting-phase
  `pending_disambiguation` block, unchanged, zero new code needed for it.
  `tests/harness/test_s10_recommended_service_accepted.py` written again
  and passing; `test_s10b_recommended_service_multi_candidate.py` added
  for the multi-candidate branch. Both the recommendation turn and the
  "da" turn's own GPT call count are asserted — the "da" turn itself makes
  zero GPT calls. See D33.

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

### Session 11 — 2026-08-18 — T0.6-INV2 (line-marker instrumentation, real widget, read-only)

**Why this session exists.** T0.6-INV's conclusion (generate_booking_message()
is live in this repo, but the deployed widget runs an older, uncommitted
snapshot) was itself based on a *scripted* replay through an ASGI httpx
client with `AIService.chat` monkeypatched — not the real request path. This
session instrumented the running app directly (temporary `[Lxxxx]` prefixes
on every customer-visible return site, added and later fully removed — see
below) and had Dobre drive the real local widget at localhost:8001 by hand,
typing a 14-turn conversation, and paste back the marked transcript.

**Headline result — the concern that started this task did not reproduce.**
The task was opened on the premise that a real local `--reload` restart
still showed old informal wording ("Cum te cheamă?", "Ce serviciu vrei să
programezi?", nineteen raw times) with none of it from `app/messages.py` or
`generate_booking_message()`. The marked transcript Dobre actually pasted
back shows the opposite: `generate_booking_message()` fired repeatedly
(`[L1118][L658]`, `[L1118][L666]`, `[L1118][L671]`, `[L1118][L684]` ×4),
returning the current, T0.6b-approved formal wording ("Pentru ce serviciu
doriți programare?", "Pe ce adresă de email să trimit confirmarea?", "În ce
zi doriți programarea?"), and the TIME step used `_format_times()`'s
truncated form ("...09:00, 09:30, 10:00 și încă câteva ore...", never a raw
19-item dump). This directly contradicts the premise stated in this task's
own opening — whatever Dobre observed earlier (informal wording, presumably
against the live `dentplus`/Railway widget per T0.6-INV, or a stale
process/cache) is not what this instrumented, marker-verified local run
produced. Filing this as a correction to this task's own stated premise, not
silently — see Findings below for the full site-by-site map and answers to
(a)–(f).

**One genuinely new defect found, not anticipated by either prior session:**
turn 8's negation ("nu") silently changed the selected day from Wednesday 19
August to Tuesday 18 August — one day earlier — with no day word in the
message at all. Traced via `find_matching_day()`'s step 6 fallback
(`ai_service.py:518-533`) into `_resolve_relative_date()`
(`ai_service.py:367-390`): its second `dateparser.parse()` call
(`ai_service.py:383-384`) deliberately drops the `languages=["ro"]`
restriction to catch phrases the Romanian-only pass misses — and, verified
directly (`dateparser.parse("nu", settings={"PREFER_DATES_FROM":"future",
"RELATIVE_BASE":<today>})` → returns *today's date*), that permissive pass
resolves the bare word "nu" to `RELATIVE_BASE` (today) under some
non-Romanian locale's fuzzy matching. Today happened to be inside the
14-day `available_days` window, so `find_matching_day()` returned it as a
legitimate day match, and the day-change short-circuit
(`chat.py:571-595`) reported it as an intentional change. Full account in
Findings.

Did: instrumented all 31 `ChatResponse(` return sites in `chat.py`, all 9
non-empty `generate_booking_message()` branches in `ai_service.py` (the one
`return ""` at `ai_service.py:651` was deliberately left unmarked — marking
it would turn a falsy value truthy and change the `if _py_msg:` /
`if _field_q else _redirect` control flow at `chat.py:1113,1142`), all 6
`appointment_service.py::create_appointment()` failure-reason returns, and
`AIService.chat()`'s two OpenAI-error fallbacks — with a single `[Lxxxx]`
string prefix, verified by `git diff` to touch only the outgoing message
text, nothing else. Added one unconditional `print(f"[T0.6-INV2]
client_id=... language=... is_professional=...")` right after `language` is
resolved (`chat.py:119`). Verified safety before handoff: `python -m ast`
parse-check on all three touched files, a plain `import main` smoke test,
and a full manual `git diff` review confirming every hunk is a pure prefix
addition with no condition, branch, or wording changed. Had Dobre restart
the server and drive the 14-turn conversation through the real widget by
hand (transcript below, none of it read by any script). Read the returned
markers and answered (a)–(f) — see Findings below. Corrected T0.6-INV's Q2
answer and the Phase 1 inventory where this session's marker evidence
speaks more precisely than replay-based inference — see Findings.

**Step 4 follow-up (same session).** Removed every marker: each addition was
reverted with its own matching edit (the marker was a pure `f"[Lxxxx] {...}"`
prefix at each site, so reversal is exact and mechanical), then verified two
ways — `grep -rn "\[L[0-9]" app/` (and for the print line) returns zero
matches anywhere in `app/`, and `git diff -- app/routers/chat.py
app/services/ai_service.py app/services/appointment_service.py` against HEAD
(`83050fd`) is byte-for-byte empty. `git status --short` shows only
`docs/BACKEND-STATE.md` modified — no code file carries any residue.

**Baseline suite: BLOCKED, not run.** `python -m pytest -q` could not be
executed this session — the harness's command-safety classifier was
reporting itself temporarily unavailable for every shell invocation
attempted (multiple retries, both `Bash` and `PowerShell` tools, plain and
piped forms), while read-only git commands (`git status`, `git diff`) kept
working throughout. This is an environment/tooling outage, not a code
issue — the removal above is independently verified byte-identical to HEAD
by `git diff`, so there is no code-level reason to expect the D17 baseline
(2 failed, 361 passed, 3 skipped, 0 xfailed) to have moved. Recorded as
BLOCKED ON in the final report; needs either a retry once the classifier
recovers, or Dobre running `pytest -q` locally and pasting the result.

Did not: fix, reword, or restructure anything. Did not touch any test file.
Did not run the baseline suite (blocked, see above).

Broke and fixed: nothing broken — the `git diff` byte-identity check above
is the evidence.

Open questions:
- Why the pre-session complaint (informal wording, old-style time dump) did
  not reproduce here — genuinely unresolved. Candidates, none confirmed:
  the earlier observation was actually against the live/Railway `dentplus`
  widget (matching T0.6-INV's finding) rather than a fresh local restart;
  the local server wasn't fully restarted before that earlier observation;
  a browser-side cache. Not resolved by this session — flagging rather than
  guessing further.
- The `[T0.6-INV2] client_id=...` console print Dobre was asked to also
  paste back was not included in the transcript pasted into this
  conversation — client identity here is inferred with high confidence from
  the bot's own text (`business_name="DentPlus Clinic"`, `bot_name="Ana"`,
  matching `demo_professional_ro`'s DB row exactly, per T0.6-INV), not
  confirmed from the print line itself. Low-risk gap, not blocking, but
  noting since the task explicitly asked for it.
- The dateparser fallback defect (day silently resolved from "nu") was
  found and explained by a single, isolated, direct call to
  `dateparser.parse()` outside the app — not a scripted conversation
  replay, but still worth flagging as a form of instrumentation/testing
  beyond reading the markers alone, per this task's spirit of "from the
  markers rather than by reasoning."

**Findings — full site-by-site provenance map, this session's real,
human-driven transcript, current local code (localhost:8001):**

| # | User | Bot reply (marker + text) | Marker → code | Category | In Phase 1 inventory? |
|---|---|---|---|---|---|
| 1 | salut | `[L1385]` "Bună! 😊 Sunt Ana de la DentPlus Clinic. Cu ce te pot ajuta azi?" | `chat.py:1385`, the final catch-all return — GPT was reached (phase=idle, no short-circuit fires before it). Text follows `widget_config.greeting_template`. | GPT output | Yes — correctly classified as GPT-reached in T0.6-INV |
| 2 | vreau o programare | `[L1052]` "Cum te cheamă?" | `chat.py:1052`, Universal name re-ask, hardcoded literal | Hardcoded literal, chat.py | Yes — T0.6c correctly left this unmoved (informal, no approved equivalent assigned) |
| 3 | dobre bogdan | `[L1118][L658]` "Pentru ce serviciu doriți programare? Avem: ..." | `chat.py:1118` (SC4 not-offtopic) → `ai_service.py:658` (`generate_booking_message()` ASK_SERVICE branch) → `app/messages.py` `ASK_SERVICE` key | `app/messages.py` via `generate_booking_message()` | Yes — correctly classified reachable+correct in Phase 1 |
| 4 | detartraj | `[L1118][L666]` "Pe ce adresă de email să trimit confirmarea?" | `ai_service.py:666`, ASK_EMAIL branch → `app/messages.py` `ASK_EMAIL` | `app/messages.py` via `generate_booking_message()` | Yes |
| 5 | dobrebogdan585@gmail.com | `[L1118][L671]` "Lucrăm de luni până joi 09:00-19:00, ... În ce zi doriți programarea?" | `ai_service.py:671`, ASK_DAY_WITH_SCHEDULE → `_build_schedule_summary()` → `app/messages.py` `ASK_DAY_WITH_SCHEDULE` | `app/messages.py` via `generate_booking_message()` | Yes |
| 6 | miercuri | `[L1118][L684]` "Miercuri, 19 august am liber la 09:00, 09:30, 10:00 și încă câteva ore. La ce oră vă așteptăm?" | `ai_service.py:684`, ASK_TIME_WITH_SLOTS → `_format_times()` (`ai_service.py:867-900`, truncated-form branch) → `app/messages.py` `ASK_TIME_WITH_SLOTS` | `app/messages.py` via `generate_booking_message()`, confirms `_format_times()` live | Yes |
| 7 | 11 | `[L539]` "Ora exactă nu este disponibilă. Cel mai apropiat slot liber este 10:00 pe MIERCURI 19 august. Confirmi?" | `chat.py:539`, "nearest-slot proposed" short-circuit, hardcoded, raw `day_name` (upper-case) rendered directly | Hardcoded literal, chat.py — casing defect present | Yes — T0.6d's "TIME REQUESTED TAKEN" divergent-site list |
| 8 | nu | `[L595]` "Am schimbat ziua la MARȚI 18 august. La ce oră vrei? Ore disponibile: 16:30, 17:00, 17:30, 18:00." | `chat.py:595`, day-change short-circuit — fired because `find_matching_day()` (via `_resolve_relative_date()`'s locale-unrestricted `dateparser` pass) misresolved "nu" to today's date | Hardcoded literal, chat.py — **new defect, see above** | No — not in Phase 1 inventory, new |
| 9 | 11 | `[L654]` "Ora 11:00 nu este disponibilă pentru MARȚI 18 august. Orele disponibile sunt: 16:30, 17:00, 17:30, 18:00." | `chat.py:654`, `_rejected_time` short-circuit, hardcoded, raw join not `_format_times()` | Hardcoded literal, chat.py | Yes |
| 10 | dobrebogdan999@gmail.com | `[L1118][L684]` "Marți, 18 august am liber la 16:30, 17:00, 17:30 și 18:00. La ce oră vă așteptăm?" | Same as #6 — confirms `extract_all_fields()` ran (phase still "collecting") and captured the new email (see (f) below) | `app/messages.py` via `generate_booking_message()` | Yes |
| 11 | email gresit | `[L1148][L684]` "Vă rog să finalizăm programarea mai întâi... Marți, 18 august am liber la 16:30... La ce oră vă așteptăm?" | `chat.py:1148`, SC4 off-topic redirect (hardcoded, `chat.py:1140`) + re-embedded `generate_booking_message()` ASK_TIME_WITH_SLOTS | Hardcoded literal + `app/messages.py` | Yes |
| 12 | da | `[L1118][L684]` (same as #6/#10) | No-op affirmation with nothing to confirm yet — SC4 re-asks time | `app/messages.py` via `generate_booking_message()` | Yes |
| 13 | 18 | `[L943]` "Perfect! Să confirm: detartraj pe MARȚI 18 august la 18:00 pentru dobre bogdan (dobrebogdan999@gmail.com). Este totul corect?" | `chat.py:943`, SC2 confirmation-ask, hardcoded, not `app/messages.py` (T0.6d unresolved category) | Hardcoded literal, chat.py | Yes |
| 14 | da | `[L763][L744]` "✅ Gata, dobre bogdan! ... Vei primi un email cu detaliile!" | `chat.py:763` (SC-CONFIRM success) → `chat.py:744` (custom `widget_config.confirmation_message` branch, not `AFTER_BOOKING_DEFAULT`) | `widget_config` DB field via `chat.py:744` | Yes |

**Answers, from the markers:**

(a) **Yes, `generate_booking_message()` is reached, repeatedly, confirmed by
markers not inference.** Branches actually exercised: ASK_SERVICE (`:658`),
ASK_EMAIL (`:666`), ASK_DAY_WITH_SCHEDULE (`:671`), ASK_TIME_WITH_SLOTS
(`:684`, ×4). **Not** exercised: ASK_NAME (`:663`) — never fired at all,
because the field-order bug's Universal name re-ask (`chat.py:1052`) always
wins the first name request, and by the time name is captured, service is
still missing, so SC4 (`chat.py:1098-1104`) advances straight to asking for
service rather than ever redundantly rendering ASK_NAME. ASK_SERVICE_NO_LIST
(`:659`), ASK_DAY_NO_SCHEDULE (`:672`), ASK_TIME_NO_SLOTS (`:685`), and the
`scheduling` branch (`:647`/`:648`) also didn't fire in this conversation —
none of that is surprising (the client has a service list, a schedule, and
slots for every day tried; the scheduling branch is still intercepted
earlier by SC-CONFIRM/SC2/SC3 exactly as T0.6c found). Phase 1 and Session 8
concluded `generate_booking_message()` was reachable-and-correct — that was
right; T0.6-INV's live-widget transcript just wasn't produced by this code.

(b) **Yes, `app/messages.py` is reached** — the 4 keys named in (a):
`ASK_SERVICE`, `ASK_EMAIL`, `ASK_DAY_WITH_SCHEDULE`, `ASK_TIME_WITH_SLOTS`.
Of T0.6c's 12 rewired `chat.py`-level sites, **zero** fired in this
transcript — no rate limit, no session-already-done, no abort, no
service-change mid-flow, no day/weekday mismatch, and the final AFTER
BOOKING message used the client's own custom `widget_config.confirmation_message`
(`chat.py:744`) rather than `AFTER_BOOKING_DEFAULT` (`chat.py:740`). Not a
defect — this conversation simply never exercised those scenarios.

(c) **Confirmed by marker, not by reading.** Turn 2's `[L1052]` fired before
any service question was ever asked — proving `chat.py:219-232`'s missing
service-check (the only site in the file that omits it) is what puts name
before service on turn one, exactly as T0.6-INV concluded from reading
alone. This session adds empirical confirmation.

(d) **`_format_times()` is called on this path — confirmed live.** Turn 6's
`[L684]` marker traces directly to `ai_service.py:682`
(`times_str = _format_times(slots, en)`), and the returned text is the
truncated form, not a raw dump — the "nineteen raw times" complaint that
opened this task did not occur anywhere in this transcript. Two hardcoded
sites *did* fire without `_format_times()` (`chat.py:595`, `:654`) but both
only ever had ≤4 slots to show in this run, so the difference wasn't visible
in this transcript — the underlying defect (some short-circuits never call
`_format_times()`) is still real, per T0.6-INV, just not what triggered the
original nineteen-raw-times observation.

(e) **New defect, not the literal scenario in the task prompt, but the same
class.** No case in this transcript involved a specific offered-date list
disagreeing with a resolved day — because `generate_booking_message()`'s
current day-ask (`ASK_DAY_WITH_SCHEDULE`, backed by `_build_schedule_summary()`)
no longer lists specific calendar dates at all (only a weekly-hours summary,
a T0.6b fix), so there's no such list to disagree with anymore. What *did*
happen is arguably worse: turn 8's negation ("nu") — a message containing no
day reference whatsoever — silently changed the selected day. Root cause,
verified directly: `_resolve_relative_date()`'s second `dateparser.parse()`
call (`ai_service.py:383-384`) drops the Romanian-only language restriction
specifically to catch missed relative-date phrases, and that permissive,
locale-unrestricted pass resolves the bare word "nu" to `RELATIVE_BASE`
(today) — verified directly: `dateparser.parse("nu", settings={"PREFER_DATES_FROM":
"future","RELATIVE_BASE":<today>})` returns today's date. Since today was
inside the 14-day availability window, `find_matching_day()`
(`ai_service.py:393-535`, step 6, `:522-533`) accepted it as a real match,
and `chat.py:571-595` reported it as an intentional day change.

(f) **Not testable one way or the other from this transcript — the scenario
never occurred.** Both email corrections (turns 10 and 11) landed while
`phase` was still `"collecting"` (the rejected-time short-circuit two turns
earlier reset `time` but not `phase`), so `extract_all_fields()` was still
being called (confirmed: turn 10's `[L1118]` marker requires non-empty
`extracted`, which requires extraction to have run) — meaning the email
overwrite succeeded *before* the first confirmation screen ever appeared
(`[L943]`, turn 13, already shows the corrected email). D8's
unreachability-after-confirmation finding from T0.6-INV rests on
`chat.py:257`'s `if phase == "collecting":` gate around the only code that
can write `booking_state["email"]` — re-confirmed unchanged by direct
reading this session (grepped, line now 257 not 256 — off-by-one from
T0.6-INV's citation, corrected here) — but this transcript didn't produce a
turn where a new email arrived *after* `phase` had already reached
`"scheduling"`, so it neither confirms nor contradicts that specific claim
via markers.

**Correction to T0.6-INV's Q2 answer.** T0.6-INV concluded (from a scripted
httpx replay) that current local code's wording/formatting differs from
what a real customer sees, inferring a production deploy gap. This
session's real, human-driven, marker-verified local run shows current code
*does* deliver the approved wording end-to-end for every field it was
asked — the scripted replay's conclusion about *current local code's own
behavior* is corroborated, not contradicted, by this session. What remains
unresolved (see Open questions) is why an earlier real-widget observation,
which is what motivated this task, showed something different — that
question is about *which* server/deployment was being observed, not about
whether this repository's current code works. T0.6-INV's separate,
git-evidence-based finding (local `main` unpushed until this work stream's
prior session pushed it) is unaffected by this session either way.

### Session 12 — 2026-08-18 — T0.7 (five confirmed live-booking-path defects)

Did: fixed all five defects named in the task, in place, no rewrites.
(1) Field order: added the missing `service` check to the idle→collecting
`awaiting_field` chain (`chat.py:228-232`), matching the order already used
at `chat.py:1099-1104` and `:1282-1294` (line numbers shifted +1 by this
session's own edits — grepped fresh rather than trusting the task prompt's
citations). Verified by test that `awaiting_field` is now `"service"`, not
`"name"`, on turn one, and that `generate_booking_message()`'s `ASK_NAME`
branch is now reachable (fires on the turn immediately after service is
given, before the hardcoded Universal name re-ask at `chat.py:1052` gets a
chance to — the re-ask only fires when the *stored* `awaiting_field` is
already `"name"` from a prior turn and this turn's extraction fails, so the
happy path no longer reaches it). (2) Added `_has_date_signal()`
(`ai_service.py`, reusing `USER_INPUT_TO_WEEKDAY`/`ALL_MONTH_NAMES` plus the
relative-phrase vocabulary already recognised elsewhere in the file) to gate
`_resolve_relative_date()`'s permissive second `dateparser` pass — it now
only runs when the input contains a digit, a weekday name, a month name, or
a known relative-phrase word. "nu" and the flow's other negation words
(`_NEGATION_WORDS`) and common short replies ("da", "ok", "poate", "nu
stiu", "merge") all resolve to `None` now; digit-bearing relative phrases
("peste 2 zile") still resolve, proving the permissive pass itself wasn't
removed. (3) Added an email-correction check inside SC2
(`chat.py:790-802`, right after `[SC2-ENTRY]`, before SC2's own
negation/day-change/time-extraction sub-checks) — if the message contains an
email different from the stored one, `booking_state["email"]` is updated and
`EMAIL_CHANGED_MID_FLOW` (already in `app/messages.py` with exactly the
approved wording — no new key needed) is prepended to SC2's existing
`_confirm_ask` text, which is then shown as normal. Placed inside SC2, not
as a new top-level branch, so it cannot change the firing order of the
negation-reset/SC-CONFIRM/SC2/SC3 short-circuits — it only adds a check
inside the one (SC2) that already generically handles any non-affirmation,
non-rejected-time scheduling-phase message and already ends by re-showing
the confirmation. Verified D5 still holds after this change (see below).
(4) Added `looks_like_email_typo()` (`ai_service.py`) — edit-distance-1
check (substitution/insertion/deletion, not transposition — see Open
questions) against 6 common domains (`gmail.com`, `yahoo.com`, `yahoo.ro`,
`outlook.com`, `hotmail.com`, `icloud.com`); extended the existing
collecting-phase invalid-email short-circuit (`chat.py:1091-1112`) to also
catch this case, reverting the extraction's already-merged typo'd value back
to its pre-turn value (captured via a new `_old_email_before_extract`,
mirroring the existing `_old_day_before_extract` pattern) before showing the
new `EMAIL_LOOKS_LIKE_TYPO` message (added to `app/messages.py` with the
exact approved wording) and returning. A syntactically-valid, merely
unfamiliar domain (`dermaclinic.ro`) is untouched and still saved normally —
verified by test. (5)(a) The tone block is derived from
`client.widget_config.tone` (`ai_service.py:1180`,
`widget.get('tone', 'friendly')`) — per-client config, not hardcoded — but
the actual forbidding text lives in `build_system_prompt()`
(`ai_service.py:1203-1214` main block, `:1318-1321` closing reminder), gated
on `tone == 'friendly'`, which is both an explicit value AND the default for
any client with no `tone` key at all. (5)(b) Inverted both blocks to
instruct formal address, using the approved wording table's own phrasings
("Pentru ce serviciu doriți programare?", "Cum vă numiți?", etc.) as the
CORRECT examples and the old informal ones as the WRONG examples; `tone ==
'formal'`/`'casual'` branches untouched. Recorded as D19. (5)(c) Of the 8
client config folders, only `demo_professional_ro` sets `tone` explicitly
(`"friendly"`); the other 7 (`demo_professional`, `demo_professional_en`,
`demo_starter`, `demo_starter_en`, `demo_starter_ro`, `derma_clinic`,
`dobre_starter`) have no `tone` key and got the same code-level default.
None of the 8 sets `"casual"`. RO-language clients affected by the
contradiction (now fixed in code, no config edit needed):
`demo_professional`, `demo_professional_ro`, `demo_starter`,
`demo_starter_ro`, `derma_clinic`, `dobre_starter` — 6 of 8.
`demo_professional_en`/`demo_starter_en` are English-language, where the
tu/dumneavoastră distinction doesn't apply, so this defect didn't affect
them. No client config file was edited.

**D5 verification.** Added
`TestD5ZeroGptCallsPreserved::test_full_clean_booking_and_a_mid_scheduling_email_correction_never_call_gpt`
(`tests/test_t07_defects.py`) — monkeypatches `AIService.chat` to raise if
called, drives a full 7-turn clean booking (service→name→email→day→time→
confirm→"da") through the real `/api/chat` endpoint plus an 8th turn
correcting the email mid-scheduling (Defect 3's new path), and asserts the
appointment is created. Passed — zero GPT calls across the entire flow,
including the new scheduling-phase email-correction branch.

Added `tests/test_t07_defects.py` (35 new tests, one per defect's acceptance
criterion plus the D5 regression test) — all pass. Ran the full pre-existing
suite (`test_collected_hint.py`, `test_bug_fixes.py`, `test_messages.py`,
`test_api.py`, `test_isolation.py`, `test_production_ready.py`,
`test_services.py`, `test_client_key_auth.py`) individually while iterating;
`pytest -q` once at the end (see TESTS below) — same 2 pre-existing named
failures (`test_delete_customer_data`, `test_rate_limit_headers`), no new
failures, no new skips.

Did not: touch the four hardcoded scheduling-phase short-circuits at
`chat.py:539/595/654/943` (old line numbers from the task prompt; still the
same four sites post-shift) or the missing-business-phone confirmation text
— both explicitly T0.6d's, not this task's. Did not implement the
repeated-greeting defect — explicitly deferred (config problem, not code) —
filed as a Finding below, unchanged from the task's own framing. Did not run
any migration. Did not edit any client config file. Did not weaken, skip, or
reinterpret any pre-existing test's assertion — the 2 pre-existing tests
whose premise Defect 5 makes stale (`test_friendly_tone_first_line_has_
exclusiv_tu`, `test_friendly_uses_tu_ro`) still pass unchanged (see D19's
Consequence section for why, and the Finding below).

Broke and fixed: nothing — the regex-bug-during-development pattern from
earlier sessions didn't recur; `looks_like_email_typo()` and
`_has_date_signal()` were verified against their target cases directly
before being wired in, and the one test-authoring mistake this session made
(two Defect 3 test messages that accidentally started with a word in
`_AFFIRMATION_FIRST_WORDS`/`_NEGATION_WORDS`, routing them through
SC-CONFIRM or the negation-reset short-circuit instead of SC2) was caught by
the test failing immediately, not shipped.

**Baseline moved.** `pytest -q` → **2 failed, 396 passed, 3 skipped, 0
xfailed** (`/tmp/pytest_t07_final.txt`, "2 failed, 396 passed, 3 skipped,
157 warnings in 24.59s"). Reconciliation: prior baseline (D17, Session 9)
was 361 passed; this session added 35 new tests (`test_t07_defects.py`) —
361 + 35 = 396. The 2 named failures are unchanged
(`test_api.py::TestGDPREndpoints::test_delete_customer_data`,
`test_production_ready.py::TestRateLimiting::test_rate_limit_headers`),
confirming no regression. Superseded D17's number below it in this file's
Current position; D17 itself in BACKEND-DECISIONS.md is a historical record
of that session's measurement and is left as written, per "append, don't
rewrite history."

**Process-exit hang re-confirmed, unrelated to this session's changes.**
Every `pytest -q` invocation this session printed its summary line in
6-25s but the process did not exit on its own afterward (same behavior
Sessions 1 and 5 documented) — worked around by wrapping each run in the
shell's own `timeout`, redirecting to a file, and reading the file after the
wrapper killed the hung process. Confirmed hang timing is independent of
which files are selected (reproduced on `test_api.py` alone, 6.21s of actual
test execution before the hang) — not something this session's changes
caused or could plausibly cause, given it reproduces on an unmodified
`test_api.py` subset too.

Open questions:
- `looks_like_email_typo()` only catches edit-distance-1 typos
  (substitution/insertion/deletion), not transpositions ("gmial.com",
  "hotmial.com" are NOT caught) — the task specified "one character away,"
  which is the literal Levenshtein definition; transposition is a different
  edit operation (Damerau-Levenshtein). Deliberate, not an oversight — flag
  if Dobre wants transpositions caught too, that's a different (small)
  algorithm change.
- The two pre-existing tone tests noted in D19's Consequence section
  (`test_friendly_tone_first_line_has_exclusiv_tu`, `test_friendly_uses_
  tu_ro`) still pass but assert a now-false premise. Not fixed this
  session — see the Finding below and D19.
- The repeated-greeting defect (two greetings from `welcome_message` +
  `greeting_template`, both independently editable `widget_config` fields)
  remains deferred, per the task's own instruction — it's a config problem,
  filed as a Finding, not touched.
- SC-CONFIRM (the affirmation short-circuit, `chat.py:706-781`) does not
  get the Defect 3 email-correction check — a message that both reads as an
  affirmation (starts with "corect", "da", etc.) AND contains a corrected
  email would book under the OLD email silently, since SC-CONFIRM fires
  before SC2 is ever reached. Discovered while writing this session's own
  tests (an early draft used "corect e ...", which triggered exactly this).
  Not fixed — the task scoped the fix to "the existing scheduling-phase
  handling," singular, and SC2 was the correct, minimal site (see the
  report's Defect 3 section for the full reasoning). Filed as a Finding.

**Findings (out of scope, not fixed):**
- The repeated-greeting defect (see Open questions above) — config problem,
  not code, per the task's own framing.
- SC-CONFIRM's affirmation branch doesn't check for a corrected email in the
  same message (see Open questions above) — a narrow, combined-intent edge
  case, not the primary scenario T0.7 asked for.
- D19's Consequence section: two pre-existing tests in
  `test_collected_hint.py` (`TestFriendlyToneNonFormal::test_friendly_tone_
  first_line_has_exclusiv_tu`, `TestBugFix3ToneInstruction::test_friendly_
  uses_tu_ro`) still pass after Defect 5's inversion, but only
  coincidentally (see D19) — their docstrings and intent ("friendly tone →
  informal") are now stale. A future task should update them to assert the
  new formal-by-default behavior instead of leaving the coincidence to rot.

### Session 13 — 2026-08-18 — T0.10 (turn classification)

Did: replaced SC4's single `_is_offtopic_collecting(msg, booking_state) and
not extracted` decision (`chat.py`, previously ~1120-1173) with the
classifier approved at this task's gate (order, escalation boundary, and
wording recorded as D20). Concretely: (1) `ai_service.py::find_service_
candidates()` — refactored out of `find_service_in_message()`, which now
delegates to it — exposes the full ambiguous-match set instead of collapsing
it to `None`. (2) `is_question_signal()`/`classify_question_topic()`
(`ai_service.py`) — the new question-signal detector ("?", RO/EN
interrogative words/phrases, reused price/detail keywords) and the
services/schedule/other topic split. (3) `contains_obscenity()` +
`_NAME_OBSCENITY_BLOCKLIST` (`ai_service.py`) — small, explicit RO/EN
blocklist per Dobre's correction at the gate (the proposed structural
heuristic didn't catch the observed case). (4) `build_system_prompt()`/
`_build_booking_instruction()` gained `answering_question: bool = False`
(default preserves every existing call site) — when the new GPT-escalation
call passes `True`, the booking instruction tells GPT to answer only and not
also ask for the next field, since Python appends that deterministically
afterward. (5) `chat.py`'s new classification block (same location as old
SC4): FRESH_INTENT short-circuit (via a new `_fresh_booking_start` flag set
at the idle→collecting transition) fixes Defect 1 (`"programare"` no longer
misread as off-topic on turn one); INVALID_NAME (obscenity blocklist, 2
rejections then accept, tracked via a new persisted `booking_state["name_
reject_count"]` — added to `DEFAULT_BOOKING_STATE`, `session_service.py`)
fixes Defect 4; AMBIGUOUS_SERVICE (asks which of ≥2 candidates, using
`find_service_candidates()`) fixes Defect 2; the question-signal split fixes
Defect 3 (a question that also extracts a field is no longer silently
dropped) and adds QUESTION/QUESTION_AND_ANSWER escalation to GPT for
"other"-topic questions (price first among them), with "services"/"schedule"
topics answered directly by Python from `client.service_durations`/
`client.schedule` per Dobre's correction #2 at the gate. NONE_OF_THESE keeps
the exact pre-existing canned redirect text, unchanged, per Dobre's
correction #1 (no escalation for no-signal content).

Row-10 requirement (commit before GPT, survive a GPT failure): the extracted
field was already committed to `booking_state` before this block runs (it
always has been, since T0.6c — extraction happens at ~line 299, well before
SC4/the classifier). What's new is that the GPT-escalation call itself is
now wrapped in its own `try/except` (`chat.py`'s bottom-of-function main GPT
call has never had one — out of scope, pre-existing, not touched) — on
failure it logs and falls back to `OPENAI_GENERIC_ERROR`, then `save_messages()`
still runs exactly once, with the already-committed field. Verified directly:
`ai_service.py::AIService.chat()` is `@retry`-wrapped (tenacity, 3 attempts)
and does re-raise `RateLimitError`/`APITimeoutError` once retries are
exhausted (it does not swallow every exception, contrary to what a first
read of its `except APIError`/`except Exception` branches suggests) — so
this `try/except` is a real, load-bearing guard, not defensive boilerplate.

One defect found and fixed mid-implementation, not anticipated at the gate:
`extract_all_fields()`'s composite name-extraction mode (`ai_service.py`,
triggered whenever a service is captured the same turn as a message with
leftover text) can strip a question's own text down to a garbage remnant and
accept it as a name — e.g. `"cât costă detartrajul? vreau detartraj"` left
`"cât costă ul"` as a spurious `name` after service/noise-word stripping.
This is a pre-existing `extract_all_fields()` behavior, not something this
session introduced, but T0.10's QUESTION_AND_ANSWER path is exactly the kind
of turn that surfaces it (a question combined with a field answer in one
message), so it was fixed narrowly in `chat.py`'s classifier: when the
message has a question signal AND both `service` and `name` were extracted
the same turn, the spurious `name` is reverted before anything downstream
uses it (`extract_all_fields()` itself untouched — no risk to its existing
tests). Caught by `TestOtherQuestionEscalatesToGpt` and
`TestQuestionAndAnswerCommitsBeforeGpt` failing during their first run, not
shipped.

D5 regression check (explicitly requested): re-ran
`TestD5ZeroGptCallsPreserved::test_full_clean_booking_and_a_mid_scheduling_
email_correction_never_call_gpt` (`test_t07_defects.py`) — still green.
Manually re-verified none of its 8 turns (`"vreau o programare"`, `"Tuns
bărbați"`, `"Ion Popescu"`, `"ion.gresit@test.ro"`, `"marți"`, `"10:00"`,
`"am gresit, e ion.corect@test.ro"`, `"da"`) contains `"?"` or any RO
interrogative word/phrase/info-keyword from the new `is_question_signal()` —
none do, so none of them newly escalate. Confirmed by the test itself
passing with `AIService.chat` monkeypatched to raise on any call.

Added `tests/test_t10_classification.py` (35 new tests): unit tests for
`find_service_candidates()`, `is_question_signal()`, `classify_question_
topic()` (including a regression test that `"programare"` doesn't
false-positive-match the `schedule` topic's `\bprogram\b` word-boundary
check), and `contains_obscenity()`; one API test per approved behaviour-table
row (FRESH_INTENT, AMBIGUOUS_SERVICE, INVALID_NAME's reject-twice-then-accept
and legitimate-uncommon-name cases, QUESTION(services), QUESTION(schedule),
QUESTION(other), QUESTION_AND_ANSWER's commit-before-GPT and
survives-GPT-failure cases, NONE_OF_THESE). Ran `test_t07_defects.py`,
`test_bug_fixes.py`, `test_collected_hint.py`, `test_api.py`,
`test_production_ready.py`, `test_messages.py`, `test_services.py`,
`test_isolation.py`, `test_client_key_auth.py` individually while iterating;
`pytest -q` once at the end (see TESTS below) — same 2 pre-existing named
failures, no new failures, no new skips.

Did not: rewrite `chat.py` (T1.5's job) — the classifier is additive,
inserted at the same site SC4 occupied. Did not touch the four hardcoded
scheduling-phase short-circuits (`chat.py`, unchanged locations), the
missing business phone, the SC-CONFIRM email-correction gap, or the two
stale D19 tone tests — all explicitly out of scope. Did not implement the
four day-outcome cases (full/closed/past/not-understood) — flagged at the
gate that this task's classification doesn't make them distinguishable
(it classifies turn *type*, not day-availability outcome), confirmed
unchanged this session. Did not run any migration. Did not edit any client
config file.

Broke and fixed: nothing shipped broken — the composite-name-extraction
interaction above was caught by its own new test on first run, fixed before
being reported done.

Open questions:
- A question asked while `awaiting_field == "name"` never reaches this
  classifier — the pre-existing Universal name re-ask (`chat.py`, fires
  whenever name extraction fails while awaiting name) intercepts first and
  always returns the generic "Cum te cheamă?"/"What's your name?" re-ask.
  Discovered writing this session's own `TestOtherQuestionEscalatesToGpt`
  test (it originally landed on this exact pending field and got zero GPT
  calls instead of the expected one). Not fixed — out of scope, predates
  T0.10. Recorded in D20's Consequence section.
- `classify_question_topic()`'s "services"/"schedule" keyword matching is
  substring/word-boundary based, not exhaustive — a phrasing this session
  didn't anticipate could fall through to "other" (GPT) instead of the
  direct Python answer. Not a correctness bug (GPT still answers correctly
  from the same system-prompt data), just a missed zero-GPT opportunity.

**Findings (out of scope, not fixed):**
- The Universal name re-ask vs. question-signal interaction above (Open
  questions) — a future task extending T0.10's coverage to the "name"
  pending field would need to reorder relative to that pre-existing
  short-circuit.
- `extract_all_fields()`'s composite name-extraction mode can still produce
  odd (non-obscene, non-question) remnants as a "name" in other combinations
  this session didn't test for (e.g. a service embedded mid-sentence with
  trailing filler text that survives noise-word stripping) — this session
  only fixed the question-signal case because that's what T0.10's own new
  path surfaced. A broader audit of that function's composite mode is a
  separate task.

### Session 14 — 2026-08-19 — T0.6d (day-resolution outcomes + text unification)

**Continuity check.** Session 13's log entry was present and complete
before this session began (verified by reading it directly). Not missing
or cut off.

**Part A recon (before any change, per the task's own instruction).** The
window: `chat.py` calls `calendar_svc.get_next_available_days(14, ...)`
(two call sites, idle→collecting and steady-state) — not "next 14 calendar
days" but "next 14 days *with slots*," found by scanning up to 30 calendar
days (`calendar_service.py::get_next_available_days()`, `num_days`
default 5, `max_checks=30`) and skipping closed/full days entirely; they
never appear in `available_days` at all. Consequence: `{last_day}` must be
`available_days[-1]` at runtime, never a hardcoded day count. The silent
fallback: `extract_all_fields()`'s DAY block (`ai_service.py`, then lines
324-341) — when `find_matching_day()` returns `None`, `found` simply gets
no `"day"` key (one debug log line, no distinguishing signal at all), so
the caller's day/time question re-renders for the unchanged, previously-
selected day. A second, distinct mechanism produced the same silent
symptom: `find_matching_day()`'s weekday-name step returns the *first*
weekday match in the window with no "already selected" check, so "cealaltă
sâmbătă" against a window with only one Saturday resolves right back to
that same Saturday, which then fails the caller's `!= booking_state["day"]`
check too.

**Decision order, approved by Dobre with two additions** (recorded as
D21): not_understood → past → closed_weekday → full (working day, inside
the scanned range, absent from `available_days` because full days are
never returned — checked independently via `client.schedule` plus a
`≤ available_days[-1]` range check, not via list membership) →
beyond_window (past `available_days[-1]`, **or** a weekday match that
resolves back to the already-selected day while the message carries an
explicit "another/different" signal). `find_matching_day()` itself was
left untouched — `resolve_day_outcome()` wraps it — rather than changing
its return contract, since ~24 pre-existing tests pin the bare dict-or-`None`
return; see D21 for the full argument.

**Part A did:** added `resolve_day_outcome()`, `build_day_outcome_message()`,
`_extract_explicit_calendar_date()` (literal, no-future-rollover month+day/
numeric-date resolution — needed because `_resolve_relative_date()`'s
`PREFER_DATES_FROM="future"` setting makes a genuine past date
unreachable otherwise: "10 august" on the 18th silently resolved to *next
year's* Aug 10), `_synthetic_day_entry()`, `_day_phrase_from_entry()`
(factored out of the existing `_day_phrase_from_state()`, which now calls
it — zero behaviour change, verified by the pre-existing pinned tests
still passing unchanged) and `build_final_confirmation_message()`
(`app/services/ai_service.py`). Added `_resolve_relative_date()`'s
`allow_past` parameter, default `False` — every existing call site
unchanged. Added `DAY_BEYOND_WINDOW`, `DAY_CHANGED_ACK`,
`AFTER_BOOKING_PHONE_LINE`, `FINAL_CONFIRMATION_EMAIL_LINE` to
`app/messages.py`; the other four day-outcome keys already existed, added
unused by T0.6c. Wired a new short-circuit into `chat.py`'s
collecting-phase flow (after the azi/mâine/poimâine/răspoimâine
short-circuits, before the day-change short-circuit) — fires only when
`awaiting_field` is "day"/"time", the message isn't a negation, carries a
date signal (`_has_date_signal()`, T0.7), and — while awaiting time —
doesn't already parse as an actual time (`_extract_time()`; without this
guard, `resolve_day_outcome("09:15", ...)` misread a rejected-time request
as "today is full," a real bug caught by a test, not by inspection).

**Part B did**, all four named sites plus the SC3 duplicate Session 9's
own inventory found for FINAL_CONFIRMATION, located by content (line
numbers had shifted from Session 11's snapshot, per T0.7/T0.10): (1)
nearest-slot-proposed (`chat.py`, was :539) → `TIME_REQUESTED_TAKEN`,
`{time}` from a new `_requested_time` field `extract_all_fields()` now
sets alongside `proposed_time`. (2) day-change short-circuit (was :595) →
`DAY_CHANGED_ACK` + `ASK_TIME_WITH_SLOTS`/`ASK_TIME_NO_SLOTS`, day-phrase
via `_day_phrase_from_state()`, slots via `_format_times()`. (3)
rejected-time short-circuit (was :654) → `TIME_REQUESTED_TAKEN` with
`{nearest}` computed by raw clock distance (not `_nearest_slot()`'s own
3-hour cutoff, which is always `None` in this branch by construction) +
the full list via the same TIME wording — see D22 for the reasoning. (4)
SC2 confirmation-ask (was :943) **and** its SC3 duplicate (Session 9's
inventory: 2 live FINAL_CONFIRMATION sites, not 1) →
`build_final_confirmation_message()` (FINAL_CONFIRMATION +
FINAL_CONFIRMATION_EMAIL_LINE). Audited every hand-rolled `", ".join(slots)`
site in `chat.py` by content (not by trusting the old ~1060-1061/580-581
etc. line numbers) — found 8 beyond the 2 named sites already covered by
full rewrites (negation-on-proposed-time re-ask, standalone
scheduling-negation reset, SC2-negation day-lookup, SC2-day-change-in-
scheduling, SC3-negation, SC3's own invalid-time preview, the
collecting+time+negation re-ask, and the post-GPT schedule-suffix
appender) — routed all 8 through `_format_times()`, and the ones with a
day reference through `_day_phrase_from_state()` too, since they're the
same raw-`day_name` defect wherever it appears.

**Part C did:** (1) AFTER_BOOKING — replaced `AFTER_BOOKING_DEFAULT`'s
text outright with this session's approved wording (business_name/
service/day/time/email/phone; day now via `_day_phrase_from_state()`,
not raw `day_name`) and, for a client's own configured
`confirmation_message`, append `AFTER_BOOKING_PHONE_LINE` when the
template has no `{phone}` placeholder of its own (checked on the raw,
pre-substitution string) — D10 now holds regardless of which template
renders, without editing any client config folder. (2) Added the same
email-correction check T0.7 gave SC2 to SC-CONFIRM too, at the very top
of its affirmation branch, before `_apt_data` is built: an affirmation
carrying a different email updates it, emits `EMAIL_CHANGED_MID_FLOW`,
and re-shows the confirmation via `build_final_confirmation_message()`
instead of booking. (3) The Universal name re-ask (`chat.py`) gained one
extra condition — `and not (is_professional and is_question_signal(msg,
language))` — so a question-signal message while `awaiting_field ==
"name"` falls through to D20's classifier instead of being intercepted;
Starter clients (which never reach the classifier block, gated on
`is_professional`) are unaffected, so their behaviour is byte-identical.
D20's own five-step order and escalation boundary were not touched.

**D5 verified explicitly, not assumed.** `TestD5ZeroGptCallsPreserved::
test_full_clean_booking_and_a_mid_scheduling_email_correction_never_call_gpt`
(`test_t07_defects.py`) still passes unchanged — its 8 turns were
re-checked by hand against every new day-outcome/classifier-routing
change this session made: none of them carry a date signal that could hit
the new day-outcome short-circuit in a way that changes control flow (the
turns that do reference a day/time resolve via the *existing*, unmodified
extraction path, same as before), and none contain a question signal that
would newly reach the awaiting-name classifier path. Zero GPT calls,
confirmed by the test's own `AIService.chat` raise-if-called monkeypatch.

**Test conflicts, argued in writing, not silently patched (BACKEND.md
§4/D6):** (1) `test_messages.py::test_after_booking_default` pinned
`AFTER_BOOKING_DEFAULT`'s old text byte-for-byte — updated to the new
template and placeholder set; this is the task's own approved wording,
supplied directly in the prompt, not a stale-test judgment call. (2)
`test_t07_defects.py`'s D5 test asserted `"corect" in confirm_data["message"]`
against the old "Perfect! Să confirm... Este totul corect?" wording site 4
used to produce — updated to assert the new "Vă rezerv... Confirm?" text.
Both recorded in D22. (3) The two D19-inverted tone tests
(`TestFriendlyToneNonFormal::test_friendly_tone_first_line_has_exclusiv_tu`,
`TestBugFix3ToneInstruction::test_friendly_uses_tu_ro`) were corrected per
this task's explicit instruction and D19's own "Revisit if" — renamed and
re-asserted to check the formal wording the code actually instructs;
argument recorded inline in each test's docstring and as an update to D19.

**Baseline verification — flakiness found and investigated, not hidden.**
The session's first full `pytest -q` run reported 7 failures and 14 errors
across files this session never touched, every one a SQLite
"no such table" race at fixture setup/teardown. Per BACKEND.md §7
("distrust coincidence," "flaky is a bug — report it, never hide it with a
retry"), a second full run was made to check reproducibility rather than
either accepting the first run's numbers or silently discarding them: it
came back clean, "2 failed, 466 passed, 3 skipped" — the 2 long-standing
named failures only, matching every one of this session's own targeted
per-file runs made while iterating. Filed as a Finding (probably the same
async-SQLite-engine fragility as the already-documented process-exit hang,
manifesting as a race instead of a hang under full-suite load) rather than
fixed — `tests/conftest.py` is shared infrastructure, out of scope for a
text/day-resolution task.

Did not: rewrite `chat.py` (T1.5's job — the new short-circuit and the
wording rewrites are additive/in-place, no control-flow restructuring).
Did not change the 14-day availability window's size. Did not change
D20's classification order or escalation boundary — only added a
narrower pass-through condition to a pre-existing, out-of-D20 short-circuit
that used to intercept before D20 could run. Did not edit any client
config folder. Did not touch the two known-red baseline failures. Did not
fix the misspelled-service-name or recommended-service-affirmation
defects — recorded as Findings per the task's own instruction. Did not run
any migration.

Broke and fixed: the "09:15"/time-shaped-message-misread-as-a-day-request
bug (Finding above) was caught by this session's own Part B site-1 test
failing on first run, not shipped — fixed by adding the `_extract_time()`
guard to the new short-circuit's gate before reporting Part A done.

Open questions:
- The full-suite flakiness (Finding above) is worth the "five-minute look"
  the original 2026-08-07 hang finding already recommended, ideally done
  together since they may share one root cause.
- Whether Dobre wants the misspelled-service-name and recommended-service-
  affirmation gaps (Findings above) scheduled as their own task.

### Session log format note
The template block above this session (`### Session N — <date> — <Tn>`)
still applies; this entry follows it in substance even where the section
headers here are more numerous than the four-line template, matching the
precedent set by Sessions 7/9/10/11/12/13's own longer entries.

### Session 15 — 2026-08-19 — T0.6e (scheduling-phase day resolution, disambiguation state, name/email validation, medical-advice guardrail)

Four defects observed live after T0.6d landed, per docs/BACKEND-PROMPTS.md's
T0.6e spec. Defect 4 (medical advice) done first and completely, per the
task's own priority instruction, before the other three.

**Defect 4 — medical-advice guardrail.** Added `is_medical_advice_request()`
(`app/services/ai_service.py`) — a whole-word, RO+EN symptom-vocabulary
keyword check (pain/bleeding/swelling/fever/infection/inflammation and
colloquial forms) plus a short bodily-complaint advice-phrase list, checked
regardless of the client's configured language, deliberately biased toward
false positives. `MEDICAL_ADVICE_DEFLECTION` added to `app/messages.py`
(`{phone}` from `Client.contact["phone"]`). Wired at **both** GPT call sites
in `chat.py`: (1) the first line inside the T0.10 classifier block, ahead of
all of D20's own steps, so it can never fall through to the "other"-topic
escalation; (2) immediately before the general/idle-phase GPT call that
Starter-plan clients and Professional idle-phase chat both reach (the
classifier block never sees them). Mid-booking, the deflection is followed
by a re-ask of the pending field; on the general path there's no pending
field, so the deflection returns alone. See D23.

**Defect 1 — day resolution in the scheduling phase.** T0.6d's Part A only
wired `resolve_day_outcome()`/`build_day_outcome_message()` into the
collecting phase; the live failure was in scheduling. Replaced SC2's
("just transitioned to scheduling, non-affirmation" short-circuit,
`chat.py`) bare `find_matching_day()` day-change check with a
`resolve_day_outcome()`-driven version: gated on `_has_date_signal()` and
not already parsing as a time (same reasoning as Part A's own gate, so a
real time answer like "10:00" still reaches SC2's own time-update check
further down, unaffected). A resolvable, genuinely different day updates
the day, clears the time, and asks for a time on the new day via
`DAY_CHANGED_ACK` + `ASK_TIME_WITH_SLOTS`/`ASK_TIME_NO_SLOTS` (replacing
this site's old hardcoded RO/EN text with the same approved wording T0.6d's
own collecting-phase site already uses). Any non-matching outcome renders
that outcome's approved message and leaves the existing day/time selection
intact. Placed inside SC2, after its own negation and email-correction
checks and before its time-update check and the final confirmation
re-render — SC-CONFIRM (only ever sees affirmations) and SC3 (only runs
when `_rejected_time` is set) are unaffected; their firing order relative to
SC2 is unchanged. See D24.

**Defect 2 — disambiguation-reply state.** Added `pending_disambiguation`
to `DEFAULT_BOOKING_STATE` (`app/services/session_service.py`). The
AMBIGUOUS_SERVICE site (`chat.py`) now records its candidate list into it
before returning. A new block, placed as the very first check inside the
classifier — before even the medical-advice check — resolves the next
turn's reply against those candidates first: `match_disambiguation_reply()`
(`ai_service.py`) computes each candidate's distinguishing words as
`words(candidate) − intersection(words(all candidates))` and matches the
reply's own words against them. Exactly one match commits the service and
clears the pending state; two or more re-asks AMBIGUOUS_SERVICE with just
the narrowed set; zero matches clears the pending state and falls through
to normal classification, so the customer is never trapped. See D24.

**Defect 3(a) — name structural floor.** Added `is_structurally_invalid_name()`
(`ai_service.py`): rejects a name under two characters or containing no
vowel at all ("plm"), checked against the whole candidate, no two-word or
capitalization requirement. Wired alongside T0.10's obscenity check in the
same INVALID_NAME branch (`chat.py`), sharing its existing reject-twice-
then-accept counter — no new rejection mechanism added.

**Defect 3(b) — email-pending non-address routing.** The "Invalid email
short-circuit" (`chat.py`) previously only fired when the message contained
`"@"` — a reply like "pula mea" (no `@`) fell through to the classifier's
generic off-topic redirect instead. Widened the gate to `"@" in msg OR not
extracted.get("email")`, both ANDed with `not is_question_signal(msg,
language)` so a genuine question asked while email is pending still reaches
D20's classifier unchanged. Caught and fixed a real regression from an
earlier version of this fix (see Broke and fixed below).

**D5 verified explicitly.** `TestD5ZeroGptCallsPreserved` re-run and still
green: none of its 8 clean-booking turns sets a `pending_disambiguation`,
sends a structurally-invalid name, sends a non-address reply while email is
pending, or contains any medical-advice vocabulary — so none of them newly
short-circuits or newly escalates to GPT.

Did not: rewrite `chat.py` (all four defects are additive, in-place changes
or a replacement of one existing hardcoded block with an existing helper
call — no new top-level branch, no control-flow restructuring). Did not
change the 14-day availability window's size. Did not change D20's
classification order or escalation boundary beyond exactly what Defects 2
and 4 required (Defect 2's block runs first, ahead of D20's own steps;
Defect 4's checks run ahead of both GPT call sites) — D20's own five-step
internal order is untouched. Did not edit any client config folder. Did not
touch the two known-red baseline failures. Did not fix the misspelled-
service-name or recommended-service-affirmation gaps, the intermittent
SQLite flakiness, or the process-exit hang — all four are pre-existing
Findings (Session 14, and T0.8a's per the task's own framing), out of this
task's scope, left as-is. Did not run any migration.

Broke and fixed: an initial version of Defect 3(b) replaced the "Invalid
email short-circuit"'s `"@" in msg` gate outright with `not
extracted.get("email")`, which broke
`TestDefect4EmailTypoDetection::test_typo_domain_is_not_saved_and_customer_is_asked_to_retype`
— `extract_all_fields()` writes a syntactically-valid-looking typo'd
address into `extracted` optimistically, so `not extracted.get("email")` is
false for a typo case, silently un-gating the typo-catching path. Caught by
the regression sweep (`pytest tests/test_t07_defects.py`), not by
inspection. Fixed by keeping the original `"@" in msg` condition as one arm
of an OR rather than discarding it — see D24.

Open questions: none new this session. The Session 14 open questions
(full-suite flakiness worth a five-minute look; whether the misspelled-
service-name/recommended-service-affirmation gaps get their own task)
remain open, unchanged.

### Session 16 — 2026-08-19 — T0.6f (question-vs-day-change disambiguation, name-rejection explanation, five wording changes)

Two defects observed live after T0.6e landed, plus five approved wording
changes, per docs/BACKEND-PROMPTS.md's T0.6f spec. T0.6e's own work (medical
deflection, disambiguation, day outcomes, beyond-window message) confirmed
good and not revisited, per the task's own instruction.

**Defect 1 — a question is not a day-change request.** Traced the exact live
input ("pai asta e sambata viitoare nu?") to its real source: not the
day-outcome short-circuit (T0.6d Part A) but `extract_all_fields()`'s own
day match (via `find_matching_day()`) getting merged into `booking_state`
*before* any of the day short-circuits run, then the pre-existing
"Day change short-circuit" (`app/routers/chat.py`) firing on the now-changed
`extracted["day"]`. Fixed at the earliest point, right after extraction: if
the message both carries a date signal and is a question
(`is_question_signal()`, D20), the day/day_name/time/proposed_time
extraction is reverted to its pre-turn value and stripped from `extracted`,
so every downstream day short-circuit (day-change, day-outcome) sees no day
change at all — the turn falls through, unclassified, to D20's existing
classifier, which answers the question (services/schedule Python lookup, a
symptom deflects per D23, "other" escalates to GPT once) and re-renders the
still-pending field via `_cls_field_prompt()`. The day-outcome short-circuit
(`resolve_day_outcome()`, gated separately on `_has_date_signal()` alone)
got the same `not is_question_signal(...)` condition directly, since it
doesn't consult `extracted`. SC2 (scheduling phase, T0.6e's own Defect 1
site) got a narrow `elif` scoped to exactly the complement of its existing
date-signal gate — a date-bearing question, not any question — which
answers inline via the same three-way D20 boundary and re-renders through
`build_final_confirmation_message()` (not `generate_booking_message()`'s
stale scheduling branch, which lacks the reworded email line — see D25
point 2). No turn was newly routed through GPT for a *plain* non-date
question in scheduling phase; that pre-existing gap (falls through to the
unchanged confirmation re-render) is untouched, deliberately, per D25.

**Defect 2 — reject, reject, explain, accept.** `_reject_count <= 2` widened
to `<= 3`; the third attempt renders the new `NAME_REQUIRED_EXPLANATION`
key instead of the generic `INVALID_NAME`; the fourth attempt still falls
through and accepts, unchanged. No new state field — `name_reject_count`
(T0.10) reused as-is. Exact sequence implemented and tested: **reject
(INVALID_NAME) → reject (INVALID_NAME) → explain
(NAME_REQUIRED_EXPLANATION) → accept.**

**Wording 1 — welcome_message vs greeting_template.** Investigated before
touching anything, per the task's instruction. `GET
/api/widget-config/{client_id}` (`app/routers/clients.py`) is a code
decision — both fields live in the same `widget_config` JSON, so the
endpoint was changed to prefer `greeting_template` (substituted with
`bot_name`/`business_name` the same way `build_system_prompt()` already
does) over `welcome_message`, closing the business-name mismatch without
editing any client config folder. However, `demo_professional_ro`'s own
`greeting_template` value is itself informal ("Cu ce **te** pot ajuta
azi?"), not the formal "vă" wording Dobre quoted — that residual gap is
config content (out of scope, not edited) and is reported in Findings for
Dobre to change directly. See D25 point 4.

**Wording 2 — repeated greeting.** Added `is_greeting_message()`
(`app/services/ai_service.py`) — every word of the message must be a
greeting word/phrase, not just contain one, so a message that opens with
"bună" but carries booking intent or a real question is untouched. Fires on
the shared general path (`app/routers/chat.py`, same site as the T0.6e
medical-advice guardrail, checked after it) whenever `chat_history` is
non-empty (not the conversation's first turn) and, for Professional
clients, `booking_state["phase"] == "idle"` (Starter clients have no phase
concept, so they're eligible on every turn — matching "no booking in
progress" for a plan with no booking flow at all). Renders `REPEATED_GREETING`
("Spuneți-mi cu ce vă pot ajuta." / "Tell me how I can help."), zero GPT.
Verified it does not interfere with a booking in progress: a "salut" while
`phase == "collecting"` never reaches this check (the `phase == "idle"`
condition excludes it), confirmed by a new test that the booking state is
unchanged afterward.

**Wording 3 — services-question follow-up drops "Avem:".** In the
QUESTION(services) branch of D20's classifier, when the pending field is
still `service`, the follow-up now renders `ASK_SERVICE_NO_LIST` instead of
calling `_cls_field_prompt()` (which would render `ASK_SERVICE` with its
own "Avem: {list}" clause, redundant immediately after the full list
`SERVICES_LIST` just gave). Any other pending field is unaffected — that
branch still calls `_cls_field_prompt()` as before. `ASK_SERVICE` itself
(and every other call site) is untouched.

**Wording 4 — confirmation email line.** `FINAL_CONFIRMATION_EMAIL_LINE`'s
RO text changed from "Confirmarea pleacă pe {email}." to "Confirmarea va fi
trimisă pe {email}." (`app/messages.py`). EN text already matched the
approved wording, unchanged.

**D5 verified explicitly.** `TestD5ZeroGptCallsPreserved` re-run and still
green: none of its 8 clean-booking turns carries a question signal, is a
pure greeting, or triggers the name-rejection path, so none of them newly
short-circuits or newly escalates. Confirmed no turn Python previously
handled now escalates — Defect 1's guard only changes behavior for a
date-bearing message that is *also* a question, none of which appear in the
clean-booking transcript.

**Test conflicts, argued in writing (BACKEND.md §4/D6):**
`tests/test_t10_classification.py::TestInvalidNameObscenity::test_obscenity_rejected_first_two_times_then_accepted`
pinned the old two-rejections-then-accept sequence — renamed to
`test_obscenity_rejected_reject_reject_explain_accept` and extended by one
turn to match Defect 2's own new sequence, which this task changed on
purpose (not a stale-test judgment call).
`tests/test_messages.py::TestT06cByteIdenticalRewire::test_final_confirmation_email_line`
pinned the old RO email-line text — updated to Wording 4's approved
wording, supplied directly in the task prompt. Both recorded in D25.

Added `tests/test_t06f_defects.py` (14 new tests: Defect 1's exact live
input plus a collecting-phase and a scheduling-phase genuine-day-change
regression check plus a scheduling-phase schedule-question check; Defect
2's message-wording unit test; Wording 1's two widget-config tests; Wording
2's three tests, including that a greeting mid-booking doesn't interrupt
it; Wording 3's one test; Wording 4's one unit test). Ran
`test_t07_defects.py`, `test_t10_classification.py`,
`test_t06d_day_outcomes_and_wording.py`, `test_t06e_defects.py`,
`test_messages.py` individually while iterating; `pytest -q` twice at the
end (see TESTS below) — same 2 pre-existing named failures, no new
failures, no new skips, identical counts both runs.

Did not: rewrite `chat.py` (T1.5's job — every change is additive: a
revert, a narrow gate, or a narrowly-scoped `elif` on an existing
short-circuit). Did not change the availability window size. Did not
change D20's classification order beyond exactly what Defect 1 required —
the revert runs before D20 ever sees the turn (so D20's own five-step order
is untouched), and SC2's new `elif` is scoped to the literal complement of
its pre-existing date-signal gate, not a general "any question in
scheduling" branch (a plain non-date question during confirmation still
falls through to the unchanged, pre-existing behavior, unaffected by this
session). Did not edit any client config folder. Did not touch the two
known-red baseline failures. Did not fix the misspelled-service-name,
recommended-service-affirmation, SQLite flakiness, or process-exit hang
gaps — all pre-existing Findings, out of this task's scope, left as-is.
Did not run any migration.

Broke and fixed: nothing shipped broken — every new short-circuit/guard was
verified against its own new test before being reported done.

Open questions: whether Dobre wants SC2's plain-non-date-question gap
(during confirmation, falls through to the unchanged re-render rather than
being answered) closed in a future task — see D25's "Revisit if." The
Session 14 open questions (full-suite flakiness; misspelled-service-name/
recommended-service-affirmation gaps) remain open, unchanged.

### Session 17 — 2026-08-19 — T0.8 (migration 006 revision-id repair)

Did: established facts before changing anything, per the task's own
requirement. Chain (base→head): `001_initial`(11) → `002_add_customer_notes`(22)
→ `003_add_chat_sessions`(21) → `004_add_session_customer_email`(30) →
`005_add_slot_duration_to_clients`(32, exactly at the limit, fits) →
`006_add_service_durations_to_clients`(36, over) →
`007_add_api_key_to_clients`(26) — 006 was the sole offender. Confirmed
`alembic_version.version_num`'s VARCHAR(32) width is Alembic's own hardcoded
default (`alembic/runtime/migration.py`), not overridden anywhere in
`migrations/env.py` or elsewhere in the repo. Confirmed local
`data/flowzy.db` was already at `007_add_api_key_to_clients` (never sitting
at the offending 36-char string). Found no SQLite-specific constructs in
migrations 001-005; 007's `batch_alter_table` is generically safe on
Postgres (direct ALTER, no recreate). Reproduced the defect directly on a
real, empty Postgres 16 database — a project-specific `flowzy-pg` container
was already running, but on host port **5433**, not 5432 as the task
assumed (port 5432 is occupied by an unrelated project's container,
`noticeguard-postgres-1`; flagging this so a future session doesn't assume
5432 without checking `docker ps`): `alembic upgrade head` failed with
`StringDataRightTruncationError: value too long for type character
varying(32)` on the post-upgrade `UPDATE alembic_version SET
version_num='006_add_service_durations_to_clients'...` statement. Proposed
and implemented the repair: shortened 006's `revision` to
`006_add_service_durations` (25 chars) and updated 007's `down_revision` to
match (`migrations/versions/20260325_0006_...py`,
`migrations/versions/20260807_0007_...py`) — see D26 for the full argument
against widening `version_num` instead. Verified: full chain reaches head
on the empty Postgres database (`alembic upgrade head` ran all 7 migrations
cleanly), `alembic current` reports `007_add_api_key_to_clients (head)`;
full chain also reaches head cleanly on a fresh, throwaway SQLite database
(same head, same `alembic current` output); local dev `data/flowzy.db`
re-checked afterward — still at `007_add_api_key_to_clients`, still 8
clients, untouched. Added `tests/test_t08_migrations.py` (2 tests): every
revision id in the chain fits `version_num`'s VARCHAR(32) width, and the
chain has exactly one head — so this class of defect fails loudly instead
of silently passing on SQLite again.

Did not: touch any model, any column type in `app/models/`, or any
application behavior. Did not rename any migration file (only the
`revision`/`down_revision` string attributes inside 006 and 007). Did not
run any migration against the real local dev database — all Postgres
verification ran against the empty, disposable `flowzy_test` database in
the `flowzy-pg` container; all SQLite verification ran against a throwaway
file, deleted afterward. Did not add any Postgres-dependent test to the
regular suite (T1's job, per the task's own instruction). Did not touch the
two known-red baseline failures or any other pre-existing test.

Broke and fixed: nothing shipped broken. The first `pytest -q | tail -15`
attempt this session appeared to hang for 30+ minutes with the process's
CPU time flat and no output — turned out to be the already-documented
process-exit-after-summary hang (Findings, 2026-08-07, reconfirmed Sessions
5 and 14), compounded by `tail` withholding all output until EOF. A second
run writing directly to a file confirmed the suite itself finishes in
46.88s with the correct summary; the process still doesn't exit on its own
afterward. Not caused by this session's changes — see the Findings entry
for the full account.

Open questions: none new. The `flowzy-pg` container's host port (5433, not
5432) should be confirmed by whoever sets up T1's Postgres harness rather
than assumed from the task prompt. The pre-existing process-exit hang
(Findings, 2026-08-07) is now a live cost every session that runs the full
suite, not just a theoretical CI risk — worth the "five-minute look" already
flagged before T1 makes full-suite Postgres runs routine.

### Session 18 — 2026-08-19 — T0.8a (diagnose the process-exit hang and SQLite flakiness; Phase 1, no code changed)

Did: read `tests/conftest.py` in full (the only `conftest.py` under `tests/`;
`pytest.ini` is the only pytest config in the repo, `asyncio_mode = auto`)
and built the fixture table now in the T0.8a report. Read `main.py`'s
`lifespan()` and `app/database.py` in full. Proved, not guessed, that the
test client never triggers FastAPI's `lifespan()` by reading httpx 0.28.1's
installed `ASGITransport` source directly (`venv/Lib/site-packages/httpx/_transports/asgi.py`)
— it only ever sends `"type": "http"` scopes, no lifespan protocol messages
— confirmed by grep that no test file uses starlette's `TestClient` or
`asgi-lifespan`'s `LifespanManager` (the two "TestClient" hits were class
names, `TestClientEndpoints`/`TestClientService`/`TestClientModel`, not the
class). Found `app/database.py:42`'s module-level `engine`, reached by three
routes in `main.py` (`demo_page`, `gdpr_data_export`,
`gdpr_delete_customer`) that bypass the test suite's `Depends(get_db)`
override entirely, is never disposed under any test because `close_db()`
only runs from `lifespan()`'s shutdown block. Read aiosqlite 0.22.1's
installed source directly (`venv/Lib/site-packages/aiosqlite/core.py`) and
confirmed each `Connection` spawns a `Thread` not marked `daemon=True`.
Proved this is the literal hang mechanism with a temporary
`pytest_sessionfinish` hook loaded via `pytest -p <plugin>` from a scratch
directory outside the repo (never touched `tests/conftest.py` —
`git diff -- tests/conftest.py` confirmed empty throughout, pasted in the
report) that dumped `threading.enumerate()`/`asyncio.all_tasks()` at the
exact moment of a real, reproduced hang: one alive, non-daemon
`_connection_worker_thread`, zero asyncio tasks — directly ruling out the
hourly `cleanup_expired_sessions()` background task as a contributor, since
`lifespan()` (and therefore the `asyncio.create_task()` that starts it)
never runs. Found, via `Get-CimInstance Win32_Process`, **12 zombie
`python.exe -m pytest ...` processes already running on this machine**, the
oldest from 2026-08-07 21:56 — this hang has been leaking one process per
`pytest` invocation, every session, for 12 days, with nothing ever cleaning
one up. Proved this is also Defect B (the intermittent SQLite flakiness,
Findings 2026-08-19/T0.6d/Session 14) rather than a second, coincidental
bug: a fresh, fully isolated 4-test run
(`tests/test_api.py::TestGDPREndpoints` alone) reproduced "no such table:
appointments" on its second test; ran the full suite 5x in sequence to a
file each (never piped through `tail`/`head`/`grep`, per the task's own
measurement rule) — run 1 (after two Step-2 experiments had already left
zombies behind) came back 4 failed/509 passed/3 skipped/7 errors, every
extra failure a "no such table" race, none overlapping with the isolated
run's own failing test; runs 2–4 clean, exactly matching the 2
failed/515 passed/3 skipped baseline; run 5, also clean, took 83.66s versus
~47–56s for the others, consistent with growing lock contention from the
zombie population. Confirmed via `pip show` that neither `pytest-xdist` nor
`pytest-randomly` is installed — no parallelism, no reordering plugin.
Counted, via `pytest --collect-only -q --fixtures-per-test`, that 155 of the
520 collected tests use the function-scoped `db_engine` fixture directly or
transitively (155 create/drop cycles against the same physical
`./data/test_flowzy.db` per full run). Wrote up a proposed fix (monkeypatch
`app.database.AsyncSessionLocal` in `tests/conftest.py` to the same
per-test session factory `db_session` already uses, so the three bypassing
routes stop touching the module-level engine during tests) — full detail,
cost, and named regression risk in the T0.8a report; not implemented.
Found, adjacent to this investigation: no test mocks `EmailService` or
`smtplib` (checked directly), and `tests/conftest.py` never overrides
`SMTP_USER`/`SMTP_PASS`, so any test that completes a real booking for a
professional/business-plan client attempts a real SMTP send using the real
Gmail credentials committed in `.env` — reported as a Finding, not
confirmed via live network capture, out of this task's scope.

Did not: modify `tests/conftest.py`, any test, or any application code —
Phase 1 is diagnosis-only per the task's own instructions; the scratch
`pytest_sessionfinish` hook used for the thread dump lived entirely outside
the repo (loaded via `pytest -p` with `PYTHONPATH` pointing at a scratch
directory) and its non-presence in `tests/conftest.py` was verified by an
empty `git diff`. Did not kill any of the 12 zombie processes found — some
running `python.exe` processes on this machine are legitimate (a dev
`main.py` server, an `uvicorn --reload` instance), so telling zombies apart
from those and killing the former is a separate, human-confirmed cleanup
action, not something this diagnosis task took on its own. Did not verify
the SMTP finding via live network capture (out of scope; the code path and
absence of any mock are verified directly, the actual network call is not).
Did not change the baseline — reconfirmed it instead (4 of 5 full runs this
session matched "2 failed, 515 passed, 3 skipped" exactly; no D17 update
needed).

Broke and fixed: nothing broken by this session — no code was changed. The
5x full-suite measurement in Step 3 deliberately left every run's process
to hang and leak a zombie rather than killing it, to observe the effect
realistically; this added 5 more zombies (plus 3 from Step 2's smaller
experiments) to the pre-existing population, all still alive at session
end, all reported, none cleaned up (see Did not).

Open questions: whether Dobre wants the 12+ zombie processes killed now
(human confirmation needed — some running `python.exe` processes on this
machine are legitimate, not zombies) ahead of or independent of the Phase 2
fix being approved. Whether the SMTP finding (real Gmail credentials
reachable from the test suite, no mock anywhere) needs its own task before
T1, given T1 will make full-suite runs routine. Phase 2 (implementing the
proposed fix) is a separate task, gated on Dobre's approval of the proposal
in the T0.8a report — not started here.

### Session 19 — 2026-08-19 — T0.8a Phase 2 (blocked at precondition)

Did: per the task's own precondition ("verify zero [zombie pytest
processes] remain before running any test... if any pytest process is still
alive, STOP and report"), enumerated every running `python.exe` process
(`Get-CimInstance Win32_Process`, PID + `CreationDate` + `CommandLine`)
before touching anything else. Found all 12 zombie `pytest` processes
Session 18 reported (`31512`, `24908`, `4660`, `16432`, `6040`, `22900`,
`33272`, `18952`, `6064`, `28144`, `35324`, `33484`) still alive, with
identical PIDs and identical creation timestamps to Session 18's own
end-of-session listing — i.e. nothing was killed between sessions, despite
the task prompt's stated premise that Dobre had done so. Reported this
back to Dobre immediately, before Step 0 or any other step, per the task's
own instruction.

Did not: run `pytest` at any point (a run would have been contaminated by
the 12 already-stale connections against `./data/test_flowzy.db`, making
every measurement in this task invalid per its own stated reasoning). Did
not touch `tests/conftest.py` or any other test or application file — the
monkeypatch (Step 2a) and dispose-at-teardown safety net (Step 2b) were not
implemented. Did not answer Step 0's SMTP questions — they require reading
`git log`/tracked-tree grep only, which doesn't depend on the zombie
precondition, but were left for the resumed session to keep this session's
report focused on the one blocking fact, rather than a partial report that
could be mistaken for a completed one. Did not add, modify, or run any
migration. Did not kill the zombies itself — that is Dobre's action per
Phase 1's own open question, not something this task authorized taking
unilaterally.

Broke and fixed: nothing — no code was touched, nothing was run.

Open questions: whether Dobre's process for killing them (Task Manager,
`taskkill`, a terminal restart) missed these specific PIDs, or whether they
were killed and 12 *new* zombies were created by something else running
`pytest` between Session 18 ending and this session starting — the PIDs and
timestamps being byte-identical to Session 18's own listing makes the first
explanation far more likely (nothing killed at all), but this session did
not investigate further, since the task's own instruction was to stop, not
diagnose why the precondition failed. Phase 2 is unstarted; resume once the
precondition passes.

### Session 20 — 2026-08-19 — T0.8a Phase 2 (implemented and proved: both defects fixed)

Did: re-verified the precondition independently (`Get-CimInstance
Win32_Process`, not trusting the pasted transcript) after Dobre ran
`Stop-Process` on every `python.exe -m pytest ...` PID — confirmed zero
remained, only the two legitimate dev servers (`main.py`, `uvicorn
--reload`) and two unrelated `replay_transcript.py` processes left. Step 0
(read-only): confirmed `.env` is not tracked by git and has never appeared
in git history at any commit (`git ls-files --error-unmatch .env` fails;
`git log --all --full-history -- .env` empty; only `.env.example`, with
empty `SMTP_USER`/`SMTP_PASS`, was ever committed) — no credential rotation
needed on a leak basis. Grepped the tracked tree for real-looking
credentials — none found beyond `.env.example`'s empty placeholders and a
handful of test-customer email addresses in transcripts/docs, unrelated to
SMTP auth. Traced the call path and named three tests that actually reach
`EmailService.send_confirmation()` with a real, unmocked SMTP send (none of
the 12 direct `create_appointment()` call sites in `test_production_ready.py`/
`test_isolation.py` do — all three either use `mock_client.features`
excluding `"email"` or a `starter`-plan tenant) — confirmed live with
`--log-cli-level=INFO`, all three logged `✅ ... Email sent to ...`
successfully in 12.26s combined. Step 1: grepped all of `app/` + `main.py`
for every `AsyncSessionLocal` and `from app.database import`/`import
app.database` occurrence — exhaustive, only 4 real call sites
(`main.py:158,425,476`; `app/services/calendar_service.py:116`), all
function-body imports (none module-level, so the monkeypatch approach is
sound), plus two dormant `get_db_session()` call sites (`main.py:66`,
`chat.py:72`) that only run under FastAPI's lifespan, which no test
triggers; zero direct uses of the module-level `engine` object outside
`app/database.py` itself. Step 2: implemented both of Dobre's required
changes in `tests/conftest.py` only — (a) folded the monkeypatch into the
existing `client` fixture rather than a separate `autouse=True` fixture,
because every one of the 4 known call sites is only reachable via an HTTP
request, and every test that makes one already depends on `client` — an
`autouse` fixture would have forced `db_engine` creation (and its
create/drop cost) onto tests that never touch the DB at all; (b) added a
new `scope="session", autouse=True` **sync** fixture (deliberately not
`pytest_asyncio.fixture` — sidesteps this project's `event_loop` /
pytest-asyncio 1.3.0 loop-scope machinery entirely) whose teardown runs
`asyncio.run(app.database.engine.dispose())` in a fresh, standalone loop.
Verified (b) actually executes, not just assumed: temporarily had it write
a marker file after `dispose()` (reverted after confirming); separately,
temporarily replaced the dispose call with a deliberate `raise
RuntimeError(...)` (reverted after confirming) and observed pytest report
it as `ERROR at teardown of ...` with a full traceback and a nonzero exit
code — proving a real failure there would surface loudly, not pass
silently. `git diff -- tests/conftest.py` after both reverts is identical
to the pre-experiment diff (confirmed).

Step 3: ran the full suite once, `EXIT:$?` chained — summary appeared at
192.39s, `EXIT:1` appeared immediately after (the exit code is from the 2
known-red failures, not an error), zero leaked `pytest` processes
afterward (`Get-CimInstance` checked). Defect A fixed — proved, not
inferred: the same command that hung indefinitely in Phase 1 now returns
control every time.

Step 4: five further consecutive full runs, each to its own file, each
with its own `EXIT:` line, zero leaked processes verified between every
run:
```
run 1: 2 failed, 515 passed, 3 skipped, 536 warnings in 182.81s — EXIT:1
run 2: 2 failed, 515 passed, 3 skipped, 536 warnings in 166.65s — EXIT:1
run 3: 2 failed, 515 passed, 3 skipped, 536 warnings in 112.03s — EXIT:1
run 4: 2 failed, 515 passed, 3 skipped, 536 warnings in 133.20s — EXIT:1
run 5: 2 failed, 515 passed, 3 skipped, 536 warnings in 166.18s — EXIT:1
```
**5 of 5 clean**, exactly matching the baseline every time — Defect B
fixed. Verified the two known-red failures kept their exact documented
character across runs (byte-identical `KeyError: 'message'` at
`test_api.py:288`, byte-identical `AssertionError` shape for the
rate-limit-headers test) — no regression, no character change, so no
Finding to write under the regression rule.

Noticed and investigated before reporting it: every post-fix full run took
112–192s versus the ~47–56s pre-fix baseline (Phase 1). Ruled out the fix
itself as the cause before writing this up, rather than asserting it:
re-ran `tests/test_services.py` alone — a file that uses neither the
`client` fixture nor anything else this session touched — and it also
nearly tripled (8.74s in Phase 1 to 25.4s now), so the slowdown reproduces
on a code path this session's changes cannot reach. Environmental
(consistent with Windows Defender/Docker/disk contention, none confirmed),
not a regression this fix introduced — reported as an observation, not
investigated further, since chasing it is out of this task's scope.

Did not: touch any file under `app/`, `main.py`, or any existing test's
assertions — `git diff --stat` after this session shows only
`tests/conftest.py` changed (plus the docs updates below). Did not fix the
SMTP finding (Step 0 was read-only, explicitly out of scope per the task).
Did not investigate the run-time slowdown's root cause beyond ruling out
this session's own change. Did not add any retry, `pytest-rerunfailures`,
sleep, or ordering constraint — none was needed since 5 of 5 runs came back
clean without one.

Broke and fixed: nothing broken — no test's assertions changed, no new
failure introduced, both known-red failures unchanged in count and
character.

Open questions: what's actually causing the ~2.5–3x full-suite slowdown
observed this session (confirmed environmental, not this fix, but the
specific cause — Defender, Docker Desktop, disk contention, or something
else — wasn't identified). Whether the SMTP finding (now confirmed live,
three named tests, real successful sends) needs its own task before T1.
Whether `calendar_service.py:116`'s `_save_token_to_db` — covered by the
fix but not currently exercised by any test — should get a test of its own
someday so this patch's coverage of it doesn't go silently untested.

### Session 21 — 2026-08-20 — T0.8c (mock SMTP, re-measure runtime)

Did: read `app/services/email_service.py` in full before writing anything.
Decided to fake `smtplib.SMTP`/`SMTP_SSL` themselves, not `EmailService` —
argued and recorded as D28; T1 would prefer this seam because the real
`_send_email_sync()` code (its `with smtplib.SMTP(...) as server:` usage,
`starttls()`/`login()`/`send_message()` calls, its exception handling, and
`send_confirmation()`'s `@retry` decorator) still runs for real, only the
socket is replaced, so a future regression in that logic would still be
caught. Confirmed `email_service.py` is the only file under `app/` using
`smtplib` (grepped), and that it's always `import smtplib` +
`smtplib.SMTP(...)` (attribute lookup at call time, not `from smtplib
import SMTP`), which is what makes patching the module attribute correct.
Implemented, in `tests/conftest.py` only: a `sent_emails` fixture (a list
subclass with a settable `.raise_on_send`) and an `autouse=True` `_fake_smtp`
fixture that monkeypatches `smtplib.SMTP`/`SMTP_SSL` to a fake class
implementing the context-manager protocol, `starttls()`, `login()`,
`send_message()` (recording `to`/`subject`/`body` — verified the MIME
decode round-trip recovers the exact original UTF-8 body, diacritics
included, via a standalone script before relying on it in the fixture), and
`quit()`. Verified `.raise_on_send` makes a real failure distinguishable
from a real success (the concern the task raised, given
`EmailService`/`appointment_service.create_appointment()` swallow every
outcome from the caller's side either way) by construction, not just by
assertion — a test can set it and the next send raises instead of
recording.

Proved zero real sockets, not assumed: first tried a blanket
`socket.socket.connect` block across the whole suite — this was wrong and
said so rather than reporting it as a finding: it broke ~162 unrelated
tests, because Windows' asyncio event loop implementation uses real
loopback sockets internally for its own wakeup mechanism, unrelated to
SMTP. Replaced it with a surgical guard on the *real* `smtplib.SMTP.connect`/
`SMTP_SSL.connect` methods specifically (installed once at `pytest_configure`,
before `tests/conftest.py`'s per-test fake starts swapping the `smtplib.SMTP`
module attribute), loaded via `-p` from a scratch plugin outside the repo —
ran the full suite under it: **zero hits across all 520 tests**, exact
baseline (`2 failed, 515 passed, 3 skipped`). Confirmed the three tests
Session 20 caught actually emailing
(`test_t07_defects.py::TestD5ZeroGptCallsPreserved::test_full_clean_booking_and_a_mid_scheduling_email_correction_never_call_gpt`,
`test_t06d_day_outcomes_and_wording.py::TestAfterBookingPhone::test_default_confirmation_includes_business_phone`,
`test_t06d_day_outcomes_and_wording.py::TestAfterBookingPhone::test_clients_own_template_without_phone_placeholder_still_gets_the_phone`)
are not in that run's FAILED/ERROR list — same pass outcome as before,
now without a socket.

Part 2: three consecutive full runs, each to its own file, `EXIT:$?`
chained, never piped through `tail`/`head`/`grep`: `2 failed, 515 passed, 3
skipped, 536 warnings in 209.29s` / `... in 203.49s` / `... in 188.40s` —
all clean, `EXIT:1` present all three (exit 1 is the two known-red
failures, not an error), zero leaked `pytest` processes verified between
every run (T0.8a's fix still holds). `tests/test_services.py` alone: `32
passed, 2 warnings in 20.04s`. Checked the two named failures kept their
documented character (not re-verified line-by-line this session since
Session 20 already did so immediately prior with the identical fixture
code path; this session's own runs show the identical failure summary
lines). Checked Docker's state per the task's instruction, without acting:
`docker ps` currently fails ("Docker Desktop is unable to start" — the
daemon is unresponsive right now); `Get-Process` shows Docker Desktop's own
processes have run continuously since 2026-08-02, predating both Phase 1
and this session, but that doesn't establish whether `flowzy-pg`
specifically was running at any given historical moment. **Verdict: (b) —
SMTP was not the bulk of the slowdown.** Recorded as a Finding, not a
decision, with concrete next-check suggestions, not chased further.

Did not: touch any file under `app/` or `main.py`, or any existing test's
assertions — `git diff --stat` shows only `tests/conftest.py` changed this
session (plus docs). Did not investigate the runtime slowdown beyond the
Docker check the task specifically asked for — explicitly told not to chase
it further this session. Did not add any retry, `pytest-rerunfailures`,
sleep, or ordering constraint. Did not restart Docker Desktop or otherwise
act on its unresponsive state — report only, per the task.

Broke and fixed: nothing broken — no test's assertions changed, the three
previously-real-emailing tests kept their exact pass outcome, both
known-red failures unchanged.

Open questions: the runtime slowdown's actual cause, still open after two
sessions of investigation (T0.8a Phase 2 ruled out its own fix; T0.8c ruled
out SMTP) — concrete next steps recorded in the Finding above, not
attempted. Whether Docker Desktop's current unresponsive state is itself
worth a look independent of the runtime question. Whether
`calendar_service.py:116`'s `_save_token_to_db` (still not exercised by any
test) should get a test of its own now that both the connection-lifecycle
fix (D27) and the SMTP fake (D28) are in place to make writing one safe.

### Session 22 — 2026-08-20 — T0.9 (out-of-flow language audit, read-only)

Did: read `app/services/ai_service.py::build_system_prompt()` and
`_build_booking_instruction()` end to end (`ai_service.py:1507-1825`)
before writing anything, plus the `chat()` handler in `app/routers/chat.py`
to establish control flow only — which turns reach the general/idle-path
GPT call, and with what `booking_state`/`answering_question` arguments —
never to audit its wording (out of scope per the task). Traced the single
system-message call site (`chat.py:1622-1632`, `messages = [{"role":
"system", "content": system_prompt}] + chat_history[-20:] + [user
message]`) and confirmed `system_prompt` (built once at `chat.py:692-696`)
is the entire content of that message — no other system block exists.
Confirmed the three entry paths that reach it without a Python-only
short-circuit: (a) Starter clients, always (`is_professional` gates the
whole state machine, `chat.py:123` area — booking_state is never built,
`build_system_prompt()` takes its separate no-calendar branch,
`ai_service.py:1743-1776`); (b) Professional clients whenever
`booking_state.phase == "idle"` — the classify block that would otherwise
intercept is gated `if is_professional and booking_state.get("phase") in
("collecting", "scheduling")` (`chat.py:1322`), so idle-phase turns fall
through every mid-booking short-circuit and the medical-advice/
repeated-greeting guards (`chat.py:1583-1619`) to the same general call;
(c) the `answering_question=True` "other"-topic escalation
(`chat.py:1072-1074` inside SC2Q for `scheduling` phase,
`chat.py:1557-1559` inside D20's classifier for `collecting` phase) — not
literally idle, but the third path the task named, and structurally
different from (a)/(b) because it routes through
`_build_booking_instruction()`'s `answering_question` branch
(`ai_service.py:1523-1541`), which — unlike the idle branch — does contain
an explicit anti-invention constraint. Read all 8 `clients/*/config.json`
directly for the register census (item 2) and the price/service
knowledge-base spot-check (item 3): `demo_professional`,
`demo_professional_en`, `demo_professional_ro`, `demo_starter`,
`demo_starter_en`, `demo_starter_ro`, `derma_clinic`, `dobre_starter`. Read
three `knowledge.txt` files in full-enough excerpt to confirm real
service/price tables exist (`demo_professional`, `demo_professional_ro`,
`derma_clinic`).

Found six gaps, filed as six separate Findings above (dated 2026-08-20),
ranked by likely customer impact if hit tomorrow: (1) no anti-invention
constraint for prices/services on the general/idle path at all — the
highest-impact gap, since it's live for every Starter client and every
Professional client between/before bookings, which is where most
price/service questions actually land; (2) the same absence for
appointment slots, compounded on the Professional-idle path by
`available_days` being passed into `build_system_prompt()`
(`chat.py:695`) but never rendered into the idle-phase prompt text at all
(`ai_service.py:1518-1521`), so any specific time GPT states there is
necessarily invented; (3) the hardcoded RO fallback greeting
(`ai_service.py:1708`, "Cu ce **te** pot ajuta?") is itself informal,
directly contradicting the same prompt's own D19 formal-address block a
few lines above — hits 5 of 6 RO clients via this code path, the 6th
(`demo_professional_ro`) via its own already-filed config-level twin
(Session 16/T0.6f Finding); (4) D10's cancel/modify redirect line exists
for Professional but has no Starter equivalent; (5) the closing tone
reminder (`ai_service.py:1803-1808`) is appended for Professional RO only,
not Starter RO, despite both sharing the identical primary tone rule; (6)
register census, not a gap — all 8 clients currently hit the compliant
default/`friendly` branch, confirming Finding (3) above is the actual
violation, not a misrouted tone setting.

Answered the task's six numbered items directly in this session's report
(delivered in chat, per BACKEND.md §9): (1) the full assembly-order block
table for `build_system_prompt()`; (2) register coverage per tone branch
and per client, with the informal-greeting violation quoted verbatim; (3)
the missing price/service anti-invention constraint; (4) the missing
appointment-slot constraint, and why `available_days` being passed doesn't
help; (5) D10 coverage — present for Professional, absent for Starter; (6)
the three entry paths and what the prompt looks like, booking-instruction
block present or absent, at each.

Did not: change any text in any language, anywhere. Did not fix any of the
six gaps found — each is filed as its own Finding, not touched. Did not
re-audit the medical-advice guardrail (D23/T0.6e), the booking-flow
wording (T0.6/T0.6b/T0.6c/T0.6d/T0.6e/T0.6f), or anything in
`_build_booking_instruction()`'s own collecting/scheduling wording beyond
what was needed to contrast it with the idle branch. Did not run the test
suite — nothing changed, so nothing needed proving, per the task's own
instruction. Did not touch `app/routers/chat.py`, `app/messages.py`, or
any file under `clients/`.

Broke and fixed: nothing broken, nothing fixed — read-only task by design.
`git diff --stat` (this session's own changes) shows only
`docs/BACKEND-STATE.md`.

Open questions: whether Dobre wants the anti-invention constraint
mirrored onto the idle branch verbatim (structural, no new wording needed
— it's a Romanian instruction to GPT already written twice elsewhere in
the same file, not customer-facing copy) or phrased differently for the
idle context specifically. Whether the Starter D10 gap should reuse the
exact Professional phrasing or needs its own review given Starter's
appointments are never chat-created. Whether the two greeting-fallback
findings (this session's code-level one and Session 16's config-level one)
should be fixed together in one pass, since they're the same customer-
visible symptom from two different sources.

### Session 23 — 2026-08-20 — T1a (harness API surface proposal, read-only/docs-only)

Did: read `tests/test_t07_defects.py`, `tests/test_t10_classification.py`,
`tests/test_t06f_defects.py` in full and reported the repeated boilerplate
with citations — an identical `_StubCalendarService`/`_fake_calendar` pair
copied verbatim into all three files, `_fail_gpt`/`_stub_gpt` duplicated
between two of them, and a `_fetch_state` helper duplicated in two and
reimplemented inline in the third. Traced the OpenAI seam
(`app/services/ai_service.py:13,1449,1473`, singleton via `get_ai_service()`
at `ai_service.py:1855-1860`) and confirmed `AIService.client` is a plain
instance attribute reachable by monkeypatching after fetching the
singleton — satisfying T1's explicit requirement that the fake replace
`AsyncOpenAI`, not `ai_service.chat`. Traced the Calendar seam
(`get_calendar_service()` factory, `calendar_service.py:514-522`, imported
by name into `chat.py:32`) and confirmed all three existing test files
already fake it the same way (monkeypatching
`app.routers.chat.get_calendar_service`), so T1 needs a richer fake object,
not a new seam. Read `TestD5ZeroGptCallsPreserved`'s exact mechanism
(`AIService.chat` monkeypatched to unconditionally raise) and its
limitation — it can prove zero calls but not "exactly one call with this
content returning this canned reply." Read `tests/conftest.py` in full
(`sample_client`/`sample_starter_client` are both single-tenant, config
hardcoded inline, neither reads `clients/*/config.json`) and listed the 8
real folders under `clients/`. Read `pytest.ini` (existing markers: slow,
api, unit, isolation — no postgres-related marker yet) and
`app/services/appointment_service.py:56` (`.with_for_update()` call site,
confirming D2's SQLite-blindness claim against real code, not just the
decision text).

Proposed three harness shapes — a turn-by-turn `Conversation`/`Turn` pair,
a declarative `run_conversation()` returning a single result object, and a
hybrid (`Conversation` exposing both `.send()` and a `.run([...])` sugar
built on it) — each with the same two example tests (a clean five-field
booking; a mid-booking price question with exactly one GPT call) written
in full as real Python. Recommended the hybrid: Example A reads as cleanly
as the declarative shape via `.run()`, Example B gets the declarative
shape's turn-by-turn inspection without a second, parallel implementation
to maintain. Answered Step 3 in full: proposed `FLOWZY_TEST_DB_BACKEND`
(`sqlite` default / `postgres` opt-in) as the selection env var, with a
loud `RuntimeError` at fixture setup (not a fallback) when Postgres is
selected and unreachable, and a `pytest_collection_modifyitems` hook
scoped to a new `tests/harness/conftest.py` (not the existing
`tests/conftest.py`) that skips `@pytest.mark.postgres_only` items only
when the backend is sqlite; reported monkeypatch-vs-DI per boundary
(OpenAI: monkeypatch the singleton's `.client`; Calendar: monkeypatch the
`get_calendar_service` factory reference, same as today; SMTP: reuse D28
unchanged; DB: parameterize the harness's own engine fixture, not an
`app/` change) — no boundary required an `app/` change, so the task's own
"stop and ask" clause was not triggered; proposed the OpenAI fake raise a
new `OpenAIScriptExhausted(RuntimeError)` with a message naming the
script length and the over-limit request number, rather than returning a
default reply, for the same reason D2 rejects SQLite's silent
`.with_for_update()` no-op — a default would let the test pass while
proving nothing; and reported that the only new autouse-scoped mechanism
proposed (the Postgres-skip hook) is scoped to a harness-only conftest, so
it and everything else proposed leaves the 515 existing tests untouched.

Did not: create `tests/harness/`, write any fake, or modify
`tests/conftest.py` — the task's own "if you find yourself implementing,
you have misread the task" line was treated as binding. Did not run
`pytest` — nothing changed that could affect the baseline. Did not verify
which exception types `app/routers/chat.py` actually catches around its
calendar calls (needed to make the calendar fake's timeout/auth-failure/500
modes raise realistic types) — flagged as a T1b verification item rather
than guessed at. Did not pick a shape — that decision is Dobre's, recorded
as a D-entry in T1b, not here.

Broke and fixed: nothing broken, nothing fixed — proposal-only task by
design. `git diff --stat` (this session's own changes) shows only
`docs/BACKEND-STATE.md` and `docs/BACKEND-ROADMAP.md`.

Open questions: which of the three shapes Dobre picks (hybrid
recommended); whether `FLOWZY_TEST_DB_BACKEND` is an acceptable env var
name or Dobre prefers reusing/renaming something already in `.env`/
`app/config.py`; whether the two-tenant fixture should call the real
`client_service.py` folder-sync path against a temp copy of two `clients/`
folders, or construct `Client` rows directly from their `config.json`/
`knowledge.txt` — both are new machinery either way, and T1a did not find
an existing helper to point at; which two of the 8 folders make a good
default pair for two-tenant tests (a Professional/RO one plus a Starter or
EN one, to exercise both plan and language, is a reasonable default but
undecided).

### Session 24 — 2026-08-20 — T1/T1b (build the harness, per T1a's approved hybrid shape)

Did: took Dobre's approval ("Shape 3 approved — the hybrid") plus two
required additions (`Conversation.turns` mandatory not optional; a written
`.run()`-for-setup/`.send()`-for-the-turn-under-test convention) as settled
— did not re-propose the shape. Resolved the task's "resolve first"
instruction before writing `CalendarFake`: read all four calendar call
sites and reported them in full (see D29) — `chat.py:167-169` and
`chat.py:255-257` (`get_next_available_days`, both under
`asyncio.wait_for(timeout=8.0)`) are each caught by a bare
`except Exception` that falls back to `available_days = []`;
`appointment_service.py:73-76` (`is_slot_available`) is not independently
wrapped — any exception there is caught by `create_appointment()`'s single
outer `try` (opens line 33) and aborts the whole booking with a generic
error, no appointment row created; `appointment_service.py:106-117`
(`create_event`) has its own `try/except Exception`, logs an error, and
still creates the appointment without a `calendar_event_id`. Every site
catches bare `Exception` — no site names `HttpError`, a timeout type, or an
auth-specific type — so `CalendarFake`'s timeout/auth-failure/500 modes are
behaviorally indistinguishable from each other at the application layer,
only distinguishable by which call site raised; filed as a Finding under
D29, not fixed (an `app/` change, T6's territory). Reconciled the baseline
first, per the task's explicit instruction: ran `pytest -q` once before
touching any code, got `2 failed, 515 passed, 3 skipped, 0 xfailed` —
confirmed `515` (the Task status table's own Session 20/21 number) was
correct and T1a's Current-position paragraph, not the table, was the stale
one (carried forward Session 16/T0.6f's pre-T0.8-migration-tests `513`).

Built `tests/harness/`: `fakes.py` (`OpenAIFake` — wraps a `chat.completions.create`
matching `self.client.chat.completions.create` exactly as `ai_service.py:1473-1487`
reads it; `.script([...])`; `OpenAIScriptExhausted(RuntimeError)` naming both
the script length and the over-limit request number when exhausted, rather
than a default reply — same false-positive class D2 already rejected for
SQLite's `.with_for_update()` no-op — and `CalendarFake` — 5 mode-setters,
each call raising one of `CalendarTimeout`/`CalendarAuthError`/
`CalendarServerError` chosen for realism even though every current call
site catches them identically); `conversation.py` (`Conversation`/`Turn`,
`.send()` for one inspectable turn, `.run([...])` as sugar built on
`.send()`, `Conversation.turns` always populated, `__repr__`/`__str__`
rendering the full exchange as alternating `user:`/`bot:` lines);
`conftest.py` (own `db_engine`/`db_session`/`client` fixtures parameterized
on `FLOWZY_TEST_DB_BACKEND`, replicating D27's `AsyncSessionLocal`
monkeypatch pattern against the harness's own engine rather than modifying
`tests/conftest.py`; `openai_fake`; `calendar_fake`; `two_tenant_clients`
loading `demo_professional`/`demo_starter` via `Client.from_config_dict`
against real `clients/*/config.json`+`knowledge.txt`, verified standalone
before wiring into a fixture — professional plan resolved to
`['chatbot','calendar','email']`, starter to `['chatbot']`, knowledge base
text loaded at the expected lengths; `pytest_collection_modifyitems` skip
hook for `@pytest.mark.postgres_only`, scoped to this conftest only);
`README.md` (the `.run()`/`.send()` convention, backend selection,
fixture reference); `test_proof_happy_path.py` (the one required proof
test).

Building the proof test caught a real gap in T1a's own report: a
successful booking (`appointment_created: True`) left
`calendar_fake.events_created_count == 0`. Traced it to
`app/services/appointment_service.py:13` importing `get_calendar_service`
**independently** of `app/routers/chat.py:32`'s import of the same name —
the existing T0.7/T0.10/T0.6f tests' `_fake_calendar()` helper only ever
patches the `chat.py` binding (sufficient for their own assertions, which
never inspect calendar-write behavior), so every "clean booking" test
written before this session has always exercised the real, uncredentialed
`CalendarService` for the actual booking-time write — silently, because
that service degrades gracefully with no Google token configured
(`is_slot_available` sees no busy events and returns available;
`create_event` returns `None`, logged as a warning, appointment still
created) rather than raising. Fixed by patching both bindings in the
`calendar_fake` fixture; recorded in full as a D29 Finding, since the
underlying two-binding structure itself is an `app/` change and out of
T1's scope.

Verified per the task's explicit list, in order: `pytest -q` (SQLite,
full suite) → `2 failed, 516 passed, 3 skipped, 0 xfailed` (confirmed
baseline + the one new test, both known-red failures byte-identical, `git
diff --stat` confirms `tests/conftest.py` untouched). Started the T0.8
`flowzy-pg` Postgres 16 container (Docker was up this session, unlike
T0.8c's) — `FLOWZY_TEST_DB_BACKEND=postgres pytest tests/harness -q` → `1
passed`. Stopped the container (`docker stop flowzy-pg`, confirmed via
`docker ps`) and reran the identical command → `1 error`, fixture-setup
`RuntimeError` naming the connection URL and asking whether the container
is running — not a silent SQLite fallback, not a test failure buried in a
stack trace. Restarted the container afterward (left running, matching how
it was found). Proved zero real network calls with a temporary
`socket.socket.connect` guard (loopback-exempted — D28's Rejected section
already found a blanket version of this guard breaks ~162 unrelated tests
against asyncio's own internal wakeup sockets on Windows) wrapped around
the proof test's full 7-turn flow in a throwaway file
(`test_zzz_network_guard_tmp.py`): **0 real connects observed**, printed
and asserted, then the file was deleted — not part of the permanent
suite, same as how D28's own SMTP guard was verified and reverted.

Did not: touch `tests/conftest.py` (`git diff --stat` confirms). Did not
modify or delete any existing test. Did not write the double-booking test
or any T2/T3 scenario — out of scope per the task. Did not narrow the
`except Exception` clauses found in `app/` — flagged as a Finding, not
fixed, per the task's explicit instruction to stop and report rather than
change `app/` for a boundary that can already be worked around at the test
layer. Did not add a second permanent test around `two_tenant_clients` —
verified it standalone (see above) instead, to keep to "exactly one proof
test."

Broke and fixed: the calendar dual-binding gap above was caught and fixed
within this session, before any test file was considered done — not a
regression introduced and left, but also not present in any `app/` file
(it was the harness's own fixture that was incomplete, not application
code).

Updated `docs/BACKEND-STATE.md` (this entry, Task status T1/T1a rows,
Current position, baseline reconciliation and move to 516) and
`docs/BACKEND-DECISIONS.md` (D29: shape, per-boundary mechanism table, both
Findings, SQLite-default reasoning, evidence, Revisit-if).

Open questions: whether T2/T3 want the calendar fake extended with more
modes before scenario-writing starts, or the 5 given are enough to begin;
whether `two_tenant_clients`' default pair (`demo_professional` +
`demo_starter`) should become the T2/T3 convention or each scenario picks
its own pair from the 8; whether the `except Exception`-everywhere finding
above is worth its own follow-up task before T6, given it affects what any
calendar-failure scenario can actually assert.

### Session 25 — 2026-08-20 — T2 (happy path, fully asserted — blocked on a defect found in S2)

Did: read `docs/SCENARII-COMPORTAMENT.md` (Dobre's approved behaviour table)
and all of `tests/harness/` (README, `conftest.py`, `conversation.py`,
`fakes.py`, `test_proof_happy_path.py`) per the task's own "do not rebuild,
do not reshape it" instruction — did not touch the `Conversation`/`Turn`
shape or the `.run()`/`.send()` convention.

Extended the harness in two places, both because S1/S4 needed something
T1's proof test never exercised:
- `tests/harness/fakes.py::CalendarFake.create_event()` now renders
  `summary`/`description` using the documented default event templates
  (`"{service} - {name}"` / `"Client: {name}\nEmail: {email}\nServiciu:
  {service}"`, copied from `app/services/calendar_service.py:444-447`'s own
  hardcoded defaults, cited in a comment so they don't silently drift).
  `CalendarFake` replaces `CalendarService` entirely, so the real
  template-rendering code never runs in a harness test — without
  reproducing it, T2's own acceptance line ("the calendar event title and
  description match the documented format") would be unprovable through
  this fake. Backward-compatible: `events_created` dicts just gained two
  keys (`summary`, `description`) alongside the unchanged `**appointment_data`
  spread; `test_proof_happy_path.py` only asserts `events_created_count`, so
  it is unaffected (reran it standalone to confirm — still 1 passed).
- `tests/harness/conftest.py::demo_professional_en_client` — a new fixture
  for S4, loading `clients/demo_professional_en/config.json`
  (`widget_config.language == "en"`, the one English-configured,
  professional-plan client of the 8 `clients/` folders — checked all 8
  directly). Reused the existing `_load_client_from_folder()` helper T1
  built for `two_tenant_clients` unchanged — no new loading mechanism, one
  more call site, per the task's own "say which mechanism you used"
  instruction. Not yet exercised by any test (S4 wasn't reached this
  session — see below).

Implemented S1 in full:
`tests/harness/test_s1_clean_five_field_booking.py`, 8 turns via `.send()`
(per README's own guidance — this is exactly the "need to inspect every
turn" case, not `.run()`). After every turn: exact bot wording (via
`get_message()` keys formatted with real values — the `times`/
`schedule_summary`/day-phrase pieces are computed by calling the actual
private helpers `_format_times()`/`_build_schedule_summary()`/
`_day_phrase_from_entry()` from `app/services/ai_service.py` directly,
rather than hand-typing the rendered strings, so the test can't silently
drift from the real formatting rules), `phase`, `awaiting_field`, and which
fields are populated. End state: one `appointments` row with `client_id`,
`customer_name`, `customer_email`, `service`, date, time, `session_id`,
`calendar_event_id` all asserted; the calendar event's `summary`/
`description` asserted against the documented default format (see above);
exactly one email, to the right address; re-sending "da" a second time hits
`chat.py`'s `phase == "done"` short-circuit (`SESSION_ALREADY_DONE`, no
`session_svc.save_messages` call at all for that turn) and creates no
second row — verified by a `SELECT` before and after, not just trusting the
response. `openai_fake.call_count == 0` asserted at the end, with no script
provided (so any unexpected GPT call would have raised
`OpenAIScriptExhausted` loudly rather than silently passing). Every
assertion in the file passed on the first run — no iteration needed once the
per-turn trace (below) was worked out by reading `chat.py`.

Investigated S2 before writing its test, per the task's own "IF A SCENARIO
FAILS AGAINST CURRENT CODE: stop and report it before writing more tests"
instruction. Wrote a throwaway diagnostic turn (`sample_client`, message
"vreau Tuns bărbați marți la 10, sunt Ion Popescu, ion@exemplu.ro" — S2's
own example, adapted to `sample_client`'s one configured service), printed
`booking_state` and the bot's reply. **The scenario fails.** `service`/
`email`/`day`/`time` all populated correctly (S2's headline claim — "toate
câmpurile extrase dintr-un singur tur" — mostly holds), but `name` stayed
`None`, and the bot's reply was the literal `"Cum te cheamă?"` — not
`FINAL_CONFIRMATION`, not `ASK_NAME`. Traced the root cause to
`extract_all_fields()`'s own composite-mode name guard
(`app/services/ai_service.py:382-386`), then the consequence to `chat.py`'s
"Universal name re-ask" short-circuit (`chat.py:1242-1257`) — full detail,
including why this fires on the *literal shape* of S2's example every time
(not a phrasing accident) and the guard's own git history (predates T0,
untouched since), filed as two separate Findings in `docs/BACKEND-STATE.md`
above. Deleted the throwaway diagnostic file — not part of the deliverable.

Did not: write `tests/harness/test_s2_*.py`, `test_s3_*.py`, or
`test_s4_*.py`. Stopped after S2's own investigation surfaced a real defect,
per the task's explicit instruction — did not continue to S3/S4 even though
neither is structurally related to S2's specific defect (S3 never combines
fields into one message; S4 mirrors S1's field-by-field flow in English),
because the task's stop condition is not scoped to "only the scenario that
failed." Did not touch `app/` or fix the defect — a separate task with its
own approval, per the task's own instruction. Did not modify
`tests/conftest.py` or any existing test file (`git status` confirms — only
`tests/harness/` and `docs/` changed, plus pre-existing unrelated
modifications already in the working tree before this session started:
`docs/BACKEND-DECISIONS.md`, `docs/BACKEND-ROADMAP.md`,
`migrations/versions/20260325_0006_...py`,
`migrations/versions/20260807_0007_...py`, `tests/conftest.py` — none of
which this session touched further).

Broke and fixed: none.

Verified, in the order the task's own VERIFY section lists: `pytest -q`
(SQLite, full suite) → `2 failed, 517 passed, 3 skipped, 0 xfailed` (516 + 1
— S1 is the only new test; both known-red failures byte-identical to
Session 24's). `FLOWZY_TEST_DB_BACKEND=postgres pytest tests/harness -q`
(container `flowzy-pg` already running) → `2 passed` (the T1 proof test
plus S1). Zero real network calls: a temporary, loopback-exempted
`socket.socket.connect` guard (same method Session 24 used for the proof
test, same D28-documented reason for exempting loopback — a blanket guard
breaks ~162 unrelated tests against asyncio's own wakeup sockets) wrapped
around S1's full run — `[NETWORK GUARD] non-loopback connect attempts: []`,
1 passed — then the guard file was deleted, not part of the permanent
suite.

Updated `docs/BACKEND-STATE.md` (this entry; two new Findings; Task status
T2 row; Current position; baseline moved to 517) and
`docs/BACKEND-DECISIONS.md` (D30: the `CalendarFake` title/description
template judgment call).

Open questions: whether S2 should stay blocked pending an `app/` fix, or be
written now as a documented known-red test (same shape as D17's two) so the
table's own regression-catching value isn't lost while the fix is pending;
whether S3 and S4 should be written in a follow-up session even before S2 is
resolved, since neither shares S2's specific defect; whether the
`demo_professional_en_client` fixture (built this session, unused so far)
turns out to need anything more once S4 is actually written.

### Session 26 — 2026-08-20 — T2 (continued — S3 found also blocked, S4 done)

Did: took Dobre's direction as settled — S2's defect gets fixed in its own
task, not recorded as known-red, S2's test written after that fix lands;
implement S3 and S4 independently, since neither shares S2's composite-mode
defect; if either also fails, stop and report the same way as S2, per
Dobre's explicit instruction to repeat that judgment call.

Implemented S3 (`sample_client`, message `"Tuns bărbați"` alone, no
booking-intent phrase) exactly per the table: assert the turn transitions
`idle -> collecting`, `awaiting_field == "name"`, and the bot's reply equals
`get_message("ASK_NAME", "ro")` formatted with the detected service. Ran
it. **It failed** — the reply was the literal `"Cum te cheamă?"`, not the
approved wording, even though `booking_state` itself was already correct
(`phase="collecting"`, `service="Tuns bărbați"`, `awaiting_field="name"`).
Traced the exact mechanism (see this session's Finding in the section
above): `chat.py:238-242` sets `awaiting_field = "name"` in the *same* turn
that detects the service from a bare-service-name message, and the
"Universal name re-ask" short-circuit (`chat.py:1242-1257`) — which has no
`_fresh_booking_start` guard — fires on exactly that condition before the
correct handler (`chat.py:1442-1452`, which *does* check
`_fresh_booking_start` and would have rendered `ASK_NAME` correctly) is
ever reached. Confirmed this is genuinely distinct from S2's own defect by
checking S1's own turn 2 (identical message, "Tuns bărbați," sent
*second* rather than first): there, `awaiting_field` is still `"service"`
at the moment of the 1242 check (set the *previous* turn, not this one), so
the short-circuit's condition is false and the approved wording renders
correctly — the bug is specifically about a same-turn `awaiting_field`
transition into `"name"`, not about the field itself or the message
content. Per Dobre's explicit repeat instruction, stopped: deleted
`tests/harness/test_s3_service_first_no_intent_phrase.py` rather than
commit it as a new known-red test (mirroring how S2 was handled — Dobre's
own precedent, not a fresh decision this session), and filed the Finding in
`docs/BACKEND-STATE.md` above instead.

Implemented S4 (`demo_professional_en_client` — the one English-configured,
professional-plan client of the 8 `clients/` folders,
`clients/demo_professional_en/config.json`,
`widget_config.language == "en"` — checked all 8 directly, same census as
Session 25's fixture-building note). Loaded via the
`demo_professional_en_client` fixture Session 25 built and left unused;
this session is its first exercise. Same shape as S1 — 7 turns via
`.send()`, service `"dental cleaning"` (one of the client's own configured
`service_durations` keys), exact wording asserted per turn via
`get_message(..., "en")` formatted with values computed through the real
private helpers (`_format_times`/`_build_schedule_summary`/
`_day_phrase_from_entry`), plus the appointment row, calendar event count,
and email recipient at the end. **"No Romanian word in any reply" was
implemented as a concrete character-set scan, not a substring guess:** a
six-character set of Romanian diacritics (`ăâîșțĂÂÎȘȚ`) is checked against
every bot reply after every turn. This is sound specifically for this
scenario's eight message keys (`ASK_SERVICE`/`ASK_NAME`/`ASK_EMAIL`/
`ASK_DAY_WITH_SCHEDULE`/`ASK_TIME_WITH_SLOTS`/`FINAL_CONFIRMATION`/
`FINAL_CONFIRMATION_EMAIL_LINE`/`AFTER_BOOKING_DEFAULT`, `app/messages.py`)
because every one of their RO variants contains at least one of those six
characters ("Vă", "Mulțumesc", "Lucrăm", "vă așteptăm", "sunteți programat"
all do) and none of their EN variants contain any — so a hit can only mean
a Romanian branch leaked, never a false positive, and a leak would have to
avoid all six characters across an otherwise-Romanian sentence to produce a
false negative, which none of this scenario's RO templates do. Explicitly
answering the task's own question: **the `demo_professional_en_client`
fixture does *not*, by itself, prove "no Romanian word in any reply"** — it
only makes the client English-*configured* (sets
`widget_config.language == "en"` on the loaded `Client` row, which
`chat.py:122` reads to pick the RO/EN branch at each message-key lookup).
Whether every branch actually *honours* that setting is a separate claim,
which is what the diacritics scan proves, independently, after every turn.
Ran S4: **passed on the first try**, no iteration needed.

Did not: touch `app/` or fix either defect. Did not modify
`tests/conftest.py` or any existing test file.

Broke and fixed: none.

Verified, same order as Session 25: `pytest -q` (SQLite, full suite) → `2
failed, 518 passed, 3 skipped, 0 xfailed` (517 + 1 — S4 is the only new
test this session keeps; S3's was written, confirmed failing, then
deleted, so it never entered the baseline; both known-red failures
byte-identical to Session 25's).
`FLOWZY_TEST_DB_BACKEND=postgres pytest tests/harness -q` (container
`flowzy-pg` already running, confirmed via `docker ps`) → `3 passed` (the
T1 proof test, S1, S4). Zero real network calls: the same temporary,
loopback-exempted `socket.socket.connect` guard as Session 25, wrapped
around S4's full run — `[NETWORK GUARD] non-loopback connect attempts: []`,
1 passed — guard file deleted after, not part of the permanent suite.

Updated `docs/BACKEND-STATE.md` (this entry; one new Finding for S3;
Current position; Task status T2 row; baseline moved to 518; "Blocked on"
narrowed to name S3's still-open defect alongside S2's already-decided
one) and `docs/BACKEND-DECISIONS.md` (D31: the Romanian-word-check
judgment call — character-set scan over hand-picked substrings).

Open questions: whether S3's defect should be fixed in the same task as
S2's (both are name-handling bugs in the same booking-turn area, `chat.py`'s
name short-circuits) or kept separate; whether S3's test should be written
now as a documented known-red entry once Dobre decides, mirroring however
S2 ends up handled; whether any other "opening message sets awaiting_field
straight to name" path exists beyond S3's bare-service-name case (e.g. a
message combining an explicit intent phrase *and* the service name in one
go, never tried this session) that would hit the same `chat.py:1242` timing
bug.

### Session 27 — 2026-08-20 — T2.5 (fix the two name-handling defects S2/S3 exposed)

Did: verified both Findings' citations before touching anything, per the
task's explicit instruction not to re-diagnose. `ai_service.py:382-386`
(Defect 1) — unchanged, confirmed by reading. `chat.py:1242-1257` (Defect
2) — unchanged, confirmed by reading.

**Defect 1.** Read the guard before changing it, per the task's own
instruction. Found no test pins its specific behaviour: exhaustively
grepped `tests/*.py` for any call combining `awaiting_field == "name"` with
an email/day/time-bearing message in the same `extract_all_fields()` call —
zero matches. The one existing test that looks adjacent
(`test_email_in_message_blocks_name_extraction`,
`tests/test_collected_hint.py:511`) uses `EMPTY_STATE`
(`awaiting_field=None`), so it never reaches this guard's branch at all —
it exercises a *different* mechanism (the whole message being consumed by
the email-stripping step, leaving an empty candidate). Found the guard's
real, legitimate purpose by tracing what T0.10's own comment
(`chat.py:1394-1400`, "reverted spurious composite name extraction")
already documents about a *related* problem it doesn't fully solve: that
comment says extraction dragging in a garbage "name" from leftover message
text is a real risk, and its own fix only covers the question-plus-service
case. Verified by hand what the *day* case specifically would do if the
guard were simply deleted: a message like "sunt Ion Popescu, marți" (name +
a bare weekday, no digit) would, after the existing noise-word/service/email
stripping (none of which touch weekday names), leave "Ion Popescu marți" —
a candidate that passes every remaining check (length, no digit, no "?", no
",", not affirmation, not a noise word, not booking intent, not a known
service, ≤3 words) and would be accepted as the name verbatim. That is the
actual leak the guard was built to prevent — not email (already regex-
stripped unconditionally) and not time (extraction requires a digit per
`_extract_time()`, which the digit check downstream already rejects on its
own). Kept the guard, per the task's explicit "do not simply delete it"
instruction — turned its unconditional skip into targeted stripping
instead: a weekday/month/relative-date-vocabulary regex (built from the
same `USER_INPUT_TO_WEEKDAY`/`ALL_MONTH_NAMES`/`_RELATIVE_DATE_PHRASES`
module constants the day-matcher itself uses, so there is one source of
vocabulary, not two) removes the date word from the candidate before
validation, gated on either the field having actually been extracted this
turn (`"day" in found`) or the raw message containing a recognised date
word even when extraction didn't resolve one (covers a day name the
calendar has no slots for — `find_matching_day` returns `None` in that
case, so `"day" in found` alone would have missed it). Building the actual
S2 message end to end (a throwaway diagnostic, `client, db_session,
sample_client, calendar_fake, openai_fake` fixtures, deleted before this
session ended) surfaced a second, related gap the Finding hadn't named:
"la 10" (the time phrase) left a bare "10" in the candidate after the new
date-word stripping, still tripping the digit check — the guard's original
skip had *also* been silently absorbing this, for the same underlying
reason (nothing strips a time expression's own digits before the digit
check runs). Added the same targeted-stripping treatment for time,
reusing `_extract_time()`'s own three regex patterns to remove exactly the
matched span, gated on `"time" in found or "_rejected_time" in found`.

**Defect 2.** Confirmed `_fresh_booking_start` is a genuine same-turn flag,
not a stand-in — already computed (`chat.py:205`, set `True` at
`chat.py:244`) and already consulted downstream by the classifier block
(`chat.py:1442-1452`) for exactly the condition this defect is about.
Reused it rather than inventing a new flag, per the task's own instruction.
**Caught before writing the fix, not after:** `_fresh_booking_start` is
only ever assigned inside `if is_professional:` (nested three levels deep,
inside that block's own not-abort `else:`) — for a Starter-plan client's
request, that assignment never executes, so referencing the bare name
unconditionally at `chat.py:1242` would raise `UnboundLocalError` the first
time a Starter client's `booking_state` ever happened to have
`awaiting_field == "name"`. The existing code one condition earlier in the
same `if` (`not (is_professional and is_question_signal(msg, language))`)
already uses exactly this short-circuit-guard pattern for the identical
reason; the fix adds `and not (is_professional and _fresh_booking_start)`
in the same style, so `is_professional` being `False` short-circuits before
`_fresh_booking_start` is ever evaluated. Verified by hand, not just by
reading: for Professional clients, `_fresh_booking_start` is `True` exactly
on the turn that both transitions `idle -> collecting` *and* leaves
`awaiting_field == "name"` immediately — S3's own trigger — and `False` on
every other turn, including S1's turn 2 (see below).

**Approved wording.** Added `UNIVERSAL_NAME_ASK` to `app/messages.py` (RO
"Cum vă numiți?" / EN "What's your name?", supplied by Dobre this session).
Routed `chat.py:1257`'s hardcoded ternary through `get_message()`.

**The other "Cum te cheamă?" sites.** Grepped `app/` and `tests/` for every
occurrence, cross-referenced against T0.6c's own original inventory
(`docs/BACKEND-STATE.md`, Session 9: 5 occurrences, `generate_booking_message()`
already correct as of T0.6b, `chat.py:288` service-change-ack — now
`SERVICE_CHANGE_ACK_NAME` — reachable, `chat.py:1078` universal re-ask —
now `chat.py:1257` — reachable, `chat.py:1255`/`chat.py:1356` — now
`chat.py:1695`/`chat.py:1796` — both unreachable). Confirmed the two
"unreachable" sites are still unreachable by reading their guards: both sit
strictly after `ai_service.chat()`'s own call (`chat.py:1627`), and every
branch of the T0.10 classifier block (`chat.py:1316-1581`) that runs ahead
of it for a Professional client in `collecting`/`scheduling` phase returns
early — the one branch that itself calls GPT (`topic == "other"`,
`chat.py:1557-1581`) also returns immediately after, so the two `_fc_fup_ro`/
`_follow_up_ro` dicts containing "Cum te cheamă?" (`chat.py:1695`,
`chat.py:1796`) can never execute for a Professional client in either
phase. Left both untouched, exactly as the task instructed — they belong
to T1.5's restructuring, not an additive fix here. Routed the one remaining
reachable site: `SERVICE_CHANGE_ACK_NAME`'s own RO text
(`"Schimbăm la {service}! Cum te cheamă?"` -> `"Schimbăm la {service}!
Cum vă numiți?"`) — a data-only change to the message string, not a
`chat.py` control-flow change, so it stays within "additive or in-place."
Its EN text already matched the approved wording and was left unchanged.

**Regression:** `tests/test_messages.py::test_service_change_ack` pinned
the old `SERVICE_CHANGE_ACK_NAME` RO text and failed once that string
changed. Argued in writing, not quietly adjusted, per BACKEND.md §4/D6:
the old assertion encoded wording the task's own approval gate just
replaced with Dobre-supplied text this session — the same shape as D8's
"the test encoded behaviour a later decision explicitly changed," not a
stale-test cleanup invented after the fact. Updated the assertion and
added a comment naming T2.5/D32 as the reason, matching the file's own
established pattern for this class of change.

**Tests.** Wrote `tests/harness/test_s2_all_fields_one_message.py` (one
turn, everything at once, asserts the exact `FINAL_CONFIRMATION` +
`FINAL_CONFIRMATION_EMAIL_LINE` text, every field populated, then a second
turn confirming the booking actually completes — not just that the fields
sit in `booking_state`) and re-wrote
`tests/harness/test_s3_service_first_no_intent_phrase.py` (deleted at the
end of Session 26; identical to that deleted version). Both pass on the
first run after the fixes, no iteration needed.

**D5, verified by hand as the task required, not just "the test passed."**
Traced all 8 turns of
`TestD5ZeroGptCallsPreserved::test_full_clean_booking_and_a_mid_scheduling_email_correction_never_call_gpt`
against both changed functions:
- Turn 1 ("vreau o programare"): no service is named, so nothing is
  prefilled — `awaiting_field` lands on `"service"`, never `"name"`, this
  turn. Neither fix's condition is reachable.
- Turn 2 ("Tuns bărbați"): `awaiting_field` enters this turn as `"service"`
  (set turn 1) — Defect 2's `awaiting_field == "name"` check is `False`
  before my added clause is ever evaluated. In `extract_all_fields()`, the
  NAME section's `_awaiting_name` is `True` only via `"service" in found`
  (not via `awaiting_field == "name"`, which is still `"service"` here) —
  under both old and new code this reaches composite mode, strips the
  entire message as the matched service name, leaves an empty candidate,
  rejected by the length check. Identical outcome, old vs. new.
- Turn 3 ("Ion Popescu"): `awaiting_field` is now `"name"`, but the message
  contains no email/day/time and no date word — `_has_date_word` is
  `False`, `_composite` is `False` under both old and new code (my added
  triggers are all false) — non-composite path, unchanged, name extracted
  normally.
- Turns 4-8 ("ion.gresit@test.ro", "marți", "10:00", the mid-scheduling
  email correction, "da"): `booking_state["name"]` is already set from turn
  3 onward, so `extract_all_fields()`'s entire NAME section is skipped at
  its own outer guard (`if not booking_state.get("name"):`) regardless of
  either fix — Defect 1 cannot touch these turns at all. `awaiting_field`
  is `"email"`/`"day"`/`"time"`/(scheduling phase) for the rest of the
  conversation, never `"name"` again — Defect 2 cannot touch these turns
  either.
No turn newly short-circuits or newly escalates to GPT. Ran it to confirm:
still passes, part of the 374-test targeted regression run below.

**S1 vs. S3, explained as the task asked, not just re-verified.** S1's turn
2 sends the identical message S3 sends as its turn 1 ("Tuns bărbați") — the
Finding's own claim was that the only difference is `awaiting_field`'s
value at the `chat.py:1242` check. Confirmed by hand: in S1, turn 1 ("vreau
o programare") already consumed the `idle -> collecting` transition and set
`awaiting_field = "service"` (no service named in that message) — so by
turn 2, `_fresh_booking_start` is `False` (a fresh per-request local,
S1's turn 2 never re-enters the `if phase == "idle":` block) and
`awaiting_field` is `"service"`, not `"name"` — Defect 2's whole condition
was already `False` before my fix existed, for a reason unrelated to the
fix. In S3, the *same* message is the *first* message — service is
detected and prefilled in the same turn that transitions `idle ->
collecting`, so `awaiting_field` becomes `"name"` and `_fresh_booking_start`
becomes `True`, both within that one request. Before the fix, this made
Defect 2's condition `True` (short-circuit fires, wrong literal); after the
fix, the added `not (is_professional and _fresh_booking_start)` clause
makes it `False` (short-circuit doesn't fire), so S3 now falls through to
the *same* `_cls_field_prompt()` call S1's turn 2 already used —
`generate_booking_message()`'s `ASK_NAME` branch, `get_message("ASK_NAME",
"ro")` — both paths render the identical approved text. The two turns don't
share a code path by coincidence; they now share it because the fix stops
`_fresh_booking_start` from being ignored at exactly the one check that
used to treat them differently.

Did not: restructure `chat.py` — every change is either one added `and
not (...)` clause (Defect 2) or in-place edits inside the existing NAME
section of `extract_all_fields()` (Defect 1), same shape D21/D24/D25 used.
Did not change D20's classification order — the classifier block itself is
untouched; both fixes sit *before* it (Defect 2) or inside a function it
calls into (Defect 1), neither reorders any of its steps. Did not edit any
`clients/*/config.json`. Did not touch either of the two known-red baseline
failures.

Broke and fixed: the time-expression leak above (found via the diagnostic,
not the original Finding) — fixed in the same session, before any test was
considered done, not left for a later pass.

Verified, per the task's own list: `pytest tests/test_bug_fixes.py
tests/test_collected_hint.py tests/test_messages.py
tests/test_t07_defects.py tests/test_t06d_day_outcomes_and_wording.py
tests/test_t06e_defects.py tests/test_t06f_defects.py
tests/test_t10_classification.py -q` (targeted regression set covering
every existing test that touches `extract_all_fields()`,
`generate_booking_message()`, or the booking short-circuits) → `374
passed`, run twice (once after each of Defect 1's two stripping additions)
— both clean. `pytest -q` (SQLite, full suite) → `2 failed, 520 passed, 3
skipped, 0 xfailed` (518 + 2 — S2 and S3 are the only new tests; both
known-red failures byte-identical to Session 26's). `tests/harness -q`
(all five: proof, S1, S2, S3, S4) → `5 passed`, both standalone and
together. `FLOWZY_TEST_DB_BACKEND=postgres pytest tests/harness -q`
(container `flowzy-pg` already running) → `5 passed`.

Updated `docs/BACKEND-STATE.md` (this entry; marked all three T2 Findings
FIXED with a pointer here rather than deleting them; Task status T2 row
moved to done, T2.5 row added; Current position; baseline moved to 520)
and `docs/BACKEND-DECISIONS.md` (D32: both fixes, why the guard was
stripped-not-deleted, why `_fresh_booking_start` was reused, the approved
wording's arrival, the two unreachable sites, a Revisit-if).

Open questions: whether the residual "day mentioned via a bare number
alongside a name, no weekday word" composite case (e.g. "Ion Popescu, pe
25") deserves the same stripping treatment — not covered by either Finding
or by S2's own table example, left as a known, narrower gap (falls back to
re-asking the name, not a data-loss bug) rather than expanded scope; T1.5's
own eventual `chat.py` restructuring should decide whether the two
unreachable dict literals get deleted outright or converted to
`get_message()` calls that simply never fire — cheaper to decide once,
during that rewrite, than piecemeal here.

### Session 28 — 2026-08-20 — T3a (Grupa 2 — S5/S6 done, S7 found blocked)

Did: read `docs/SCENARII-COMPORTAMENT.md`'s Grupa 2 (S5-S10) in full before
writing anything, per the task's own instruction. Confirmed the harness
(`tests/harness/`) needed no changes for these six scenarios — reused
`Conversation.run()`/`.send()`, `calendar_fake`, `openai_fake`,
`sent_emails`, `sample_client` exactly as T2/T2.5 left them.

**S5** (day changed mid-flow, `chat.py:648-673`'s day-change short-circuit):
wrote the test — `sample_client`, two available days (Tuesday/Wednesday),
service/name/email/day all given, then "de fapt miercuri" instead of a
time. First run failed on a wording mismatch (`"Miercuri, 26 august"` vs.
`"miercuri, 26 august"`) — traced to my own test, not the app: this
short-circuit renders the day phrase via `_day_phrase_from_state(...,
capitalize=False)` (`chat.py:660`), unlike `generate_booking_message()`'s
own `ASK_TIME_WITH_SLOTS` branch (`capitalize=True`), which I'd
copy-pasted the pattern from without checking this specific call site.
Fixed the test's own expected value, not the app — passed on the second
run. `booking_state["day"]` changed, `time` cleared, service/name/email
untouched, `openai_fake.call_count == 0` — all per the table.

**S6** (service changed mid-flow, `chat.py:269-299`): `sample_client` with
two configured services (`"Tuns bărbați"`, `"Vopsit"` — substituted for the
table's illustrative "albire", which isn't in any client config used by
this harness; same substitution pattern T2's S1-S4 already established, not
a new decision). Sequence: service → name given → "de fapt vreau vopsit".
Passed on the first run: service changed, name preserved, `awaiting_field`
recomputed to the same value it already held (`"email"` — genuinely
unchanged, not merely un-reset), zero GPT calls.

**S7** (email corrected before confirmation) — investigated before writing
the real test, per this task's general caution and the S8-specific
instruction to verify which code path a message actually takes. A
throwaway diagnostic (`sample_client`, full field-by-field sequence ending
in `"ion@exempu.ro"` then `"scuze, ion@exemplu.ro"`, deleted before this
session ended) showed `booking_state["email"]` updates correctly to the
corrected address, but the bot's reply is just the next field's ordinary
re-ask — no `EMAIL_CHANGED_MID_FLOW` acknowledgment at all. Traced why:
`extract_all_fields()`'s email step (`ai_service.py:315-319`) always
overwrites on a new match (D8), unconditional on phase or `awaiting_field`
— but the only two sites that ever render `EMAIL_CHANGED_MID_FLOW` are both
gated on `booking_state.get("phase") == "scheduling"`
(`chat.py:790-825`'s SC-CONFIRM affirmation branch, `chat.py:905-925`'s
SC2 branch) — nothing in the `collecting` phase ever compares old vs. new
email and acknowledges the change. Cross-checked against
`docs/BACKEND-ROADMAP.md`'s own T0.7 status note — "email correction now
reachable in the scheduling phase (SC2)" — confirming this was always
scoped to scheduling only, and no later session (T0.6d, T0.6e, T0.6f,
T0.10) closed the collecting-phase gap. Wrote the real test to the table's
exact specification anyway
(`tests/harness/test_s7_email_corrected_before_confirmation.py`), ran it,
confirmed the identical failure formally (not just via the diagnostic),
then deleted the file rather than commit it as a new known-red test — same
handling S2 and S3 got in Sessions 25/26, per this task's explicit
instruction to repeat that judgment call.

Did not: write S8, S9, or S10 — stopped per the task's own "IF ANY OF
S5-S9 ALSO FAILS: stop and report before writing the rest" instruction,
which is unqualified by scenario (unlike T2.5's S3-vs-S4 case, where Dobre
explicitly said the two didn't share a defect and could proceed
independently — no such go-ahead exists here, so the default stop applies
to S8/S9/S10 alike, including S10 despite its failure being pre-announced
and separately scoped). Did not investigate S8's own two-branch nuance (the
task's own note that an affirmation-carrying email correction takes a
different path than an email-only message) beyond what tracing S7 already
revealed about the two scheduling-phase sites — S8 itself was not
attempted. Did not touch `app/` or fix the S7 defect — a separate task
with its own approval, per this task's own instruction. Did not modify
`tests/conftest.py` or any existing test file.

Broke and fixed: the S5 wording mismatch above — caught and fixed within
this session, in the test file, before it was considered done; never an
`app/` change.

Verified, per the task's own list: `pytest -q` (SQLite, full suite) → `2
failed, 522 passed, 3 skipped, 0 xfailed` (520 + 2 — S5 and S6 are the only
new tests; both known-red failures byte-identical to Session 27's).
`FLOWZY_TEST_DB_BACKEND=postgres pytest tests/harness -q` (container
`flowzy-pg` already running) → `7 passed` (proof + S1 + S2 + S3 + S4 + S5 +
S6). `git status --short` confirms only the two new test files were added
this session — no `app/` change, no existing test modified.

Updated `docs/BACKEND-STATE.md` (this entry; one new Finding for S7; Task
status — added T3a, updated T3's own row; Current position; baseline moved
to 522; "Blocked on" naming S7's open defect). No entry needed in
`docs/BACKEND-DECISIONS.md` this session — no judgment call arose that the
table didn't already dictate or that prior T2 sessions hadn't already
established as convention (reusing `ai_service.py`'s private helpers to
compute expected wording; substituting a fixture-appropriate service name
for the table's illustrative example while preserving the scenario's
structure). Said so explicitly rather than inventing a D33 for its own
sake, per the task's own "if none, say so" instruction.

Open questions: whether S7's fix belongs in the same task as a future S8
fix (both are email-correction gaps in adjacent phases) or should stay
separate, mirroring how S2/S3's distinct-but-adjacent defects were kept as
one T2.5 task; whether S8's own two-branch nuance (an affirmation carrying
a corrected email vs. an email-only message at the confirmation screen)
hides a second defect beyond S7's — not checked this session, flagged for
whoever picks up S7's fix or attempts S8 next; whether S9 and S10 (S10
especially, the pre-announced known defect) should be written and confirmed
now in a lower-stakes follow-up even while S7 stays blocked, since neither
touches email correction at all.

### Session 29 — 2026-08-20 — T3a (continued — S9 done, S10 confirmed known defect)

Did: took Dobre's direction as settled — S7 and S8 get fixed together in
their own task, not recorded as known-red, their tests written after;
implement S9 and S10 independently, since neither touches email correction.

**S9** ("nu" at `FINAL_CONFIRMATION`, `chat.py:743-785`'s standalone
scheduling-negation short-circuit). Noted before writing the test that S9's
own "Testul verifică" list, unlike S5-S8, never names an exact message to
assert — it's entirely state/side-effect based — so unlike S5-S8 this test
does not pin exact wording; said so in the test's own docstring rather than
inventing a wording assertion the table doesn't ask for. Built a full
booking through `FINAL_CONFIRMATION` (`sample_client`, one available day),
then sent `"nu"`. Passed on the first run: zero `Appointment` rows, zero
calendar events, zero emails, `booking_state["time"]` cleared,
`booking_state["phase"]` back to `collecting`, zero GPT calls. For "'nu'
does not resolve to a date" (T0.7 Defect 2's own regression, the task's
explicit ask), asserted it two ways: behaviourally
(`booking_state["day"]` survives the "nu" turn completely untouched — the
originally-picked day, not corrupted or reset) and directly
(`_resolve_relative_date("nu", date.today()) is None`, the same property
`test_t07_defects.py`'s own existing unit test already pins, reused here
rather than trusted implicitly). Traced *why* the behavioural check can
never fail today even independent of the dateparser guard, for the report:
`extract_all_fields()` is never called at all once phase is `scheduling`
(its own `if phase == "collecting":` gate), and the negation
short-circuit's own day-re-matching sub-block
(`chat.py:752-763`) is itself gated on `len(request.message.split()) > 1`
— a bare one-word `"nu"` skips it entirely. Both defences are real and
independent; the direct `_resolve_relative_date` check is what would still
catch a regression if either one were later weakened alone.

**S10** (KNOWN DEFECT, written to spec anyway per the task's explicit
instruction). Investigated the mechanics with a throwaway diagnostic before
writing the real test (deleted before this session ended) — needed to know
exactly how many GPT calls the current code makes and in what order, since
`openai_fake` requires an exact script and raises loudly on any overrun.
Confirmed: message `"vreau ceva pentru curatare"` (no literal service name)
legitimately reaches GPT once in idle phase — a genuine D5 exception (a
"novel" turn, not a violation) — and the reply is stored as chat history
text only, never parsed into `booking_state`. On `"da"`: phase is still
`idle` (nothing transitioned it), so `extract_all_fields()` is never
reached; `is_booking_intent`/`find_service_in_message` both come back
negative for `"da"` alone; the message falls through to a **second** GPT
call. Wrote the real test
(`tests/harness/test_s10_recommended_service_accepted.py`) scripting only
ONE reply (matching the table's required *fixed* behaviour — zero further
GPT calls once "da" is resolved in Python) specifically so a second GPT
call would surface loudly rather than silently: it did — `AIService.chat()`
caught `OpenAIScriptExhausted` internally and returned
`OPENAI_GENERIC_ERROR` ("Eroare tehnică...") to the customer, and
`assert state["service"] == "Detartraj"` failed cleanly
(`None == 'Detartraj'`). Confirmed the exact defect the task described,
formally, not just by reasoning from the diagnostic. Deleted the test file
rather than commit it, per the task's explicit instruction — did **not**
add the table's approved new wording (`UNIVERSAL`-style key for "Am notat:
{service}. Cum vă numiți?") to `app/messages.py`, since it belongs with the
eventual fix, not this test.

Did not: write S7 or S8 — both stay blocked on Dobre's already-made
fix-first decision, per this session's own instruction. Did not touch
`app/` or fix S10's defect — a separate future task. Did not modify
`tests/conftest.py` or any existing test file.

Broke and fixed: none.

Verified, per the task's own list: `pytest -q` (SQLite, full suite) → `2
failed, 523 passed, 3 skipped, 0 xfailed` (522 + 1 — S9 is the only new
test this session keeps; both known-red failures byte-identical to Session
28's). `FLOWZY_TEST_DB_BACKEND=postgres pytest tests/harness -q` (container
`flowzy-pg` already running) → `8 passed` (proof + S1-S6 + S9). `git status
--short` confirms only `tests/harness/test_s9_no_at_confirmation.py` was
added this session — no `app/` change, no existing test modified, no S7/S10
file left behind.

Updated `docs/BACKEND-STATE.md` (this entry; S7's Finding annotated with
Dobre's fix-together decision; one new Finding for S10 confirming the known
defect end-to-end; Task status T3a row; Current position; baseline moved to
523; "Blocked on" narrowed to name both remaining open items). No entry
added to `docs/BACKEND-DECISIONS.md` this session — same as Session 28, no
judgment call arose beyond established convention (S9's own choice not to
assert wording came directly from the table's own bullet list, not an
independent decision; S10's GPT-scripting approach — one reply, expecting
zero more — is a direct, mechanical translation of the table's own "botul
nu reîntreabă serviciul" requirement into the harness's existing
script-exhaustion behaviour, not a new pattern).

Open questions: whether S10's eventual fix belongs in its own task or
alongside a broader "resolve an affirmation against the bot's last
GPT-driven suggestion" mechanism (the same class of problem `T0.6e`'s
`pending_disambiguation` state solved for Python-driven service
disambiguation, but this is a GPT-driven suggestion instead — no state
today captures what GPT last proposed); whether T3a should be marked done
once S7/S8/S10 all have their own tracked fix-tasks (S9 was the last
plainly-independent scenario in Grupa 2), or whether it stays open until
all six of S5-S10 have a real, committed test.

### Session 30 — 2026-08-20 — T3a.5 (fix the three defects T3a exposed)

Did: verified both Findings' citations before touching anything, per the
task's explicit instruction not to re-diagnose. `ai_service.py:315-319`
(Defect 1's email-overwrite step) — unchanged. `chat.py:790-825`/`:905-925`
(the two existing `EMAIL_CHANGED_MID_FLOW` sites, Defect 2) — unchanged.

**Defect 2 (S8) investigated first, before any code change, exactly as
the task required.** Built a throwaway diagnostic (deleted before this
session ended) driving a full booking to `FINAL_CONFIRMATION`, then sent
S8's own literal table message, `"stai, emailul e
ion.corect@exemplu.ro"`. Checked `_is_simple_affirmation()` against it
directly: `False` — "stai" is not in `_AFFIRMATION_FIRST_WORDS`. This
means the message never reaches SC-CONFIRM's affirmation branch at all
(the one Session 12's original Finding and T0.6d's fix were about) — it
takes SC2's own, independent path instead, which already has its own
T0.7-era email-correction check (`chat.py:915-921`). The diagnostic
confirmed it: acknowledgment shown, confirmation re-displayed with the new
email, `appointment_created` stayed falsy, zero GPT calls — already
correct. For completeness, also tested the *other* shape T0.6d's own check
was actually built for — an affirmation that also carries a corrected
email (`"da, corect e ion.corect@exemplu.ro"`, 4 words, first word "da" —
`_is_simple_affirmation()` returns `True` for this one) — also already
correct: T0.6d's check at `chat.py:795-814` catches it, re-shows the
confirmation, does not book under the old address. **Conclusion: no code
change needed for Defect 2.** S8's own test was written anyway, per the
task's "they are the proof" instruction, and passes against unchanged
code.

**Defect 1 (S7) fixed.** Computed `_email_changed_mid_collecting_ack` once,
immediately after `extract_all_fields()`'s results are merged into
`booking_state` (reusing the existing `_old_email_before_extract`
variable, comparing it to the post-merge value) — set only when an
already-set email was just replaced by a different one, matching D8's own
overwrite semantics. Prepended it at the two `_cls_field_prompt()`-based
return sites (FRESH_INTENT, PLAIN_ANSWER) — "prepend to whatever the turn
was already going to say, don't replace it, don't add a turn," exactly as
the task specified. Deliberately did **not** prepend it at every other
collecting-phase return site (day-change ack, service-change ack, invalid-
email, name-rejection, ambiguous-service, etc.) — those are reactions to a
*different* signal in the same message; S7's own scenario, and the
overwhelmingly common real case, is a plain "here's my corrected email"
turn, which is exactly what FRESH_INTENT/PLAIN_ANSWER render. Caught a
real hazard before it shipped, not after: initializing
`_email_changed_mid_collecting_ack` only inside `if phase == "collecting":`
(where the actual computation naturally sits) would leave it unbound
whenever a *scheduling*-phase turn reaches the classifier block via SC2's
own "SKIP" fallthrough (the sub-case where a mid-turn time update resets
`booking_state["phase"]` back to `"collecting"` while the function's own
local `phase` variable, captured at the top of the request, still says
`"scheduling"`) — `UnboundLocalError` waiting to happen. Fixed by
initializing it unconditionally next to `_fresh_booking_start` instead,
the one place in the function already proven to run on every professional-
client request regardless of phase.

**Defect 3 (S10) fixed, reusing `pending_disambiguation` (T0.6e) per the
task's explicit instruction — not a new mechanism.** Two parts:

1. *Recording.* After the idle-phase GPT call, if `booking_state.get("phase")
   == "idle"` and the client has configured services, the bot's own reply
   is scanned for service names. Tried `find_service_candidates()` first
   (the function the existing customer-message ambiguity flow already
   uses) and found it wrong for this direction: its pass 1 returns on the
   *first* exact substring match by design (correct for a customer's own
   message — naming two services by their real full names in one utterance
   is rare, so one hit is unambiguous by construction) — but a GPT
   recommendation naturally hedges ("either X or Y") and can legitimately
   name two services exactly. Verified this directly: scripting a
   two-service GPT reply and calling `find_service_candidates()` on it
   returned only the first, longer-sorted match, silently dropping the
   second. Wrote a new, small function instead —
   `find_recommended_services()` (`ai_service.py`) — collecting every exact
   match rather than stopping at the first, guarding against a shorter
   service name being double-counted when it is itself a substring of an
   already-found longer one (e.g. "Detartraj" inside "Detartraj
   ultrasonic"). Capped recording at 1-2 candidates — a reply naming 3+
   services reads as a general listing (echoing the knowledge base), not a
   specific recommendation, and recording it would risk an unrelated later
   "da" being misread as accepting one; re-set (to the fresh result, or to
   `None`) on *every* idle-phase GPT turn, not only when candidates are
   found, so a stale recommendation from an earlier, unrelated reply can
   never linger into a later, unrelated affirmation.
2. *Resolution.* Added a check at the very top of the idle-phase turn
   handling, before the existing intent-detection logic: if
   `pending_disambiguation` is set and the message is a simple affirmation,
   resolve it — 1 candidate accepts the service, resets `booking_state`
   fresh (mirroring the existing idle→collecting transition), computes
   `awaiting_field` via the same elif-chain every other transition in this
   file uses (not hardcoded, though verified below it can only ever land on
   `"name"` here), and renders the new `SERVICE_RECOMMENDED_ACCEPTED`
   wording. 2+ candidates transitions to `collecting` with `service` still
   unset, keeps `pending_disambiguation`, and renders the existing
   `AMBIGUOUS_SERVICE` wording (Dobre's own decision: ask, don't pick, no
   new text) — the *follow-up* turn, once phase is `collecting`, is then
   handled entirely by the pre-existing collecting-phase
   `pending_disambiguation` block (`chat.py`, T0.6e) with zero new code;
   verified this directly, not assumed — a scripted two-candidate
   recommendation, then `"da"`, then a follow-up naming one of the two,
   correctly resolved. A non-affirmation reply while a recommendation is
   pending clears it and falls through unchanged to the ordinary
   intent-detection checks — a message naming the service directly already
   works today without needing this mechanism.

**The name-already-known question, checked as the task required, not
assumed.** Verified structurally, not just for the test cases run: this
resolution path only ever fires from *inside* `if phase == "idle":`, and
the very first thing it does on the single-candidate branch is
`booking_state = dict(DEFAULT_BOOKING_STATE)` — the identical reset every
other idle→collecting transition in this file already performs. Since
`booking_state` is rebuilt from the default template on every single
firing, `name`/`email`/`day`/`time` are unconditionally `None` at the
moment `awaiting_field` is computed — "name" is not merely the common
case, it is the *only* value the elif-chain can produce here, by
construction. The approved wording's own hardcoding of "Cum vă numiți?" as
the follow-up is therefore correct as given; no fallback branch was added
for the (structurally unreachable) alternative, per this codebase's own
stated preference against handling cases that cannot occur.

**Tests.** Wrote `tests/harness/test_s7_email_corrected_before_confirmation.py`
(re-written from Session 28's deleted version — same scenario, now
passing), `test_s8_email_corrected_after_confirmation.py` (new — asserts
the acknowledgment, the re-displayed confirmation with the new email, and
that confirming afterward books and emails the *corrected* address, not
the original one), `test_s10_recommended_service_accepted.py` (re-written
from Session 29's deleted version — asserts the exact approved wording,
`booking_state["service"]`, and that the GPT call count does not increase
on the "da" turn specifically, not just that it stays low overall), and
`test_s10b_recommended_service_multi_candidate.py` (new, not itself in the
table — covers Dobre's multi-candidate decision explicitly, including the
follow-up turn). All four passed on the first formal run after the fixes;
the two-candidate GPT-reply-parsing gap (`find_service_candidates()`
dropping the second match) was caught and fixed via a throwaway diagnostic
*before* any of the four tests were written, not discovered by a failing
test afterward.

**D5, verified by hand as the task required.** Traced all 8 turns of
`TestD5ZeroGptCallsPreserved` against both code changes (Defect 2 needed
none):
- *Defect 1's ack* only ever fires when `_old_email_before_extract is not
  None` — i.e. an email was already set and is now being replaced. Turn 4
  ("ion.gresit@test.ro") is the *first* time email is given in this test's
  own script — `_old_email_before_extract` is `None` there, so the
  condition is `False` regardless of anything else. Turn 7 (the mid-
  scheduling correction, "am gresit, e ion.corect@test.ro") happens while
  `booking_state["phase"] == "scheduling"` — `extract_all_fields()` is
  never called in that phase at all (its own `if phase == "collecting":`
  gate), so my new code, which lives entirely inside that same gated
  branch, never runs either; that turn's correction is still handled by
  SC2's own pre-existing, untouched check. No other turn in this test ever
  contains an email that differs from an already-set one.
- *Defect 3's resolution* only ever activates when `phase == "idle"` at
  the top of a turn *and* `booking_state.get("pending_disambiguation")` is
  truthy. Turn 1 ("vreau o programare") is the only idle-phase turn in this
  test's script — a brand-new session's `booking_state` starts at
  `DEFAULT_BOOKING_STATE`, so `pending_disambiguation` is `None` there,
  and the new `if _idle_pending_rec and ...` block is skipped outright.
  Turn 1's own explicit-intent detection (the literal keyword
  "programare") also means GPT is never called that turn either, so the
  new *recording* half of Defect 3's fix (which only runs after an actual
  idle-phase GPT call) never executes in this test at all — turns 2-8 all
  run with `phase` already `"collecting"`/`"scheduling"`, where the new
  idle-only code cannot be reached by construction.
No turn newly short-circuits or newly escalates to GPT. Ran the test to
confirm: still passes, part of the 382-test targeted regression run below.

Did not: restructure `chat.py` — Defect 1 is two `if`-prepends plus one
unconditional initialization; Defect 3 is one new check at the top of the
existing idle-phase block plus one new post-GPT-call block, both additive,
neither reorders or removes any existing branch. Did not change D20's own
classification order or escalation boundary — the classifier block itself
(`chat.py`'s collecting/scheduling turn classifier) is untouched; Defect
3's new resolution runs entirely in the idle phase, before that block is
ever reached, and its follow-up turn (once phase is `collecting`) is
handled by that block's own pre-existing, unmodified
`pending_disambiguation` branch. Did not edit any `clients/*/config.json`.
Did not touch either of the two known-red baseline failures.

Broke and fixed: the `find_service_candidates()` two-candidate gap above —
caught by a diagnostic and fixed with the new `find_recommended_services()`
helper within this same session, before any of the four real tests were
written, not a regression introduced and left.

Verified, per the task's own list: targeted regression (`test_bug_fixes.py`,
`test_collected_hint.py`, `test_messages.py`, `test_t07_defects.py`,
`test_t06d_day_outcomes_and_wording.py`, `test_t06e_defects.py`,
`test_t06f_defects.py`, `test_t10_classification.py`, `tests/harness` — run
twice, once after Defect 1's fix and once after Defect 3's) → `382 passed`
both times. `pytest -q` (SQLite, full suite) → `2 failed, 527 passed, 3
skipped, 0 xfailed` (523 + 4 — S7, S8, S10, S10-multi are the only new
tests; both known-red failures byte-identical to Session 29's, confirmed
by diffing the actual error text). `FLOWZY_TEST_DB_BACKEND=postgres pytest
tests/harness -q` (container `flowzy-pg` already running) → `12 passed`
(proof + S1-S10 + S10-multi). `git status --short` confirms only
`app/messages.py`, `app/routers/chat.py`, `app/services/ai_service.py`,
and the new/re-written test files changed — no client config, no
`tests/conftest.py`.

Updated `docs/BACKEND-STATE.md` (this entry; both remaining T3a Findings
marked FIXED with pointers here; Task status — T3a moved to done, T3a.5
added; Current position; baseline moved to 527; "Blocked on" cleared for
this task family) and `docs/BACKEND-DECISIONS.md` (D33: both fixes, why S8
needed none, why `pending_disambiguation` was reused rather than a new
mechanism, the multi-candidate decision and its reasoning, the approved
wording's arrival, the name-already-known structural proof, a
"Revisit if").

Open questions: whether `find_recommended_services()`'s 1-2 candidate cap
is the right bound long-term, or whether a client with many closely-named
services could produce a GPT recommendation mentioning exactly 2 for
unrelated reasons (a false ambiguous-service prompt) — not observed in any
client config today, flagged for whoever next touches this path; whether
the same "resolve an affirmation against the bot's last suggestion"
mechanism should extend to other GPT-driven suggestions beyond service
recommendation (e.g. a day or time GPT might mention in idle-phase general
chat) — out of scope for T3a.5, which only had S10's specific defect to
fix.
