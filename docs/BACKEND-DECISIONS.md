# BACKEND-DECISIONS.md

Every decision that was made rather than followed. The point is that six months
from now, nobody re-litigates a settled question or reverses one by accident.

Format: what was decided, why, what was rejected, and — where it applies — what
would make us change our mind.

---

## D1 — Appointment reads are gated by a per-client API key, not the global admin key

**Decided.** A new `api_key` column on `Client`, sent as `X-Client-Key`. The
existing global admin key remains as an override.

**Why.** `client_id` is public by design — it sits in the embed snippet on every
client's own website. It authenticates nothing. Using the global admin key alone
would mean any read requires a credential that must never leave my machine,
which forecloses ever giving a business owner access to their own data. A
per-client key does both jobs.

**Rejected.** Making `client_id` a secret UUID. It is already public in
production embeds; changing it breaks every existing widget and only moves the
problem.

**Revisit if.** A real dashboard with user accounts arrives. Then this becomes
session auth and the key becomes a machine-to-machine credential.

---

## D2 — The test harness must run against Postgres, not only SQLite

**Decided.** DB backend selectable; row-locking tests marked Postgres-only.

**Why.** SQLite silently ignores `.with_for_update()`. The double-booking guard
therefore does not exist locally. A green SQLite suite would assert a property
production has and dev does not — the worst kind of passing test.

**Cost accepted.** Slower local runs, a container dependency. Worth it.

---

## D3 — No legal text is written before T7

**Decided.** Privacy policy, DPA and the marketing site's data claims are
written after retention is implemented, not before.

**Why.** Today the honest retention answer is "indefinitely". Publishing a
concrete number before the deletion job exists creates a written promise that is
broken from the first day, which is worse than saying nothing.

**Consequence.** The site's existing claims — "restricted access to data", "data
does not leave the EU" — are currently false and must not go live in their
present form.

---

## D4 — Phone number: CLOSED — see D10

**Not decided** (at the time this entry was written). `Appointment.customer_phone`
exists as a column, is never collected in the flow, and is hardcoded to `None`
in the booking payload.

Two options:
- **Collect it.** Adds a sixth field to the flow, lengthens every booking,
  increases abandonment, adds a PII category to every policy and DPA.
- **Drop the column.** Simplest, but businesses may genuinely want to phone a
  customer who no-shows.

**Blocks.** T3 (whether scenarios include a phone step) and BACKEND-FACTS.md.
Decide before T3 starts.

**Closed by D10.** The column is dropped, not collected — see D10 for the
decision and reasoning.

---

## D5 — Preserve the Python-short-circuit design

**Decided.** GPT is called only for genuinely novel or off-topic turns. Tests
assert GPT call count, and a clean booking must produce zero.

**Why.** It is cheaper, faster and far more deterministic than routing every turn
through a model. It is also the reason the booking flow can be tested at all. A
change that makes GPT handle a turn a Python short-circuit used to handle is a
regression even if the conversation still works.

---

## D6 — Existing tests are never weakened to make a suite pass

**Decided.** No deleting, skipping, `xfail`-ing or assertion-loosening. If an
existing assertion is wrong, it gets argued in writing first and the argument is
recorded here.

**Why.** 314 tests are the only evidence the system works. Evidence that bends
under pressure is not evidence.

---

## D7 — No client-creation endpoint added to surface a newly generated api_key

**Decided.** T0's constraint ("print the key only in the client-creation
endpoint response, once") assumes an HTTP endpoint that doesn't exist —
clients are only ever created via folder sync (`sync_from_folders`,
triggered by startup or `POST /api/sync-clients`). `app/routers/clients.py`
is outside T0's declared scope.

**Why.** Adding an endpoint is a scope violation ("no new endpoints" per
BACKEND.md §2) for a problem T0 wasn't asked to solve. `sync_from_folders`
already never logs or returns the key; that satisfies the "never log"
constraint even without a reveal path.

**Rejected.** Extending `POST /api/sync-clients`'s response with newly
generated keys — would have touched `app/routers/clients.py`, outside scope.

**Consequence.** Today there is no admin-facing way to read a client's
`api_key` after creation except a direct DB query. Businesses cannot yet use
their own key for anything (matches "no UI for keys" being explicitly out of
scope for T0).

**Revisit if.** A task adds an admin-facing way to manage/view client keys —
flagged as an idea in BACKEND-STATE.md.

---

## D10 — Phone number is dropped, not collected

**Decided.** Remove `customer_phone` from the `Appointment` model and from
any booking payload. Instead, the final confirmation message must include
the business's phone number with a line telling the customer to call if
they want to reschedule or change anything.

**Why.** The flow already never collected it; adding a sixth field
lengthens every booking and adds a PII category to every policy and DPA for
no operational gain. The bot deliberately does not modify existing
bookings — with a single calendar and no end-customer authentication,
letting a bot change appointments would let anyone move someone else's
slot. Phone to reception is the correct escalation path, and it must be
stated in the bot's own words or customers will assume the bot can do it.

**Rejected.** Collecting the phone number — same reasoning as above: an
extra field the bot can't act on anyway, for no operational gain.

**Unblocks.** T3.

**Note.** This requires a migration to drop the column — do NOT write it
yet. Tracked in BACKEND-ROADMAP.md's parked list, alongside T9.

---

## D11 — SMTP credentials come from the client, we do not create mailboxes

**Decided.** At onboarding, each client supplies either an app-specific
password for their own mail account, or the SMTP credentials of their own
domain mail server. We never ask for their actual account password. If a
client genuinely cannot do this, a shared fallback is an exception, not the
default.

**Why.** Creating a Gmail per client would make us hold their credentials,
make Google our sub-processor, hit Gmail's daily send limits by the third
or fourth active client, and send confirmations from an address that looks
unprofessional in a patient's inbox. Client-supplied credentials mean the
email comes from their real address, lands in spam less often, and Google
is not our sub-processor.

**Rejected.** Provisioning a shared or per-client Gmail mailbox as the
default — see Why. Kept only as a documented exception, not the default.

**Consequence.** Client SMTP credentials are stored in our database. This
raises the priority of T8 — these are not just tokens, they are
credentials that would let someone send email as a clinic.

---

## D12 — The Google Calendar account always belongs to the client

**Decided.** We never host bookings in a calendar we own.

**Why.** It keeps Google as the client's provider rather than our
sub-processor, and it means a departing client revokes our access
themselves. We must still describe in the DPA what we write into their
calendar — customer name, email, service, date and time — and that it is
visible to anyone with access to that calendar.

**Rejected.** Hosting bookings in a company-owned Google Calendar account —
would make Google our sub-processor and complicate offboarding.

---

## D13 — Conversation retention becomes 30 days

**Decided.** The conversation row is retained for 30 days from creation, then
deleted. The active session lifetime is unchanged — a session stays usable for
1 hour of inactivity, after which a returning visitor starts a new one. What
changes is storage, not that TTL: previously the row was discarded at roughly
session expiry; now it survives 30 days past expiry before deletion.

**Why.** Two paid features read historical conversations: the monthly report
of most-frequent questions (Starter tier) and the missed-lead alert
(Professional tier, T7.6). Neither is implementable if rows vanish an hour
after the visitor leaves.

**Consequence.** 30 days is now the retention period that must appear in the
privacy policy and in the DPA. It must be implemented and enforced in T7,
before either is published — T7's scope is expanded accordingly. See T7 in
BACKEND-ROADMAP.md.

**Revisit if.** The frequent-questions report or the missed-lead alert is
dropped from the product — the retention period would then have no
justification tied to a sold feature.

---

## D14 — The job scheduler is a prerequisite, not a feature

**Decided.** T7.5 (job scheduler) is blocking infrastructure, not an optional
enhancement that can be deferred indefinitely.

**Why.** It blocks the 24h appointment reminder, the monthly
frequent-questions report, and later the one-click confirmation for the
Business tier. It depends on the Postgres migration being complete first,
because a scheduler that persists its own state cannot run on an ephemeral
SQLite file that is wiped on every Railway redeploy.

**Consequence.** T7.5 cannot start before Postgres is live, and anything that
depends on scheduling cannot start before T7.5 has both a chosen mechanism and
an approved design. See T7.5 in BACKEND-ROADMAP.md.

---

## D8 — Email correction overwrites the stored email; the test asserting otherwise was stale

**Decided.** `extract_all_fields()`'s behaviour is correct: an email found anywhere
in a message overwrites `booking_state["email"]` even when one is already set.
`TestExtractAllFields::test_does_not_overwrite_existing_email` asserted the
opposite and was wrong. Renamed to
`test_overwrites_existing_email_as_correction` and its assertion inverted to
match the code.

**Why.** `extract_all_fields()` (`app/services/ai_service.py:256-260`) has an
explicit comment directly on the email-extraction step: "override dacă user
trimite un email nou (corectare)" — override if the user sends a new email
(correction) — and the code has no `if not booking_state.get("email")` guard
the way the service field does one line above it. That asymmetry is
deliberate, not an oversight: a customer who mistypes an email mid-flow needs
a way to fix it without restarting the whole booking, and there is no other
mechanism in the flow to correct a field once set. T0.7 (BACKEND-ROADMAP.md)
independently confirms this is the intended design — its second item is
"Silent email change: when the visitor supplies a new email mid-flow, the
change is stored with no acknowledgement. Needs an explicit confirmation
line," which presupposes the overwrite happens and asks only for a
confirmation message to be added on top of it, not for the overwrite to stop
happening. The old test therefore encoded a constraint the code was never
built to satisfy and that a later task already treats as settled behaviour.

**Rejected.** Changing `extract_all_fields()` to guard email the same way it
guards `service` — would remove the only correction path a visitor has for a
mistyped email, and would contradict T0.7's premise.

**Revisit if.** T0.7 decides email correction should require an explicit
confirmation step *before* overwriting (not just an acknowledgement line
after) — that would change this function's contract, not just its
surrounding message.

---

## D9 — xfail(strict=True) is the sanctioned way to mark a test for unwritten, scheduled work

**Decided.** The 12 `ai_service.py` tests in `TestOneFieldAtATime` (8) and
`TestBugFix2AvailableDaysInInstruction` (4) that target per-field booking
instruction text not yet written are marked
`@pytest.mark.xfail(strict=True, reason="...")`, each reason naming T0.6 by
name. This is the only exception to BACKEND.md §4's general prohibition on
`xfail`.

**Why.** These tests are not wrong — they describe `_build_booking_instruction()`
behaviour that T0.6 (BACKEND-ROADMAP.md) is explicitly scoped to build, under
an APPROVAL GATE on Dobre's Romanian wording table. Leaving them red makes
`pytest -q` permanently non-green for a reason unrelated to any actual defect,
which defeats T0.5's whole purpose (a green baseline other tasks can trust).
Skipping or deleting them would hide the two remaining unwritten-instruction
gaps documented in BACKEND.md §3. `strict=True` is the load-bearing part: the
moment T0.6 makes one of these pass, the suite fails loudly on an
"unexpectedly passing" xfail, forcing the mark's removal in the same session
rather than letting a stale mark rot silently and mask a regression later.

**Rejected.** `skip` — would hide the tests entirely instead of keeping them
red-but-visible (`pytest -q -rX` lists every xfail explicitly). Loosening the
assertions to pass against today's static instruction text — would make the
tests stop describing the behaviour T0.6 is supposed to build.

**Revisit if.** Never, as a general policy — but each individual mark must be
removed the session T0.6 makes that specific test pass; a strict xfail that
lingers after its test starts passing is itself a bug.

---

## D15 — Cross-tenant cancel/complete returns 404, not 403; three tests asserting 403 were stale

**Decided.** `POST /api/appointments/{id}/cancel` and `.../complete`
(`app/routers/appointments.py:107-154`) are correct as written: when
`appointment.client_id != client_id`, they raise 404, with an inline comment
already explaining why ("Return 404 rather than 403 to avoid leaking that the
appointment exists"). `test_api.py::test_cancel_appointment_wrong_owner` and
`test_isolation.py::test_cancel_cross_tenant_returns_403` /
`test_complete_cross_tenant_returns_403` asserted 403 and were wrong. Updated
to assert 404; the two isolation tests renamed to `..._returns_404` since
their old names encoded the wrong status code.

**Why.** 403 vs. 404 here is an information-leak question, not a style
choice. Returning 403 tells an attacker holding any valid admin/client
credential and a guessed `appointment_id` that the ID is real and belongs to
*someone*, just not to them — an enumeration primitive. 404 tells them
nothing beyond "this request did not succeed." BACKEND.md §1's first
hardening property is tenant isolation "not through a guessable id" — a
codebase enforcing that property elsewhere (per-client API keys, D1) would be
undermining itself by using 403 here. The route's own comment shows this was
a deliberate choice, not an oversight discovered by accident.

**Rejected.** Changing the route to return 403 to match the tests — would
reintroduce the exact leak the existing comment was written to prevent, and
is exactly the kind of "change application behaviour to make a test pass"
BACKEND.md §4 prohibits.

**Revisit if.** Never, absent a product requirement that a caller be able to
distinguish "not yours" from "doesn't exist" for these two routes
specifically — no such requirement exists today.

---

## D16 — `GET /api/usage/{client_id}` requires `X-Admin-Key`; the isolation test that omitted it was stale

**Decided.** `test_isolation.py::test_usage_stats_scoped_to_correct_tenant`
now sends `X-Admin-Key: TEST_ADMIN_KEY` on both requests. The endpoint
(`app/routers/clients.py:117-120`, `get_usage`) has required
`Depends(verify_admin_key)` since before this work stream — this is
pre-existing, unrelated to T0 — and BACKEND-STATE.md's Session-1 Findings
already noted the test omits the header. The fix is to add the header, not to
remove the endpoint's auth requirement.

**Why.** The endpoint exposes a tenant's message-usage counters; requiring
admin auth to read them is exactly the kind of access control this work
stream exists to enforce (BACKEND.md §1). The test's own name and body
("must return that client's stats only") show its intent was to prove
per-tenant scoping, not to prove the endpoint is unauthenticated — omitting
the header was an oversight, not a deliberate assertion that no auth should
be required.

**Rejected.** Removing `verify_admin_key` from the route to make the
unauthenticated call succeed — would remove a real access control for a
tenant's usage data, the opposite of this work stream's goal.

---

## D17 — The green baseline for this work stream is "2 failed, 361 passed, 3 skipped, 0 xfailed," not zero

**Updated 2026-08-22 (Session 44, T7).** Baseline moved from "2 failed, 742
passed, 6 skipped, 0 xfailed" (Session 43) to **"1 failed, 748 passed, 8
skipped, 0 xfailed"** (Session 44), measured by a `pytest -q` run at the end
of the session (summary: "1 failed, 748 passed, 8 skipped, 2867 warnings in
215.18s"). This is the case this decision's own "Revisit if" line named:
`test_api.py::TestGDPREndpoints::test_delete_customer_data` is fixed — T7
is GDPR-adjacent (retention/erasure) and the task prompt explicitly invited
fixing it here. The fix (`main.py`'s `gdpr_delete_customer` response now
includes a `"message"` key alongside the existing `"deleted"`/`"note"`
keys, formatted `f"Deleted {n} appointments and {m} chat sessions."`) does
not change `delete_customer_data()`/`delete_customer_sessions()` behavior,
only the response shape — T4.5's per-tenant erasure contract (asserted via
`body["deleted"][...]`, never `body["message"]` or `body["note"]`) is
unaffected, confirmed by re-running `tests/harness/test_t4_3_same_email_two_tenants_gdpr_erasure.py`
as part of the full suite. **The other named failure,
`test_production_ready.py::TestRateLimiting::test_rate_limit_headers`,
remains — this decision's floor is now that single failure, not zero.**
Arithmetic: 742 passed + 1 (the GDPR test moving from failed to passed) + 5
new T7 tests that ran and passed on SQLite (`test_t7_1_retention_cleanup.py`
has 6 tests, 2 marked `postgres_only` and skipped under the default SQLite
backend, so 4 ran; `test_t7_2_no_raw_message_at_default_log_level.py` has 1)
= 748. Skipped: 6 + 2 (the two new `postgres_only` tests, skipped under
SQLite, run for real under `FLOWZY_TEST_DB_BACKEND=postgres` — see D47) = 8.
No test was deleted, weakened, or had its assertions loosened.

**Updated 2026-08-19 (Session 17, T0.8).** Baseline moved again, from "2
failed, 513 passed, 3 skipped, 0 xfailed" (Session 16) to **"2 failed, 515
passed, 3 skipped, 0 xfailed"** (Session 17), measured by a `pytest -q` run
at the end of the session (summary: "2 failed, 515 passed, 3 skipped, 536
warnings in 46.88s"). Arithmetic: 513 + 2 new tests
(`tests/test_t08_migrations.py`) = 515. No test was deleted or modified.
The 2 named failures are unchanged — confirming no regression. Note: the
first full-suite attempt this session appeared to hang indefinitely with no
output; this was the already-documented process-exit-after-summary hang
(Findings, 2026-08-07, reconfirmed Session 5 and Session 14) compounded by
piping through `tail`, which cannot emit anything until it sees EOF — a
second run writing straight to a file confirmed the suite itself finishes
in 46.88s and the summary is correct; not a new defect.

**Updated 2026-08-19 (Session 16, T0.6f).** Baseline moved again, from "2
failed, 499 passed, 3 skipped, 0 xfailed" (Session 15) to **"2 failed, 513
passed, 3 skipped, 0 xfailed"** (Session 16), measured by two consecutive
clean `pytest -q` runs at the end of the session (summaries: "2 failed, 513
passed, 3 skipped, 534 warnings in 44.59s" and "... in 30.38s" — identical
counts both times, no flakiness this session). Arithmetic: 499 + 14 new
tests (`tests/test_t06f_defects.py`) = 513. No test was deleted; one
existing test in `tests/test_t10_classification.py` was renamed and
extended in place (net zero new tests from that file). The 2 named failures
are unchanged — confirming no regression.

**Updated 2026-08-19 (Session 15, T0.6e).** Baseline moved again, from "2
failed, 466 passed, 3 skipped, 0 xfailed" (Session 14) to **"2 failed, 499
passed, 3 skipped, 0 xfailed"** (Session 15), measured by two consecutive
clean `pytest -q` runs at the end of the session (summaries: "2 failed, 499
passed, 3 skipped, 476 warnings in 42.73s" and "... in 49.04s" — identical
counts both times, no flakiness this session). Arithmetic: 466 + 33 new tests
(`tests/test_t06e_defects.py` — Defects 1/2/3/4's own tests) = 499. The 2
named failures are unchanged — confirming no regression.

**Updated 2026-08-18 (Session 9, T0.6c).** Baseline moved again, from "2
failed, 345 passed, 3 skipped, 0 xfailed" (Session 8) to **"2 failed, 361
passed, 3 skipped, 0 xfailed"** (Session 9), measured by a single
`pytest -q` run at the end of the session (summary: "2 failed, 361 passed,
3 skipped, 78 warnings in 53.73s"). Arithmetic: 345 + 16 new tests
(`tests/test_messages.py` — 4 for `app/messages.py` itself, 12 pinning the
exact pre-T0.6c output of every rewired call site) = 361. The 2 named
failures are unchanged — confirming no regression.

**Updated 2026-08-18 (Session 8, T0.6b).** Baseline moved again, from "2
failed, 329 passed, 3 skipped, 0 xfailed" (Session 7) to **"2 failed, 345
passed, 3 skipped, 0 xfailed"** (Session 8), measured by a single
`pytest -q` run at the end of the session (summary: "2 failed, 345 passed,
3 skipped, 78 warnings in 147.69s"). Arithmetic: 329 + 16 new tests
(`TestT06bGenerateBookingMessage`, asserting `generate_booking_message()`'s
approved wording per step in RO/EN plus a negative-control anti-invention
check — see D18) = 345. The 2 named failures are unchanged — confirming no
regression.

**Updated 2026-08-18 (Session 7, T0.6).** Baseline moved from "2 failed, 311
passed, 3 skipped, 12 xfailed" (Session 5) to "2 failed, 329 passed, 3
skipped, 0 xfailed" (Session 7), measured by a single `pytest -q` run at
the end of the session (summary: "2 failed, 329 passed, 3 skipped, 78
warnings in 90.10s"). Arithmetic: 311 passed + 12 formerly-`xfail(strict=True)`
tests now passing for real (T0.6 wrote the instruction text D9 was waiting
on, discharging D9's standing obligation — see D9's own "Revisit if" line)
+ 6 new tests added this session for T0.6's acceptance criteria (4 in the
implementation pass, 2 negative-control tests added in the same session's
closeout pass) = 329. The 2 named failures are unchanged —
`test_production_ready.py::TestRateLimiting::test_rate_limit_headers` and
`test_api.py::TestGDPREndpoints::test_delete_customer_data` — confirming no
regression. Per this decision's own "Revisit if" line below, updating here
in the same session the baseline moved, rather than letting it drift.

**Decided (original, Session 5).** From Session 5 (T0.5) onward, BACKEND.md
§8's "no new failures introduced" is measured against a named baseline, not
against a fully green 0-failed run. The 2 named failures are
`test_production_ready.py::TestRateLimiting::test_rate_limit_headers`
and `test_api.py::TestGDPREndpoints::test_delete_customer_data`.

**Why.** T0.5's own Group 4 triage concluded, in writing, that both of these
two tests are correctly failing because the *code* is wrong, not the test —
and BACKEND.md §4 prohibits changing application behaviour to make a test
pass within this task's scope. That leaves a structural conflict: T0.5's
acceptance line says "`pytest -q` reports 0 failed," but §4's instruction for
exactly this situation ("leave the test failing... report it as a remaining
failure") is the more specific, and more repeatedly emphasized, rule. Given
that conflict, treating these 2 failures as the new floor — rather than
pretending T0.5 achieved literal zero, or reporting every future session as
carrying "26 failures" when it's actually just these 2 — is what makes
BACKEND.md §8 usable at all for T0.6 onward.

**Rejected.** Reporting the baseline as "0 failed" — would misstate what
T0.5 actually left behind. Reporting it as "26 failed" going forward — would
hide that 24 of the original 26 were genuinely fixed this session and treat
two known, named, argued-in-writing findings as equivalent to an
unexamined pile of red tests.

**Revisit if.** A future task (in scope to touch `app/middleware.py` or
`main.py`'s GDPR response shape) fixes either of the two named code defects.
Update this line and the Current-position baseline in BACKEND-STATE.md the
same session that happens — do not let the baseline drift silently.

---

## D18 — No pre-existing test asserted `generate_booking_message()`'s wording; there was no stale-test conflict to resolve for T0.6b

**Decided.** T0.6b's task prompt anticipated a conflict analogous to T0.6's
(where pre-existing tests asserted informal placeholder substrings like
`"cheamă"` against approved formal wording) and asked for it to be argued in
writing before any test was touched. On investigation, that conflict does
not exist for `generate_booking_message()`. Three separate searches, all
negative:
  - `grep -rn "generate_booking_message" tests/` → no matches. No test
    calls the function directly, unit-level or otherwise.
  - `grep -rn "Cum te cheamă|Ce email ai|Ce serviciu vrei|La ce oră vrei|Ce zi preferi|Să confirm:|Perfect! To confirm" tests/`
    → no matches. None of the old informal placeholder strings this
    function used to return appear in any test, directly or as part of a
    larger assertion.
  - `grep -rn "data\[.message.\]|response.json().*message|.message ==" tests/`
    → the only HTTP-level assertions on a chat response's `message` field
    are `test_production_ready.py`'s off-topic/prompt-injection tests
    (checking the *absence* of leaked content like "paris"/"system prompt")
    and one unrelated GDPR test — none assert booking-flow wording.
  - The `"cheamă"` example the task prompt itself gave is a real assertion,
    but it targets `_build_booking_instruction()`
    (`tests/test_collected_hint.py::TestOneFieldAtATime::test_name_missing_asks_only_name_ro`)
    — a different function, T0.6's declared scope, explicitly not touched
    by T0.6b. The task prompt's own note ("A test asserting on
    `_build_booking_instruction()` output is NOT stale") already excludes
    it.

No test was updated, weakened, or argued away, because none needed to be.
16 new tests were added instead (`TestT06bGenerateBookingMessage`,
`tests/test_collected_hint.py`), asserting the approved wording verbatim for
every reachable step plus a negative-control anti-invention check, so a
future regression to the informal placeholders fails loudly going forward —
which is what the anticipated stale-test cleanup would have achieved, had
one been needed.

**Why.** `generate_booking_message()` was not covered by any of the tests
that exercise the booking flow (`test_bug_fixes.py`, `test_api.py`,
`test_production_ready.py`, `test_isolation.py`, `test_collected_hint.py`)
before this session — a real gap (T0.6b's own motivation was that this is
the function real customers read, yet nothing pinned its wording), not
evidence the wording was untestable. Filling that gap with new tests is the
correct response to an untested function; inventing a "stale test" argument
for tests that don't exist would have been fabricating a resolution to a
non-problem.

**Rejected.** Writing a decision entry that describes updating specific
named pre-existing tests — would misrepresent what happened. Skipping a
decision entry entirely — the task explicitly asked for one, and "we
checked and there was nothing to resolve" is itself worth recording so a
future session doesn't re-run the same search from scratch.

**Revisit if.** A future audit finds a test this search missed (e.g. an
integration test added after this session, or a fixture-level snapshot
test) that does assert old placeholder wording. If so, that test is stale
under the same reasoning as D8/D15/D16 and should be updated with its own
argument, not silently left red.

---

## D19 — Tone default is formal ("dumneavoastră") for every client, superseding the old informal-by-default rule

**Decided.** The system prompt's tone block, for the default/`friendly` tone
(`ai_service.py::build_system_prompt()`, both the main `REGULĂ ABSOLUTĂ DE
TON` block and the closing `REAMINTIRE FINALĂ TON` reminder), now instructs
formal address (`dumneavoastră`/`Vă`/`doriți`/etc.) using the approved
wording table's own phrasings as the CORRECT examples, and the old informal
forms (`tu`/`te`/`Cum te cheamă?`) as the WRONG examples. This inverts the
previous rule, which forbade `dumneavoastră` outright, in capitals, three
times, for exactly this tone value. `tone == "formal"` was already correct
and untouched; `tone == "casual"` is untouched (still deliberately informal
if a client explicitly opts into it).

**Why.** `widget.get('tone', 'friendly')` (`ai_service.py:1180`) makes
`friendly` both the DEFAULT for any client with no `tone` key at all and an
explicit value. Every string in `app/messages.py` (the approved wording
table, T0.6/T0.6b/T0.6c) is formal. A client on the default tone therefore
ran two contradictory tone rules in the same conversation: Python-emitted
booking text formal, GPT instructed under an absolute, capitalized,
thrice-repeated rule to never use the same forms. Dobre's instruction for
T0.7 was explicit: formal everywhere, for every client — this is what the
approved wording table already encodes, so the code should stop fighting it.

Of the 8 client config folders, only `demo_professional_ro` sets `tone`
explicitly (`"friendly"`); the other 7 have no `tone` key and got the same
informal default at runtime. None of the 8 sets `tone: "casual"`, so no
client had *deliberately* opted into informal — the contradiction was purely
a code-level default, not a per-client choice being overridden. Fixing the
default branch's text therefore resolves the contradiction for all affected
clients without touching any client config file (out of scope this task —
see the report's Defect 5(c) for the full per-client list).

**Rejected.** Changing `widget.get('tone', 'friendly')`'s default value to
`'formal'` — would silently change which *branch* runs for every client
based on a magic default, rather than fixing what the existing default
branch actually says; also out of proportion to what a docs/text-only defect
needs. Forcing `tone == 'casual'` clients through the formal branch in code
— no client currently sets `casual`, so there was nothing to force; if one
ever does, that is a deliberate choice this decision does not override.

**Consequence.** Two pre-existing tests in `tests/test_collected_hint.py`
(`TestFriendlyToneNonFormal::test_friendly_tone_first_line_has_exclusiv_tu`,
`TestBugFix3ToneInstruction::test_friendly_uses_tu_ro`) still pass after this
change, but only coincidentally — their assertions look for the literal
substrings `"tu"` and the *absence* of `"Folosești „dumneavoastră""`, both of
which are still technically true of the new (inverted) text for unrelated
reasons (`"tu"` now appears only inside the forbidden-word list; the new
formal instruction is phrased `"Folosești EXCLUSIV forma de politețe
(„dumneavoastră")"`, not the literal substring the old assertion checked
for). Their docstrings ("tone=friendly → prompt instructs 'tu'") are now
false. Left unedited this session — they pass, and BACKEND.md §4 only
requires arguing a change when a test *fails*— but flagged as a Finding for
whichever task next touches this area, since the coincidence is fragile and
a future refactor could break it silently.

**Revisit if.** A client is deliberately onboarded with `tone: "casual"` and
Dobre wants that respected as written (this decision doesn't touch that
branch, so it already would be) — or if Dobre decides the two
coincidentally-passing tests above should be corrected now rather than left
for later.

**Update (2026-08-19, Session 14, T0.6d).** The two coincidentally-passing
tests were corrected this session, per this entry's own "Revisit if" —
`test_friendly_tone_first_line_has_exclusiv_tu` →
`test_friendly_tone_first_line_has_exclusiv_dumneavoastra` and
`test_friendly_uses_tu_ro` → `test_friendly_uses_dumneavoastra_ro`
(`tests/test_collected_hint.py`), now asserting the formal address the code
actually instructs rather than the informal premise their old names and
substring checks implied.

---

## D20 — T0.10 turn-classification order and escalation boundary

**Decided.** A collecting/scheduling-phase turn is classified, in this order,
before Python decides Python-vs-GPT: (0) the message that just triggered
idle→collecting this turn (FRESH_INTENT) short-circuits classification
entirely; (1) affirmation/negation/abort (unchanged, pre-existing helpers);
(2) INVALID_NAME — a same-turn name extraction matching a small RO/EN
obscenity blocklist, rejected up to twice then accepted on the third attempt;
(3) AMBIGUOUS_SERVICE — a partial service match with ≥2 candidates; (4)
question-signal split: no signal → PLAIN_ANSWER (Python renders the next
field) or NONE_OF_THESE (canned Python redirect) exactly as `_is_offtopic_
collecting()`/`extracted` decided before, just no longer reachable by a turn
that also contains a question; a signal present → topic-classified into
"services" (Python, from `client.service_durations`), "schedule" (Python,
from `client.schedule` via `_build_schedule_summary()`), or "other" — price
first among them — which escalates to GPT once per turn, with any field
extracted that same turn already committed to `booking_state` beforehand.

**Escalation boundary, exactly.** Python alone: FRESH_INTENT, affirmation/
negation/abort, INVALID_NAME, AMBIGUOUS_SERVICE, PLAIN_ANSWER, NONE_OF_THESE,
and the "services"/"schedule" question topics. GPT: only the "other" question
topic. The line is "does Python have complete, deterministic information to
build a specific, correct reply on its own" — true for a known field, a known
candidate set, or a known validity rule; false for open-ended content,
including genuinely off-topic chatter with no structural signal at all
(NONE_OF_THESE stays Python-only, by explicit instruction — escalation is for
uncertainty between "answer" and "question," not for the no-signal case,
which is treated as the abuse surface and gets a deterministic canned reply).

**Why.** This replaces SC4's single `_is_offtopic_collecting(msg,
booking_state) and not extracted` line (`chat.py`, previously ~1120), which
conflated two different questions — "does this turn contain a question" and
"is this turn off-topic" — into one boolean, and evaluated it for every
mid-flow turn including the one that had just started the booking. That
conflation is the root cause named in the task: turn 1 of a booking
("programare") had no structural off-topic carve-out and no extraction hit,
so it read as off-topic; a message that both asked a question and extracted a
field (`"and not extracted"`) always read as *not* off-topic, so the question
itself was silently dropped. Splitting "is this a question" out as its own,
first-class signal — checked before, not tangled with, the off-topic
determination — fixes both without weakening D5: a clean booking's turns are
all FRESH_INTENT/PLAIN_ANSWER/affirmation/negation, none of which call GPT.

**Rejected.** Escalating NONE_OF_THESE to GPT too (the original proposal at
the approval gate, reasoning that "not confident this is a plain answer"
covers it) — rejected by Dobre: defects 1 and 3 are fixed by correct
classification, not by escalation, and a message with zero structural signal
is exactly the input an abuse-resistant flow should answer deterministically,
not hand to a model. Escalating "services"/"schedule" questions to GPT — both
are direct lookups against data Python already has (the same list
`ASK_SERVICE` renders; the same `_build_schedule_summary()` call
`ASK_DAY_WITH_SCHEDULE` already makes) — escalating would make a
deterministic answer non-deterministic and cost a GPT call for nothing.

**Consequence.** GPT is now reachable mid-booking for "other" questions
(price first among them) in a path that previously never reached it — SC4's
off-topic branch returned a fixed Python redirect and never called GPT at
all. This is a deliberate widening, not a regression: D5's guarantee — a
*clean* booking makes zero GPT calls — is unaffected, because a clean booking
by construction has no question turns. `build_system_prompt()` and
`_build_booking_instruction()` gained an `answering_question: bool = False`
parameter (default preserves all existing call sites unchanged) so the
escalation call can tell GPT to answer only, using the client's own data, and
not also ask for the next field — Python appends that deterministically
afterward, whether the GPT call succeeds or falls back to
`OPENAI_GENERIC_ERROR` after a network failure.

A known, unfixed interaction: a question asked while `awaiting_field ==
"name"` never reaches this classifier at all — the pre-existing, out-of-scope
Universal name re-ask (`chat.py`, fires whenever name extraction fails while
awaiting name) intercepts first and always returns "Cum te cheamă?"/"What's
your name?" regardless of what the message actually said. Not touched this
session — it predates T0.10 and wasn't named in scope.

**Revisit if.** A future task wants questions answered while `awaiting_field
== "name"` too (would require reordering relative to the Universal name
re-ask, which is T0.6d/T1.5 territory) — or if the "other" question topic
grows enough direct-lookup sub-categories (hours-for-a-specific-day, a
specific service's price if that's ever added to client config) that more of
it can move to the Python-only side of the boundary above.

---

## D21 — T0.6d day-request outcome resolution: decision order, the two beyond-window mechanisms, and resolve_day_outcome() as an additive wrapper

**Decided.** A day request that fails to resolve is classified, in this order, into exactly one of five outcomes: (1) `not_understood` — no date signal in the message at all (`_has_date_signal()`, T0.7); (2) `past` — the request names an explicit calendar date (month+day or numeric dd/mm) that has already occurred this year, detected via a new `_extract_explicit_calendar_date()` helper that constructs the literal date with no future-rollover — needed because `_resolve_relative_date()`'s `PREFER_DATES_FROM="future"` setting means dateparser itself can never report a past date for a bare month+day phrase (asked for "10 august" on the 18th, it silently resolves to next year); (3) `closed_weekday` — the resolved date's weekday is closed per `client.schedule`; (4a) `full` — a working day, within the range the calendar scan actually covers, but absent from `available_days` (`get_next_available_days()` never returns a full day, so this is checked independently: weekday open per schedule AND date ≤ `available_days[-1]`); (4b) `beyond_window` — resolved date > `available_days[-1]`, **or** a bare-weekday match resolves back to the already-selected day while the message carries an explicit "another/different" signal ("cealaltă", "altă", "another", "different") — there being no later instance of that weekday in the window *is* the answer to "cealaltă sâmbătă", not a no-op. Approved beyond-window wording: RO "Momentan pot face programări doar până pe {last_day}. Pentru o dată mai îndepărtată, sunați la {phone}." / EN "I can currently book up to {last_day}. For a later date, please call {phone}." — `{last_day}` is `available_days[-1]`, derived at runtime, never a hardcoded day count.

`resolve_day_outcome()` (`app/services/ai_service.py`) wraps `find_matching_day()` rather than changing its return contract. `find_matching_day()` itself is untouched — same signature, same bare dict-or-None return, same 24 pre-existing pinned tests (`test_bug_fixes.py`, `test_collected_hint.py`) passing unchanged.

**Why.** The task's own approval explicitly said "returning a reason code from find_matching_day() rather than bare None" — but `find_matching_day()`'s existing contract (dict or `None`) is asserted directly by 24 pre-existing tests (e.g. `assert find_matching_day("luni", []) is None`, `result["date"] == ...`), and BACKEND.md §4/D6 forbid changing an existing test's assertion without a defect argument — there is no defect here, those tests are correct for what `find_matching_day()` itself does. T0.10 already established the precedent for this exact situation (`answering_question: bool = False` added to `build_system_prompt()`/`_build_booking_instruction()`, default preserving every existing call site) — an additive wrapper achieves the same outcome (a reason code is now obtainable, called from the same area of the module) without breaking a single existing assertion.

**Rejected.** Changing `find_matching_day()`'s return type to a tuple — would fail roughly 15 pre-existing assertions that treat its return value as a bare dict or `None`, for a benefit (one function instead of two) not worth that cost. Detecting `past` by simply calling `_resolve_relative_date(..., allow_past=True)` alone — tried first; dateparser's future-bias makes it structurally incapable of reporting a past month+day date at all (verified directly: `dateparser.parse("10 august", settings={"PREFER_DATES_FROM":"future", ...})` returns next year's Aug 10, not this year's), so `_extract_explicit_calendar_date()`'s literal, no-rollover construction was added specifically for this check.

**Revisit if.** A future task wants `find_matching_day()`'s reason code exposed as its own return value directly (e.g. if a caller outside `resolve_day_outcome()` needs it) — the additive wrapper can be folded back into `find_matching_day()` itself at that point, updating the ~15 affected pre-existing assertions deliberately, as its own scoped task.

---

## D22 — T0.6d Part B wording decisions: TIME_REQUESTED_TAKEN's {nearest} for a rejected (>3h) time, and AFTER_BOOKING_DEFAULT's wording replacement

**Decided.** Site 3 (the rejected-time short-circuit, `chat.py`, fires when `_nearest_slot()` returns `None` because every slot is >3h from the requested time) renders TIME_REQUESTED_TAKEN's `{nearest}` using the closest slot that day by raw clock distance — computed directly (`min(slots, key=lambda s: abs(_parse_hhmm(s) - _parse_hhmm(rt)))`), not through `_nearest_slot()`'s own 3-hour business-rule cutoff — followed immediately by the full slot list via the approved TIME wording (`ASK_TIME_WITH_SLOTS`, `_format_times()`). AFTER_BOOKING_DEFAULT's stored text (`app/messages.py`) was replaced outright with this task's approved wording (business_name/service/day/time/email/phone), superseding T0.6c's original text; the one pre-existing test pinning it byte-for-byte (`test_messages.py::test_after_booking_default`) was updated to the new template and placeholder set, and the "Perfect! Să confirm... Este totul corect?" pin in `test_t07_defects.py`'s D5 regression test was updated to assert the new FINAL_CONFIRMATION text ("Vă rezerv... Confirm?") instead.

**Why.** The task's own instruction for site 3 says "same as site 1's TIME REQUESTED, TAKEN, followed by the approved TIME wording through `_format_times()`" — TIME_REQUESTED_TAKEN's template requires a `{nearest}` value, and by construction (`_rejected_time` is only ever set when `_nearest_slot()` already returned `None`) there is never a slot within the 3-hour business rule to offer. The 3-hour cutoff is a rule about when Python may *auto-propose and pre-fill* a slot for a one-tap confirm (site 1's scenario) — it is not a claim that no slot exists at all. Naming the objectively closest slot in the acknowledgment sentence, immediately followed by the complete list the customer can actually pick from, satisfies the literal instruction without inventing a placeholder value. AFTER_BOOKING_DEFAULT's replacement is not a stale-test cleanup in the D8/D15/D18 sense (the old text wasn't wrong when T0.6c wrote it) — it's this task's own approval-gate wording, supplied directly in the task prompt, which the two pinning tests necessarily had to move with.

**Rejected.** Reusing `_nearest_slot()`'s existing 3-hour-gated return (always `None` in this branch) and omitting the `{nearest}` clause entirely for site 3 — would silently drop half of the literally-instructed message pairing. Leaving the two now-stale pinned assertions red and filing them as "known defects" — both are simple, correct maintenance updates to text this same task changed on purpose, not evidence of a code defect; BACKEND.md §4's argue-in-writing bar is met by this entry.

**Revisit if.** A future task wants the rejected-time acknowledgment to omit a specific "closest slot" number entirely (e.g. if user feedback says naming a 9-hour-off slot as "closest" reads as absurd) — that's a wording-table change, not a code defect.

---

## D23 — Medical-advice guardrail: Python-only, keyword-based, checked ahead of every GPT call

**Decided.** A symptom or medical-advice question is detected in Python (`ai_service.py::is_medical_advice_request()`), before GPT is ever invoked, and answered with the fixed `MEDICAL_ADVICE_DEFLECTION` wording (`app/messages.py`, `{phone}` from `Client.contact["phone"]`) instead. This is checked at **both** GPT call sites in `chat.py`: (1) as the first line inside the T0.10 turn-classifier block (`is_professional and phase in ("collecting","scheduling")`), ahead of D20's own five steps — so it can never fall through to the classifier's "other"-topic escalation — and (2) immediately before the general/idle-phase GPT call that Starter-plan clients and Professional-plan idle-phase chat both fall through to, which the classifier block never reaches. Detection is a whole-word RO+EN symptom-vocabulary list (pain/bleeding/swelling/fever/infection/inflammation and colloquial forms) plus a short list of bodily-complaint advice phrases, checked regardless of the client's configured language. Mid-booking, the deflection is followed by a re-ask of the pending field (same pattern as every other classifier branch); on the general path there is no pending field, so the deflection is returned alone.

**Why.** A booking assistant for a medical clinic must never evaluate a symptom or recommend a course of action — this is a liability boundary, not a wording choice. The live transcript that promoted this from T0.9 (audit-only) to a direct fix showed GPT giving medical advice despite whatever tone/register instructions the system prompt already carries — proof that instructing the model not to do this is not sufficient on its own. Checking in Python before either GPT call site closes both routes a symptom question could reach GPT through, matching D5's own reasoning (Python decides what it can decide deterministically; GPT is asked only when it must be) rather than adding a third, weaker instruction to the prompt.

**Rejected.** Relying on a stronger/more explicit system-prompt instruction telling GPT to refuse medical questions — this is exactly the mechanism the live transcript shows failing; a keyword-based deflection is deterministic and testable, a prompt instruction is not. Checking only at the classifier's "other"-topic escalation site — would leave the general/idle-phase path (Starter-plan clients, and Professional clients before a booking starts) able to reach GPT with a symptom question unguarded, which is where the live transcript's own message plausibly originated (T0.9's scope was "the general system prompt outside the booking flow").

**Consequence.** Detection is deliberately biased toward false positives (a message vaguely resembling a symptom complaint may get deflected when it wasn't one) rather than false negatives — argued directly in the task's own instruction and in `is_medical_advice_request()`'s docstring: a missed deflection is the clinic's bot practising medicine without a license, a false one only costs a slightly awkward reply the customer can just continue past. A plain price/service question naming a treatment ("cât costă un tratament de canal") is unaffected — the symptom-word list and treatment/price vocabulary don't overlap, so no separate carve-out was needed. D5 (zero GPT calls for a clean booking) is unaffected — `TestD5ZeroGptCallsPreserved` re-verified passing with `AIService.chat` monkeypatched to fail if called; none of its 8 turns contain any word from the symptom/advice vocabulary, so none of them newly escalates or newly short-circuits through this check.

**Revisit if.** A future client wants dedicated informational (non-advice) health content surfaced instead of a blanket deflection — that would need a real product/legal decision about what a clinic's bot is allowed to say about health topics at all, not a code change made unilaterally here.

---

## D24 — T0.6e Defects 1–3: SC2 placement, the distinguishing-word algorithm, the name floor, and the widened email gate

**Decided.** Four judgment calls made while implementing T0.6e's non-medical defects, each dictated by the task in outline but not in exact mechanism:

1. **Defect 1 placement.** The scheduling-phase day-resolution check was placed inside SC2 (`chat.py`, the "just transitioned to scheduling / non-affirmation" short-circuit), replacing its existing bare `find_matching_day()` day-change check — not as a new top-level branch. It runs after SC2's own negation and email-correction checks (both of which must keep intercepting their own message shapes first) and before the time-update check and the final confirmation re-render. This preserves SC-CONFIRM → SC2 → SC3 firing order exactly: SC-CONFIRM only ever sees affirmations (this check never runs there), and SC3 only runs when `_rejected_time` is set, which this check does not set.
2. **Defect 2's distinguishing-word algorithm.** `match_disambiguation_reply()` computes each candidate's distinguishing words as `words(candidate) - intersection(words(all candidates))` — a word common to *every* candidate is never distinguishing, even if it's absent from some. This is a plain set operation, not a language model or an edit-distance heuristic, matching D5's zero-GPT constraint and T0.10's own precedent of small, deterministic Python for classification steps GPT used to leave to guesswork.
3. **Defect 3(a)'s name floor.** `is_structurally_invalid_name()` rejects on exactly two conditions — under two characters, or no vowel (`a,e,i,o,u` after diacritic-stripping) — checked against the whole candidate, not per-word. No length-3 floor, no capitalization check, no two-word requirement, so a real short or unusual name is never caught by this alone (`extract_all_fields()`'s own extraction step already enforces a 3-character minimum before a candidate ever reaches this check).
4. **Defect 3(b)'s email-gate widening.** The "Invalid email short-circuit" (`chat.py`) kept its original `"@" in msg` trigger (needed for typo detection — `extract_all_fields()` already writes a syntactically-valid-looking typo'd address into `extracted`/`booking_state` optimistically, so `not extracted.get("email")` alone would miss it) and gained a second, ORed trigger: `not extracted.get("email")`, for a reply with no "@" at all. Both are gated on `not is_question_signal(msg, language)`, so a genuine question asked while email is pending ("ce servicii oferiți?") still reaches D20's classifier and its services/schedule/other handling unchanged — only a non-address, non-question reply is redirected to INVALID_EMAIL instead of the generic off-topic redirect.

**Why.** Each mechanism was chosen to satisfy the task's stated behavior with the smallest, most literal change against the pinned contracts already in place: Defect 1 reuses `resolve_day_outcome()` verbatim (built for exactly this in T0.6d, D21) rather than inventing a second resolution path; Defect 2's set-difference approach is the simplest thing that satisfies "match the distinguishing part, not the full string" without adding a dependency or fuzzy matching; Defect 3(a)'s two-condition floor is the narrowest rule that catches "plm" without touching `extract_single_field()`'s own length gate; Defect 3(b)'s OR (not replacement) of the original gate was necessary after an initial version that replaced `"@" in msg` outright broke `TestDefect4EmailTypoDetection::test_typo_domain_is_not_saved_and_customer_is_asked_to_retype` — caught by the regression sweep, not by inspection, and fixed by restoring the original condition as one arm of an OR instead of discarding it.

**Rejected.** For Defect 3(b): gating solely on `not extracted.get("email")` (the first, broken version) — silently stopped catching malformed-but-@-containing addresses, since those *do* get written into `extracted` optimistically. Gating on `awaiting_field == "email"` without excluding question-signal messages — would have pulled a legitimate mid-flow question ("cât costă?" while email is pending) into INVALID_EMAIL wording instead of D20's classifier, widening the escalation boundary beyond what Defect 3 asked for. For Defect 2: a full string-similarity/edit-distance match — rejected as unnecessary complexity for a two-to-three-candidate set the bot itself just generated, and inconsistent with the deterministic, inspectable style the rest of T0.10's classification steps already use.

**Consequence.** `TestD5ZeroGptCallsPreserved` re-verified passing after all three defects — none of its 8 clean-booking turns sets a `pending_disambiguation`, sends a structurally-invalid name, or sends a non-address reply while email is pending, so none of them newly short-circuits or newly escalates.

**Revisit if.** A future task wants Defect 2's matching to handle synonyms or partial misspellings of a candidate's distinguishing word (not just exact word overlap) — that would need a real fuzzy-matching decision, not a set operation. Defect 3(a)'s floor should be revisited if a legitimate name is ever reported as wrongly rejected — the bar is deliberately "clearly not a name," not a real validation of names in general.

---

## D25 — T0.6f: question-before-day-resolution scope, the reject/reject/explain/accept sequence, and the widget-config greeting routing

**Decided.** Five judgment calls made while implementing T0.6f:

1. **Defect 1's guard is a revert, not a reorder.** The collecting-phase fix reverts whatever `extract_all_fields()` resolved for `day`/`day_name`/`time`/`proposed_time` this turn, right after extraction (`app/routers/chat.py`), whenever the message both carries a date signal and is a question (`is_question_signal()`) — rather than moving D20's question check earlier in the file or changing `extract_all_fields()`'s own contract. The reverted turn then falls through, unclassified as a day change, to D20's existing classifier unchanged. The day-outcome short-circuit (`resolve_day_outcome()`, T0.6d Part A) got the same `not is_question_signal(...)` gate directly, since it doesn't consult `extracted` at all. SC2 (scheduling phase, T0.6e's own Defect 1 site) got a narrow `elif` scoped to exactly the complement of its existing day-resolution gate (date signal present, not a time, and now a question) — not a general "any question in scheduling" branch — so a plain non-date question in scheduling phase is untouched, keeping the change to precisely what Defect 1 requires.
2. **SC2's question branch answers inline rather than falling through to D20's classifier.** The classifier's own `phase == "scheduling"` handling exists but is currently unreachable in practice (SC2 unconditionally intercepts every non-affirmation scheduling turn first) and its `_cls_field_prompt()` would render `generate_booking_message()`'s stale, pre-T0.6d "Vă rezerv...Confirm?" scheduling branch — missing the FINAL_CONFIRMATION_EMAIL_LINE this same task reworded. SC2's new branch instead answers using the same three-way D20 boundary (medical deflection, services/schedule Python lookup, "other" GPT escalation) inline, then re-renders via `build_final_confirmation_message()` — the same builder SC2's own confirm-ask already uses — so the email line stays consistent regardless of which branch produced the confirmation.
3. **Defect 2 extends the threshold from two to three rejections, not the mechanism.** `_reject_count <= 3` (was `<= 2`), with the third attempt's message switched from `INVALID_NAME` to the new `NAME_REQUIRED_EXPLANATION` key; the fourth attempt still falls through and accepts. No new counter or state field — `name_reject_count` (T0.10) is reused as-is.
4. **Wording 1 is split between a code fix and a config gap, not purely one or the other.** `GET /api/widget-config/{client_id}` (`app/routers/clients.py`) now prefers `widget_config.greeting_template` (substituted the same way `build_system_prompt()` already does) over `welcome_message`, closing the business-name-mismatch part of the defect without editing any client config folder. However, `demo_professional_ro`'s own `greeting_template` value is itself informal ("Cu ce **te** pot ajuta azi?"), not the formal "vă" wording Dobre quoted — that gap is config content, out of scope here (BACKEND.md §4: do not edit client config folders), and is reported back to Dobre rather than silently left unmentioned.
5. **The repeated-greeting check (`is_greeting_message()`) requires every word of the message to be a greeting word/phrase**, not just the presence of one — a message that opens with "bună" but also carries booking intent or a real question (e.g. "Bună, vreau o programare") is excluded, so it's still handled by its own, earlier path (idle→collecting intent detection, or D20's classifier) rather than being misread as a pure greeting.

**Why.** Each mechanism was chosen to satisfy the task's literal scope with the smallest change against already-pinned contracts, matching D21/D24's own precedent: a revert/gate is additive and doesn't touch `find_matching_day()`/`extract_all_fields()`'s existing return contracts (~15+24 pre-existing pinned tests between them); SC2's inline answer avoids introducing new, previously-unreachable classifier control flow whose correctness for the scheduling phase has never been exercised in production; the reject-count extension is the minimal diff satisfying "reject, reject, explain, accept" literally; the widget-config split reports precisely what code can and cannot fix, per the task's own explicit instruction not to guess past that boundary.

**Rejected.** For Defect 1: gating SC2's new branch on `is_question_signal()` alone (any question, not just a date-bearing one) — would have widened D20's escalation boundary beyond what Defect 1 asked for (a plain "cât costă?" during confirmation was pre-existing, unaffected behavior; changing it is a separate decision, not filed here). For SC2's answer construction: falling through to D20's classifier by restructuring SC2 to not return — rejected as a materially larger, unverified control-flow change for a single-session task with an explicit "do not restructure `chat.py`" boundary (D20/BACKEND.md §2). For Wording 1: leaving the routing question purely as "config-only" — the routing itself (which field the endpoint serves) genuinely is a code decision and was fixed; only the specific tu/vă text inside `greeting_template` is config content.

**Consequence.** `TestD5ZeroGptCallsPreserved` re-verified passing (see the T0.6f report's VERIFY D5 section) — no turn in its 8-turn clean booking carries a question signal, a repeated greeting, or an invalid name, so none of this task's changes newly short-circuit or newly escalate. `tests/test_t10_classification.py::TestInvalidNameObscenity::test_obscenity_rejected_first_two_times_then_accepted` was renamed and extended to `test_obscenity_rejected_reject_reject_explain_accept` (5 turns instead of 4) to match the new sequence — argued here rather than left stale, since the two-rejection threshold is exactly what this task's Defect 2 changed on purpose. `tests/test_messages.py::TestT06cByteIdenticalRewire::test_final_confirmation_email_line`'s RO assertion was updated to the new wording — Wording 4's own approved text, supplied directly in the task prompt.

**Revisit if.** A future task wants a plain non-date question answered during SC2's confirmation stage too (not just a date-bearing one) — that would need SC2 restructured to fall through to D20's classifier (or its own broader inline branch), a larger change than this task's literal scope. `demo_professional_ro`'s `greeting_template` should be revisited by Dobre directly (config edit, not code) to align its "te" with the formal "vă" wording D19 already established as the default register.

---

## D26 — T0.8: migration 006's revision id shortened to fit `version_num`, not the column widened

**Decided.** `006_add_service_durations_to_clients` (36 chars) renamed to `006_add_service_durations` (25 chars) in `migrations/versions/20260325_0006_006_add_service_durations_to_clients.py`; `007_add_api_key_to_clients`'s `down_revision` updated to match in `migrations/versions/20260807_0007_007_add_api_key_to_clients.py`. Filenames unchanged — only the `revision`/`down_revision` string attributes, which are what Alembic actually resolves the chain by.

**Why.** `alembic_version.version_num` is `VARCHAR(32)`, Alembic's own hardcoded default (`alembic/runtime/migration.py`), not something this repo overrides in `migrations/env.py` or anywhere else. Reproduced directly against a clean Postgres 16 database (`flowzy-pg` container, `flowzy_test` db): `alembic upgrade head` failed with `StringDataRightTruncationError: value too long for type character varying(32)` on the `UPDATE alembic_version SET version_num='006_add_service_durations_to_clients'...` statement that runs after migration 006's own `upgrade()`. SQLite never enforces this bound, which is why the chain has always run locally. Every other revision id in the chain is ≤32 chars (`005_add_slot_duration_to_clients` sits exactly at the 32-char limit and fits); 006 was the sole offender. Renaming is the standard, minimal fix and touches only migration metadata — no model, column type, or application behavior changed, per T0.8's declared scope.

**Rejected.** Widening `version_num` itself (e.g. an `ALTER TABLE alembic_version ALTER COLUMN version_num TYPE VARCHAR(255)` run ahead of or inside migration 006). Rejected because: (a) it means a domain migration ("add service_durations to clients") reaching into Alembic's own internal bookkeeping table, which is surprising to a future reader and not what that migration is nominally about; (b) SQLite's lack of native `ALTER COLUMN` would force `batch_alter_table` handling for a column SQLite doesn't even enforce the width of, adding complexity with no corresponding benefit on that backend; (c) it's a strictly larger blast radius than a rename for a defect that a rename fully closes.

**Consequence for existing databases.** The local dev SQLite database (`data/flowzy.db`, 8 clients, real data) is unaffected — verified its `alembic_version.version_num` was already `'007_add_api_key_to_clients'` (26 chars, unchanged by this rename) before touching anything; it was never sitting *at* the old 36-char string, only briefly passed through it during a prior local run, and SQLite doesn't validate the column width, so no stored row anywhere references the renamed id. No production database exists to migrate (prod has been offline since February, ephemeral Railway filesystem, no data to preserve — confirmed via BACKEND.md §1 framing and the task's own constraints). Any other database whose `alembic_version` currently holds the literal old 36-char string would need `UPDATE alembic_version SET version_num = '006_add_service_durations' WHERE version_num = '006_add_service_durations_to_clients';` run by hand before `alembic upgrade` would resolve again — none is known to exist.

**Do not undo by renaming back.** A future session must not "fix" this by reverting 006's id to the descriptive-but-36-char original — that reintroduces the exact defect this decision closes. If a more descriptive id is wanted, any replacement must stay ≤32 chars; `tests/test_t08_migrations.py::test_every_revision_id_fits_version_num_width` enforces this for the whole chain going forward and will fail loudly if violated.

**Revisit if.** Alembic ever changes its own default `version_num` width (unlikely — it's been VARCHAR(32) for the project's lifetime), or this repo deliberately adopts a `version_table_pk`/custom version table with a wider column, in which case D26's constraint (≤32 chars) and its test should be revisited together.

---

## D27 — T0.8a Phase 2: monkeypatch `app.database.AsyncSessionLocal` in the test client, plus an unconditional session-teardown dispose — not an `app/` change

**Decided.** Two changes, both in `tests/conftest.py` only, no file under `app/` or `main.py` touched:

**(a) Isolation.** The existing `client` fixture (not a new, separate `autouse=True` fixture) now also does, on every test: `monkeypatch.setattr(app.database, "AsyncSessionLocal", <a session factory built on this test's own db_engine>)`. Folded into `client` rather than made `autouse` because every call site this needed to cover — `main.py`'s `demo_page`, `gdpr_data_export`, `gdpr_delete_customer`, and `app/services/calendar_service.py:116`'s `_save_token_to_db` — is only reachable via an HTTP request, and every test that makes one already depends on `client`; an `autouse` fixture would have forced `db_engine`'s create/drop cost onto the ~365 tests that use `db_session`/`db_engine` directly (service-level tests) or neither, for zero benefit. Verified exhaustive by grepping all of `app/` + `main.py` for every `AsyncSessionLocal` and `app.database` import (T0.8a Phase 2 report, Step 1) — exactly 4 real call sites, every one a function-body `from app.database import AsyncSessionLocal` (not module-level), which is what makes patching the module attribute at test time actually reach all of them.

**(b) Safety net.** A new `scope="session", autouse=True` **plain sync** fixture (not `pytest_asyncio.fixture`) whose teardown, after every test in the session has finished, runs `asyncio.run(app.database.engine.dispose())` in a fresh, throwaway event loop and disposes the module-level engine unconditionally — regardless of whether (a) or anything else touched it that run.

**Why patch the test harness, not `app/`.** The actual defect — three routes bypassing `Depends(get_db)` to call `app.database.AsyncSessionLocal` directly — is arguably an application-code smell (an inconsistency with every other endpoint's DI pattern), and a fix inside `main.py` (routing those three through `Depends(get_db)` like everything else) would probably be the more principled long-term shape. But T0.8a Phase 1 and Phase 2 were both explicitly scoped to test infrastructure only ("Anything under `app/` or `main.py`" is OUT OF SCOPE in both task prompts) — this is a test-isolation defect (production code has no test-double DB to leak against; the leak only exists because the test suite's DB lifecycle and the module-level engine's lifecycle disagree about who owns disposal), so the fix belongs in the file that owns that lifecycle, `tests/conftest.py`, not in the routes themselves.

**Why (b) in addition to (a), not (a) alone.** Phase 1's own evidence is the argument: the leak existed for **12 days and 12 accumulated zombie processes** before anyone traced it (2026-08-07 to 2026-08-19), across multiple sessions that each ran the full suite and reported clean-looking summaries — because the symptom (a hang *after* the summary, or an intermittent race in an unrelated test file) never points a finger at its own cause. (a) fixes every call site that exists today. A route added in six months that reaches `app.database.AsyncSessionLocal` or `app.database.engine` directly — the same shortcut the three existing bypassing routes already took — would silently reintroduce exactly this leak, and Phase 1's evidence says that kind of leak does not announce itself; it just accumulates. (b) makes that specific failure mode structurally impossible: no matter how many future call sites bypass (a)'s patch, the module-level engine gets disposed once, unconditionally, at the end of every session. This is deliberately defence in depth, not redundant with (a) — (a) is what makes the *current* run correct; (b) is what stops the *next* undetected regression from costing another twelve days.

**Rejected.**
- **Widening scope into `app/`** (routing `demo_page`/`gdpr_data_export`/`gdpr_delete_customer` through `Depends(get_db)` instead of `AsyncSessionLocal`, or adding lifespan handling to the test client via `asgi-lifespan`'s `LifespanManager` so `close_db()` runs for real). Both explicitly out of scope per the task prompt; the `LifespanManager` option was also rejected on the merits even if scope allowed it — it would additionally start the real `asyncio.create_task(cleanup_expired_sessions())` background task on every test, which itself would then need explicit cancellation in fixture teardown to avoid a *second* kind of leak, trading one leak for the risk of another.
- **Any retry-based mitigation** (`pytest-rerunfailures`, a `flaky` decorator, a sleep, an ordering constraint) — never considered as a candidate fix; explicitly forbidden by BACKEND.md §7 and by both task prompts. Flaky is a bug to report and fix at its source, not to paper over.
- **A session-scoped `pytest_asyncio.fixture` for (b)**, instead of a plain sync fixture calling `asyncio.run()` — rejected after reading pytest-asyncio 1.3.0's loop-scope behaviour (`asyncio_default_fixture_loop_scope=None`, this project's own legacy `event_loop` override at `conftest.py:39-44`): an async session-scoped fixture's teardown timing relative to that shared loop's own teardown isn't guaranteed by this project's current setup, which is exactly the "runs after the event loop is closed, fails silently" failure mode the task itself warned about. A plain sync fixture with its own throwaway `asyncio.run()` loop sidesteps that ambiguity entirely.

**Evidence this actually works, not asserted.** Proved, not assumed, per the T0.8a Phase 2 report: a single full run now prints its summary *and* returns control (`EXIT:` appears, where it never did before) with zero leaked processes afterward; five further consecutive full runs came back 5 of 5 clean at exactly `2 failed, 515 passed, 3 skipped`, `EXIT:` present every time, zero leaked processes verified between every run. (b) specifically was verified to execute (a temporary marker-file write, reverted after confirming) and to fail loudly rather than silently if it ever raises (a temporary deliberate `RuntimeError` in its teardown, reverted after confirming it surfaced as a pytest `ERROR at teardown of ...` with a full traceback and a nonzero exit code, not a silent pass).

**Consequence.** No baseline change — same `2 failed, 515 passed, 3 skipped`, both known-red failures kept their exact documented character (byte-identical failure text, checked across runs). No test was added, deleted, or reassigned. `app/services/calendar_service.py:116`'s `_save_token_to_db` is now covered by (a) but still isn't exercised by any current test — the patch protects a currently-untested path; it doesn't add a test for it.

**Revisit if.** A future route or service function starts doing real, meaningful work through `app.database.AsyncSessionLocal`/`app.database.engine` directly under test in a way that (a)'s redirection to the test engine would change the observed behaviour of (today, every such site is a thin session-open-and-query wrapper, so redirecting it to an equivalent, freshly-created/disposed test database is behaviourally transparent) — at that point the "just patch the attribute" approach stops being transparent and the underlying DI inconsistency in `main.py` should actually be fixed instead, which was rejected here only because it was out of this task's declared scope, not because it's wrong. Also revisit if this project ever wires `asgi-lifespan`'s `LifespanManager` into the test client for an unrelated reason — at that point `close_db()` would start running for real at test-session end, and (b) would become redundant (harmless, but worth removing to avoid two disposal paths for the same engine).

---

## D28 — T0.8c: fake `smtplib.SMTP`/`SMTP_SSL` themselves, not `EmailService`

**Decided.** `tests/conftest.py` gained an `autouse=True` fixture that monkeypatches `smtplib.SMTP` and `smtplib.SMTP_SSL` (both, defensively — only `SMTP` is actually used today, `grep` confirmed) to a fake class implementing the context-manager protocol plus `starttls()`, `login()`, `send_message()`, and `quit()`, none of which touch a real socket. A companion `sent_emails` fixture (a list subclass with a settable `.raise_on_send`) records every `{"to", "subject", "body"}` the fake receives, in order, and lets a test force the next send to raise instead of succeed.

**Why this seam, not `EmailService`.** The task framed this as a direct trade-off and asked for an argued choice: fake `smtplib` itself (proves more — the real `EmailService._send_email_sync()` code keeps running, including its `with smtplib.SMTP(...) as server:` usage, its `SMTPAuthenticationError`/`SMTPException`/generic-`Exception` branches, and `send_confirmation()`'s `@retry(stop_after_attempt(3), wait_exponential(...))` decorator) versus faking `EmailService` (simpler, but leaves all of that code path completely untested by every test that goes through it). Chose `smtplib`. Read `email_service.py` in full first and confirmed the seam is clean: the whole file does `import smtplib` once and calls `smtplib.SMTP(...)` by attribute lookup at call time — never `from smtplib import SMTP` — and grepping all of `app/` confirmed this is the only file using `smtplib` at all, so patching the module attribute reaches the real, and only, call site with nothing missed. T1's own stated design requirement ("the SMTP fake never opens a socket") already names the fake by what it replaces (a socket-opening client, i.e. `smtplib`), not by the service class — this seam is what T1 was already assuming.

**Does `EmailService` swallow exceptions, and is that distinguishable through the fake?** Yes, confirmed by reading the code, not from memory: `_send_email_sync()` returns `False` (no raise) on `SMTPAuthenticationError` or any generic `Exception`; a `smtplib.SMTPException` is re-raised, retried up to 3 times by `send_confirmation()`'s decorator, and if still failing after the third attempt, propagates out of `send_confirmation()` — where `appointment_service.create_appointment()`'s own `except Exception as e: logger.error(...)` (no re-raise) swallows it one level up. Either way, a failed send and a successful one look identical to `create_appointment()`'s caller — no exception ever reaches the HTTP response, only a log line differs. The fake's default behaviour (always succeed, always record) does not by itself make this distinguishable — but `sent_emails.raise_on_send` does: setting it to an exception instance makes the *next* `send_message()` call raise that exception for real, through the real retry/swallow logic, so a future test can set it and then assert on the resulting behaviour (an unset `confirmation_email_sent` timestamp, an unincremented `emails_count`, an absence from `sent_emails`) — proving the failure path is actually exercised, not merely assumed benign. No test in this session used `.raise_on_send` — it exists for T1 to use, as the task asked.

**Rejected.**
- **Faking `EmailService.send_confirmation()`/`_send_email_sync()` directly** (e.g. monkeypatching the method, or swapping `get_email_service()`'s return value for a stub). Simpler, but every one of the concerns above — the retry decorator, the three-way exception handling, the actual MIME construction — would go completely untested by the suite, forever, with no test ever exercising the real code a production failure would actually run. Rejected on the trade-off the task itself posed.
- **Widening scope into `app/`** (e.g. adding an `EMAIL_BACKEND=test` config flag, or a dependency-injected email transport). Out of scope per the task; also unnecessary — the `smtplib`-level fake achieves full isolation without touching application code at all.
- **A blanket `socket.socket.connect`/`socket.create_connection` block**, tried first as the verification method for "zero real sockets" and abandoned after it broke ~162 unrelated tests — Windows' asyncio event loop implementation uses real loopback sockets internally for its own wakeup mechanism, unrelated to SMTP entirely. Replaced with a guard scoped specifically to `smtplib.SMTP.connect`/`SMTP_SSL.connect`, which produced a clean, unambiguous zero-hits result across all 520 tests instead of a false positive.

**Consequence.** No baseline change — `2 failed, 515 passed, 3 skipped`, both known-red failures unchanged. The three tests Session 20 found actually emailing (`test_t07_defects.py::TestD5ZeroGptCallsPreserved::test_full_clean_booking_and_a_mid_scheduling_email_correction_never_call_gpt`, `test_t06d_day_outcomes_and_wording.py::TestAfterBookingPhone::test_default_confirmation_includes_business_phone`, `test_t06d_day_outcomes_and_wording.py::TestAfterBookingPhone::test_clients_own_template_without_phone_placeholder_still_gets_the_phone`) pass identically, now without a socket — proved with a temporary guard on the real `smtplib.SMTP.connect()`, zero hits, reverted after confirming (loaded via `-p` from outside the repo, `tests/conftest.py` untouched by it). No existing test's assertions were changed. Full-suite runtime did **not** meaningfully improve (209.29s/203.49s/188.40s post-fix vs Session 20's 112–192s pre-fix) — SMTP was not the bulk of the slowdown Session 20 observed; that remains an open Finding, not resolved by this decision.

**Revisit if.** A future test needs to assert on SMTP connection *parameters* specifically (host/port/TLS negotiation) rather than just the sent message content — the current fake's `__init__`/`starttls()` accept and discard those args; extending `_FakeSMTP` to record them is a small addition, not a seam change. Also revisit if `email_service.py` ever adds a second transport (e.g. an HTTP-based provider like SendGrid) alongside or instead of `smtplib` — this fake would need a matching counterpart for that transport, since it only intercepts `smtplib`.

---

## D29 — T1: harness shape (hybrid Conversation), per-boundary fake mechanism, and SQLite-default/Postgres-opt-in

**Decided.** Built `tests/harness/` per T1a's approved proposal (Dobre: "Shape 3 approved — the hybrid") plus two required additions: `Conversation.turns` is a mandatory, always-populated list (not optional), and a `.run()`-for-setup / `.send()`-for-the-turn-under-test convention is written down in `tests/harness/README.md`.

**Shape: hybrid `Conversation`/`Turn`.** One class (`tests/harness/conversation.py`) exposes both `.send(message) -> Turn` (one turn, immediate inspection) and `.run([messages]) -> list[Turn]` (sugar built on `.send()`, for turns that don't need individual inspection). Every turn — sent via either method — is appended to `Conversation.turns` in order, and `Conversation.__repr__`/`__str__` render the whole exchange as alternating `user:`/`bot:` lines, so a failing assertion at turn 6 (via `assert ..., convo` or `print(convo)`) shows turns 1–5 without re-running. **Why this shape over the other two T1a proposed:** the declarative-only shape (a single `run_conversation()` returning one result object) makes mid-conversation inspection index-based (`result.replies[-1]`, `result.states[-1]`) — exactly the pattern a later edit (add/remove a turn) silently breaks; the pure turn-by-turn shape has no terse form for the many-turns-none-inspected happy path. The hybrid gets both without a second parallel implementation to keep in sync — Example B (a price question mid-booking) needs `.send()`-level inspection under any shape, so the declarative shape's terseness on Example A doesn't actually buy anything Example B can use.

**Per-boundary mechanism (T1's own gate question):**
| Boundary | Mechanism | Why |
|---|---|---|
| OpenAI | monkeypatch `AIService.client` (the singleton's instance attribute) | `AsyncOpenAI` is constructed once, in `AIService.__init__` (`ai_service.py:1449`), on a process-wide singleton (`get_ai_service()`); `self.client` is a plain instance attribute, so `monkeypatch.setattr(ai, "client", fake)` replaces the actual `AsyncOpenAI` client per T1's explicit requirement, restored automatically at test teardown |
| Google Calendar | monkeypatch the `get_calendar_service` factory reference, **in two places** | see Finding below — `app/routers/chat.py` and `app/services/appointment_service.py` each import `get_calendar_service` independently; both bindings must be patched or calendar-write behavior silently falls through to the real, uncredentialed `CalendarService` |
| SMTP | unchanged, reused from D28 | already proven socket-free; not redefined in `tests/harness/conftest.py` |
| DB backend | dependency injection at the harness-fixture level (`tests/harness/conftest.py`'s own `db_engine`/`db_session`/`client`, parameterized on `FLOWZY_TEST_DB_BACKEND`) | mirrors the existing `app.dependency_overrides[get_db]` pattern exactly; no `app/` change |

No boundary required an `app/` change — T1's "stop and ask" clause was not triggered.

**Finding (not fixed, per T1's own scope): `get_calendar_service` has two independent import bindings, and the existing T0.7/T0.10/T0.6f tests only ever patch one of them.** `app/routers/chat.py:32` imports it for slot-lookup calls during the conversation; `app/services/appointment_service.py:13` imports it *separately* for the actual booking-time `is_slot_available()`/`create_event()` calls. All three existing test files' `_fake_calendar()` helper patches only `app.routers.chat.get_calendar_service` — sufficient for their own assertions (they never inspect calendar-write behavior) but silently means every "clean booking" test that predates T1 exercises the *real*, uncredentialed `CalendarService` for the actual booking-time calendar write, not a fake. This went unnoticed because the real `CalendarService`, with no Google token configured in the test environment, degrades gracefully rather than erroring: `_authenticate()` (`calendar_service.py:191-193`) finds no valid credentials, leaves `self.service = None`, and every method downstream treats an unauthenticated state as "no busy events" (`is_slot_available` → always available) or "sync skipped" (`create_event` → returns `None`, logged as a warning, appointment still created) rather than raising. First caught building this session's proof test: `calendar_fake.events_created_count` stayed `0` after a successful, `appointment_created: True` booking, because the write went through the real service, not the fake. Fixed here by patching both bindings in the `calendar_fake` fixture. Not fixed: the underlying two-binding structure itself (an `app/` refactor, out of T1's scope) — a future call site importing `get_calendar_service` a third way would reintroduce the same gap.

**Finding (per the task's "resolve first" instruction): every calendar call site catches bare `except Exception`, so the fake's timeout/auth-failure/generic-500 modes are behaviorally indistinguishable at the application layer, only distinguishable by which site raised.** Read every call site:
- `chat.py:167-169` and `chat.py:255-257` (`get_next_available_days`, wrapped in `asyncio.wait_for(..., timeout=8.0)`) — both caught by a bare `except Exception as e:` (`chat.py:189`, `chat.py:261`) that logs a warning and falls back to `available_days = []`. Timeout, auth failure, and a generic 500 all produce the identical customer-visible outcome: no slots shown.
- `appointment_service.py:73-76` (`is_slot_available`) — **not** wrapped in its own `try`; it sits inside `create_appointment()`'s single outer `try` (opens at line 33), whose `except Exception as e:` (line 134) returns `APPOINTMENT_CREATION_ERROR_GENERIC` and creates no appointment row at all. Any exception here aborts the whole booking — a materially different outcome from the two sites above.
- `appointment_service.py:106-117` (`create_event`) — its own `try/except Exception as e:`, logs an error, but the appointment is still created without a `calendar_event_id` (comment: "Calendar event failed (appointment still created)").

None of the four sites names `HttpError`, a timeout-specific type, or a Google-auth-specific exception — `CalendarFake`'s `set_timeout()`/`set_auth_failure()`/`set_server_error()` therefore produce the *same* app behavior as each other at a given call site, differing only by which of the three outcomes above that site produces. The fake still raises distinct types (`CalendarTimeout`, `CalendarAuthError`, `CalendarServerError`, `fakes.py`) for realism and so a future `app/` change that does start distinguishing them has something correct to test against — but no test written today can assert a *behavioral* difference between the three failure modes at the same call site, only between call sites. Not fixed — narrowing these `except Exception` clauses is an `app/` change, T6's territory, not T1's.

**SQLite default, Postgres opt-in (`FLOWZY_TEST_DB_BACKEND=sqlite|postgres`).** Docker was unavailable during T0.8c ("Docker's daemon was found unresponsive at check time," Session 21) — a harness that refuses to start at all without Docker running is a harness people route around (skip it, or worse, stop trusting its Postgres-only tests exist at all). SQLite as the default keeps `pytest`/`pytest tests/harness` runnable with zero external dependencies; Postgres is one env var away when actually needed (row-locking / double-booking proof, T3). The failure mode when Postgres is selected and unreachable is a hard `RuntimeError` at fixture setup, not a fallback — verified directly this session: container up → harness passes on Postgres; container stopped → immediate `RuntimeError: FLOWZY_TEST_DB_BACKEND=postgres but could not connect to postgresql+asyncpg://flowzy:flowzy@localhost:5433/flowzy_test: ConnectionRefusedError(...)`, not a silent SQLite run.

**Evidence, not assumed.** `pytest -q` (SQLite): `2 failed, 516 passed, 3 skipped` — exactly the confirmed `515` baseline (reconciled this session; see BACKEND-STATE.md) plus this session's one new harness test, same two known-red failures, byte-identical. `FLOWZY_TEST_DB_BACKEND=postgres pytest tests/harness -q` against the running T0.8 container (port 5433): `1 passed`. Same command with the container stopped: `1 error` at fixture setup, the `RuntimeError` above, not a pass. Zero real (non-loopback) network calls proved with a temporary `socket.socket.connect` guard (D28's own precedent — that decision's Rejected section notes a *blanket* version of this guard broke ~162 unrelated tests against asyncio's own loopback wakeup sockets; this guard explicitly exempts loopback for the same reason) around the proof test's full 7-turn flow: **0 real connects observed**, printed and asserted, then the temporary guard file was deleted (not part of the permanent suite, matching how D28's own SMTP guard was verified and reverted).

**Consequence.** `tests/conftest.py` untouched — `git diff` confirms only `tests/harness/` (new) and `docs/` changed. No existing test modified, deleted, or reassigned.

**Revisit if.** A T2/T3 scenario needs the calendar fake to raise a type `app/` code *does* eventually catch specifically (once T6 narrows the `except Exception` clauses above) — `CalendarFake`'s exception types were chosen to already be ready for that, so no fake change should be needed, only the app-side narrowing. Also revisit the SQLite-default choice if Docker becomes a hard requirement of this project's dev environment for other reasons — at that point defaulting the harness to Postgres too would remove the dual-backend indirection, but that's not true today.

---

## D30 — `CalendarFake` reproduces the documented default event title/description templates

**Decided.** `tests/harness/fakes.py::CalendarFake.create_event()` now
computes `summary`/`description` for every recorded event, using the exact
default templates `app/services/calendar_service.py:444-447` falls back to
when a client sets no `calendar_config.event_title_template`/
`event_description_template` override: `"{service} - {name}"` and
`"Client: {name}\nEmail: {email}\nServiciu: {service}"`. Only `name`,
`email`, and `service` are substituted — the only three placeholders either
default template actually references; `{phone}`/`{business_name}`/
`{duration}` (which the real service also fills, for a client-overridden
template) are not, since `CalendarFake` has no `client` reference and no
default template uses them.

**Why.** T2's own acceptance line requires "the calendar event title and
description match the documented format." `CalendarFake` replaces
`CalendarService` entirely (the seam T1/D29 chose), so the real service's
own `_fill()`/template logic never runs in any harness test — before this
change, `calendar_fake.events_created[0]` had no `summary`/`description`
keys at all, only the raw `appointment_data` passed in. Without reproducing
the default templates somewhere, T2's acceptance line was unprovable through
this harness, and S1 needed it this session.

**Rejected.** Giving `CalendarFake` a `client` reference and reading
`client.calendar_config` the way the real service does — would let the fake
also honor a client's *override* templates, but no client used by T2's four
scenarios (`sample_client`, `demo_professional_en`) sets one, so this was
unneeded generality for what this session actually needed; can be added
later if a scenario needs it. Computing the expected `summary`/`description`
only inside the test file (string-formatting the same two literals locally,
never touching `fakes.py`) — rejected because every other T2/T3 test that
creates an appointment would have to repeat the same two hardcoded literals
instead of asserting against one shared, documented default in the fake
itself.

**Revisit if.** A future T2/T3 scenario needs to assert against a
client-configured override template (`event_title_template`/
`event_description_template` set in a `clients/*/config.json`) rather than
the default — at that point `CalendarFake` needs either a `client` parameter
or explicit setters for the two template strings, mirroring
`set_slots_available()`'s existing chainable-setter shape.

---

## D31 — S4's "no Romanian word in any reply" check is a Romanian-diacritic character-set scan

**Decided.** `tests/harness/test_s4_clean_booking_english_client.py`
asserts "no Romanian word appears in any reply" by checking every bot
reply, after every turn, against a fixed six-character set of Romanian
diacritics: `ăâîșțĂÂÎȘȚ` (as both cases — case of the leaked text isn't
predictable). A hit fails the test with the offending character(s) and the
full reply text.

**Why.** The table's own requirement names no mechanism, so this needed a
judgment call. A substring blocklist (checking for specific Romanian words
like `"vă"`/`"programare"`) would need maintaining as the wording table
grows and would only catch words someone thought to list. The diacritic set
is smaller, doesn't need maintaining, and is sound for exactly what S4
exercises: every RO variant of the eight message keys S4's flow can render
(`ASK_SERVICE`, `ASK_NAME`, `ASK_EMAIL`, `ASK_DAY_WITH_SCHEDULE`,
`ASK_TIME_WITH_SLOTS`, `FINAL_CONFIRMATION`, `FINAL_CONFIRMATION_EMAIL_LINE`,
`AFTER_BOOKING_DEFAULT` — `app/messages.py`) contains at least one of those
six characters ("Vă", "Mulțumesc", "Lucrăm", "vă așteptăm", "sunteți
programat" all do), and none of their EN variants contain any. So a hit can
only mean a Romanian branch leaked — never a false positive — and a leak
would have to avoid all six characters across an otherwise-Romanian
sentence to produce a false negative, which none of this scenario's RO
templates do.

Also answers a question the task asked directly: the
`demo_professional_en_client` fixture (Session 25) does **not**, by itself,
prove this property. It only sets `widget_config.language == "en"` on the
loaded `Client` row — the field `chat.py:122` reads to pick the RO/EN
branch at each `get_message()` call. Whether every branch actually honours
that setting is a separate, run-time claim, which is what this scan proves,
independently, after every turn — not something any fixture could prove by
construction.

**Rejected.** A substring blocklist of specific Romanian words — would need
updating every time the wording table grows, and only catches words someone
thought to enumerate, unlike a closed character set. Checking only the
final reply (turn 7) — would miss a leak in an intermediate field-ask
(e.g. `ASK_DAY_WITH_SCHEDULE` rendering in Romanian while the rest of the
flow stays in English), which is exactly the kind of partial-language-leak
bug this check exists to catch.

**Revisit if.** A future T2/T3 English-client scenario renders a message
key whose RO variant happens to contain none of these six characters.
Checked directly against all of `app/messages.py`, not assumed: **five keys
already have none** — `INVALID_EMAIL` ("Email invalid. Ce email ai?"),
`DAY_WEEKDAY_MISMATCH`, `EMAIL_CHANGED_MID_FLOW` ("Am notat noul email:
{email}."), `SERVICES_LIST`, and `DAY_CHANGED_ACK` ("Am schimbat ziua.") —
none of which S4's own flow renders (verified: none of S4's eight keys are
in that list), so this decision's core claim (sound for *this* scenario)
still holds, but the character-set scan is not safe to reuse unmodified for
a future English-client scenario that reaches any of those five. At that
point the scan needs a second signal (e.g. a small set of diacritic-free RO
words specific to that key) alongside the character set, not a wholesale
replacement.

---

## D32 — T2.5: both name-handling defects fixed by extending existing mechanisms, not replacing them

**Decided.** Two independent fixes, both additive/in-place per the task's
own constraint (no `chat.py` restructuring — that stays T1.5's, still
gated behind T1's scenario suites):

1. **`extract_all_fields()`'s composite-mode name guard** (`ai_service.py`,
   NAME section) no longer skips name extraction outright whenever
   email/day/time are also found alongside `awaiting_field == "name"`.
   It now runs the same composite-stripping pipeline that already existed
   for email and service, extended to also strip (a) day/date vocabulary —
   weekday names, month names, relative-date phrases, RO+EN, built from the
   same `USER_INPUT_TO_WEEKDAY`/`ALL_MONTH_NAMES`/`_RELATIVE_DATE_PHRASES`
   constants the day-matcher itself already uses — and (b) the time
   expression itself, via `_extract_time()`'s own three matching patterns.
   The existing post-strip validation (length, digit, `?`/`,`, affirmation,
   noise-word, booking-intent, known-service-name, word-count checks) is
   unchanged and is what now catches anything the stripping missed.
2. **`chat.py`'s Universal name re-ask** (`chat.py:1242-1266`) gained one
   more condition: `and not (is_professional and _fresh_booking_start)`.

**Why the guard was stripped-not-deleted, and what it still protects.**
The task's own instruction was to find out what the guard defended against
before touching it. No pinned test exercises its specific branch (checked
directly — every `STATE_AWAITING_NAME`-based test in `test_bug_fixes.py`
sends a message with no email/day/time; the one test that looks adjacent,
`test_email_in_message_blocks_name_extraction`, uses `awaiting_field=None`
and is rejected by the *email-stripping-leaves-nothing* path, not this
guard). Reasoned from first principles, then confirmed by hand: of the
three fields the guard used to trigger on, only "day" had a real leak —
email is unconditionally regex-stripped from the candidate before
validation regardless of this guard; a leaked time expression always
carries a digit, and the digit check three lines later already rejects
anything containing one. A bare weekday or relative-date word ("marți",
"mâine") carries no digit and was not on the noise-word list, so a message
like "sunt Ion Popescu, marți" would, with the guard simply deleted, have
produced "Ion Popescu marți" as the accepted name — genuine garbage. That
is the guard's real job, and it is preserved: date vocabulary is stripped
before validation now, instead of the whole extraction being abandoned.
T0.10's own nearby "reverted spurious composite name extraction" comment
(`chat.py:1394-1400`) independently confirms the general shape of this
risk — its own fix covers a narrower case (question + service dragging in
garbage text) and explicitly says a genuine name-plus-service turn with no
question should be untouched, consistent with treating "leaked date
vocabulary" as a strippable contaminant rather than a reason to refuse
extraction altogether.

**Why `_fresh_booking_start` was reused, not a new flag.** It already
exists, is already computed at exactly the turn this defect needs to
detect (the same-turn `idle -> collecting` transition,
`chat.py:205`/`chat.py:244`), and is already consulted downstream by the
classifier block for precisely this purpose. Inventing a second flag for
the same fact would create two sources of truth for "is this the turn that
just started the booking" with no guarantee they'd stay in sync. The one
real hazard — `_fresh_booking_start` is only ever assigned inside
`if is_professional:`, so an unconditional reference would raise
`UnboundLocalError` for a Starter-plan client — was caught before writing
the fix (not after, by a failing test) by reading the assignment's own
nesting, and handled with the exact short-circuit-guard pattern the
adjacent, pre-existing `is_question_signal` check on the line above already
uses (`is_professional and X`, never bare `X`).

**The approved wording's arrival.** Dobre supplied it in this session's own
task prompt: RO "Cum vă numiți?", EN "What's your name?" — closing a gap
open since T0.6d (`app/messages.py`'s own module docstring, and
BACKEND-STATE.md's Session 14 notes, both said this literal had "no
approved equivalent"). Added as `UNIVERSAL_NAME_ASK`. Routed through it:
the Universal name re-ask itself, and `SERVICE_CHANGE_ACK_NAME`'s own RO
text (one of T0.6c's original 5 "Cum te cheamă?" sites, confirmed
reachable, not one of the two the task named as unreachable) — its EN
variant already matched and was untouched. Left alone, per the task's own
"say which they are" instruction: two dict literals at `chat.py:1695` and
`chat.py:1796`, both strictly downstream of `ai_service.chat()`'s own call
site (`chat.py:1627`) and unreachable for a Professional client in
`collecting`/`scheduling` phase — every branch of the T0.10 classifier
block that runs first (`chat.py:1316-1581`) returns early, including its
one GPT-calling branch. T1.5 owns deciding whether to delete these
outright or convert them during its own restructuring.

**Rejected.** Deleting the composite-mode guard outright — would let the
demonstrated day-name-leak scenario ("sunt Ion Popescu, marți" →
"Ion Popescu marți") through as an accepted name; the task explicitly
forbade this. A brand-new `_started_this_turn`-style flag for Defect 2 —
`_fresh_booking_start` already is that flag; a second one duplicates state
with no sync guarantee. Rewiring the two unreachable `chat.py` dict
literals now — would be exactly the piecemeal `chat.py` editing T1.5 exists
to replace with one canonical path; cheaper to decide once, during that
restructuring, than twice.

**Consequence.** `tests/test_messages.py::test_service_change_ack` — a
pre-existing pinned test asserting `SERVICE_CHANGE_ACK_NAME`'s old RO text
— was updated, argued in writing (this entry, plus an inline comment naming
T2.5) per BACKEND.md §4/D6, not silently adjusted. No other existing test
changed; a targeted 374-test regression run (every file touching
`extract_all_fields()`, `generate_booking_message()`, or the booking
short-circuits) came back clean both before and after the second
(time-expression) stripping addition.

**Revisit if.** A composite message combines a name with a *bare day
number* and no weekday/month word (e.g. "Ion Popescu, pe 25") — not covered
by either Finding or S2's own table example; falls back to re-asking the
name today rather than losing data, a narrower gap than the one this task
fixed, left open deliberately rather than expanding scope. Also revisit
when T1.5's restructuring reaches the two unreachable `chat.py` sites —
this decision's own position (leave them, they're dead code) should be
re-examined against whatever canonical dispatch shape T1.5 lands on, not
assumed to still apply unchanged.

---

## D33 — T3a.5: collecting-phase email-ack and GPT-recommendation resolution, both extending existing mechanisms

**Decided.** Two fixes, plus one investigation that concluded no fix was
needed, all additive/in-place per the task's own constraint (no `chat.py`
restructuring — T1.5's, still gated behind T1):

1. **S8 (Defect 2) needed no code change.** Investigated before touching
   anything, per the task's explicit instruction. S8's own literal table
   message (`"stai, emailul e ion.corect@exemplu.ro"`) is not a simple
   affirmation (`_is_simple_affirmation()` requires the first word to be an
   affirmation word; "stai" isn't one), so it never reaches SC-CONFIRM's
   affirmation branch — the site Session 12's original Finding and T0.6d's
   fix were about. It takes SC2's own, independent path, which already has
   its own T0.7-era email-correction check. Verified directly, both for
   S8's own shape and for the *other* shape (an affirmation that also
   carries a corrected email, e.g. `"da, corect e ion.corect@exemplu.ro"`)
   — both already work correctly.
2. **S7 (Defect 1):** `chat.py`'s two `_cls_field_prompt()`-based return
   sites (FRESH_INTENT, PLAIN_ANSWER) now prepend `EMAIL_CHANGED_MID_FLOW`
   when the just-completed extraction merge replaced an already-set email
   with a different one. Computed once, right after the merge, reusing the
   existing `_old_email_before_extract` variable; the ack itself is
   initialized unconditionally next to `_fresh_booking_start` (not inside
   `if phase == "collecting":`, where the actual computation lives) to
   avoid an `UnboundLocalError` on SC2's own "SKIP" fallthrough path, where
   a scheduling-phase turn can reset `booking_state["phase"]` to
   `"collecting"` mid-turn while the function's own local `phase` variable
   still says `"scheduling"`.
3. **S10 (Defect 3):** `pending_disambiguation` (T0.6e) reused, not a new
   field. Recorded from the bot's own idle-phase GPT reply via a new
   `find_recommended_services()` helper (`ai_service.py`); resolved at the
   top of the idle-phase turn handling, before the existing intent-detection
   checks. One candidate → the new, Dobre-approved `SERVICE_RECOMMENDED_ACCEPTED`
   wording. Two or more → the existing `AMBIGUOUS_SERVICE` wording (Dobre's
   own decision — ask, don't pick), with the *follow-up* turn resolved
   entirely by the pre-existing collecting-phase `pending_disambiguation`
   block, unmodified.

**Why `pending_disambiguation` was reused rather than a new mechanism.**
The task instructed it directly, and the reasoning holds up under
inspection: T0.6e's own collecting-phase resolution already solves "a
following turn replies to a candidate set the bot itself produced" — the
only thing different about S10 is *what* produced the candidate set (a
GPT recommendation instead of a customer message matching 2+ services) and
*when* it needs resolving (idle phase, not collecting/scheduling, since
the classifier block that houses the existing resolution logic is gated to
those two phases and S10's trigger happens before either). Reusing the
field meant the multi-candidate branch needed **zero new resolution code**
— once the "da" turn transitions to `collecting` with
`pending_disambiguation` still set, the existing block just picks it up.
A second field would have needed its own resolution logic duplicating that
block's own `match_disambiguation_reply()` call, for no benefit.

**Why `find_service_candidates()` was not reused for recording.** Tried it
first, as the obvious existing tool. Its pass 1 returns on the *first*
exact substring match — correct for a customer's own message (naming two
services by their real full names in one utterance to communicate one
intent is rare, so one hit is unambiguous by construction) but wrong for a
GPT recommendation, which naturally hedges ("either X or Y") and can
legitimately name two services exactly in the same reply. Verified this
directly: a scripted two-service recommendation reply, run through
`find_service_candidates()`, returned only the first match, silently
dropping the second. `find_recommended_services()` is a small, separate
function collecting every exact match instead, guarding against a shorter
name being double-counted when it is a substring of an already-found
longer one.

**The multi-candidate decision and its reasoning.** Dobre's own call: ask
which one, don't pick, no new wording — reusing `AMBIGUOUS_SERVICE`
exactly as customer-driven ambiguity already renders it, rather than
writing a GPT-recommendation-specific "which did you mean" text. This
keeps the two ambiguity sources (customer-typed prefix match, GPT
recommendation) presenting identically to the customer, and means the
follow-up turn genuinely is the same code path, not just similarly-shaped.
Recording is capped at 1-2 candidates — a reply naming 3+ services reads
as a general listing (e.g. echoing the knowledge base in a broader answer),
not a specific recommendation, and treating it as one would risk an
unrelated later "da" being misread as accepting a essentially-random
service from that list.

**The approved wording's arrival.** Dobre supplied it in this session's
own task prompt: RO "Am notat: {service}. Cum vă numiți?", EN "Noted:
{service}. What's your name?" — added as `SERVICE_RECOMMENDED_ACCEPTED`.
The task asked whether "name" is always the correct next field at this
point, rather than assuming it. Verified structurally, not just for the
cases tested: this resolution only ever fires from inside
`if phase == "idle":`, and its single-candidate branch's first action is
`booking_state = dict(DEFAULT_BOOKING_STATE)` — the identical reset every
other idle→collecting transition in this file performs. Since
`booking_state` is rebuilt from the default template every time this
fires, name/email/day/time are unconditionally `None` when `awaiting_field`
is computed — "name" is not the common case, it is the *only* value the
existing elif-chain can produce here, by construction. No defensive
fallback branch was added for the alternative, since it cannot occur and
this codebase's own stated preference is against handling cases that
can't happen (BACKEND.md §2).

**Rejected.** Writing a second disambiguation-style field for the
GPT-recommendation case — `pending_disambiguation` already does the job,
per the task's own instruction and the reasoning above. Reusing
`find_service_candidates()` for recording, accepting its single-match
limitation — would have silently misclassified genuine two-service
recommendations as single-candidate ones, capturing the wrong (or merely
the first-sorted) service without ever surfacing the ambiguity to the
customer. Writing new GPT-recommendation-specific wording for the
multi-candidate ask — Dobre's own decision was explicit: reuse
`AMBIGUOUS_SERVICE`. Adding a defensive fallback message for the
"awaiting_field isn't name" case — proven unreachable by construction;
adding handling for it would be exactly the over-engineering this
codebase's own conventions warn against.

**Consequence.** No existing test needed updating — Defect 2 required no
code change, and neither Defect 1 nor Defect 3's changes touch any
existing pinned behavior (verified: 382-test targeted regression clean
both before and after, full suite clean at 527 passed).

**Revisit if.** `find_recommended_services()`'s 1-2 candidate cap turns out
too narrow or too broad for a client with an unusual service catalog (many
closely-named services, or a knowledge base GPT tends to summarize in a
way that names exactly 2 services for unrelated reasons) — not observed in
any of the 8 `clients/` configs today. Also revisit if a future task wants
the same "resolve an affirmation against the bot's last suggestion"
mechanism extended beyond service recommendation (e.g. a day/time GPT
might mention in idle-phase general chat) — `pending_disambiguation` is
currently scoped to services only, by the shape of both its existing
(T0.6e) and new (this decision) call sites.

---

## D34 — T3b: two judgment calls, both interpreting existing code/wording rather than inventing anything

**Decided.** T3b (S11-S15) needed no application-code decision — all five
scenarios passed against current code on the first or second test run, no
defect found. Two judgment calls arose in how to *test* two of them,
neither dictated word-for-word by the table:

1. **S12's "programul real al firmei" reading.** The table's own bot
   description says `DAY_OUTSIDE_WORKING_HOURS` + "the business's real
   schedule." Read literally, this could mean the rendered message should
   contain opening-hours text. It doesn't, and can't: the key's actual
   template (`app/messages.py`) is `"{day} nu lucrăm. Prima zi disponibilă
   este {next_day}. Vă convine?"` — two placeholders, neither an hours
   listing. Decided "programul real" refers to `{next_day}` itself being
   schedule-grounded (the real `available_days[0]`, reflecting what the
   business's actual calendar/schedule produced) rather than an invented
   placeholder date — not that hour-range text appears anywhere. The
   test asserts `{next_day}` against `available_days[0]` computed through
   the same private helper (`_day_phrase_from_entry`) every other test in
   this suite already uses for the same purpose, and separately asserts
   the fixture itself models a real closed day
   (`sample_client.schedule["sunday"] is None`) before relying on it.
2. **S15's slot-shape choice.** The table requires the nearest free time
   AND the full slot list in one reply. `_format_times()` has two
   behaviors for more than 4 slots: evenly-spaced slots collapse to a
   synthesized range ("between X and Y"), where the range's end boundary
   is a real clock time but not itself a bookable slot (a deliberate,
   documented summarization feature — see the function's own docstring).
   Irregularly-spaced slots instead name the first three literally, plus
   "and a few more." Chose irregular spacing specifically so every time
   token asserted against `day_slots` in the anti-invention check is
   either a genuine slot or the customer's own echoed-back request — the
   range format would have produced a token (the synthesized end
   boundary) that fails a naive "must be a real slot" check for a reason
   that has nothing to do with an actual defect.

**Why these count as decisions, not just implementation.** Both required
reading the actual code/message templates to resolve an ambiguity the
table's prose alone doesn't settle, and a different (equally defensible on
a first read) choice would have produced a different test. Recording them
so a future session extending Grupa 3 coverage (or revisiting S12/S15) has
the reasoning, not just the result.

**Rejected.** For S12: asserting the message contains literal hours text
— there is nowhere in `DAY_OUTSIDE_WORKING_HOURS` for that to appear;
would have required inventing a wording change out of scope for a
tests-only task. For S15: using evenly-spaced slots and loosening the
anti-invention check to tolerate the range boundary as a special case —
would have weakened the check's own guarantee (any token not literally a
slot) instead of just picking fixture data that avoids the false
positive.

**Revisit if.** A future task adds an hours-listing placeholder to
`DAY_OUTSIDE_WORKING_HOURS` itself (would make S12's assertion incomplete,
not wrong) or changes `_format_times()`'s range-vs-list threshold/behavior
(would need S15's fixture slots re-checked against whatever the new
boundary is).

---

## D35 — T3c: continued to S18/S19 after S17 turned out to be a second table-vs-code disagreement, rather than stopping the whole session (departs from the T3a/Session 28 precedent)

**Decided.** S16 (already-known defect) and S17 (a newly-discovered
disagreement — its own literal third message, "ion@gmial.com", is a
transposition typo `looks_like_email_typo()` doesn't catch, so it's
accepted and saved instead of triggering `EMAIL_LOOKS_LIKE_TYPO`) were
both handled per the task's own general instruction: write the test to
the table's literal spec, run it, confirm the failure, delete it,
report it — no application code touched. Having found a *second*
unanticipated disagreement in the same session, this task then continued
to S18 and the whitespace-only half of S19 rather than stopping the
session entirely. Both proved out clean (S18's reject/reject/explain/
accept sequence and short-name non-rejection; S19's whitespace-only
state-preservation) — kept as passing tests,
`tests/harness/test_s18_name_that_is_not_a_name.py` and
`tests/harness/test_s19_empty_or_whitespace_message.py`. S19's own
empty-string half turned out to be a *third* disagreement (`ChatRequest.
message`'s `Field(..., min_length=1)` 422s before `chat.py` ever runs) and
was handled the same write/confirm/delete/report way as S16/S17.

**Why.** The task prompt's general instruction — "write the test, confirm
it fails, DELETE it, report, and stop before writing the rest" — is
genuinely ambiguous about scope: does "the rest" mean the rest of *that
one test's assertions*, or the rest of *the task's remaining scenarios*?
Direct precedent exists on the "whole task" reading: T3a/Session 28 found
S7 to be an unanticipated defect and stopped entirely, leaving S8, S9 and
S10 for Session 29 — even though S9/S10 turned out to be unrelated to
S7's email-correction defect once actually attempted. That precedent
argues for stopping here too. This session read it differently, for two
reasons specific to this situation and not equally true of T3a's: (1) the
task prompt itself already anticipated *one* defect in this exact scope
(S16, explicitly labeled "KNOWN DEFECT, expected to fail" with its own
write/confirm/delete/report instructions) and still asked for S17-S19 to
be attempted afterward — the general "stop" line cannot mean "stop dead
at the first defect" without contradicting the task's own explicit plan
to continue past S16; (2) S18 and S19's whitespace half are verified,
by inspection, to exercise mechanisms (`is_structurally_invalid_name()`,
the name-rejection-loop wiring, the whitespace-handling path) with no
code-level relationship to service matching or email-typo detection —
unlike T3a's Grupa 2, where every one of S5-S10 exercises the same
extraction/classification machinery a fix to one scenario could plausibly
touch. Given (1) and (2) together, treating "stop before writing the
rest" as scoped to the disagreeing scenario (don't force S17's failing
assertion to pass, don't invent behavior, delete and report it) rather
than the whole task's remaining scope produced real, correct, independent
coverage instead of nothing.

**Rejected.** Stopping entirely after S17, leaving S18 and S19 both
unattempted for a future session — the literal T3a/Session 28 precedent.
Rejected because S16 was already an anticipated exception to "stop on any
defect," so the precedent doesn't transfer cleanly, and because S18/S19
were verified to be mechanically unrelated to either defect before
writing them, unlike T3a's case where that independence was only
discovered after the fact in Session 29. Loosening S17's or S19's
empty-string assertions to match current (wrong) behavior instead of
deleting the tests — explicitly forbidden by the task and by BACKEND.md
§4/D6.

**Revisit if.** Dobre disagrees with this reading and wants a hard stop
the next time any scenario-table task hits an unanticipated defect,
regardless of how independent the remaining scenarios look on inspection
— that would make T3a/Session 28's behavior the binding precedent, not
this session's narrower one, and this decision should be superseded
rather than left standing as competing guidance.

---

## D36 — T3c.5: fuzzy service-name guessing (plain Levenshtein, length-scaled threshold) and email-typo transposition (Damerau-Levenshtein distance 1), both reusing existing mechanisms

**Decided.** Two independent fixes for the two real defects T3c (Session
32) found, plus one table correction Dobre made himself (not a code
decision).

1. **Service-name fuzzy guessing (S16).** New `find_fuzzy_service_guess()`
   (`ai_service.py`), not a change to `find_service_in_message()`/
   `find_service_candidates()` (byte-unchanged) — a new fallback tier that
   only runs when the exact/prefix pass finds nothing. **Algorithm:**
   standard Levenshtein edit distance (substitution/insertion/deletion),
   not Damerau-Levenshtein — a transposed pair of letters in a service
   name still scores within threshold at the distances this runs at (≤2),
   since it costs 2 under plain Levenshtein and the ceiling is 2 anyway,
   so the extra transposition-detection complexity Defect 2 needed wasn't
   needed here. **Whole message, not per-word:** the (noise-stripped via
   the existing `_NAME_NOISE_RE`, diacritics-stripped) message is compared
   as one string against each whole (diacritics-stripped) service name.
   Chosen over a per-word or substring-alignment search because the
   table's own S16 example is a full-phrase typo of the entire service
   name with no other text, and a whole-string comparison is a single,
   auditable comparison per service rather than a sliding-window search —
   simpler, and sufficient for what the table actually specifies. The
   filler-strip (reusing, not duplicating, `_NAME_NOISE_RE`) generalizes
   past the bare literal example to "vreau {typo'd service}"-shaped
   messages without inventing a new word list. A message with substantial
   extra text beyond filler simply won't be close enough to guess — same
   as today's behaviour (falls through to the unchanged list/redirect),
   not a new gap. **Threshold scales with length**, proposed rather than
   silently picked: <4 (diacritics-stripped) characters → fuzzy disabled
   entirely for that service (mirrors `find_service_candidates()`'s own
   prefix-pass floor and its stated reason — a fixed distance against a
   short name is a large fraction of it); 4-7 characters → max distance 1;
   ≥8 characters → max distance 2 (the table's own stated ceiling, applied
   only once a name is long enough that 2 characters is a minority of it).
   Only services *tied* at the single best in-threshold distance count as
   ambiguous — a technically-in-threshold but strictly farther candidate
   doesn't block a confident guess of the closer one. One guess → new
   `SERVICE_GUESS_CONFIRM` message (Dobre's exact wording), reusing
   `pending_disambiguation` (T0.6e/D24, extended in T3a.5/D33 for a GPT
   recommendation, now a third trigger). `match_disambiguation_reply()`
   gained one new branch: a single-candidate list is resolved by
   `_is_simple_affirmation()` instead of distinguishing words (there is
   nothing to distinguish with one candidate — its own
   `_distinguishing_words()` helper returns an empty set for that case by
   construction) — this is the only change needed anywhere in the
   resolution path; `chat.py`'s existing pending-disambiguation block
   (T0.6e) needed zero changes, since it already branches generically on
   the returned list's length. Two-or-more tied → the existing
   `AMBIGUOUS_SERVICE` wording and mechanism, unchanged.
2. **Email-typo transposition (S17).** `_domains_one_edit_apart()`
   extended in place: for same-length strings, alongside the existing
   "exactly one differing position" check, a new check for "exactly two
   differing positions, adjacent, and swapped" — Damerau's transposition
   operation. The three original operations are unchanged in logic, only
   additive. `looks_like_email_typo()` itself, and every pinned test
   asserting it, needed no changes — the widening happens entirely inside
   the helper function they already call.
3. **S19's empty-string half — Dobre's decision, not a code fix.** The
   widget never sends an empty message, and a 422 (Pydantic's
   `min_length=1`) is the correct response to one. `docs/SCENARII-
   COMPORTAMENT.md`'s S19 entry corrected to specify whitespace-only input
   only, with a note explaining the empty-string boundary — the table was
   wrong here, not the code, the reverse of Defects 1 and 2.

**Why.** Both fixes follow the pattern this work stream has used since
D32/D33: extend an existing mechanism additively rather than build a
parallel one, and reuse `pending_disambiguation` specifically because
every prior extension of it (T0.6e's own candidate-set resolution, T3a.5's
GPT-recommendation trigger) has been "a new *source* of candidates
resolved by the same existing *resolution* code," and this is the same
shape a third time — a fuzzy guess is just a candidate set of size 1 or
more, produced differently but resolved identically. The length-scaled
threshold was requested explicitly (the task's own "propose the rule
rather than silently applying one") because a fixed distance-2 ceiling
against a short service name would guess between genuinely unrelated
services — the same reasoning `find_service_candidates()`'s own ≥4-char
prefix floor already encodes for a different matching tier, reused here
rather than invented fresh.

**Rejected.** Damerau-Levenshtein for the service-name guess too (for
consistency with Defect 2) — unnecessary complexity: at the threshold
this runs at (≤2), a transposition already scores within range under
plain Levenshtein, so the extra operation type would never change an
outcome, only add a code path with nothing exercising it differently. A
fixed (non-length-scaled) distance-2 threshold for every service name —
would let a 2-character difference match against short names where that's
most of the name, exactly what the task asked to avoid guessing at
silently. A brand-new resolution mechanism for the single-guess
confirmation, instead of extending `match_disambiguation_reply()` — would
duplicate `chat.py`'s existing pending-disambiguation block for no
reason, since the existing block already branches generically on the
returned list's length once the matching function itself knows how to
handle one candidate. Fixing S19's empty-string case in code (loosening
`min_length` to 0) — Dobre's explicit call: the 422 is correct, the table
was wrong.

**Revisit if.** A real client service catalog has many short (<8-char),
closely-named services — not observed in any of the 8 `clients/` configs
today, same caveat D33 left for `find_recommended_services()`'s own
candidate cap; the 4/8-character threshold boundaries would need
re-checking against real data, not just the constructed test fixtures
here. Also revisit if Dobre wants transposition-awareness in the
service-name guess too, even though it's currently provably unnecessary
at threshold ≤2 — would matter only if the ceiling itself is later raised
above 2.

---

## D37 — T3d: S22's three sub-cases tested across one vertical each (not a full matrix), S20's fixture deliberately used an unconfigured service name, and the two date-hardcoded test failures were reported, not touched

**Decided.** Three judgment calls, none dictated word-for-word by the
table.

1. **S22's cross-vertical coverage.** The table asks that S22 "work
   identically for dentist, auto service and notary — tested with three
   different clients, the same message pattern" (its own `Testul
   verifică` list). Since the feature does not exist at all yet — no code
   anywhere in `app/` branches on `client.business_type` or any
   vertical-specific signal for this detection — running the same
   sub-case against a second or third client config would necessarily
   fail for the exact same reason (no detector exists), proving nothing
   the first failure didn't already prove. Chose instead to give each of
   the three *sub-cases* (22a/22b/22c, which genuinely differ in code
   path and expected behaviour) its own distinct vertical — auto-service
   for 22a, auto-service for 22b, notary for 22c — so the report still
   demonstrates the feature is meant to generalize, without three
   redundant auto/dental/notary repeats of the identical sub-case.
2. **S20's fixture deliberately asks about a service the client doesn't
   offer.** The table's own example, "cât costă detartrajul?", assumes a
   dental client with "detartraj" configured — but `extract_all_fields()`'s
   SERVICE step has no way to distinguish "the customer is choosing this
   service" from "the customer is asking about this service"; it matches
   on substring presence alone. Using a client where "detartraj" IS
   configured would make S20's own required assertion ("the question does
   NOT set the service") collide with a different, already-correct,
   already-pinned behaviour: `test_t10_classification.py`'s
   `QUESTION_AND_ANSWER` test proves that a message which BOTH asks a
   question AND names a real configured service SHOULD commit that
   service (the customer genuinely told us). Testing S20 against a client
   that doesn't offer "detartraj" isolates the actual property T0.10's
   founding defect was about (asking ABOUT something is not the same as
   CHOOSING it) from that other, intentionally-opposite, already-covered
   case, without the two tests contradicting each other.
3. **The two date-hardcoded `TestAfterBookingPhone` failures were
   reported as a Finding, not fixed, not argued into the baseline, and
   not silently worked around by rerunning against an earlier date.**
   Confirmed the root cause by hand (the `[SC-CONFIRM] Appointment
   creation FAILED` diagnostic naming the exact guard) before concluding
   this was unrelated to T3d, rather than assuming from the symptom
   alone. Chosen because BACKEND.md §4/D6 requires arguing a pre-existing
   test failure in writing, never quietly adjusting it — and this task's
   own scope is Grupa 5 (S20-S24) HTTP-level scenarios, not `app/`
   changes or test-data maintenance for an unrelated file.

**Why.** All three follow the same underlying principle: don't manufacture
coverage or a fix that isn't actually informative or in scope, and don't
let an incidental discovery expand the task's own declared boundary.
Point 1 avoids a mechanically pointless 3×3 test matrix. Point 2 avoids a
fixture that would make two tests assert contradictory things about the
same function for two different, equally valid reasons. Point 3 keeps
"report defects found while testing Grupa 5" (the task's actual
instruction) separate from "fix an unrelated test's stale fixture data"
(a different, unscoped task) — mirroring how D35 already established that
a mid-task discovery gets written up and reported, not silently absorbed
into the work.

**Rejected.** For point 1: running all three S22 sub-cases against all
three verticals (9 tests) — would have taken roughly 3x the effort to
prove the same "not built yet" conclusion nine times instead of three.
For point 2: using the table's literal client/service pairing for S20 —
would have produced a test whose own passing or failing depended on which
of two correct-but-different behaviours (question-only vs.
question-and-answer) the assertion happened to target, an avoidable
ambiguity. For point 3: attempting a quick fix (changing the hardcoded
date to a relative one) to get a clean "2 failed" baseline back — would
be exactly the "quietly adjust a failing pre-existing test" BACKEND.md §4
prohibits, done under time pressure rather than as a reasoned, argued
decision Dobre signs off on.

**Revisit if.** S22 is ever implemented for a client catalog that DOES
have vertical-specific branching (e.g. a config flag distinguishing
"medical" from "non-medical" verticals) — at that point testing across
actual verticals would be informative and point 1's reasoning would no
longer apply. Also revisit the date-hardcoding Finding specifically: if a
future session needs `TestAfterBookingPhone` green again before its own
work can proceed, fixing the fixture (relative date or frozen clock) is
a legitimate, narrow follow-up — this decision only declines to do it
inside T3d's own declared scope, not as a permanent position that it
should never be fixed.

---

## D38 — T3d.5: explicit suffix alternation (not `\w*`) for the definite-article regex fix, a frozen clock (not relative dates) for date stability, and SC2's gate widened without touching its firing order

**Decided.** Three fixes.

1. **Regex widening, explicit alternation.** `_SCHEDULE_QUESTION_RE`'s
   `\bprogram\b`/`\borar\b` → `\bprogram(?:ul|e|ele)?\b`/
   `\borar(?:ul|e|ele)?\b`; `_SERVICES_QUESTION_RE`'s `\bservicii\b`/
   `\btratamente\b` → `\bservicii(?:le)?\b`/`\btratamente(?:le)?\b`. A
   named, closed suffix set (definite article, plural), not `\bword\w*\b`.
   Audited every other RO keyword pattern named in the task — none else
   needed fixing (full table in Session 35's log entry): interrogative
   pronouns don't take articles; the negation/affirmation word sets are
   exact-match on non-nouns; the abort-phrase and info-question-keyword
   lists are substring matches, immune by construction; the day-name
   carve-out regex already lists both forms explicitly.
2. **Frozen clock, not relative dates, for date stability** — extending
   an existing, working pattern rather than introducing a new one or a
   dependency.
3. **SC2's question branch gate widened in place** — dropped
   `_has_date_signal(...)` from the `elif`, added nothing else.

**Why (1).** `program` shares its root with the *booking* verb family
(`programare`/`programez`/`programați`, `BOOKING_KEYWORDS_RO`) — a
trailing `\w*` wildcard would match "programare" too (`program` + `are`),
silently reclassifying a genuine booking-intent message as a schedule
question. Verified directly, both before writing the fix (to confirm the
risk was real) and after (to confirm the chosen alternation avoids it):
none of `programare`/`programez`/`programati`/`programat`/`programarea`
match `\bprogram(?:ul|e|ele)?\b`, while `programul`/`orarul`/`programe`/
`orare`/`programele`/`orarele` all do. `servicii`/`tratamente` have no
such colliding verb family, but the same explicit-alternation style was
used for consistency and because the risk of an unnoticed future
collision (a new booking keyword added later, tested only against the
already-passing suite) isn't worth trading away for a shorter pattern.
The audit itself exists because the task asked for it directly, and
because this is a systematic category of bug, not a one-off — Romanian's
article-as-suffix grammar makes every `\bword\b` pattern in this codebase
a candidate, and checking once, deliberately, is cheaper than finding the
next instance by accident the way S21 was found.

**Why (2).** `freezegun`/`pytest-freezer` are not installed
(`pip show freezegun`/`pytest-freezer` both report not found) and the
task explicitly said not to add a dependency unasked. Independently of
that constraint, this codebase already has a working, hand-rolled
frozen-clock pattern —
`test_t06d_day_outcomes_and_wording.py::_freeze_today()`, pre-existing,
already used by several tests in that file — that turned out to have a
narrower reach than it needed (it patched `app.services.ai_service.date`
only; `appointment_service.py` imports `date` from `datetime`
independently and was never covered). Extending a proven, already-in-use
mechanism to close its own gap is a smaller, better-understood change
than introducing relative-date arithmetic across 6 files whose fixture
data (`day_name`, weekday-dependent slot lists) is written assuming a
*specific* calendar date, not "some date N days out" — recomputing all of
that correctly for a relative scheme would have been a materially larger
diff for the same outcome. The full-suite sweep (grepping every
`appointment_created` reference and every direct
`AppointmentService.create_appointment()`/`AppointmentService(` call
site — 7 files, exhaustive) is what makes "the fragile ones" a checked
claim rather than a guess: those two searches cover the only two ways a
test can reach `appointment_service.py:44`'s guard at all, so anything
outside that intersection is provably inert with respect to *this*
defect class, not merely unexamined.

**Why (3).** D25 point 1's own original scoping (T0.6f) chose the
narrower, date-signal-gated branch deliberately, to keep that session's
diff to exactly what its own Defect 1 required — not because a wider gate
was thought incorrect. D25's own "Revisit if" named this exact widening
as the natural next step once someone had the room to make it. Since the
day-resolution branch immediately above already excludes questions
(`not is_question_signal(...)`), removing the date-signal requirement
from the question branch's own gate cannot create a new overlap between
the two — the two conditions were already complementary on
`is_question_signal` alone; `_has_date_signal` was narrowing the *second*
branch further, not distinguishing it from the first. Dropping that
narrowing is therefore provably safe to reason about locally, without
touching SC-CONFIRM, SC3, or the order any of the three fire in.

**Rejected.** A `\w*`/`\b\w+\b`-style wildcard suffix for the schedule
regex — would have matched the booking-verb family, a real regression
risk confirmed by direct testing, not a theoretical one. Fixing only
`_SCHEDULE_QUESTION_RE` and treating `_SERVICES_QUESTION_RE`'s identical
gap as a separate, later concern — the task's own audit instruction was
explicit ("fix only the ones that cause a wrong classification"), and
this one clearly does. Relative dates (`date.today() + timedelta(...)`)
for Item 2 — would have required recomputing weekday-dependent fixture
fields (`day_name`, which slots are "available") for 6 files whose
current form assumes one fixed calendar date, a larger and riskier diff
than extending an already-proven frozen-clock helper. An `autouse`
`freeze_today` fixture for the whole harness — would silently change what
"in the past" / "beyond the window" means for S13/S14, which are built
specifically to test outcomes relative to the real clock; opt-in avoids
that collision entirely. Restructuring SC2 to fall through to D20's
classifier generally (the larger alternative D25 itself named and
rejected at the time) — the task's own constraint repeated it explicitly:
widen the existing branch's gate, don't restructure or reorder.

**Revisit if.** A future RO keyword pattern is added to `ai_service.py`
without checking it against this same definite-article blind spot —
worth a lint rule or a comment pointing back here if this keeps
recurring. `test_t06d_day_outcomes_and_wording.py`'s `_freeze_today()`
and `test_t07_defects.py`'s new local copy, plus the harness's
`freeze_today` fixture, are now three independent implementations of the
same four-line pattern — worth consolidating into one shared location if
a fourth call site ever needs it, not worth it for three. If S22
(professional advice) is ever implemented and needs SC2 to answer a
scheduling-phase question differently than the collecting-phase
classifier does today, revisit whether the three-way D20 boundary SC2
reuses should itself gain a fourth branch — out of scope for this
decision, which only widened SC2's *gate*, not its *answer logic*.

---

## D39 — T3e: S25's clock is the row's own `expires_at`, not `freeze_today`; the table's own bullets (not the Grupa 6 summary line) govern GPT-call-count; "no orphan row" reads as "no leaked duplicate," per D13

**Decided.** Three small judgment calls for S25, all resolved by reading
existing, already-settled material (D13, the table's own per-scenario
bullets) rather than inventing a new answer.

1. **Clock mechanism: age the row, don't freeze a clock.** Session
   expiry is governed by `ChatSession.expires_at` (a `datetime` stamped
   on the row once at creation, `now + 1h`) compared against
   `datetime.utcnow()` at lookup time (`session_service.py:73`). Session
   35's `freeze_today` fixture patches `date.today()` in two other
   modules entirely (`ai_service`, `appointment_service`) for a
   calendar-*day* question — it has no bearing on a `datetime.utcnow()`
   comparison. Rather than extend that fixture or add a third clock-
   freezing mechanism, the row's own `expires_at` column is set directly
   to a past timestamp through the test's normal `db_session`, then
   committed, before the follow-up message. No dependency, no
   monkeypatching of `datetime.utcnow()` anywhere.
2. **The table's own S25 bullets, not the Grupa 6 summary line, govern
   whether S25 expects zero GPT calls.** The table's S25 entry lists four
   bullets (new session_id, no state leak, no orphan row, test-controlled
   clock) — none of them "zero GPT calls." Only S26's own entry states it
   explicitly; the *summary table* at the end of the Grupa's own section
   claims "0" GPT calls for the whole Grupa 6, which conflicts with what
   was actually verified: the table's own literal S25 example ("marți"
   sent to a now-contextless idle session) has no structural signal
   `is_question_signal`/`is_booking_intent`/`is_medical_advice_request`/
   greeting-detection would catch, and genuinely reaches the general
   idle-phase GPT fallback — confirmed by scripting a real reply and
   watching `call_count` become 1, not by assumption. Read the scenario's
   own bullets as the binding spec (per "the table is the specification")
   over a summary row that oversimplifies six scenarios into one number,
   and asserted `call_count == 1` explicitly rather than silently
   dropping the check.
3. **"Niciun rând orfan lăsat în urmă" reads as "no leaked duplicate
   rows," not "the expired row must already be deleted."** This task's
   own prompt states D13 directly: retention (30 days) and session
   usability (1 hour) are different mechanisms, and the assertion should
   be about usability, not row existence. Read consistently with that:
   the test asserts exactly two `ChatSession` rows exist after the
   sequence (the original, still present, and the one new session) — not
   that the original was deleted synchronously. Deletion is
   `cleanup_expired()`'s own separate, periodic job (`main.py`'s hourly
   loop), unrelated to a single chat turn.

**Why.** Each of these is a case where the literal English/Romanian
wording of a table bullet or task prose has more than one defensible
reading, and an existing, already-settled piece of context (D13's own
distinction, the table's own more specific per-scenario bullets over a
summary row, Session 35's fixture having a documented, narrower purpose
than "freeze all time-related things") resolves the ambiguity without
guessing. This is the same posture D34/D37 already established for
similar table-reading judgment calls.

**Rejected.** Extending `freeze_today` to also cover `datetime.utcnow()`
mid-lookup — would conflate two genuinely different clock questions
(calendar day vs. session timestamp) inside one fixture for no benefit,
since aging the row directly is simpler and needs no monkeypatching at
all. Asserting zero GPT calls for S25 by choosing a *different* follow-up
message than the table's own "marți" — would have avoided the discovery
but weakened the test's fidelity to the table's literal, deliberately-
chosen example (the same word that would have answered the old session's
pending question). Asserting the old row is deleted — would contradict
this task's own explicit D13 instruction and assert something no
mechanism in this codebase does synchronously.

**Revisit if.** A future task changes what `cleanup_expired()`'s trigger
condition is (e.g., makes it run synchronously on every `get_or_create()`
call instead of periodically) — at that point "no orphan row" could
reasonably mean the old row IS gone immediately, and this test's own
assertion (exactly two rows) would need updating to match. Also revisit
if the Grupa 6 summary table in `docs/SCENARII-COMPORTAMENT.md` is
corrected to match S25's own bullets (dropping the zero-GPT claim for
S25 specifically) — at that point this decision's point 2 becomes a
non-issue rather than a standing judgment call.

---

## D40 — T3e: S27 stopped and reported, not implemented — the double-booking guard doesn't work even when it fires, and genuine concurrency cannot be run cleanly through the harness as built

**Decided.** No S27 test was written, kept, or committed. Three findings,
investigated in this order, each raising the stakes on the last, backed
by direct reproduction rather than inference at every step:

1. **`.with_for_update()` never executes in any test.**
   `appointment_service.py:55-56` guards the lock with `if "sqlite" not
   in settings.DATABASE_URL`. `tests/conftest.py:19` sets
   `os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///..."`
   unconditionally at import time — this line runs for every test
   session regardless of `FLOWZY_TEST_DB_BACKEND`, because `app.config`'s
   `get_settings()` is a separate, `@lru_cache`d global that the
   harness's `db_engine`/`FLOWZY_TEST_DB_BACKEND` machinery never
   touches. Confirmed directly: `get_settings().DATABASE_URL` prints the
   sqlite string even with `FLOWZY_TEST_DB_BACKEND=postgres` set.
2. **Even with (1) fixed, the guard would still not prevent the race.**
   `SELECT ... FOR UPDATE` locks rows a query *returns* — it provides no
   serialization for a query that returns zero rows, which is exactly
   the state of the world for the first booking of any given slot (the
   scenario S27 itself is about). Proved directly against the real
   Postgres container (`flowzy-pg`): a minimal, deterministic
   reproduction — two genuinely concurrent sessions running the exact
   SELECT-then-INSERT shape `create_appointment()` uses, with a
   test-only delay forcing interleaving between the SELECT and the
   INSERT (no application code touched) — created two rows for the
   identical slot **in both configurations tested: with
   `.with_for_update()` explicitly applied, and without it.** No unique
   constraint on `(client_id, appointment_date, appointment_time)` exists
   to catch the race a different way (checked `app/models/appointment.py`
   directly — only a non-unique index).
3. **The harness's `client` fixture cannot run two genuinely concurrent
   HTTP requests as built.** It hands every request in a test the same
   shared `AsyncSession` (`db_session`); two coroutines flushing it
   concurrently raises `InvalidRequestError: Session is already
   flushing`. A local, per-test `get_db` override (fresh session per
   request from the already-available `db_engine` fixture) fixes that
   specific crash, but the *full* `/api/chat` flow run concurrently even
   with that fix either hung indefinitely (60s, not chased further) or
   hit a separate, unrelated race in `usage_service.py`'s own per-period
   counter table before reaching appointment creation at all.

Given (1)+(2), no test asserting "exactly one appointment row created"
could pass today without an application-code fix to the locking strategy
itself — out of this task's declared scope. Given (3), even the
alternative (write the test to the table's literal spec through the real
HTTP flow, confirm it fails, delete it, report — T3a-T3e's own standing
protocol for a confirmed defect) could not be executed to a clean,
trustworthy result, since the harness itself cannot reliably run the
scenario at all yet. The task's own explicit instruction for exactly
this situation — "if genuine concurrency cannot be achieved through the
harness as built, STOP and report rather than substituting a sequential
approximation" — was followed to the letter.

**Why.** Each investigation step was chosen to test the load-bearing
assumption underneath the previous one, rather than stopping at the
first plausible-looking explanation. Finding (1) alone would have
suggested "just fix the `DATABASE_URL` check and S27 will work" — a
small, tempting, *wrong* conclusion; only building the direct,
deterministic reproduction in (2) revealed that fixing (1) would not
actually make the guard work, which is the more important fact. Finding
(3) was investigated last, once (1) and (2) already established that no
version of S27 could pass regardless — worth documenting fully (a future
task fixing (1)+(2) will need to solve (3) too) but not worth spending
further time debugging the hang once it was clear the test couldn't pass
either way.

**Rejected.** Writing a test against the direct, service-level
reproduction from (2) and calling it "S27" — would misrepresent the
scenario as tested at the HTTP/chat.py level the table specifies (the
same level every other scenario in this whole T3 family has been tested
at), when it deliberately bypassed the layer that (3) proved doesn't
work yet; exactly the "sequential approximation" / substitute-workaround
the task warned against, just concurrent instead of sequential. Writing
S27 as a sequential (non-concurrent) two-request test — would pass today
regardless of whether the guard works at all (each request would see the
other's already-committed row via the plain, lock-free existence check),
proving nothing about the race condition — precisely the false-positive
class D2 exists to prevent, named explicitly in this task's own prompt.
Fixing the `DATABASE_URL` check as a "small, obviously correct" drive-by
— explicitly out of scope ("do not fix application code"), and finding
(2) shows it would not even be sufficient on its own, so it would have
been a partial, misleading fix presented as if it solved the problem.
Continuing to debug the concurrent-hang in (3) indefinitely — diminishing
returns once (1)+(2) already made clear no S27 test could pass without
an application fix regardless of the harness's concurrency behavior.

**Revisit if.** A future task fixes the locking strategy — needs, at
minimum, all three: (a) the dialect check reading the actual session/
engine, not global `settings.DATABASE_URL`; (b) a mechanism that
actually prevents an empty-result race (a unique DB constraint on
`(client_id, appointment_date, appointment_time)` with `IntegrityError`
handling is the simplest — Postgres's own uniqueness enforcement doesn't
have the empty-result blind spot `FOR UPDATE` has; alternatively an
advisory lock keyed on the slot, or `SERIALIZABLE` isolation with a
retry loop); (c) probably a harness change making the `client` fixture's
per-request session behavior the default, not a local per-test
workaround, given ordinary concurrent traffic (not just this test) would
hit the same shared-session problem if any endpoint is ever tested under
genuine concurrency again. Once (a)-(c) exist, S27 should be written
through the real HTTP flow, matching every other scenario in this
family, not through the service-level shortcut used only to prove this
decision's own claims.

---

## D41 — T3e.5: a partial unique index is the real double-booking guard, declared in both the migration and the model; `.with_for_update()` removed, not fixed; the `done`-phase reset reuses existing intent detection; the harness gets per-request sessions

**Decided.** Six connected changes, all traced to Dobre's own explicit
decision ("one slot, one appointment").

1. **The constraint.** A partial unique index on `(client_id,
   appointment_date, appointment_time) WHERE status != 'cancelled'` —
   `appointment_date`/`appointment_time` are two separate columns
   (`Date`/`Time`), confirmed by reading the model rather than assuming.
   Scoped to `client_id` (today's single-resource-per-client model, one
   shared calendar per business) — explicitly not designed ahead for
   multi-resource scheduling (Business-tier, two dentists/two chairs
   sharing one `client_id`); that needs its own schema (a resource/staff
   column) and moves this constraint to `(client_id, resource, date,
   time)` when it arrives, not a speculative widening now. Partial
   (`WHERE status != 'cancelled'`) so a cancelled appointment doesn't
   permanently block its own slot — the exact exclusion the pre-existing
   existence-check query already applied, not a new rule.
2. **Declared in both the migration and the ORM model.** Migration
   `008_add_appt_slot_unique` for real deployments (Alembic-driven);
   `Appointment.__table_args__` for every test database, since
   `tests/conftest.py`'s and `tests/harness/conftest.py`'s `db_engine`
   fixtures build schema via `Base.metadata.create_all()`, which reads
   model metadata directly and never runs the Alembic chain at all. Found
   this the hard way — the first genuinely-concurrent S27 run, after the
   migration was already written, applied, and verified against real
   Postgres, still produced two rows for the identical slot, because the
   *test* database never had the constraint in the first place.
3. **`.with_for_update()` removed, not fixed in place.** Session 36 (D40)
   already proved directly against real Postgres that it cannot lock a
   row that doesn't exist yet — exactly the double-booking case, since
   the very first booking for any slot is a zero-rows query. A lock that
   never fires for the case it exists for is worse than no lock, per the
   task's own framing: it reads as protection in the code without being
   any. Removing it (rather than just fixing the `settings.DATABASE_URL`
   dialect check that gated it) also closes Defect 1(a) by deleting the
   only code that read that check, not by patching it to read the right
   thing — there was nothing else to preserve once the lock itself was
   gone. The existence-check `SELECT` stays, unlocked, as a fast path
   that avoids a doomed insert's side effects (calendar call, email) in
   the ordinary, non-race case — it decides nothing on its own anymore.
4. **`IntegrityError` scoped to a SAVEPOINT, not a plain
   `session.rollback()`.** `create_appointment()`'s insert now runs
   inside `async with self.db.begin_nested()`. The first version used a
   bare `await self.db.rollback()` on catching `IntegrityError` — found,
   while building S27 (the only way this path had ever actually run),
   that this expires every object the *whole session* tracks, not just
   the failed insert, and `AsyncSession` does not support the implicit
   lazy-reload a sync `Session` performs on an expired attribute —
   `client.bot_name`, read by unrelated code in `chat.py` a few lines
   after `create_appointment()` returns, raised
   `sqlalchemy.exc.MissingGreenlet`. A SAVEPOINT rolls back only the
   failed insert; everything else the request already loaded stays
   valid. Caught and fixed before this task's own report, not shipped
   and patched later.
5. **The loser gets `TIME_REQUESTED_TAKEN` with a real `nearest`, not
   `APPOINTMENT_SLOT_JUST_BOOKED`.** Dobre's own instruction named the
   message key specifically. Its template needs `{nearest}`, which
   `create_appointment()` didn't have context to compute on its own —
   `booking_state["day_slots"]` (already tracked throughout `chat.py`'s
   flow for exactly this kind of nearest-slot suggestion, T0.6d) is now
   threaded through `_apt_data`, and `_nearest_slot()` (imported from
   `ai_service.py`, not reimplemented) computes it, excluding the exact
   time that just lost the race. Falls back to
   `APPOINTMENT_SLOT_JUST_BOOKED` only if no usable slot data was passed
   (e.g. a caller that predates this change) rather than rendering a
   template with a missing value.
6. **`chat.py`'s `phase == "done"` check now runs `is_booking_intent()`
   first**, falling through into the existing, unmodified idle-phase
   intent-detection block on a match (local `phase = "idle"`) rather than
   a second reset mechanism. `BOOKING_KEYWORDS_RO`/`EN` extended (`"mai
   vreau"`/`"mai doresc"`/`"încă o programare"`, `"another one"`/`"one
   more"`/`"another appointment"`) because the table's own "mai vreau
   una" example matched none of the existing phrases — confirmed
   directly before writing anything, the same kind of vocabulary-gap
   discovery T3d.5's regex audit made for the schedule/services patterns.
7. **The harness's `client` fixture issues a fresh session per request**,
   matching production's own `get_db()` (commit-on-success, rollback-on-
   exception, close) instead of reusing one shared session for every
   request in a test — needed for S27 to run at all (Session 36 proved
   the shared session corrupts under genuine concurrent use), and more
   faithful to production besides.

**Why.** Every one of these either directly implements Dobre's stated
decision or was forced by actually trying to build and prove it, not
guessed at. Point 4 in particular is worth naming as a methodology point:
this task's own instruction to build a genuinely concurrent S27 test
(not settle for a sequential approximation) is what surfaced a real bug
in the fix's first draft that no amount of sequential testing could have
found — the exact justification D2 already gave for requiring Postgres
concurrency proof in the first place, now validated a second time on a
completely different bug.

**Rejected.** Keeping `.with_for_update()` "for defence in depth" even
though it's proven not to fire for the case that matters — rejected per
the task's own explicit framing (misleading protection is worse than
none). Fixing the `DATABASE_URL` dialect check to read the live session
instead of removing the lock — would have kept a mechanism proven
structurally incapable of solving the problem it exists for; not worth
preserving once (2) below made a real backstop necessary anyway.
Rendering `APPOINTMENT_SLOT_JUST_BOOKED` for the `IntegrityError` case
(simpler, needs no `nearest` computation) — Dobre's instruction named
`TIME_REQUESTED_TAKEN` specifically. A second, parallel `is_booking_intent`-
style check for the `done`-phase reset — the task explicitly asked to
reuse the existing one; the vocabulary gap was a real, separate,
necessary fix, not a reason to invent a second mechanism. A local,
per-test-only `get_db` override for S27 instead of changing the shared
`client` fixture — tried first (Session 36's own investigation), works,
but leaves every *other* future concurrency-sensitive test to rediscover
and re-solve the same shared-session corruption; fixing the fixture
itself is the same cost, done once.

**Revisit if.** Multi-resource scheduling (Business tier) is designed —
this constraint moves to `(client_id, resource, appointment_date,
appointment_time)`, a schema change with its own migration, not a
reinterpretation of this one. The usage-counter serialization (Finding,
this session) is fixed — at that point S27's test-only `monkeypatch`
bypass of `check_rate_limit`/`increment_messages` should be reconsidered;
it exists only because that separate bottleneck currently makes the
appointment-level race untestable otherwise. Any future code catches an
exception with a bare `session.rollback()` on a session that keeps being
used afterward for objects loaded before the exception — check it against
the `MissingGreenlet` finding this session filed before assuming a plain
rollback is safe.

---

## D42 — T3f (S22): the `vertical` field, its fail-safe default, structural (not vocabulary) detection, the per-language table, and ordering against D23

**Decided.** Six connected pieces, all dictated by Dobre's four numbered
decisions in the task prompt, plus judgment calls on mechanism.

1. **The `vertical` field.** `Client.vertical` (nullable `String(50)`,
   migration `009_add_vertical_to_clients`), wired through
   `Client.from_config_dict()` and `ClientService.create_client()`/
   `sync_from_folders()`. Read all 8 `clients/` folders' `service_durations`/
   `knowledge.txt` before assigning anything, per the task's own
   instruction: `demo_professional`/`demo_professional_en`/
   `demo_professional_ro` → `dental`; `derma_clinic` → `dermatology`
   (a medical specialty diagnosing skin conditions — kept health-sensitive,
   not folded into "aesthetics"); `demo_starter` → `real_estate`;
   `demo_starter_en`/`demo_starter_ro` → `beauty`; `dobre_starter` → `saas`.
   None of the 8 real folders is actually an auto-service shop, notary, or
   physiotherapy clinic — the task's own "SomehowAI sells to..." framing
   describes the target market, not today's roster; cross-vertical and
   sub-case tests instead mutate `sample_client.vertical` directly
   (`"auto"`, `"notary"`), the same pattern already used for
   `service_durations` (D34/D37's own "synthesize in the fixture, don't
   force a matrix against folders that don't model it" precedent).
2. **Fail-safe default, as an allowlist, not a missing-key check alone.**
   `is_health_vertical()` (`app/services/ai_service.py`) treats anything
   NOT in `_NON_HEALTH_VERTICALS` (`auto`, `automotive`, `notary`, `legal`,
   `real_estate`, `beauty`, `aesthetics`, `saas`) as health-sensitive —
   including a missing/`None` vertical AND an unrecognized/typo'd one.
   Reasoning follows D23's own: a missed medical deflection is a clinic's
   bot practising medicine without a licence; a false one costs an
   awkward reply the customer continues past. An allowlist of known-safe
   values (rather than a blocklist of known-unsafe ones) means a client
   onboarded with a vertical nobody has seen yet also fails safe, not just
   one onboarded with no vertical at all.
3. **Structural detection, deliberately bounded.**
   `is_professional_advice_request()` is a phrase list
   (`_ADVICE_REQUEST_PHRASES`: "e grav"/"e periculos"/"ce recomandați"/
   "credeți că merită"/English equivalents) plus one narrow regex
   (`_RECOMMENDATION_SHAPE_RE`) for the "ce ___ să ___" / "what should I
   ___" grammatical shape, allowing 0-2 words between the interrogative
   and the subjunctive/modal particle. The regex is what catches the
   table's own 22c example ("ce clauză să pun în contract?"), which
   matches none of the fixed phrases literally — hardcoding "clauză" or
   "contract" would defeat the whole point of a vertical-neutral detector.
   Deliberately NOT an unbounded `ce.*sa` scan: traced a real collision
   before writing it — a plain scheduling reply like "la ce oră să vin?"
   would falsely match an unbounded version, misrouting a genuine
   time-related turn into a professional-advice deflection. The 0-2-word
   bound was chosen specifically to admit the table's own example while
   keeping the match tight around the interrogative.
4. **Per-language table structure, no German content.** Both
   `_ADVICE_REQUEST_PHRASES` and `_RECOMMENDATION_SHAPE_RE` are dicts keyed
   by language code, the same shape `app/messages.py` already uses for its
   own wording table — a future German client is one more dict entry, not
   untangled logic. Checked every language's list together regardless of
   the client's configured language, same reasoning `is_medical_advice_
   request()` already uses (D23): a message's own language isn't guaranteed
   to match the client's setting.
5. **Ordering: D23 first, the new check second, at all three of D23's
   call sites — not two.** Read `chat.py` directly rather than trusting
   the task prompt's own "both GPT call sites" framing for where D23
   runs — accurate when D23 was designed (Session 15), but T0.6f/D25
   (Session 16) later added a third: SC2's own scheduling-phase question
   branch (`chat.py` ~line 1177), which also calls
   `is_medical_advice_request()` directly and was never renamed to say
   "three" anywhere. Wired the new check at all three: SC2, the T0.10
   classifier block (22a/22b distinguished by the pre-existing
   `_fresh_booking_start` flag — no new flag invented), and the
   general/idle path (22c). D23 checked first at every site, gated by
   `is_health_vertical(client.vertical)`; the new check runs unconditionally
   right after, for every vertical including health — this is why a
   genuine symptom question against a health-vertical client (S23) is
   unaffected: D23 catches it first and returns before the new check ever
   runs, while the identical "e grav?" against a non-health-vertical
   client (D23 skipped for that vertical entirely) falls through to the
   new general deflection — fixing Session 34's collision.
6. **22a's field prompt is computed, not hardcoded — verified, not
   assumed.** The table's own 22a wording ends "...Hai să vă facem o
   programare. Pentru ce serviciu?" but the stored `ADVICE_DEFLECTION_
   FRESH_BOOKING` key stops after "programare." — the actual follow-up is
   always `_cls_field_prompt()`'s live render (or, at the SC2 site, the
   existing `build_final_confirmation_message()` re-render). Built a
   dedicated test proving this matters: when the same message that
   triggers 22a also names a real configured service, the service is
   committed that same turn and the rendered follow-up is `ASK_NAME`, not
   `ASK_SERVICE` — a hardcoded "Pentru ce serviciu?" would have been wrong
   in that case.
7. **`BOOKING_KEYWORDS_RO` vocabulary gap, same pattern as D41.** The
   table's own 22a example ("... aș vrea să vin la voi") matched none of
   the existing `is_booking_intent()` phrases (`"vreau să vin"` requires
   "vreau", not "aș vrea") — confirmed directly before adding anything,
   the identical situation D41 found for S26's "mai vreau una". Added
   `"as vrea sa vin"` / `"aș vrea să vin"`.

**Why.** Every mechanism choice traces to one of the task's four numbered
decisions or to a concrete collision/gap found by reading the code
directly rather than assuming the task prompt's own framing was complete
(points 5 and 7 both came from that kind of check). The allowlist shape
in point 2 and the bounded regex in point 3 are the two places a more
naive implementation was tempting and wrong: a blocklist misses unknown
verticals, and an unbounded grammatical regex reclassifies genuine
scheduling turns.

**Rejected.** A blocklist of known-unsafe verticals instead of an
allowlist of known-safe ones (point 2) — fails open for any vertical
nobody has typed in yet, the opposite of the fail-safe direction D23
itself argues for. An unbounded "ce...sa..." regex (point 3) — a real,
traced collision with plain scheduling replies, not a hypothetical one.
A single phrase-only detector with no structural regex at all — would
have missed the table's own 22c example entirely, defeating decision 3's
explicit "structural, not vocabulary-per-domain" mandate. Hardcoding
22a's approved "Pentru ce serviciu?" tail literally — proven wrong by
this session's own second 22a test. Wiring the new check at only the two
sites D23's own decision entry names — would have left SC2's
scheduling-phase question branch (a real, reachable site) unguarded by
the new deflection while still gated by D23 for health verticals,
producing an inconsistent guard between three structurally-identical
call sites. Onboarding a real auto-service or notary client into
`clients/` to give the cross-vertical tests a "real" fixture — no such
client exists today; mutating `sample_client.vertical` directly is the
same fixture-synthesis pattern D34/D37 already established rather than
fabricating a business that isn't onboarded.

**Consequence.** `TestD5ZeroGptCallsPreserved` re-verified passing,
traced by hand: none of its 8 clean-booking turns contains any
`_ADVICE_REQUEST_PHRASES` entry, and none contains the word "ce" (which
both the RO phrase set's shape-based entries and `_RECOMMENDATION_
SHAPE_RE`'s RO pattern require), so none of them newly escalates or
newly short-circuits through the new check. No pre-existing D23 test
needed updating — `sample_client` (the fixture every existing D23 test
uses) has no `vertical` set by default, so it fails safe to
health-sensitive automatically, exactly reproducing pre-session behavior
for every test that didn't explicitly opt a client into a non-health
vertical this session.

**Revisit if.** A future client's vertical is genuinely ambiguous between
health and non-health (e.g. a physiotherapy or med-spa/aesthetics clinic
that does both cosmetic and clinical work) — today's allowlist treats
"aesthetics" as clean non-health and anything else as health-sensitive by
default; a mixed-practice client would need its own product decision, not
a code guess. Also revisit if a real auto-service or notary client is
ever onboarded — at that point the cross-vertical tests built against a
mutated `sample_client` should be re-pointed at the real folder, the same
way D29/D30's own `two_tenant_clients` fixture uses real folder config
where one exists. And revisit `_RECOMMENDATION_SHAPE_RE`'s 0-2-word bound
if a future table example needs a longer gap between "ce"/"what" and the
modal particle than this session's examples required.

---

## D43 — T4 judgment calls: cancel/complete's missing auth is not a new leak, the null-byte client_id sweep is backend-conditional, and two_tenant_clients' starter can't stand in for a second booking-capable tenant

**Decided.** Five judgment calls made writing T4 (isolation proven over HTTP):

1. **Cancel/complete's total absence of authentication is filed as a Finding, not treated as the kind of leak that halts the session.** `POST /api/appointments/{appointment_id}/cancel` and `.../complete` (`app/routers/appointments.py`) have no `Depends(verify_client_key)`/`Depends(verify_admin_key)` at all — literally the only thing route inventory's own instruction says to flag as a Finding. Traced before treating it as new: `BACKEND-ROADMAP.md`'s T0 entry, "Out of scope," says explicitly *"the existing cross-tenant guard on cancel/complete — add alongside, never replace"* — a conscious, recorded scope decision at T0 time, not an oversight nobody remembered. The cross-tenant *boundary* these two routes do enforce (D15's 404) is real, tested here again over HTTP with zero credentials (matching what an actual uncredentialed caller can do today), and holds. What's absent is any credential requirement to act on your *own* tenant's data at all — a real gap, but a different, already-documented one, not a new cross-tenant leak.
2. **`GET /demo/{client_id}` (`main.py`) is filed as a documentation-gap Finding, not a leak.** No auth, not named in T0's "deliberately public" pair (`POST /api/chat`, `GET /api/widget-config`). Read its body directly: it returns only `business_name`/`bot_name`/`bot_avatar`/`primary_color` — the same category of already-public data `widget-config` serves unauthenticated for the same reason (D1: `client_id` is a public embed-page slug, authenticates nothing). Not a new exposure; worth naming in the "deliberately public" list next time that list is written.
3. **The concurrent-booking test (item 1) is not marked `postgres_only`.** Unlike S27 (T3e.5), it never exercises `.with_for_update()` or the unique-slot constraint — the two conversations run against two *different* `client_id`s, so there is no shared row to race over. Genuine concurrency (`asyncio.gather`) is still used, per the task's own instruction, but the property under test (no cross-tenant contamination) holds identically on SQLite and Postgres, so gating it to Postgres-only would just make it silently unverified on the far more commonly run default backend for no reason tied to D2.
4. **Two professional (booking-capable) tenants, not `two_tenant_clients`' own pair.** `two_tenant_clients` returns `(demo_professional, demo_starter)` — `demo_starter` is Starter plan, no `calendar` feature, structurally unable to complete a booking (`is_professional = "calendar" in client.features`, `chat.py`). Item 1 needs *two* tenants that can each finish a real booking, so `two_tenant_clients`' own `professional` (demo_professional, RO) is paired with the pre-existing `demo_professional_en_client` fixture (T2/S4) instead — both real `clients/` folder configs, no new fixture invented.
5. **The NUL-byte `client_id` case (`demo_professional%00`) is excluded from the main hostile-value sweep and given its own backend-conditional test instead of being forced into the sweep's uniform assertion.** Found while running item 5 on Postgres: `Client.client_id == client_id` is a plain parameterized query on both backends, but SQLite's TEXT affinity accepts an embedded NUL byte silently (safe 404, same as any other unknown id), while Postgres's UTF8 wire-protocol validation rejects it outright with `asyncpg.exceptions.CharacterNotInRepertoireError` before the query runs at all. Under the harness's `AsyncClient(transport=ASGITransport(...))` (default `raise_app_exceptions=True`) this surfaces as a raised exception in the test process itself, not a `Response` object — in a real gunicorn/uvicorn deployment the same exception would instead reach `main.py`'s `@app.exception_handler(Exception)` and render as a generic JSON 500. That is a real "none may 500" acceptance-criterion miss on Postgres specifically (same "SQLite silently permits what Postgres rejects" class D2 already established for `.with_for_update()`) — not a cross-tenant leak, so not fixed here; documented as a Finding and asserted directly, per-backend, in its own test (`test_null_byte_client_id_is_a_backend_dependent_finding`, `tests/harness/test_t4_5_hostile_client_id_values.py`) rather than silently dropped or forced to pass a wrong assertion.

**Why.** Each call follows the same rule the task itself states: only a genuine cross-tenant leak stops the session; anything else observed along the way (a pre-existing, documented auth gap; an undocumented-but-consistent public route; a backend-specific input-validation gap) is a Finding, reported and left for its own task and Dobre's decision, per BACKEND.md §4/§5 (no fixing application code outside declared scope) and this task's own "IF A LEAK IS FOUND" instruction (which is specifically about cross-tenant data exposure, not every possible defect).

**Rejected.** Treating cancel/complete's missing auth as a stop-and-report leak — would contradict T0's own roadmap text, which already scoped this out by name. Forcing the NUL-byte case into the uniform sweep (either weakening the sweep's "never 500" assertion for one value, or hiding the Postgres-only behavior by only testing on SQLite) — either would misrepresent what actually happens on the backend BACKEND.md §3 says is authoritative for anything claiming to prove a property "provable on SQLite too" doesn't already cover. Marking item 1 `postgres_only` by default, matching S27's precedent — rejected because nothing in item 1 depends on the mechanism D2's marker exists for; doing so would just remove real SQLite coverage of a property that holds on both backends.

**Revisit if.** A future task adds authentication to cancel/complete (would need its own scoped task + Dobre's decision, per this file's own precedent for security-relevant scope changes) — then this entry's item 1 and its test's now-uncredentialed assertions should move together. Or if the NUL-byte 500 is judged worth fixing (e.g. validating `client_id` shape at the router boundary before it reaches the DB) — same, own task.

---

## D44 — T4.5: `verify_client_key` added to cancel/complete, `client_id` shape validated at the router boundary, `/demo/{client_id}` documented as deliberately public

**Decided.** Closes the three Findings T4 (Session 39) filed:

1. **Gap 1 — `POST /api/appointments/{id}/cancel` and `.../complete` now require `Depends(verify_client_key)`**, the same dependency D1 (T0) put on the three GET appointment endpoints, with the same global-admin-key override preserved. Verified safe before writing a line of code: `static/widget.js` (grepped directly, the only frontend JS in the repo) calls exactly two routes, `/api/chat/{client_id}` and `/api/widget-config/{client_id}` — never cancel or complete. `BACKEND-PROMPTS.md`'s own T0 prompt text ("Do NOT change the cancel/complete endpoints' existing cross-tenant guard. Add the new dependency alongside it, do not replace it") confirms this was anticipated at T0 time, not an accidental gap nobody remembered. No STOP condition (task's own instruction) was triggered.
2. **Gap 1's D15 contract, reasserted.** `verify_client_key`'s own `client_id` parameter is resolved from the same query parameter the route already declared (`client_id: str = Query(...)`) — no route or dependency signature conflict. Two distinct "not this caller's" outcomes now exist and are asserted separately, not conflated: a key that doesn't match the *claimed* `client_id` (query param) → 403, from `verify_client_key` itself, before the route body ever runs; a key that correctly authenticates the caller as tenant X, naming an `appointment_id` that actually belongs to tenant Y → 404, from the route body's own pre-existing ownership check (D15, untouched). `TestD5ZeroGptCallsPreserved` re-verified passing — these are router-level `Depends()` additions, nothing in `chat.py`'s booking flow was touched.
3. **Gap 3 — `validate_client_id_shape()`** (`app/auth.py`) rejects any `client_id` outside `^[a-zA-Z0-9_-]+$` with 404, before any DB query runs. This is the same charset CLAUDE.md already documents for `client_id` and `main.py`'s `/demo/{client_id}` already enforces on its own (independently, pre-existing, untouched). Applied two ways: (a) as a direct `Depends()` on every route that takes a `client_id` and doesn't already go through `verify_client_key` — `POST /api/chat/{client_id}`, `GET /api/widget-config/{client_id}`, `GET /api/clients/{client_id}`, `GET /api/usage/{client_id}`, `GET /api/validate/{client_id}`, `GET /gdpr/data-export/{client_id}`, `DELETE /gdpr/delete-customer/{client_id}/{email}`; (b) as a plain function call at the top of `verify_client_key()` itself, before its own `select(Client).where(...)` query — covering the three GET appointment endpoints and (after Gap 1) cancel/complete in one place, regardless of declaration order between `Depends()` entries. This is the narrowest point that covers every route taking a `client_id`: it runs before any of them touch the database, independent of which service method or query each one happens to use downstream (`ClientService.get_client`/`get_active_client` for most; `AppointmentService.delete_customer_data`/`SessionService.delete_customer_sessions` for GDPR-delete, which never looks up a `Client` row at all and would otherwise still 500 on the same byte).
4. **Gap 2 — `GET /demo/{client_id}` added to the "deliberately public" list**, `docs/BACKEND-STATE.md`'s route inventory, with a one-line reason (same data class `widget-config` already serves unauthenticated — business name/bot name/avatar/color — used as a client-facing preview/demo page for the embeddable widget). Not recommended for removal: it reads a real template (`static/demo.html`) and is wired into `main.py` as a normal route, with nothing in the repo (`Findings`, `Known-dead-paths`) suggesting it's unused or deprecated. Code unchanged — it already independently guards against the same malformed-`client_id` class (`re.match(r'^[a-zA-Z0-9_-]+$', client_id)`, `main.py:156`, pre-existing) with its own 400, not 500; this session's `validate_client_id_shape()` was not applied here since there was nothing broken to fix.

**Why.** Each fix is the narrowest change that closes the specific gap named, per the task's own constraints (no `chat.py` restructuring, no weakening D15, no touching the two known-red baseline failures, no client-config edits). Gap 1 reuses D1's existing dependency rather than inventing a second auth mechanism. Gap 3's placement (a shared function, called two ways) was chosen over alternatives that would have covered only some routes: a `Path(..., pattern=...)` constraint would return 422, not the 404 the task asked for, and would need repeating per-route anyway; validating only inside `ClientService` would miss GDPR-delete, which never calls it.

**Rejected.** For Gap 1: leaving cancel/complete unauthenticated because "nothing calls them from the browser anyway" — the point is exactly that nothing *legitimate* does, so requiring a credential costs the product nothing and closes a same-tenant authorization gap. For Gap 3: fixing this inside `ClientService.get_client()`/`get_active_client()` alone — would leave `verify_client_key`'s own inline query (three GET appointment endpoints, now cancel/complete) and GDPR-delete's client_id-filtered queries (which never call `ClientService` at all) still exposed to the same Postgres `CharacterNotInRepertoireError`. For Gap 2: removing `/demo/{client_id}` — no evidence it's unused; removing a route on a guess is a product decision, not a docs/test-scope one.

**Consequence.** `tests/harness/test_t4_4_cross_tenant_every_route.py::TestCrossTenantCancelComplete` (Session 39, T4) called cancel/complete with no credential at all, matching the gap that existed then — updated in this same session to send each caller's own real `X-Client-Key`, per this task's own regression rule (an existing test asserting the old, gap-having behavior is a Finding to argue and fix, not a reason to weaken the new auth). `tests/harness/test_t4_5_hostile_client_id_values.py`'s dedicated NUL-byte Finding test (Session 39) is now stale in the literal sense — the Postgres-specific 500 it documented no longer happens — folded the NUL-byte value back into that file's ordinary `SIMILAR_VALUES` sweep (now uniformly 404 on both backends) and removed the special-cased test; the exhaustive per-route/per-backend proof of the fix lives in the new `test_t45_2_client_id_shape_validation.py` instead. No pre-existing test outside `tests/harness/` (`tests/test_api.py`, `tests/test_isolation.py`) needed updating — both already sent `X-Admin-Key` on every cancel/complete call, confirmed by reading each call site directly before concluding this.

**Revisit if.** A future task adds a customer-facing "cancel my own appointment" flow through the chat widget itself — that would need a different, customer-scoped credential (not the business's own `X-Client-Key`, which must never reach the browser), a new design question for that task, not a reason to loosen this one. Or if `/demo/{client_id}` turns out to have zero real traffic (an analytics/usage question this task has no data for) — worth revisiting removal then, with real evidence.

---

## D45 — T5: the message-quota boundary, once-per-period owner alerts, calendar-month reset, mid-booking completion, and the atomic-increment fix

**Decided.** Six connected pieces, all traced to Dobre's five explicit decisions.

1. **The boundary message.** `MESSAGE_LIMIT_EXCEEDED` (`app/messages.py`) replaced outright with Dobre's approved wording — RO "Momentan nu vă pot răspunde. Vă rugăm să sunați la {phone}.", EN "I can't respond right now. Please call us at {phone}." — superseding the old "Contactați administratorul pentru upgrade" text (T0.6c). `{phone}`, not `{limit}`: the old key's only placeholder no longer appears anywhere in the approved copy. `chat.py`'s quota gate now formats it from `client.contact.get('phone', '')`, the same source every other phone-bearing message in the app already reads from (`AFTER_BOOKING_DEFAULT`, `MEDICAL_ADVICE_DEFLECTION`, `DAY_BEYOND_WINDOW`).

2. **The owner emails — approved wording, wired up end to end.** `EmailService.send_owner_alert()` (new method) and four new `app/messages.py` keys (`OWNER_QUOTA_WARNING_80`/`_SUBJECT`, `OWNER_QUOTA_LIMIT_REACHED`/`_SUBJECT`) — sent to `client.contact['email']` (the business owner's own contact address, not the visitor), through the same SMTP seam `send_confirmation()` already uses (D11: client's own credentials if configured, else the system default via `self.enabled` — this is an operational alert about the client's own account, not a customer-facing message, so the same "whose mailbox does this leave from" answer applies unchanged). Content: business name, how many messages used (or the limit, for the 100% mail), the limit itself, and `{reset_date}` — the first day of the calendar month after the alert's period, computed by a new pure function (`_reset_date_for_period()`, `usage_service.py` — derived from the already-known `period` string, not the real clock, so it needs no test-clock freezing of its own) and rendered "1 septembrie 2026" / "1 September 2026" (`_format_reset_date()`) — day-month(-year) order for both languages, reusing the app's own RO month-name table (`ai_service._RO_MONTH_NAMES`/`_RO_TO_EN_MONTH`) rather than a new one, and matching the EN date order the app already uses elsewhere (`_day_phrase_from_entry`'s "Monday 30 March"), not the US "September 1" order — chosen because the app's one EN-configured client (`demo_professional_en`) is UK-contact-numbered, and because introducing a second EN date convention in the same product would be its own small inconsistency. The 100% email's claim that "bookings already in progress before the limit can still finish" was verified true against the actual implementation (point 6 above, `test_t5_6_quota_mid_booking_completes.py`) before shipping copy that promises it, not assumed. Byte-for-byte pinned in `tests/test_messages.py` (`TestT5OwnerQuotaAlertsApprovedWording`) — approved text this task changed on purpose, same D22-style situation as `AFTER_BOOKING_DEFAULT`'s replacement, not a stale-test argument. The harness tests (`test_t5_5_quota_owner_notifications.py`) still assert the mechanism only (recipient, thresholds, once-per-period, every placeholder populated), deliberately not duplicating the exact-wording pin, so a future approved wording change only touches one file.

3. **Once-per-period, not once-per-message-over-the-line.** Two new `Usage` columns, `warned_80_sent`/`limit_reached_sent` (migration `010_add_usage_notification_flags`, `nullable=False, default=False`) — one row already exists per client per calendar-month period (pre-existing `Usage.current_period()`/unique index), so "once per period" falls out of "once per row" for free; no new table needed. Both flags are flipped via a **conditional UPDATE** (`WHERE id = :id AND flag = false`), checked by `result.rowcount`, never a read-then-write `if not flag: send()` — the same shape D41 used for the double-booking guard's loser-notification path, chosen for the same reason: two concurrent requests crossing a threshold at the same instant can't both observe `False` and both send. Crossing the limit (100%) also sets `warned_80_sent=True` in the same UPDATE, even if the 80% checkpoint was never separately crossed (only reachable via `increment_messages(count>1)`, no real `chat.py` call site does this today, but a defect all the same) — found building this task's own test: without it, a later over-limit call would still see `warned_80_sent=False` and fire the 80% email *after* the 100% one had already gone out.

4. **The period is the calendar month.** `Usage.current_period()` already returned `"%Y-%m"` — no code change here, this decision only confirms and tests existing behaviour. `tests/harness/conftest.py`'s `freeze_today` fixture (D38) extended to also monkeypatch `app.models.usage.datetime` (that module imports `datetime` independently, same shape as the two `date` imports `freeze_today` already patched), so rollover can be tested against a controlled clock, per the task's instruction to reuse the established frozen-clock pattern rather than depend on the real date.

5. **What counts.** Unchanged: every `increment_messages()` call site in `chat.py` already sits after the 404/rate-limit/spam/quota gates, so a request that errors before reaching the bot's own logic was already structurally excluded from the counter. This session's tests prove it (`test_t5_2_quota_no_count_on_error.py`) rather than change it.

6. **Mid-booking completion.** `phase in ("collecting", "scheduling")` is the reading used, named explicitly per the task's own request for it. The quota gate (`app/routers/chat.py`) now runs a read-only peek — `SessionService.peek_active_session()` (new method: same existing-session lookup `get_or_create()` already does, minus the "create a new one" branch) — at any session named by an incoming `session_id`, before deciding whether to block. A visitor with no `session_id` yet cannot be mid-booking by construction, so this only ever changes behaviour for an existing, active session. Deliberately NOT implemented by moving `get_or_create()` itself above the gate: that would create (and orphan) a `ChatSession` row for every quota-blocked *new* visitor, a side effect the old code never had — caught before shipping it, by asking what a blocked-and-therefore-never-referenced `session_id` in the response would mean.

7. **The atomicity fix — a single `INSERT ... ON CONFLICT DO UPDATE ... RETURNING`, committed immediately on the caller's own session, not a separate connection.** Replaces the old `get_or_create_usage()` → `usage.messages_count += count` → `flush()` shape, which had two distinct problems, not one: (a) a lost-update race (a plain Python `+=` computed from a possibly-stale read, then written back with a bare assignment, not a `SET x = x + 1`); (b) full end-to-end serialization of concurrent requests for the same client, because the resulting row lock lived as long as the caller's *entire request transaction* — `chat.py`'s `get_db()` commits once, at the very end, and `increment_messages()` is called early in almost every branch. Session 37's Finding undersold this: it isn't a narrow race, it's a hard bottleneck (confirmed directly: two concurrent `/chat` turns for one client, under the old code, ran one fully after the other — not interleaved, not merely racy).
   - **A separate connection for the increment (its own `get_db_session()`) was tried first and rejected.** SQLite (the default local/test backend, and several existing unit tests' only backend — `UsageService(db_session)` called directly, no HTTP layer, nothing committed until test teardown) blocks a second connection's write against *any* uncommitted write on the first, including a plain `flush()`. Confirmed directly: a second session's `flush()` against a row an uncommitted first session had already touched hung until timeout. A second connection would have deadlocked against exactly the shape `tests/test_services.py::TestUsageService::test_increment_messages` and `tests/test_isolation.py`'s `TestUsageIsolation` tests already use.
   - **Same connection, explicit early `self.db.commit()`, has none of that problem** — it is the commit the caller (`chat.py`'s `get_db()`) would have issued anyway, just moved earlier, and it also commits whatever the caller already flushed earlier in the same request (e.g. `SessionService.save_messages()`, called immediately before most `increment_messages()` sites) — deliberate: nothing in the booking flow depends on an earlier flush in the same turn being rolled back if something later in that turn fails, and decision 5 above already treats "the message reached the bot's own logic" as final regardless of what happens afterward.
   - **`.returning(Usage)` on the upsert itself, not a separate `SELECT` afterward, turned out to matter for more than tidiness.** The first working version did the upsert, then a second `SELECT ... execution_options(populate_existing=True)` (needed regardless — see below) before committing; a genuinely-concurrent timing test built to prove non-serialization showed that one extra round trip between the upsert and the commit was enough to make 20 concurrent increments to the same row cost roughly a low-double-digit multiple of one increment's own latency, not the near-1x a truly short critical section should cost. Moving to `.returning(Usage)` (confirmed directly to populate the ORM row correctly for both dialects, including the `ON CONFLICT ... DO UPDATE` branch) collapsed the pre-commit work to one statement. The 80%/100% notification check (`_maybe_flip_notification_flag`) therefore runs as its **own**, separate, short transaction, strictly *after* `increment_messages()`'s commit — it needs the row again only on the rare call that crosses a threshold, not on every call, and the owner-alert email itself is sent after that, so the SMTP round trip never extends any lock.
   - **`populate_existing=True` was independently required** for `get_or_create_usage()`'s own re-`SELECT` after its `INSERT ... ON CONFLICT DO NOTHING` (also rewritten this session, same non-atomic-create problem for two concurrent first-ever requests) — confirmed directly: a raw Core DML statement does not sync an already-loaded ORM object of the same identity sitting in the session's identity map, so a caller that had already loaded a stale `Usage` earlier in the same request (true of every `chat.py` call site: `check_message_limit()` always runs before `increment_messages()`) got the stale cached object back, not the row the statement had just written. Traced and fixed before this task's own tests could catch it — the very first version of the fix passed the concurrency proof but failed `test_services.py::test_increment_messages`, which is what surfaced it.
   - **Proven on real Postgres** (`tests/harness/test_t5_7_quota_concurrent_atomic_increment.py`, `postgres_only`, D2): one test proves correctness (N genuinely concurrent increments to the same row produce an exact final count — a lost-update race would under-count); a second proves non-serialization, but not by comparing "N concurrent" throughput against "N × one call" — writes to the *same* row are inherently queued at the database level by any correct implementation, so that comparison tests something structurally impossible to satisfy on any database, and an earlier draft of this test failed on exactly that basis (confirmed directly: even a lock-free `SELECT 1` against a cold connection pool showed a ~9x "20 concurrent vs 1" ratio, purely from TCP/SSL connection setup, before the pool was warmed). What actually distinguishes the fixed behaviour from the bug is *what* gets serialized — the row's own brief update (fine, unavoidable, correct), or the caller's entire downstream request (the bug). The second test reproduces that directly: one request increments then spends 0.5s on unrelated work (standing in for a GPT call/calendar lookup/email send); a concurrent second request for the same client must still get its own increment answered in well under that 0.5s — under the old behaviour it would have had to wait for the full 0.5s.

**Discrepancy against the pricing page, reported as instructed.** `Client.message_limit` (`app/models/client.py`) already derives the limit from `plan` (`{"starter": 2000, "professional": 5000, "business": 10000}`) — the numbers Dobre named (Starter 2000, Professional 5000) match. A `"business": 10000` branch already existed, unannounced on the pricing page and not part of this task's scope; not touched. Separately, `app/config.py` has `PLAN_STARTER_MESSAGES`/`PLAN_PROFESSIONAL_MESSAGES`/`PLAN_BUSINESS_MESSAGES` settings (same three numbers) that are **defined but never read anywhere in the codebase** (confirmed by grep) — a second, currently-dead source of truth for the same three numbers, sitting next to the one that's actually used. Not removed this session (not named in scope, and deleting unused settings is a different kind of change than fixing the quota boundary) — flagged here so a future task doesn't accidentally treat it as authoritative or edit it expecting an effect.

**Where the limit lives, and why not hardcoded.** `Client.message_limit`, already a property on the model before this task, keyed off `plan` — this task's own logic (`_maybe_flip_notification_flag`) reads `client.message_limit` rather than duplicating the `{"starter": 2000, ...}` dict a second time (an early draft did exactly that by mistake — a literal dict inside `usage_service.py` — caught and removed before this report, per the task's own explicit constraint). A future Business-tier rollout or a per-client override changes one property in one place; still not a config-file or database-driven table, which would be the next step if per-client overrides are ever wanted (today every client on a given plan shares that plan's limit, by construction).

**T7 (cleanup_usage.py in production).** Not wired into `Procfile` or `railway.json` (both checked directly) — the only startCommand either declares is the `gunicorn`/`uvicorn` web process. No cron, no scheduled job, no reference to the script anywhere outside `docs/` and its own file. It does not run in production today. Matches D14's own framing (the job scheduler, T7.5, is itself still unbuilt) — this is T7's question to answer definitively, not T5's, but the negative is reported as instructed.

**Rejected.** A separate connection/transaction for the atomic increment (see above — deadlocks existing SQLite-backed unit tests). Hardcoding the 80%/100% thresholds or the plan limits as literals inside `usage_service.py` — an early draft did this once, for the notification threshold, and was corrected before this report; the shipped version reads `client.message_limit` and derives 80% from a single `WARNING_THRESHOLD_FRACTION` module constant, not a second copy of the plan-limit table. Elif-only threshold logic without the "crossing 100% also marks 80% sent" fix — would (rarely, only via `count>1`) send the 80% email after the 100% one. `"dd.mm.yyyy"` or the US month-day order for `{reset_date}` — rejected in favor of day-month(-year), matching the app's own existing EN date convention (see point 2). Moving `session_svc.get_or_create()` above the quota gate to detect mid-booking — would create an orphaned `ChatSession` row for every blocked new visitor.

**Revisit if.** A Business tier (or any per-client override) is designed — `Client.message_limit` moves from a plan-keyed property to something reading a stored value, and `app/config.py`'s dead `PLAN_*_MESSAGES` settings should be deleted or wired up at that point, not left ambiguous. T7's job-scheduler work (D14) ships — `cleanup_usage.py` either gets wired into it or is superseded by whatever T7 builds instead; either way this decision's "does not run in production" claim needs re-checking then, not assumed still true.

**Update (2026-08-22, same session, T5 addendum).** The owner-email copy (point 2) was a DRAFT when this decision was first written; Dobre approved final RO text in the same session, supplied directly (not written by this task — same category as `AFTER_BOOKING_DEFAULT`'s D22 replacement). EN mirrored per this file's own established convention (natural phrasing conveying the same content, not a literal word-for-word translation — matches how every other bilingual key in `app/messages.py` is written). `{reset_date}` was not computed anywhere before this addendum; added as described in point 2 above, verified against real dates (`2026-08`→`2026-09-01`, `2026-12`→`2027-01-01`) before shipping. `tests/test_messages.py::TestT5OwnerQuotaAlertsApprovedWording` and `TestT5ResetDateFormatting` pin the exact approved text and the date-formatting function respectively — both new, not a stale-test situation for either.

---

## D46 — T6: keep-and-notify for calendar sync failures, the marker's shape, the exception taxonomy (verified against installed packages), the dead-retry fix, and two Findings left open

**Decided (the approval gate, Dobre's).** Keep the appointment row, mark it,
notify the business owner immediately — do not fail the booking, do not
change what the customer sees. Rejected at the gate: failing the booking
outright (the customer has already been told it's confirmed; retracting
that is worse than a row the business can act on), and a health-flag-only
approach with no email (a flag nobody looks at is not a notification).

**The marker.** `Appointment.calendar_sync_failed_at`, nullable `DateTime`,
default `NULL` (migration `011_add_calendar_sync_failed_at`). Not a
boolean: a timestamp costs nothing extra and tells a future reconciliation
job *when* the gap started, not just that one exists. Not a status enum:
this is a binary condition (synced or not) with a "when," not a
multi-state workflow — exactly the shape `confirmation_email_sent`/
`reminder_email_sent` already use on the same model. A reconciliation job
finds affected rows via `calendar_event_id IS NULL AND
calendar_sync_failed_at IS NOT NULL`, distinguishing "failed" from
"client doesn't have the calendar feature enabled" (both columns `NULL`
there).

**The customer sees nothing different.** Confirmed by reading
`appointment_service.py`: the confirmation message is built and returned
regardless of what the calendar/email steps do afterward. Not touched.
Proven, not assumed: `test_t6_2_calendar_sync_failed_marker_and_owner_
email.py`'s two failure tests assert the final turn's message is
byte-identical to `test_s1`'s clean-booking message (`AFTER_BOOKING_
DEFAULT`, same formatting call).

**Exception taxonomy — verified against the installed
`google-api-python-client 2.188.0`/`google-auth 2.47.0` source, not
memory.** Session 24 (T1) and D29 both flagged this as unverified.
Verified this session by reading source and constructing real instances:
- `googleapiclient.errors.HttpError` — raised by any `.execute()` call
  that gets a non-2xx response. Carries `.resp.status`; `401`/`403` vs.
  `5xx`/`429` is how a revoked-token-discovered-mid-call is told apart
  from a generic server error at the *same* call site, by status alone.
- `google.auth.exceptions.RefreshError` — raised by `creds.refresh()`
  when the token endpoint rejects the refresh (a revoked/`invalid_grant`
  token), **and** automatically from inside `google_auth_httplib2.
  AuthorizedHttp.request()`'s own built-in "401 → refresh → retry once"
  logic when *that* inline refresh also fails. Carries a public
  `.retryable` property (read from `google.oauth2._client.
  _handle_error_response`: `invalid_grant` sets `retryable=False`; a
  transient token-endpoint 5xx sets `retryable=True`).
- `google.auth.exceptions.TransportError` — wraps any
  `requests.exceptions.RequestException` (including a timeout)
  specifically during a token refresh HTTP call.
- Builtin `TimeoutError` (Python 3.13 — `asyncio.TimeoutError` is this
  same type since 3.11) — unwrapped, straight from `httplib2` on an
  actual Calendar API call's own socket timeout; also what
  `asyncio.wait_for(timeout=8.0)` raises.

**Where two modes can't be told apart, they aren't forced apart.** A
revoked token discovered mid-session can surface as *either*
`RefreshError` (the inline auto-refresh-and-retry failed) or
`HttpError(401/403)` (refresh succeeded or wasn't attempted, but the call
was still rejected) — verified by reading `AuthorizedHttp.request()`
directly, not inferred. Both map to the same owner-facing category
(`revoked_token`) and the same email `{reason}` phrase. A token-refresh
failure (`_authenticate()`'s own `except RefreshError`) is bucketed into
the same category, for the same reason: from the owner's side, both mean
"reconnect Google Calendar," and inventing a fourth category the app
can't act on differently would be manufacturing a distinction, not
finding one.

**Two shapes of failure — only one of them raises anything.**
- **Shape B/C (raises).** `create_event()` fails at an actual API call,
  after `_authenticate()` succeeded. Narrowed and re-raised (was:
  swallowed, `return None`) so the caller can categorize and mark.
- **Shape A (raises nothing — the more serious one, and the literal
  scenario in the task's own framing: "the calendar write fails after
  retries, the row is kept, nobody is told").** A token already dead
  before any call is attempted: `_authenticate()`'s refresh fails,
  `self.service` stays `None`, and every downstream method degrades
  silently — `get_busy_slots()` returns `[]` (line 225-ish), and
  `create_event()` returns `None` (line 403-ish) with no exception
  anywhere in the chain. Narrowing `except Exception` clauses does
  **not** touch this path by construction — there is no exception to
  narrow. Handled by treating `create_event()` returning falsy as its
  own failure category (`revoked_token`) in `appointment_service.py`,
  regardless of whether anything raised.

**The dead-retry decorator — proved, not assumed.** `create_event()`
carried `@retry(stop_after_attempt(3), wait_exponential(multiplier=1,
min=1, max=5))` before this session, but its own body caught
`HttpError`/`Exception` internally and returned `None` instead of
re-raising — no exception ever escaped the function, so tenacity never
saw a failure to retry. Proved directly: a forced `HttpError` produced
**exactly 1 call, 0s elapsed**, not 3 calls with backoff.

**Fixing the swallow wasn't sufficient by itself — retry moved to the
call site.** The natural fix (re-raise, keep the `@retry` decorator on
`CalendarService.create_event()`) was tried first and found to prove
nothing: `tests/harness/`'s `CalendarFake` replaces the *entire*
`get_calendar_service()` return value (D29) — `CalendarFake.create_event()`
is a different method on a different class, never wrapped by any
decorator on `CalendarService`. A decorator there passes every real test
and is silently never exercised by the one seam this codebase's tests
actually drive calendar behaviour through — discovered by writing the
retry-count test itself (`create_event_call_count == 3` came back `1`
against a real, running booking flow, even though the same assertion
against `CalendarService.create_event()` directly, isolated, proved 3).
Moved to a new `appointment_service._create_calendar_event_with_retry()`
wrapper around `calendar_svc.create_event(...)` — applies uniformly to
whichever object is injected, real or fake, which is also the
architecturally correct place for it: retry is caller-side "how many
times do we call this dependency" policy, not an implementation detail
of one specific backend.

**Retry/backoff values — unchanged from what the dead decorator already
declared:** 3 attempts, exponential backoff `min=1, max=5` (so ~1s then
~2s between attempts). Only retries what `is_retryable_calendar_error()`
says is worth retrying — `HttpError` with `.resp.status` in `{429, 500,
502, 503, 504}`, `RefreshError` with `.retryable is True`, any
`TimeoutError`/`TransportError`. Everything else (`HttpError` 401/403,
`RefreshError` with `.retryable is False`) is attempted exactly once —
retrying a permanently-dead grant three times just delays the identical
failure. Both counts proven by test against `CalendarFake`
(`create_event_call_count`), including the negative case
(`test_non_retryable_auth_failure_attempted_exactly_once` /
`test_non_retryable_http_403_attempted_exactly_once`, elapsed time
asserted `< 1.0s`) — the task's own instruction that "a retry nobody has
measured is a guess" is why these exist as tests, not comments.

**`CalendarFake` had to change to make any of this provable — and, in
the process, got more realistic, not less.** Two changes: (1)
`CalendarAuthError`/`CalendarServerError` now construct **real**
`google.auth.exceptions.RefreshError`/`googleapiclient.errors.HttpError`
instances (verified they build and `__repr__` cleanly with a
`SimpleNamespace` `resp`), not proxy `RuntimeError` subclasses — D29's
own "a fake that already raises realistic types costs nothing today" was
still true, but "today" had arrived: `categorize_calendar_failure()`/
`is_retryable_calendar_error()` do real `isinstance` checks, so a fake
that raised look-alike types would test nothing. (2) **Not symmetric
across `is_slot_available()`/`get_next_available_days()`/
`create_event()` — an earlier draft that raised identically from all
three was a false positive.** Every real call site that *reads* from
Google (both of the first two are built on `get_busy_slots()`) already
catches `HttpError`/`Exception` **internally** and returns `[]` — a
single read never raises for a calendar-originated failure, no matter
how the underlying API call fails; only `create_event()` was changed to
stop swallowing. A fake that raised from `is_slot_available()` too made
the booking abort one step too early, at the availability re-check,
*never reaching* `create_event()` at all — caught building the very
first version of the retry test (`create_event_call_count` stayed `0`
against a `set_server_error(500)` fixture, because the booking had
already failed with a generic error at the prior step). Fixed by
removing `is_slot_available()`'s `_maybe_raise()` call entirely, and
narrowing `get_next_available_days()`'s to fire only in `"timeout"` mode
— the one failure surface `get_busy_slots()`'s own internal swallow
*can't* absorb, because it's `chat.py`'s outer `asyncio.wait_for(8.0)`
wrapping the whole 14-day loop, not any single call's own exception.
Also added: `create_event_call_count` (every attempt, including ones
that raise) and `set_create_event_no_token()` (Shape A: returns `None`,
no exception, independent of `_mode`/availability).

**Availability-fetch logging — fixed mostly at `get_busy_slots()`, not
`chat.py`, once the above was understood.** The task's own framing
("today those two look the same in the logs") holds only for the
`asyncio.wait_for(8.0)` timeout — every other calendar-originated
availability failure was *already* being swallowed one layer below
`chat.py`'s `except Exception`, inside `get_busy_slots()` itself, which
also logged nothing distinguishable. Added a `logger.warning` there for
the `self.service is None` branch (Shape A) and category-tagged
`logger.error` in its `except (HttpError, RefreshError, TransportError,
TimeoutError)`/`except Exception` — behaviour unchanged (`[]` either
way), only the log line differs from the genuinely-empty-result path
(which still logs nothing). `chat.py`'s own two `except Exception`
blocks (T1/D29's named four-call-site list) were also narrowed in place
— same shape, one line changed to name the category — not restructured
(T1.5 still gates any real restructuring of `chat.py`).

**A larger defect found, not fixed — Finding 1.** When `self.service`
is `None`, `get_busy_slots()` returning `[]` (no busy events) makes
`get_available_slots()` compute *every* working-hour slot as available —
a dead token doesn't degrade to "no slots," it degrades to "every slot
looks free, including ones that are actually taken." This is broader
than Shape A alone: any calendar-originated failure during a single
availability check (not just a missing token) is swallowed the same way
at the same layer, so the same "everything looks available" outcome
follows from a mid-session timeout or 500 too. Not fixed — a real fix
changes availability-*computation* semantics (what `get_available_slots`
returns when it can't actually check), a materially different and
larger change than narrowing exception clauses and adding a failure
marker. Flagged per the task's own instruction to report rather than
silently expand scope.

**A second Finding, adjacent — no self-service reconnect flow exists.**
`_authenticate()` only ever reads `client.google_token`/the pickle file;
there is no route, endpoint, or UI anywhere in the codebase (grepped
directly) that lets a business owner re-run Google OAuth once a token
dies. Today, a dead token requires Dobre to intervene in the database by
hand. Fine at zero clients; not at ten. Adjacent to T8 (key management)
and to the admin-dashboard idea already in BACKEND-ROADMAP.md's parked
list — not this task's to build.

**Owner email — approved in the same session as drafted**, no
draft/final split (unlike T5's). RO/EN copy plus three `{reason}`
phrases (`CALENDAR_FAILURE_REASON_REVOKED_TOKEN`/`_TIMEOUT`/
`_SERVER_ERROR`, `app/messages.py`). No `{business_phone}` — this email
goes to the business, not a customer, per Dobre's explicit correction.
Reuses `EmailService.send_owner_alert()` (D45's seam) — no second
sending path.

**Rejected.** Failing the booking on a calendar failure, and a
health-flag with no email (both rejected at the approval gate, above).
Decorating `@retry` back onto `CalendarService.create_event()` after
fixing the swallow — proved untestable through the harness's own fake
(see above). Inventing a fourth owner-facing category to separate a
revoked token from a refresh failure, or an `HttpError` 401 from a 403 —
the exceptions themselves don't carry that distinction cleanly enough to
act on differently. Fixing the availability-computation defect (Finding
1) inside this task — a materially larger change than what was scoped.

**Revisit if.** A future reconciliation job is built — it's the intended
reader of `calendar_sync_failed_at`, and this decision's "narrowest
marker that lets it find these rows" claim should be re-checked against
what that job actually needs once it exists. Finding 1 (availability
shows-everything-as-free on any calendar failure) or Finding 2 (no
reconnect flow) get picked up by a future task — both are reported, not
resolved, here.

---

## D47 — T7: 30 days / 24 months retention, both enforced by the pre-existing hourly per-worker loop; a plain conditional DELETE is what makes 4 concurrent workers safe; raw messages moved to DEBUG; a bigger logging-hierarchy defect found and left open

**Decided.**

1. **`ChatSession`: 30 days from `created_at`** (D13, restated — not
   reopened). `SessionService.cleanup_expired()`'s deletion trigger changed
   from `expires_at < now` (the 1-hour usability TTL — rows were being
   destroyed almost immediately, which is what made D13's two sold features
   impossible) to `created_at < now - 30 days`. `expires_at` is untouched
   and still the only thing `get_or_create()`/`peek_active_session()` check
   to decide whether a session is resumable — session usability and
   retention remain the two different mechanisms D13 always said they were;
   T7 just made the retention half actually match the decision instead of
   contradicting it.

2. **`Appointment`: 24 months from `appointment_date`.** New
   `AppointmentService.delete_old_appointments()`. Dobre's own reasoning
   (task prompt): a business wants to know when a patient last came in, and
   two years covers a reasonable recall cycle; beyond that there is no
   operational justification for holding the data as a processor. Not
   revisited — asked to report if either number looked wrong, and neither
   does: 24 months is generous enough to cover annual-or-biennial-visit
   patterns (dental recall, MOT-style auto servicing) without holding data
   the business itself has no use for.

3. **Where the job runs: the pre-existing hourly per-worker loop, not a new
   scheduler.** `chat.py`'s `cleanup_expired_sessions()` — already an
   `asyncio.create_task()` loop started once per gunicorn worker in
   `main.py`'s `lifespan()`, meaning 4 independent copies run against the
   same database — now also calls `AppointmentService.delete_old_appointments()`
   each hour, alongside the (retargeted) session cleanup. No new task, no
   new trigger mechanism. T7.5 (job scheduler) remains unbuilt and untouched
   — its own approval gate is not this task's to clear.

4. **Why running this from 4 workers concurrently is safe: both deletes are
   plain conditional `DELETE ... WHERE <column> < :cutoff`, with no
   read-then-write step.** This is a structurally different hazard class
   from T5's counter increment (D45) — that bug was a *lost update*
   (`read count → compute count+1 → write count`, where two concurrent
   reads before either write clobber one increment). A conditional DELETE
   has no read step to race on: each worker's DELETE is evaluated against
   the database's current state at the moment it executes, so a row already
   removed by another worker's concurrent DELETE simply no longer matches
   the WHERE clause — that worker's rowcount is 0 for that row, not an
   error, not a double-delete, not a lost delete. Proved, not asserted,
   under Postgres (D2 — SQLite's single-writer lock would hide a real bug
   here): `tests/harness/test_t7_1_retention_cleanup.py`'s two
   `postgres_only` tests each seed 10 expired rows + 1 kept row, fire the
   real service method from 4 independent sessions via `asyncio.gather()`
   (mirroring 4 worker processes, D45's own precedent), and assert (a) no
   exception from any of the 4 concurrent runs, (b) the rowcounts summed
   across all 4 runs equal exactly 10 — not 40 (double-delete), not less
   than 10 (a lost delete), (c) the one kept row survives. Ran for real
   under `FLOWZY_TEST_DB_BACKEND=postgres` (both tests pass; see the T7
   report).

5. **Log rotation: keep the existing cap (10MB × 5 backups per file,
   `flowzy.log` and `errors.log`), not a new age-based scheme.** This
   predates T7 (`app/utils/logger.py`'s `RotatingFileHandler`s existed
   already — BACKEND.md's defect #3 calling this "no rotation" was wrong,
   corrected in place). Argument for keeping the numbers as they are:
   bounded disk usage (~120MB combined ceiling) is the property that
   matters on a single-container, single-replica deploy with no separate
   log-shipping infrastructure; an age-based scheme (`TimedRotatingFileHandler`)
   would add a second axis (time) to reason about for no benefit here,
   since a 10MB file, cut with any real request volume, rotates on the
   order of hours to low-single-digit days anyway — an age cap would
   almost never be the binding constraint. Not changed.

6. **Raw/truncated customer-message content moved from `.info()` to
   `.debug()` at all 4 sites that had it** (grepped, not assumed —
   `logger\.(info|debug|warning|error)\(.*(message|msg|content)` across
   `app/`): `chat.py:144` (`[ENTRY]`, full message), `chat.py:162`
   (`[booking]`, first 60 chars), `chat.py:1061` (`[SC2-ENTRY]`, full
   message), `ai_service.py:474` (`[extract] find_matching_day`, first 60
   chars). The three `ai_service.py` sites already at `.debug()`
   (`extract`/email-regex/`_extract_time` diagnostics) were untouched —
   already correctly gated.

7. **A separate, larger, unfixed defect found while verifying #6: most
   `app/services`/`app/routers` logging doesn't reach `logs/*.log` (or
   console) at all, at any level below WARNING — not because of any
   deliberate gating, but because `get_logger(__name__)` returns a logger
   object (e.g. `"app.routers.chat"`) that is not a descendant of
   `"flowzy"`, the only logger `setup_logging()` attaches handlers or a
   level to. With nothing else in the codebase setting the root logger's
   level, every `app.*` logger's effective level defaults to root's
   WARNING, so `.info()`/`.debug()` calls on them are discarded before
   `isEnabledFor()` even lets them through — verified directly (not
   assumed): `logger.getEffectiveLevel()` on `app.routers.chat` returns 30;
   an `.info()` call produces no output anywhere; a `.warning()` call
   reaches stderr only, via Python's `lastResort` handler, unformatted (not
   through `JSONFormatter`, not into `logs/errors.log`). Practical
   consequence: item 6's fix is real and correct regardless, but the actual
   current-state answer to "does a raw customer message appear in
   `logs/*.log` at INFO today" was already "no" before this session's
   change — for the wrong reason (an accident of logger naming, not
   intentional gating). This is a real defect, independent of retention —
   it means almost no operational logging from the services/routers layer
   is actually captured in production today, which materially reduces
   incident-response and debugging capability. **Not fixed in T7** — fixing
   it means either namespacing every `get_logger(__name__)` call under
   `"flowzy."` or configuring the root logger directly, a change that
   touches every module in `app/` and deserves review as its own task, not
   a side effect of a retention task. Filed as a Finding (see the T7
   report and BACKEND-STATE.md Session 44).
   **RESOLVED, Session 45 (T7.1, D48):** `get_logger()` fixed by
   namespacing under `"flowzy."`, exactly the mechanism named above as the
   fix. See D48 for the fix, the PII re-audit it made necessary, and a
   real Postgres-only test bug it surfaced along the way.

**Why (retention numbers).** See D13 for `ChatSession`'s own reasoning
(two sold features need 30-day history). `Appointment`'s 24-month number is
Dobre's own call, stated directly in the task prompt, with the reasoning
given in point 2 above.

**Rejected.** A new scheduler/cron mechanism for either deletion job —
explicitly out of scope (T7.5 owns that decision and has its own approval
gate); reusing the existing hourly per-worker loop is strictly simpler and
already proven safe under concurrency (point 4). Fixing the logger-hierarchy
defect (point 7) as part of this task — correct in principle, but a
different shape of change (touches every module, not a retention concern)
than what T7 was scoped to do; reported instead. An age-based log rotation
scheme — no identified benefit over the existing size-based cap for this
deployment shape (point 5).

**Consequence.** `docs/BACKEND-FACTS.md` §3/§6 updated: both retention
periods now say "decided and enforced" instead of "TBD — T7". `cleanup_usage.py`'s
production-wiring question (open since T5, Session 41) is closed
definitively: it does not run in production, confirmed by checking
`Procfile`, `railway.json`, and the absence of any CI/cron mechanism in the
repo — recorded in `docs/BACKEND-FACTS.md` §7.

**Revisit if.** T7.5 (job scheduler) lands — at that point, consider moving
both retention deletes off the per-worker hourly loop and onto the
scheduler instead, so the "4 independent loops against one DB" shape this
decision's point 4 depends on goes away by construction rather than by
proof; the concurrency test above would then no longer be exercising a
real production condition and should be revisited (still useful as
regression coverage, but not as a load-bearing safety proof). Also revisit
if a future task fixes the logging-hierarchy defect in point 7 — at that
point, item 6's `.debug()` downgrade stops being "correct but currently
inert" and starts actually gating console/file output, which is worth
re-confirming with a fresh test run.

---

## D48 — T7.1: the logger-hierarchy fix, the PII it uncovered, and a real test bug it surfaced along the way

**Decided — the cause.** Verified directly (`app/utils/logger.py::setup_logging()`
and `get_logger()` read in full before changing anything, per the task's own
instruction), not assumed. `get_logger(name)` returned
`logging.getLogger(name)` unmodified. Nearly every call site passes
`__name__` — e.g. `"app.routers.chat"` — which is a real Python logger
name, but NOT a descendant of `"flowzy"`, the only logger
`setup_logging()` ever sets a level on or attaches handlers to (it builds
`logging.getLogger("flowzy")` specifically, adds a console handler, a
`RotatingFileHandler` for `logs/flowzy.log`, and a second one for
`logs/errors.log`). Python's effective-level resolution walks a logger's
dotted-name ancestors until it finds the first one with an explicitly-set
level; since nothing between `"app.routers.chat"` and the root logger
had one, the walk reached root, whose default level (WARNING) is never
changed anywhere in this codebase. Confirmed: `getEffectiveLevel()` on
`get_logger("app.routers.chat")` returned 30 before the fix. This was a
pure naming/routing bug, not a `propagate=False` issue anywhere (grepped;
no hits) and not a `logging.disable()` call (grepped; no hits).

**Decided — the fix.** `get_logger()` now namespaces any name other than
`"flowzy"` itself under `"flowzy."` (`app/utils/logger.py`): `get_logger("app.routers.chat")`
now returns `logging.getLogger("flowzy.app.routers.chat")`, a genuine
descendant. It inherits `"flowzy"`'s configured level (`LOG_LEVEL`,
default INFO) and propagates to `"flowzy"`'s handlers. No call site in
`app/services` or `app/routers` was touched — the fix is entirely in the
one shared helper function, so every module's own `logger.info(...)`/
`.debug(...)`/etc. calls keep meaning exactly what their authors wrote;
only where those calls end up changed. Verified directly against the real
handlers, not just Python's internal bookkeeping:
`logging.getLogger("app.routers.chat").getEffectiveLevel()` (via
`get_logger`) now returns `LOG_LEVEL`'s value; a `.error()` call from a
service-namespaced logger was confirmed landing in the actual
`logs/errors.log` file, as a JSON line with the correct `logger`/`level`/
`message` fields, by reading the file before and after.
`tests/test_t71_logging_hierarchy.py` pins both properties directly (5
tests): the namespacing itself, effective-level inheritance, INFO reaching
`caplog`, and ERROR reaching the real file handler with the real format.

**Decided — the PII re-audit, and what it found.** Grepped every
`logger\.(info|debug|warning|error|critical|exception)\(` call in `app/`
and `main.py` (not just the `message|msg|content` pattern T7 used — this
pass also checked for name/email/phone), then read each one's context to
judge whether the interpolated value could be customer PII. Four new
findings, all fixed by a level change only (per this task's own
constraint — no call site's *content* changed):

1. `chat.py`'s `[booking] Extracted: {extracted}` (previously
   `logger.info`, now `.debug()`) — `extracted` is
   `extract_all_fields()`'s return value: whatever field(s) the customer
   just gave, including `name` and `email` verbatim, on every turn that
   extracts anything.
2. Five sites in `email_service.py` (all now `.debug()`, were `.info()`/
   `.warning()`): `send_confirmation()`'s invalid-format warning, its
   `[MOCK]`/real-send confirmations (both interpolate the customer's own
   `to` address); `send_owner_alert()`'s equivalent three (the business
   owner's contact address — lower sensitivity than customer PII, but
   fixed the same way for consistency within one function's logging
   posture, not left arbitrarily half-hidden); `send_reminder()`'s
   `[MOCK]` line (`appointment.customer_email`).
3. `main.py`'s GDPR-erasure log line (`🗑️ GDPR deletion for {email}: ...`,
   now `.debug()`) — the customer's own email, in the endpoint whose whole
   purpose is erasing that customer's data. Distinct from the other three:
   this one was **already live in production** before this session, since
   `main.py` calls `setup_logging()` directly and gets the real `"flowzy"`
   logger, never affected by the hierarchy bug this session fixed. Not
   newly surfaced by the fix — an independently-existing leak the re-audit
   caught.
4. A structural class, not a single call site: nothing in this codebase
   set `hide_parameters` on the SQLAlchemy engine (`app/database.py`).
   SQLAlchemy's default `StatementError.__str__` includes the failed
   statement's bound parameter *values*, not just its shape. Several
   `except Exception as e: logger.error(f"...{e}")` sites wrap DB writes
   that carry `customer_name`/`customer_email`/`customer_phone`
   (`appointment_service.create_appointment()`'s own outer catch-all,
   among others) — with the hierarchy fix making these `.error()` calls
   real output for the first time, an unhandled DB error there would have
   put raw customer PII into `logs/errors.log`. Fixed with one engine-level
   flag, `hide_parameters=True` (`app/database.py`), which hides parameter
   values from both exception messages and `echo` SQL logging everywhere
   in the app, while keeping the statement shape visible for debugging.
   This is the one change in this session that is not a per-call-site
   level change — a level change cannot fix it (these must stay at ERROR
   for real operational visibility), and the leak is in what SQLAlchemy
   puts in the *value* of `{e}`, not the log call's level. Treated as
   necessary despite the task's "level changes only" framing, given
   BACKEND.md §4's blanket prohibition on logging customer data at any
   level.

Two residual, lower-probability vectors found and **not** fixed, same
reasoning as point 4's "can't fix with a level change, and ERROR must stay
visible" — filed as Findings, not silently accepted: `smtplib`
exceptions (`email_service.py`, `appointment_service.py`'s email-failure
catch) could rarely embed a recipient's address via
`SMTPRecipientsRefused`; Google Calendar `HttpError`/`RefreshError`
strings (`calendar_service.py`, `appointment_service.py`'s calendar-failure
catches) could theoretically echo request-body content, though the Calendar
API's own error responses typically don't. Both would need a content-level
fix (stop interpolating `{e}` raw, or catch the specific exception type and
extract only the safe parts) that this task's "do not change what any
module logs, beyond level changes" constraint does not license — flagged
for whoever next touches SMTP or Calendar error handling.

Two new tests prove the current, correct end-state directly:
`tests/harness/test_t71_no_pii_at_default_level.py`'s
`test_no_customer_pii_in_caplog_at_genuine_default_level` (no
`caplog.set_level` override at all — the app's real default) and
`test_no_customer_pii_in_the_real_log_files` (reads `logs/flowzy.log`/
`logs/errors.log` directly, byte-offset diffed around one real
conversation carrying a distinctive customer name, email and message
marker). Both pass.

**Decided — a real bug this uncovered in T7's own test, fixed.**
`tests/harness/test_t7_2_no_raw_message_at_default_log_level.py` started
failing on Postgres only, after the `get_logger()` fix landed, despite
having passed cleanly on both backends under T7. Root-caused, not
patched around: the test called `caplog.set_level(logging.DEBUG)` with no
`logger=` argument, which only elevates the ROOT logger. Before this
session, that was sufficient — `"app.routers.chat"` (unnamespaced)
resolved its effective level through the otherwise-unconfigured root, so
forcing root to DEBUG forced it to DEBUG too, and the test genuinely
captured real `.debug()` output. After the fix, `"flowzy.app.routers.chat"`
resolves through `"flowzy"` first, which has its own explicit level
(`LOG_LEVEL=INFO`) — resolution stops there and never reaches root, so
the bare `caplog.set_level(DEBUG)` stopped doing anything to it.
`debug_hits` came back completely empty on Postgres — the test correctly
caught its own now-broken override. It kept passing on SQLite anyway, for
an unrelated reason discovered by printing every captured record: 984
stray `aiosqlite` DEBUG records were present (that driver logs every
cursor execute call, including bound parameters, independent of
SQLAlchemy's own `echo`/`hide_parameters`), and since the test's marker
ends up inside a bound parameter (the stored chat message JSON) on every
write to `chat_sessions`, one of those 984 happened to contain it. The
test's `debug_hits` filter never checked which logger emitted a record, so
it was satisfied by the wrong one — a real "distrust coincidence" case
(BACKEND.md §7). Fixed two ways: `caplog.set_level(logging.DEBUG,
logger="flowzy")` (the only mechanism that still works), and restricting
`debug_hits` to records whose logger name starts with `"flowzy."`, so an
unrelated library's own DEBUG output can never satisfy this assertion by
accident again, on either backend. Both backends pass now, verified.

**Why.** Fixing the routing in one shared function, rather than editing
every call site, is the minimal change that restores the intended
behavior without touching what any module logs — exactly what the task
asked for. The PII re-audit was explicit in scope ("do it again now that
output is real"); finding and fixing four more sites (plus the structural
`hide_parameters` class) is the point of doing it, not scope creep. The
`hide_parameters` exception to "level changes only" is deliberate: BACKEND.md
§4 prohibits logging customer data at *any* level, which a level change
alone cannot satisfy for an exception whose *value* is the leak.

**Rejected.** Editing all ~11 `get_logger(__name__)` call sites individually
to pass an already-namespaced string — functionally equivalent but far
larger a diff for no behavioral difference, and easy to miss one.
Configuring the root logger directly instead of namespacing under
`"flowzy"` — would also fix effective-level resolution, but every
third-party library's logger (already seen: `httpx`, `aiosqlite`,
`tzlocal`) would then also inherit `"flowzy"`'s level and start writing
into `logs/*.log`/console through this app's handlers, which is not
wanted. Leaving the two residual SMTP/Calendar exception-string vectors
unfixed by relaxing the "no content changes" constraint — rejected because
the task was explicit about that boundary and both are lower-probability,
better addressed together with whoever next does real work in those files.

**Consequence.** `LOG_LEVEL=INFO` (or any value) now actually governs what
reaches `logs/*.log` and console, for every module — a real, previously
false, load-bearing assumption throughout T7 and everything before it. Any
future `logger.debug(...)` call anywhere in `app/services`/`app/routers`
is now live the moment `LOG_LEVEL=DEBUG` is set — including the four sites
T7 downgraded and the five this session downgraded — so gating decisions
made under the belief that "DEBUG is inert anyway" no longer hold.

**Revisit if.** A future task wants a genuine audit trail of GDPR erasure
requests (who was erased, when) — that's a deliberate, retained,
access-controlled record, not something that belongs sitting at any level
in `logs/flowzy.log`'s general rotation; design it as its own feature
rather than restoring the erasure endpoint's log line to INFO. Also revisit
if `smtplib`/Calendar exception-string content ever needs closing — would
mean touching call-site content, out of this task's scope but named above
as a Finding.

---

## D49 — T6.5: `get_busy_slots()` returns `None` (not `[]`) when availability can't be determined; propagated through the whole read chain; a booking cannot be created into an unverified slot

**Decided.** `CalendarService.get_busy_slots()` now returns
`Optional[List[tuple]]`: `None` when availability could not be determined
at all (no valid token — `self.service` unset — or the read itself raised
`HttpError`/`RefreshError`/`TransportError`/`TimeoutError`/anything else),
`[]` only for a genuine, successful result of zero busy events. This
propagates: `get_available_slots()` returns `None` when `get_busy_slots()`
does (unchanged at `[]` for a closed/non-working day — a schedule fact,
not a calendar read, so it stays a determined empty result);
`get_next_available_days()` aborts its whole multi-day scan and returns
`None` the instant any date in the window comes back `None`, rather than
returning a partial list that looks complete; `is_slot_available()` returns
`Optional[bool]`, `None` meaning "cannot verify" — never coerced to `True`
or `False`.

Two customer-facing call sites act on `None`, chosen so the message renders
inside the normal conversational flow rather than as a dead end: (1)
`chat.py`'s day/time-ask fetch (both existing fetch sites) short-circuits
to the new `CALENDAR_CANNOT_VERIFY` message the moment the fetch returns
`None` AND `phase == "collecting"` AND `booking_state["awaiting_field"]` is
`"day"` or `"time"` — gated specifically to `"collecting"`, not
`"scheduling"`, so a stale `awaiting_field` value left over from before the
scheduling phase never intercepts the "da" confirmation turn (that turn
goes through call site 2 instead, deliberately, so the two guards stay
separable and independently testable). Earlier fields (service/name/email)
never consult calendar data and are unaffected — verified by reading
`ASK_SERVICE`/`ASK_NAME`/`ASK_DAY_WITH_SCHEDULE`'s own render paths,
none of which touch `available_days`. (2)
`AppointmentService.create_appointment()`'s booking-time `is_slot_available()`
check refuses to create the appointment row when the result is `None`
(previously: fell through to the `not is_available` branch's sibling code
path and always proceeded, since the old contract made "couldn't check"
and "confirmed free" identical), returns the same `CALENDAR_CANNOT_VERIFY`
message to the customer, and notifies the owner via a new
`_notify_owner_calendar_unavailable()` helper — built directly from
`appointment_data`, not from an `Appointment` row, since none is created in
this path (T6/D46's `calendar_sync_failed_at` marker assumes a row that
this scenario deliberately never writes).

**Why the `None`-vs-`[]` shape, specifically.** The task named this shape
as "the obvious one" and asked for the alternative to be read out before
choosing it — done: the alternative would have been a second return value
(e.g. a `(slots, ok)` tuple, or a dedicated `AvailabilityResult` type) or a
raised exception. A tuple/dataclass return would touch every call site's
unpacking regardless of which layer changed, for the same information a
sentinel already carries for free in a codebase where `[]` and a populated
list are otherwise interchangeable truthy/falsy checks throughout (`if not
booking_state.get("day")`-style checks are the dominant idiom here — see
D19/D20/D38's own text). Raising an exception was rejected because
`get_busy_slots()`/`get_available_slots()`/`get_next_available_days()`
already have an established, tested "we swallow calendar failures and
return an empty-shaped value, never raise" contract (D46) that
`chat.py`/`appointment_service.py` are written against and tested against
(`test_t6_3_availability_fetch_logging.py`'s own timeout test asserts
exactly this - "falls back to `[]`... behaviour unchanged"); `None` keeps
that contract's shape (never raises) while finally giving it a second,
distinguishable value. `is_slot_available()` becoming `Optional[bool]`
rather than raising for the same reason - its one production caller
(`appointment_service.py:117`) already wraps the call in a
try/except that re-raises real bugs unchanged; making "can't verify" a
third exception type would conflate a legitimate business outcome with the
"genuinely unexpected local bug" class that except block exists for.

**What each caller does with it, concretely** (read directly, not assumed,
per the task's explicit instruction): `get_busy_slots()` has no caller
outside `calendar_service.py` itself. `get_available_slots()` likewise has
no caller outside `calendar_service.py` (`get_next_available_days()` and
`is_slot_available()` are its only two callers). `get_next_available_days()`
has exactly two production callers, both in `chat.py`, both already wrapped
in `asyncio.wait_for(timeout=8.0)` inside a `try/except` that already
existed for the timeout case — that except block is untouched (still logs
and falls back to `[]`; a `None` return from the awaited call is not an
exception, so it never reaches that except at all, it's handled by the new
`if available_days is None:` check placed right after the `await`).
`is_slot_available()` has exactly one production caller,
`appointment_service.py:117`, inside a try/except that only ever fires for
a genuinely unexpected local bug (D46's own comment there, still accurate)
- `None` is a normal return value, not an exception, so it's handled by a
new `if is_available is None:` check placed after that try/except, not
inside it.

**Why this message is distinct from "no slots", and what breaks if merged.**
`ASK_TIME_NO_SLOTS`/`DAY_REQUESTED_FULL` mean "the calendar was
successfully read and is genuinely full" - the correct response is to
offer the next real opening or ask for a different day, because the
business truly has no room. `CALENDAR_CANNOT_VERIFY` means "nothing was
read at all" - offering alternatives here would be inventing them, since
there is no data to offer them from. Merging the two would produce one of
two wrong behaviours depending on which side won: either a dead-token
business reads to every customer as permanently, suspiciously fully
booked (silently making the business look closed for as long as the token
stays dead, with no distinguishing signal for Dobre to notice from logs
alone - `test_t6_3`'s own logging distinction exists for exactly this),
or - the actively dangerous direction, and the whole reason T6.5 exists -
a calendar failure reads as "no slots exist to conflict with", making
every hour look free and letting the bot confirm bookings nobody checked.
`test_genuinely_no_slots_stays_distinct_from_unavailable`
(`tests/harness/test_t6_5_...py`) hits the identical call site (the time
ask, right after a day pick) with a real empty-slots day versus a `None`
result, and asserts the two render different text - the one assertion that
proves the merge didn't happen.

**The booking-time guard.** Before T6.5, `create_appointment()` called
`is_slot_available()`, got `True` back from a dead-token `CalendarService`
(the exact defect being closed), and proceeded to create a `CONFIRMED`
row - the double-booking risk Dobre's decision exists to prevent (two
customers told "you're booked" for the same slot, discovered only when
both show up). Now a `None` result refuses the booking outright: no row is
created, the customer is told to call, and the owner is emailed directly
(unlike T6's mark-and-notify path, there is no `Appointment` row at this
point to set `calendar_sync_failed_at` on, so `_notify_owner_calendar_unavailable()`
is a parallel, appointment_data-driven alert down the same
`EmailService.send_owner_alert()` seam D45/D46 established). This is
deliberately NOT the same outcome as T6's own mark-and-notify path, even
though both ultimately reach for the same owner-alert mechanism: T6's path
fires *after* availability was already confirmed clean and only the
calendar *write* failed (safe to keep the row - the slot really was free
at the moment of booking), while T6.5's path fires when availability was
never confirmed at all (unsafe to keep a row - the slot's status is
unknown).

**Rejected.** A `(slots, ok)` tuple or dedicated result type instead of a
`None` sentinel - see "Why the shape" above. Raising an exception from
`get_busy_slots()`/`get_available_slots()`/`get_next_available_days()` -
would break D46's own established "these never raise" contract and its
existing test pin. Creating the appointment row anyway and marking
`calendar_sync_failed_at` (reusing T6's exact path verbatim) - would create
a `CONFIRMED` row into a slot nobody verified, which is the precise
scenario Dobre's decision exists to prevent; T6's marker is for a
different, safer situation (see above). Propagating the specific failure
category (revoked_token/timeout/server_error) into the booking-time owner
email - would need new plumbing through `is_slot_available()`'s single
boolean-or-`None` return across three function layers for one email's
wording; deferred, see "Revisit if".

**Consequence.** Three pre-existing `test_services.py` unit tests
(`TestCalendarSlotDuration::test_default_60_min_slots`/`test_30_min_slots`/
`test_45_min_slots`) set `svc.service = None` purely to get a clean, empty
busy list for unrelated slot-duration-arithmetic assertions - exploiting
the exact collapse this decision closes. Fixed in place (assertions
unchanged) to stub `get_busy_slots()` directly instead, matching a sibling
test in the same class that already did this
(`test_busy_range_blocks_overlapping_slots`). Separately,
`tests/test_t07_defects.py::TestD5ZeroGptCallsPreserved` asserted
`appointment_created is True` after a full clean booking - its own
`_fake_calendar()` helper (defined at the top of that file) only ever
patches `app.routers.chat.get_calendar_service`, never
`app.services.appointment_service`'s own import, so the booking-time check
has always run against a real, credential-less `CalendarService`. Before
T6.5 that returned `True` (the defect), so the booking silently succeeded
and got marked/notified by T6's path - Session 43's own log entry named
this "a silent side effect... harmless" at the time. T6.5 is exactly what
makes it no longer harmless, so the assertion was updated (not weakened)
to the new, correct outcome (`appointment_created is False`, the new
message, `phase` stays `"scheduling"`); D5's actual proof - zero GPT calls
across the whole flow, including this turn - is unaffected, since
`AIService.chat` stays monkeypatched to raise for the entire test and
still never fires.

A separate, unrelated pre-existing test
(`test_s12_closed_sunday_shows_real_next_open_day`) started failing this
session purely because real wall-clock time crossed the date its hardcoded
fixture assumed - confirmed NOT caused by this decision (identical failure
against unmodified `HEAD`). Not fixed here; filed as a Finding in
`docs/BACKEND-STATE.md`. `pytest -q`'s floor is therefore two named
failures as of this session (`test_rate_limit_headers`, unchanged since
D17, plus this new one), not one - noted here so a future session doesn't
mistake the second one for a T6.5 regression.

**Revisit if.** A future task wants the booking-time owner email to name
*why* availability couldn't be verified (revoked token vs. timeout vs.
server error) rather than a generic "the connection isn't working" line -
requires threading the category out of `get_busy_slots()`'s internal
`categorize_calendar_failure()` call, through `get_available_slots()` and
`is_slot_available()`, as a second return value or alongside the `None`
sentinel some other way. Also revisit if `get_next_available_days()`'s
"abort on first `None`" behaviour ever needs to become "skip just that one
date and keep scanning" - rejected here because `self.service` is fixed
for the object's whole lifetime, so a real dead token fails identically on
every date and a partial scan would just be slower for the same outcome,
but a future failure mode where individual dates fail independently (not
modeled today) would need this reconsidered.

---

## D50 — T8: credentials encrypted at rest with Fernet, key from one function, decryption failure never returns a working credential

**Decided — the key.** `CREDENTIAL_ENCRYPTION_KEY` lives in an environment
variable on Railway, alongside `DATABASE_URL`. This is a deliberate,
documented trade-off, not a claim of strong protection.

**What it protects against:** a leaked database backup, an exposed dump,
read-only DB access, a misconfigured Postgres, a stolen disk. **What it
does not protect against:** full compromise of the runtime environment,
where an attacker has both the database and the environment (the key is
right there next to it). The most likely real leak for this app is a
backup or a dump, not a full environment compromise, so this is worth
doing — but it is not theatre, and must never be described as more than
this, in the code, the docs, or anything Dobre could paraphrase into a DPA.

The key's source is one function, `get_encryption_key()`
(`app/utils/crypto.py`). Moving to a KMS later changes only that
function's body — nothing about how encryption/decryption itself works.

**Decided — library.** `cryptography`'s `Fernet` — authenticated symmetric
encryption, no mode or IV decisions to get wrong. Not already a dependency
(confirmed: not importable, not in `requirements.txt`, not pulled in
transitively by `google-auth`); added (`cryptography>=42.0.0`), as the
task itself named as acceptable.

**Decided — storage shape.** Self-describing ciphertext, no new column, no
schema change:
- `google_token` (a `Text` column): an `enc:v1:` prefix marks ciphertext;
  an unprefixed value is legacy plaintext (pre-migration), returned as-is.
- `email_config` (a `JSON` column, stays declared `JSON`): the whole dict
  is `json.dumps`'d then encrypted as one blob; an encrypted row's DB
  value is therefore a JSON *string*, while a legacy, not-yet-migrated
  row's value is still a JSON *object* (dict). The value's own Python type
  (`str` vs. `dict`) on read is the marker — SQLAlchemy's `JSON` type
  already round-trips that distinction on both dialects for free, so
  neither the migration nor the `TypeDecorator` needs a separate flag
  column or an `ALTER COLUMN TYPE`.

**Decided — where encryption/decryption happens.** A SQLAlchemy
`TypeDecorator` per shape (`EncryptedText`, `EncryptedJSON`,
`app/utils/crypto.py`), applied directly on the two `Column(...)`
declarations in `client.py`. This is the layer that makes both halves of
the task's own requirement true at once: a future *write* cannot
accidentally store plaintext (every ORM write through any session goes
through `process_bind_param`, with no opt-out), and a future *read* cannot
accidentally bypass decryption (every ORM read goes through
`process_result_value`). A service-layer wrapper or explicit per-call-site
encryption were rejected — either only protects the call sites that
remember to use it; a future consumer (an admin script, a new service, a
test fixture) reading or writing `client.google_token` directly would
either get raw ciphertext (safe but broken) or, worse, silently write
plaintext (the actual danger this task exists to close). The column-level
type decorator makes that structurally impossible rather than a matter of
discipline.

**Decided — decryption failure.** Never returned as a working credential,
and never raises at the ORM boundary. The second half matters as much as
the first: SQLAlchemy processes every mapped column eagerly when a
`Client` row loads (`select(Client)` hydrates all columns before returning
the object), so a `TypeDecorator` that raises on a bad decrypt would crash
*any* read of that row — listing clients, an incoming chat message for
that `client_id`, a GDPR export — not just the calendar/email code paths
that actually care, over one damaged column. Traced directly through
SQLAlchemy's row-hydration path before choosing not to do this, not
assumed. Instead each `TypeDecorator` catches its own `DecryptionError`,
logs `ERROR` (never the key, never plaintext), and returns a
distinguishable sentinel — `DECRYPTION_FAILED` (a string no legitimate
token/pickle bytes could ever equal) for `EncryptedText`,
`{"_encryption_error": True}` for `EncryptedJSON` — rather than collapsing
into `None`/`{}` indistinguishably from "never configured".

**What each caller does with that sentinel, concretely:**
- **Calendar** needed no new code path. `CalendarService._authenticate()`
  already has a nested try/except around parsing `self.client.google_token`
  (JSON-credentials parse, falling back to pickle) that catches *any*
  garbage value and falls through to "no valid credentials" — traced by
  hand that a `DECRYPTION_FAILED` string flowing through this cascade
  lands in exactly that branch, `self.service` stays unset, and T6.5's
  existing `None`-propagation (D49) already renders `CALENDAR_CANNOT_VERIFY`
  to the customer and alerts the owner at booking time. One explicit early
  check was still added (`if self.client.google_token ==
  DECRYPTION_FAILED:`) purely so the log line says *why* directly, instead
  of via two extra caught exceptions with a generic message.
- **Email did need new code** — this is Dobre's Correction 1, and the
  reasoning is worth restating: a client whose email credential just broke
  is not the same situation as a client who never configured one. Their
  confirmation emails silently stop arriving either way, but only the
  first case is *new* and actionable — T6 already established the pattern
  for exactly this class of problem (keep going, mark it, tell the owner),
  and there was no reason to invent a different shape for email.
  `EmailService.__init__` now sets `self.credentials_corrupted` from the
  JSON sentinel (kept distinct from `self.enabled`, which still reflects
  whether *any* usable credential — the client's own or a system-level
  fallback — exists); `send_confirmation()` refuses outright when
  corrupted, **deliberately not** falling back to a system-level SMTP
  account for a customer-facing send even when `self.enabled` ends up
  `True` via that fallback — a customer confirmation silently going out
  from a different account than the one the client configured is a bigger,
  undiscussed change than this task asked for, so the booking still
  succeeds and this one channel just doesn't fire, the same shape as
  calendar's "cannot verify".
  `AppointmentService.create_appointment()`'s email block checks the flag
  and calls a new `_notify_owner_email_credentials_corrupted()` instead of
  `send_confirmation()` — reusing `send_owner_alert()` (T5/D45's seam),
  **not a parallel channel**, per the task's explicit instruction.
  The trap the task named directly: the credential needed to send *this*
  alert may be the same corrupted one. Traced, not assumed:
  `EmailService.__init__` already falls back to system-level
  `SMTP_USER`/`SMTP_PASS` (`app/config.py`'s `Settings`) whenever the
  per-client config is empty — which a corrupted `email_config` collapses
  to internally — so `send_owner_alert()` (same `EmailService` instance)
  still reaches the owner *if* a system-level SMTP account happens to be
  configured. Today's production `.env` has none set
  (`docs/BACKEND-FACTS.md` §7), so this fallback is currently inert, but
  where it isn't, `_notify_owner_email_credentials_corrupted()` checks
  `email_svc.enabled` **before** calling `send_owner_alert()` and logs a
  distinct `ERROR` instead when it's `False` — calling
  `send_owner_alert()` anyway and trusting its return value would be
  wrong, because with no real SMTP configured that call takes the
  `[MOCK]` path and returns `True`, which would silently look like the
  alert worked when nothing was sent. A twin
  `_notify_owner_calendar_credentials_corrupted()` exists for the same
  reason on the calendar side, used only by the startup check below (a
  live booking's own calendar-unavailable path already has one, T6.5).

**Decided — the startup key check has a bounded failure rule (Correction
2).** `CREDENTIAL_ENCRYPTION_KEY`'s *format* is validated at `Settings`
construction (`app/config.py`, same `field_validator` pattern as
`OPENAI_API_KEY`) — missing or malformed, the app never boots, before any
request or DB touch. That cannot catch a well-formed but **wrong** key
(rotated, rolled back, copy-pasted from a different environment) — the
only way to catch that is to try it against real stored data, which is
what `main.py::_verify_credential_encryption()` does, once, right after
`init_db()`, before client sync.

The rule, argued rather than defaulted, per the task's own instruction:
every stored `google_token`/`email_config` is read through the normal ORM
(so each one is already decrypted-or-sentinel'd). If **every** one that
exists fails to decrypt, that is the key itself — abort startup outright,
because a service that boots fine and then cannot read a single credential
is worse than one that refuses to boot. If **only some** fail, the key is
fine and specific rows are individually damaged (an interrupted write, bit
rot, a manual DB edit) — refusing to boot over one bad row would take
every *other* client offline for a problem that has nothing to do with
them, so instead: log each one at `ERROR` and notify its owner (same
mechanism a live booking's own corrupted-credential path already uses),
then start normally. A fresh database with nothing encrypted yet is a
no-op either way.

**This is a decision, not the only defensible one, and the task asked for
that to be said plainly.** At this app's current scale — a handful of
client folders, not hundreds — "every credential failed" is a much weaker
statistical signal than it would be at scale: one client with one bad row
already *is* 100% of a 1-credential sample, which the abort branch would
treat identically to a genuinely wrong key. Accepted anyway: the
alternative (never aborting, always treating every failure as "some rows
are damaged") can't distinguish a wrong key from mass corruption at all,
which is the more dangerous blind spot of the two — a wrong key deployed
by mistake would otherwise run for however long it takes someone to notice
every calendar/email integration silently failing, one owner-alert at a
time, instead of refusing to boot at deploy time. **Revisit if the client
count grows enough that the sample-size caveat above stops being
credible** — see "Revisit if" below.

**Decided — the migration.** `012_encrypt_client_credentials`
(`migrations/versions/20260823_0012_012_encrypt_client_credentials.py`) is
a pure data rewrite — no `ALTER COLUMN`, no new column, both columns keep
their existing declared SQL type. Idempotent by construction (checks the
same self-describing marker the `TypeDecorator`s use before touching a
row — an already-encrypted row is a no-op, not a double-encrypt). Refuses
outright, before touching a single row, if the key isn't set:
`get_encryption_key()` is called explicitly at the top of `upgrade()`, and
merely *importing* `app.utils.crypto` already imports `app.config`, whose
`Settings()` construction has already validated the key by the time any
Alembic revision's `upgrade()` can run at all. `NULL`/empty values are
left untouched (nothing to protect, and `encrypt_value()` passes them
through unchanged). `downgrade()` reverses it (decrypts back to
plaintext), for symmetry, not because it's expected to be used routinely.

**Decided — key rotation, not built.** What it would concretely require:
(1) a second, "previous" key alongside the current one, tried in order by
`_get_fernet()`/`decrypt_value()` when the primary fails — `Fernet` has no
native multi-key support, so this would be a small wrapper trying each key
in turn; (2) a script (structurally identical to the migration above:
read every row, decrypt with whichever key works, re-encrypt with the new
one, write back) run once against the live database; (3) the old key kept
available only for the duration of that script's run, then discarded.
Nothing in this design blocks that: `get_encryption_key()` being the one
function every encrypt/decrypt call goes through is exactly what a
rotation script would extend, not fight.

**Rejected.** Raising `DecryptionError` at the `TypeDecorator` boundary
instead of returning a sentinel — would crash any read of an unrelated
column on the same row, see "Decided — decryption failure" above. A
`(slots, ok)`-style tuple return or a dedicated result type instead of a
sentinel value — same reasoning D49 already used for `get_busy_slots()`'s
`None`: a second, distinguishable value achieves the goal without touching
every call site's unpacking. Falling back to a system-level SMTP account
for a *customer-facing* confirmation when the client's own credential is
corrupted — would silently change which account a patient's confirmation
email appears to come from, a bigger and undiscussed change than "notify
the owner". Deferred (asymmetric) column loading (SQLAlchemy `deferred()`)
as a way to let decryption raise safely without touching unrelated
columns — would require every `client.google_token`/`client.email_config`
read site to become an explicit async attribute load
(`AsyncAttrs`/`session.refresh()`), a much larger and riskier change for
an async ORM than the sentinel approach, for a benefit (raising instead of
sentinel-and-check) that isn't needed once the sentinel exists. Always
aborting startup on any single decrypt failure — rejected per Correction
2's own reasoning above. Never aborting — same place, opposite direction,
rejected because it can't distinguish a wrong key from isolated row damage
at all.

**Revisit if.** The client count grows large enough (order of dozens, not
the current handful) that "every credential failed" becomes a reliable
signal on its own terms rather than one that a single unlucky client could
trigger — at that point the bounded-failure threshold in
`_verify_credential_encryption()` could tighten (e.g. requiring a minimum
sample size before treating 100% failure as conclusive) without changing
the underlying mechanism. Also revisit if Dobre signs a contract term that
requires a managed KMS (a specific enterprise client's security
questionnaire, a compliance certification) — `get_encryption_key()` is the
one seam that changes; nothing about `EncryptedText`/`EncryptedJSON`
themselves would need to.

---

## D51 — T8.5: GDPR export scoped to one customer, a session-splitting fix to make that scoping actually hold, and the dead-column Finding behind why it was possible

**Decided — export scoping.** `GET /gdpr/data-export/{client_id}` (took no
customer identifier, returned every appointment for the whole tenant) is
now `GET /gdpr/data-export/{client_id}/{email}`, matching
`DELETE /gdpr/delete-customer/{client_id}/{email}`'s own shape exactly.
Returns `AppointmentService.get_customer_appointments(client_id, email)`
(same `(client_id, customer_email)` filter `delete_customer_data()`
already used — a new read-only counterpart, not new matching logic) plus a
new `"chat_sessions"` key from `SessionService.get_customer_sessions()`.

**Why export must cover exactly what erasure covers, structurally, not by
convention.** T8's own GDPR audit found the asymmetry: erasure removes
appointments *and* chat sessions, scoped by email; export returned every
customer's appointments for the tenant and no session data at all — a
compliance access request answered with someone else's data is a breach,
and an export that covers less than erasure means the two disagree about
what "this person's data" is. `SessionService.get_customer_sessions()` and
`SessionService.delete_customer_sessions()` now both call one private
method, `_find_customer_sessions()` — the scan (client's sessions, then a
case-insensitive substring check for the email across each session's
joined message content) lives in exactly one place. Two copies of the same
scan could drift the moment either one is touched without the other in
mind; one method called twice cannot.

**Decided — no production caller broke.** Grepped the whole repo
(`app/`, `static/`, `scripts/`, tests, docs) for `data-export` before
changing the signature — no script or `static/widget.js` call exists, only
test files and this project's own docs reference the URL. Five existing
tests hit the old one-segment URL and needed updating (not weakening — the
old shape *was* the defect): `tests/test_api.py`'s three
`TestGDPREndpoints` export tests, `tests/test_production_ready.py`'s two
`test_gdpr_no_auth`/`test_gdpr_wrong_key`, and
`tests/harness/test_t45_2_client_id_shape_validation.py`'s NUL-byte export
test — all updated to the two-segment URL (a placeholder email where the
test's own point is auth/shape, not data). One test rewritten more
substantially: `tests/harness/test_t4_3_..._gdpr_erasure.py`'s
`test_data_export_scoped_to_one_tenant_does_not_include_the_others_row`
asserted the tenant-wide shape directly — updated to the new URL and
extended to prove the same colliding-email tenant-isolation property for
the new `chat_sessions` key too, reusing the erasure test's own fixture
shape (not a new mechanism).

**Decided — auth unchanged, re-argued.** `Depends(verify_admin_key)` +
`Depends(validate_client_id_shape)`, re-verified against `app/auth.py`
directly (not carried over from T4/T4.5 without checking) — still
accurate. Judged still correct, if anything more clearly correct now: the
endpoint returns one identifiable person's full record (name, email,
conversation content), the same sensitivity class `delete-customer` is
also gated at admin-only for. Not widened to `verify_client_key` (D1) —
that credential's whole design purpose is appointment reads for a
business's own dashboard use, and using it here would let a lower-trust
key pull a customer's full personal record than the paired erasure
endpoint requires.

**Decided — the session-splitting fix (the part that makes the scoping
actually hold).** Without this, scoping export by email alone would still
be wrong in one case: T3e.5's repeat-booking path ("mai vreau una",
D41) resets `booking_state` on a completed booking but keeps the same
`session_id`, so if the *next* booking in that same browser conversation
uses a *different* customer's email, one `ChatSession` row ends up
containing both people's typed content. `_find_customer_sessions()`'s scan
would then return/delete that whole row for either email — export for
customer B would include what customer A typed, and erasure requested by
B would delete A's data. Fixed at `app/routers/chat.py`'s `phase == "done"`
+ `is_booking_intent()` site (the same one T3e.5/D41 already touches, not
a new mechanism): on the repeat-booking trigger, `session_id`/`history`
are reassigned via `session_svc.get_or_create(client_id, None)` — the same
"unknown/expired session_id" path `get_or_create()` already takes, not a
new one. Because `session_id` is a single local variable every one of
`chat.py`'s ~30 dispersed `save_messages()`/`ChatResponse()` call sites
already references by name, reassigning it once at this one point is
enough — none of those call sites changed.

**Decided — split unconditionally, not only when the new email turns out
to differ.** The precise trigger ("only split if the next booking's email
is actually different") is not implementable at this decision point
without either knowing the future or restructuring: the new booking's
email is not known yet here — it hasn't been collected this turn (`"mai
vreau una"` carries no email) — so "split only if different" would mean
deciding *after* the email is collected, by which point one or more turns
("mai vreau una", possibly a service/name turn too) have already been
saved under the *old* session_id via `save_messages()` at whichever of the
dispersed return sites handled them. Correcting that after the fact would
mean re-keying already-saved messages from inside one of those sites — the
kind of restructuring T1.5 gates, for a task that explicitly said not to
touch `chat.py`'s structure. Splitting unconditionally is a strict
superset of the safety property (a session can never end up holding two
customers' data, whether or not the split turns out to have been
"necessary" for a given repeat booking) and requires no new state to
survive the `DEFAULT_BOOKING_STATE` reset. Its only cost: a same-person
repeat booking (S26) now spans two `ChatSession` rows instead of one — S26
re-run and re-verified to still pass unchanged (nothing in it, or anywhere
else in this codebase, depends on cross-booking session continuity;
`booking_state` is reset to defaults on every repeat booking regardless,
same-person or not, and GPT is never called for a clean flow either way,
D5).

**What each caller does with the split, verified, not assumed:**
`tests/harness/test_t85_session_split_on_different_customer_repeat_booking.py`
drives a real two-customer conversation over HTTP and asserts, directly:
the second booking's `session_id` differs from the first's; the two
`ChatSession` rows' content does not cross-contain the other customer's
email; a `GET /gdpr/data-export/.../{second_email}` afterward contains
neither the first customer's email nor name anywhere in its
`chat_sessions`; and `test_s26_repeat_booking.py` (same-customer repeat
booking) still passes unchanged.

**Decided — the dead column, filed correctly, not fixed.**
`ChatSession.customer_email` (`app/models/session.py`) is a real, indexed
column whose comment claimed it was "populated on booking for GDPR
erasure" — grepped every write site in the codebase; nothing writes it,
ever. `tag_session_email()` only appends to the JSON `messages` list. This
is the underlying reason `_find_customer_sessions()` has to scan message
content as a substring match instead of doing an indexed
`WHERE customer_email = ?` lookup, which is in turn the reason a session
*can* structurally hold ambiguous/multi-customer content in the first
place (a scan has no natural single key to split on; an exact column
would). Comment corrected in place to say plainly that the column is
unpopulated — not deleted (per Dobre's explicit instruction), so the next
person doesn't have to rediscover this by grepping the way this session
did. Filed as a Finding (`docs/BACKEND-STATE.md`), with what using it
properly would require: write it alongside `tag_session_email()`'s
existing write, backfill a migration for existing rows, then switch
`_find_customer_sessions()`'s query from a Python scan to a real
`WHERE client_id = ? AND customer_email = ?`. Not built here — bigger than
T8.5's own scope (scoping export to match erasure), and changes matching
semantics (exact vs. substring) in a way that deserves its own look at
whether anything currently relies on the substring match's looseness.

**Rejected.** Keeping export's old client-wide shape and only adding a
`chat_sessions` key — would still be a data breach in response to a
compliance request, the more serious of the two problems T8's audit found.
Widening the export endpoint's auth to `verify_client_key` — see "Decided
— auth unchanged" above. Fixing the dead column in this task — correct
diagnosis, wrong scope; it would touch the write path, need a backfill
migration, and change matching semantics, none of which T8.5 was asked to
do. Splitting the session only when the new email is confirmed different —
see "Decided — split unconditionally" above; not implementable here
without restructuring `chat.py`.

**Revisit if.** `ChatSession.customer_email` is ever actually populated (a
future task) — `_find_customer_sessions()` should switch to an exact query
at the same time, and the session-splitting fix here could then key off an
exact prior-booking email instead of splitting unconditionally, if the
same-person-repeat-booking session-continuity cost above ever turns out to
matter for something (e.g. T7.6's frequent-questions report wanting one
row per visit rather than one row per booking).

---

## D52 — FIX-MANUAL-1: nine defects from a real manual conversation, five mechanisms

**Decided.**

1. **Anti-invention coverage.** `_build_booking_instruction()`'s idle-phase
   branch (`phase not in ("collecting", "scheduling")`) and the Starter
   no-calendar prompt block in `build_system_prompt()` both now carry the
   same anti-invention constraint the collecting/scheduling branch and the
   `answering_question=True` escalation already had (T0.9's Finding,
   Session 22). `phone` is threaded as a new parameter into
   `_build_booking_instruction()` so the approved "I don't have that
   information" fallback can name the real contact number. Deliberately
   NOT fixed in the same pass: `available_days` still isn't rendered into
   the idle-phase prompt text — GPT is now told not to invent a slot, but
   still can't correctly answer a real availability question while idle.
   Surfacing real slot data into a prompt that currently has none was
   judged materially larger than "add a forbidding sentence" and is filed
   as a still-open Finding (see BACKEND-STATE.md, Session 51).

2. **Fuzzy service matching — whole-string to per-word, with a coverage
   rule.** `find_fuzzy_service_guess()` now splits both the message and
   each service name into significant words (≥4 diacritics-stripped
   characters — words under that are never a match candidate on either
   side, closing the "filler word matches everything" risk: "de" in
   "consultatie de urgenta" is 2 chars, always excluded) and compares word
   to word instead of the whole message to the whole name. A second rule
   was needed, found empirically (not designed up front): when the message
   has AT LEAST as many significant words as the service name, every one
   of the service's words must match within threshold or the service is
   disqualified outright — not merely penalized. Without this,
   `test_s16_three_letters_wrong_no_guess_shows_list` broke, because a
   message that gets one common word right ("urgenta") while completely
   botching another ("cxnsyltatze" vs "consultatie", 3 edits) still scored
   as a partial match under a naive per-word sum. When the message has
   FEWER words than the service name, partial coverage is allowed but
   penalized via a `(unmatched_count, summed_distance)` tuple — this is
   what lets a one-word reply ("coroane") guess into a two-word service
   ("coroana ceramica") without that becoming a free pass once word counts
   are equal, and what keeps "detartraje" (had it reached the fuzzy tier —
   in practice it's caught one step earlier, by the exact/prefix tier)
   from tying "detartraj" against "detartraj ultrasonic" (both contain the
   word "detartraj"; the tuple ranks the service with zero unmatched words
   ahead of the one with one).

3. **Two-message email correction.** New `_is_email_change_intent()`
   (keyword check: "alt"/"altă"/"corectez"/"greșit"/"diferit" + "email"/
   "mail") detects an announcement with no address yet, at the
   confirmation phase only (`chat.py`'s SC2 block). Deliberately excludes
   "schimb"/"altul"/"alt serviciu" — already claimed by the pre-existing
   `_is_abort()` (cancels the WHOLE booking, checked earlier in the
   handler) — so the two mechanisms never compete for the same message. A
   transient `booking_state["_awaiting_email_correction"]` flag is saved
   WITHOUT the usual underscore-key strip that every other short-circuit's
   save call applies — the same technique `_rejected_time` already uses
   (set by `extract_all_fields()`, read at the top of the next turn) to
   survive to the following turn. While the flag is set, the next message
   is read as an email attempt unconditionally — an address captures and
   re-confirms (reusing the SAME code path the one-message case
   S7/S8 already prove: `EMAIL_CHANGED_MID_FLOW` +
   `build_final_confirmation_message()`); anything else, including a
   syntactically invalid address containing digits (which the day-
   resolution checks further down would otherwise misread as a
   day-of-month), gets `INVALID_EMAIL` and keeps the flag for another
   attempt.

4. **GPT-already-asked detection.** `gpt_reply_already_asks_field()`
   (`ai_service.py`) is a keyword-substring check — generalized from the
   SUFFIX mechanism that already existed for a different call site (BUG 3
   FIX / S14, `chat.py`) into one shared table (`_FIELD_ASK_KEYWORDS`),
   rather than a new technique invented for this call site. Applied at
   D20's classifier QUESTION(other) collecting-phase escalation
   (`chat.py`) — the exact site the transcript's own duplicate ("Cum vă
   numiți?" twice in one reply) came from. `answering_question=True` was
   checked and confirmed already passed correctly there — the defect isn't
   a missing/wrong argument, it's that GPT doesn't reliably follow the
   resulting instruction, and Python's own field-append used to be
   unconditional regardless. A structurally identical sibling
   (`chat.py`'s SC2Q scheduling-phase question handling, which
   unconditionally appends the full confirmation re-render) was found but
   NOT fixed — no direct transcript evidence it fires, and the
   "confirmation" field's own keywords ("confirm"/"corect") are far more
   collision-prone with an unrelated GPT answer than a field noun like
   "email" is, so applying the same mechanism there carries a real
   false-positive-suppression risk this task's evidence doesn't justify
   taking on. Filed as a Finding (BACKEND-STATE.md, Session 51).

5. **Date-resolver overconfidence + weekday capitalization** (two
   related but separate fixes, same investigation). `dateparser` treats
   `+` (and other characters no legitimate date shape in this domain ever
   contains: `* = < > ^ ~ _ | \`) as an ad-hoc day/month separator exactly
   like `.` or `/` — reproduced directly against the installed package,
   not assumed: `dateparser.parse("25+7", ...)` confidently returns 25
   July. Fixed with a character-denylist check placed INSIDE
   `resolve_day_outcome()` itself, deliberately not folded into
   `_has_date_signal()` — that function also gates `chat.py`'s OUTER "is
   this worth treating as a date attempt at all" check; an early version
   that put the denylist there made `_has_date_signal("25+7")` return
   False, which skipped the whole day-outcome short-circuit and produced a
   generic re-ask instead of the required `DAY_NOT_UNDERSTOOD` — caught by
   this session's own new test failing, not by inspection, fixed by moving
   the check one layer in so the outer gate is untouched and only the
   inner "should I trust what dateparser just told me" decision changes.
   Capitalization: audited every `_day_phrase_from_state()`/
   `_day_phrase_from_entry()` call site in `ai_service.py` and `chat.py`
   (18 total) against its actual template position. 5 render a
   sentence-initial `{day}` (2 in `build_day_outcome_message()`'s
   `DAY_OUTCOME_CLOSED_WEEKDAY`/`DAY_OUTCOME_FULL` branches; 3 in
   `chat.py` where `ASK_TIME_WITH_SLOTS` opens a new sentence right after
   `DAY_CHANGED_ACK`'s or `TIME_REQUESTED_TAKEN`'s own closing
   punctuation) and were rendering it lowercase — fixed to
   `capitalize=True`. The other 13 sites are genuinely mid-sentence and
   were already correct — left untouched.

**Also decided, smaller.** Two new day-outcomes,
`DAY_OUTCOME_BARE_DAY_NEEDS_MONTH` and `DAY_OUTCOME_MONTH_NEEDS_DAY` — a
bare day number with no month, resolving into the past, is ambiguous about
WHICH month (not a deliberate past reference — an explicit "12 iulie"
still gets the existing `DAY_IN_THE_PAST` wording, since the customer WAS
explicit); a bare month name is an incomplete date, not a request beyond
the booking window. `INVALID_EMAIL`'s own RO text was informal since
T0.6c — corrected directly (it was already routed through
`app/messages.py`; there was no second hardcoded site, contrary to what
the defect report guessed might be the case). Two greeting sources fixed:
`ai_service.py`'s hardcoded RO fallback (T0.9's Finding) and 4 client
config greeting fields (`demo_professional_ro`'s `greeting_template`,
`demo_starter`, `demo_starter_ro`, `dobre_starter`'s `welcome_message`).

**Why.** Each mechanism reuses or extends something the codebase already
does elsewhere (the SUFFIX keyword check, the `_rejected_time`
unstripped-save technique, the collecting/scheduling branch's existing
anti-invention sentence) rather than inventing a new pattern per defect —
consistent with T0.10's own established style of small, deterministic,
auditable Python for classification and short-circuit decisions, and with
this task's own constraint against restructuring `chat.py`. The fuzzy-
matching coverage rule and the date-resolver layering (denylist inside
`resolve_day_outcome()`, not `_has_date_signal()`) were both found by a
regression breaking, not designed correctly the first time — recorded
here so a future session doesn't reintroduce either mistake while
"simplifying."

**Rejected.** For Defect 9: applying `gpt_reply_already_asks_field()` to
the SC2Q sibling site too — rejected for now, no transcript evidence and a
real false-positive-suppression risk from the "confirmation" keyword set's
generic words; revisit if evidence surfaces. For Defect 8: including
"schimb"/"altul" in the email-change-intent word list — rejected, both
already belong to `_is_abort()`'s own phrase list and a message containing
either is intercepted by that check first regardless of what this task
did downstream; including them anyway would have been dead code. For
Defect 6: folding the punctuation denylist into `_has_date_signal()` —
tried first, reverted after it broke the outer gate (see "Decided" above).

**Consequence.** `TestD5ZeroGptCallsPreserved` re-verified passing, then
traced by hand against every change in this task — none of its 8 turns
newly escalates or newly short-circuits differently (see BACKEND-STATE.md,
Session 51, for the full per-turn trace). The weekday-capitalization fix
broke 6 pre-existing pinned tests that had encoded the old, lowercase
behavior as correct (`test_s5`, `test_s11`, `test_s12`, `test_s15`, and 2
assertions in `test_t06d_day_outcomes_and_wording.py`) — all updated with
a comment explaining why, per BACKEND.md §4/D6, not weakened or deleted.

**Revisit if.** A future task builds real availability-answering for the
idle phase (needs `available_days` actually rendered into that prompt, not
just an anti-invention sentence — see Finding (a) above). A future
transcript shows the SC2Q confirmation-duplication shape actually
happening — apply the same `gpt_reply_already_asks_field()` mechanism
there, scoped to a "confirmation" field or a narrower signal than the
current keyword table. Someone locates the real, unredacted transcript
this task's own "THE TRANSCRIPT" section was supposed to contain (left as
its unfilled placeholder this session) — the reconstructed replay test
(`test_manual1_reconstructed_transcript_e2e.py`) should be replaced with a
genuine verbatim one at that point.

---

## D53 — FIX-A: widen booking-flow entry for an ambiguous service prefix (Layer 1) and add a real output guard against GPT confirming a phantom booking (Layer 2)

**Decided.** Two independent, both-required fixes for the real manual-testing
transcript where a customer typed "consult" (and, separately, "consultation")
and GPT replied with a full booking confirmation — no appointment row, no
calendar event, no email.

**Root cause — verified directly against `demo_professional_ro`'s real
11-service table, not assumed, and it is NOT what the task brief suspected.**
The brief's hypothesis was `find_fuzzy_service_guess()`'s edit-distance cap
(2 characters). That function is never even reached: it only runs inside the
already-entered collecting-phase SC4 block. The actual break is one phase
earlier, at idle-phase entry (`chat.py`'s `if _intent or _detected_service:`
check). `_detected_service` comes from `find_service_in_message()`, a
single-value API built on `find_service_candidates()`'s prefix pass — "consult"
prefix-matches BOTH `"consultatie"` and `"consultatie de urgenta"`, so the
single-value lookup collapses that ambiguity to `None`. `is_booking_intent()`
doesn't fire on a bare service fragment either (no keyword substring). With
both signals `False`/`None`, the FSM was never entered at all, and the turn
fell straight to the idle GPT path. Verified with the real functions against
the real config dict (not reasoned about in the abstract):
```
find_service_candidates("consult", demo_professional_ro_services) ->
    ["consultatie de urgenta", "consultatie"]   # 2 candidates
find_service_in_message("consult", ...) -> None                    # collapsed
is_booking_intent("consult", "ro") -> False
```
Also checked directly, per the task's own explicit question: does the
idle-phase system prompt describe the booking-confirmation process to GPT?
**No** — Session 51 (FIX-MANUAL-1, D52) already added an anti-invention
constraint there (`_build_booking_instruction()`'s
`phase not in ("collecting", "scheduling")` branch); it only says "don't
invent, ask what service they want." GPT hallucinated the confirmation
anyway, despite that instruction — which is exactly D23's point restated:
instructing GPT away from a behavior is never sufficient on its own. Layer 2
is not optional scaffolding around Layer 1; it is the actual backstop.

**Layer 1.** `chat.py`'s idle-entry block: when `is_booking_intent()` is
`False` and the single-value `find_service_in_message()` lookup comes back
empty, additionally call `find_service_candidates()`. 2+ candidates now
enters `collecting` phase with `pending_disambiguation` set and returns the
existing `AMBIGUOUS_SERVICE` message — the exact mechanism the
collecting-phase SC4 block already uses for the identical ambiguity
(T0.6e/D24, T3a.5/D33, T3c.5/D36), just reached one phase earlier. Zero new
mechanism, zero GPT calls (D5). A single-candidate prefix match (e.g.
"extrac" → `"extractie simpla"` alone) is untouched — Layer 1 only changes
the 2+-candidate case, which used to silently fail to enter at all. The
customer's next reply, if it matches neither candidate, is resolved by the
SAME pre-existing `pending_disambiguation` block (`chat.py`, the "no match →
clear and fall through" escape hatch T0.6e built) — since Layer 1 sets the
identical state shape (`phase`, `pending_disambiguation`, `awaiting_field`)
the collecting-phase-triggered case already used, the escape hatch applies
unchanged; verified directly with a harness test
(`test_no_match_after_idle_triggered_ambiguity_clears_and_falls_through`),
not just by reasoning that it should.

**Why not raise the fuzzy-tier threshold instead.** The task brief itself
argued this and it holds regardless of the corrected root cause: raising
`find_fuzzy_service_guess()`'s edit-distance cap would make short service
names match almost anything, and D36's own per-length scaling exists
specifically to prevent that. Prefix matching ("consult" is a literal prefix
of "consultatie") is a strictly narrower, already-proven mechanism
(`find_service_candidates()`'s Pass 2) — Layer 1 reuses it rather than
touching the fuzzy tier at all.

**Layer 2.** A new detector, `contains_booking_confirmation_language()`
(`app/services/ai_service.py`), structured exactly like D42's
`_ADVICE_REQUEST_PHRASES` — a dict per language, diacritics-stripped RO
phrases plus English equivalents, checked together regardless of the
client's configured language (same convention `is_professional_advice_request()`
uses, since GPT's own reply language isn't guaranteed to match). Full list
used:
```
ro: "va rezerv", "am rezervat", "programarea este", "v-am programat",
    "va asteptam la", "veti primi un email", "am notat programarea"
en: "i'll book you", "i will book you", "i'm booking you",
    "i've booked", "i have booked", "your appointment is",
    "i've scheduled you", "i have scheduled you",
    "we'll see you at", "we will see you at",
    "you will receive a confirmation email", "you'll receive a confirmation email",
    "i've noted your appointment", "i have noted your booking"
```
Applied via `_apply_confirmation_guard()` (`chat.py`) at **all three**
`ai_service.chat()` call sites in that file (SC2Q's scheduling-phase
question escalation, the collecting-phase `QUESTION(other)` escalation, and
the general/idle path) — exhaustive by grep
(`grep -n "ai_service.chat(" app/routers/chat.py`), not assumed to be three
because that's how many were found by reading; a structural test
(`test_every_ai_service_chat_call_site_is_guarded`) now pins the invariant
itself (compares the count of real call sites against the count of guard
calls, both found by source inspection) so a future fourth call site added
without a paired guard call fails immediately, independent of line numbers.

**Placement — why GPT output only, never the final response string.** The
guard is applied to `ai_response`/`_sc2q_answer`/`_q_answer` immediately on
return from `ai_service.chat()`, never to a Python-templated FSM message.
This is load-bearing, not a stylistic choice: `FINAL_CONFIRMATION`'s own
approved wording is `"Vă rezerv {service} {day} la {time}, pe numele
{name}. Confirm?"` — it contains `"Vă rezerv"`, one of the guard's own
trigger phrases, and `test_t07_defects.py`'s existing
`TestD5ZeroGptCallsPreserved` pins exactly that text
(`assert "vă rezerv" in confirm_data["message"].lower()`). A guard scoped to
the final outgoing string would have blocked a real, correct confirmation.
Scoping to genuine GPT output — never to Python's own template output — is
what makes "catch GPT's hallucination" and "never touch a real FSM
confirmation" simultaneously true, and both are proven directly:
`test_idle_path_guard_catches_hallucinated_confirmation` /
`test_collecting_phase_question_escalation_guard_fires` /
`test_scheduling_phase_sc2q_escalation_guard_fires` for the first,
`test_guard_does_not_fire_on_a_real_fsm_confirmation` (which monkeypatches
`AIService.chat` to raise, same technique `TestD5ZeroGptCallsPreserved`
uses, so a booking that touched GPT at all would fail the test outright) for
the second.

**"A booking really happened" is a real fact, not an inference.** A single
request-scoped local, `_appointment_created_this_turn`, starts `False` at
the top of `chat()` and is set `True` in exactly one place — immediately
after `AppointmentService.create_appointment()` succeeds inside the
SC-CONFIRM block — and that block returns immediately on success, before
any of the three GPT call sites can run in the same request. The guard
reads this real variable, not `booking_state.get("phase")` and not
`"[PROGRAMARE:" in ai_response` (the old block's signal — see below). Two
things prove this is a genuine fact-check and not a disguised phase check:
(1) a direct unit-test suite
(`tests/test_d53_confirmation_guard_unit.py`) sweeps every real phase value
with `appointment_created=True` and confirms the guard never fires,
regardless of phase; (2) the flag is read, not hardcoded — a future code
path that legitimately creates a booking before calling GPT and correctly
sets the same flag stays un-blocked, by construction, without touching the
guard itself.

**Removed, not left alongside.** A dead `# FIX A: False confirmation
blocker` block already existed in `chat.py` (~50 lines, at the general/idle
call site only) before this session. It only ever ran when
`booking_state.get("phase") in ("scheduling", "collecting")` — never
`"idle"`, which is exactly the phase both real transcripts stayed in — and
used `"[PROGRAMARE:" not in ai_response` as its "was this real" signal, a
text inference rather than a fact. It also covered only one of the three
`ai_service.chat()` call sites; the other two had zero false-confirmation
protection of any kind before this session. Two mechanisms for the same job,
one of which silently never ran, is how the idle-phase gap went unnoticed
for as long as it did — removed entirely rather than kept alongside the new
guard, per direct instruction. No existing test pinned its specific
(phase-tailored) fallback text, so removal is not a regression to argue
around (D6).

**Redirect wording.** Approved, fixed, not phase/field-tailored (unlike the
old dead block's per-field re-ask):
```
ro: "Vă pot programa acum. Pentru ce serviciu doriți programare?"
en: "I can book that for you. Which service would you like?"
```
Added as `BOOKING_CONFIRMATION_GUARD_REDIRECT` in `app/messages.py`, not a
literal in `chat.py`.

**Logging.** Every guard hit logs at ERROR (`logger.error`, tag
`[D53-GUARD]`) with `client_id`, `session_id`, `phase`, and a 200-char
snippet of the blocked reply — enough to find the conversation without
reproducing customer message content beyond what's already routed through
GPT.

**Why.** D23 already established that instructing GPT away from a
hallucination is never sufficient alone — this transcript is a second, live
proof of exactly that, this time against an anti-invention instruction that
already existed. A guard that only covers the one call site someone happened
to be looking at is not a guard; the grep-verified three-site coverage plus
the structural test are what make "not only the GPT path" an enforced
invariant instead of a one-time claim.

**Rejected.** Raising `find_fuzzy_service_guess()`'s edit-distance threshold
(see above — D36's own per-length scaling exists to prevent exactly this).
Building English-name mapping for service names on a Romanian-configured
client, to make "consultation" itself enter the FSM — explicitly out of
scope per the task ("Dobre has judged this an edge case not worth the
complexity"); Layer 2 covers the consequence without it, proven by
`test_idle_path_guard_catches_hallucinated_confirmation` (no Layer 1 help
for that input at all). Keeping the old "FIX A" block alongside the new
guard, gated to non-idle phases as a belt-and-suspenders — rejected: it
would have meant two divergent redirect texts reachable depending on phase,
and the old block's own gap (idle phase, tag-presence signal) is what this
task exists to close, not preserve in a corner.

**Consequence.** `TestD5ZeroGptCallsPreserved` re-verified passing, then
traced by hand across all 8 turns (see BACKEND-STATE.md, this session's log
entry, for the full per-turn trace): turn 1 has explicit intent
(`is_booking_intent("vreau o programare")` is `True`), so Layer 1's new
branch — gated on `not _intent` — never executes for it, structurally, not
by luck; turns 2-8 are all collecting/scheduling-phase and never touch
`chat.py`'s idle block at all. None of the 8 turns reaches any of the three
`ai_service.chat()` call sites (confirmed by the test's own
`AIService.chat` = raise-on-call monkeypatch still passing), so Layer 2 is
equally inert for the whole test. Both layers are provably no-ops for this
scenario, not merely untriggered in practice.

**Revisit if.** A future transcript shows a customer naming a service in a
form neither prefix-matches nor fuzzy-matches at all (a genuine synonym, not
a misspelling or truncation) — Layer 1 doesn't help there by design; Layer 2
remains the backstop. A third client language is added — both the Layer 2
phrase table and D42's advice-phrase table are one dict entry away, per
their shared structure.

---

## D55 — FIX-C: name capitalization fixed at every live customer-facing render site, not just the widget confirmation; dead/unreachable duplicates left alone

**Decided.** The task named one defect (`demo_professional_ro`'s widget
`confirmation_message` showing "Gata, valentin" lowercase) but instructed
"capitalize the customer's name wherever it is rendered to the customer" —
an audit, not a single-site patch. The audit found the customer's typed name
rendered raw (no capitalization) at five places in the codebase. Three are
live in the real HTTP booking flow and were fixed with a new
`app.utils.text.capitalize_name()` helper (capitalizes the first letter of
each space-separated word, leaves the rest of each word as typed — display
only, nothing stored is rewritten):
  - `chat.py`'s widget `confirmation_message` template render (the named
    defect).
  - `ai_service.build_final_confirmation_message()` (FINAL_CONFIRMATION),
    live at five `chat.py` call sites (SC2, SC2Q, SC3, both email-correction
    reconfirm sites).
  - `email_service.py`'s confirmation-email body — both the client's own
    `email_template.body` substitution and the hardcoded default template
    (`send_confirmation()`, live from `appointment_service.create_appointment()`).

Two more sites render the name but were left untouched, and are reported
here rather than silently fixed:
  - `ai_service.generate_booking_message()`'s `phase == "scheduling"`
    branch (lines ~1271-1278) — a hardcoded duplicate of FINAL_CONFIRMATION's
    wording, unreachable from any real HTTP request (chat.py has two
    dedicated `scheduling`-phase short-circuits, covering both the
    `_rejected_time` and non-`_rejected_time` cases, that always return
    before the classifier block that would call this function with
    `phase == "scheduling"` — verified by tracing every branch between
    them, not assumed). It IS exercised directly by
    `test_collected_hint.py::test_final_confirmation_ro/en`, which is why it
    surfaced at all. Left alone rather than capitalized in place — it never
    renders to an actual customer, and touching it would be fixing a
    duplicate that D53's own write-up already flagged as a consolidation
    candidate, not this task's defect.
  - `email_service.py::send_reminder()` — same raw-name pattern, but the
    function has no caller anywhere in `app/` and no scheduler wires it up
    (confirmed by grep — the only hits are its own definition and doc
    mentions of a reminder feature that was never built). Not customer-facing
    today because it never runs.
  - Two further sites were checked and are **not** customer-facing at all,
    so were excluded from the audit's "render to the customer" scope
    entirely: `ai_service._build_system_prompt()`'s own `confirmation_message`
    substitution (computed at lines ~2263-2282, then never read by either the
    STARTER or PROFESSIONAL branch that follows — dead code, unrelated to
    this task's fix), and `calendar_service.py`'s event title/description
    (`Client: {name}`) — written to the business owner's own Google Calendar,
    with no attendee invite sent to the customer.

Deliberately NOT capitalized at storage time (`booking_state["name"]` /
`Appointment.customer_name`): nine test files assert exact `customer_name`
values end to end; a storage-time rewrite risks silently changing what's
asserted there for no requirement this task actually has (the defect was
about what the customer *reads*, not what's stored). Display-time fixes at
each render site avoid that blast radius entirely.

**Why.** "Wherever it is rendered to the customer" is broader than the one
named defect, and the confirmation email is unambiguously something the
customer reads — arguably more so than the chat window, since it's the
record they keep. Fixing only the widget template would have left the same
bug live in the email a moment later in the same booking. The two
unreachable sites are reported, not fixed, because they cost nothing to a
real customer today and fixing dead code inflates the diff without
protecting anyone — but leaving them unmentioned would have hidden a
findable wording-drift risk (if `generate_booking_message()`'s scheduling
branch is ever wired back up, or D-approval later changes "Confirm?" to
"Confirmați?", this duplicate needs updating too, and now there's a written
trail pointing at it).

**Rejected.** Capitalizing at extraction/storage time
(`ai_service.extract_all_fields()`'s `found["name"] = candidate`) — would
have fixed every render site in one line, but changes `Appointment.
customer_name` in the database, which nine test files pin by exact value;
a much larger, riskier diff than the task's actual defect required.
Capitalizing the two unreachable/dead sites anyway "for consistency" —
would touch code with zero real-world effect and no test coverage
requirement, against CLAUDE.md's own instruction not to touch unrelated
code.

**Revisit if.** `generate_booking_message()`'s scheduling-phase branch is
ever wired back into the live `chat.py` flow (it would need the same
`capitalize_name()` fix as `build_final_confirmation_message()` at that
point). A reminder-email scheduler is built for `send_reminder()` (same).
`_build_system_prompt()`'s dead `confirmation_message` computation
(lines ~2263-2282) is a separate, pre-existing dead-code Finding worth its
own small cleanup task — not folded into this one since it was never a
customer-facing render to begin with.

**Addendum (same session, round 2) — approved wording applied; two keys
stayed blocked on a real placeholder gap, not deferred by choice.** Dobre
approved all seven `app/messages.py` keys' rewrite plus FINAL_CONFIRMATION's
"Confirm?" → "Confirmați?". Five keys and the "Confirmați?" change were
applied verbatim (RO supplied, EN mirrored) — including to the
`generate_booking_message()` scheduling-phase duplicate this decision's own
main body flagged as a wording-drift risk, closing that specific risk while
it was still open. Two keys — APPOINTMENT_CREATE_EXCEPTION and
SCHEDULE_INFO_NO_DATA — were held back: Dobre's supplied text for both adds
a `{phone}` placeholder that neither key's live call site currently
`.format()`s in (`chat.py:1157`, `chat.py:1450`/`2009` all call
`get_message(key, lang)` with zero format arguments today). Applying the
text as-is would leak a literal `"{phone}"` into what a customer reads —
worse than staying informal. This round's own task instruction was explicit
("report the mismatch and stop rather than dropping a placeholder"), so
both keys were left exactly as they were, reported in
`docs/BACKEND-STATE.md`'s Session 55 entry and in
`tests/test_manual1_defect4_invalid_email.py`'s now-shrunk canary test,
rather than either silently dropping `{phone}` from the approved copy or
unilaterally wiring the call sites to supply it (a code-flow decision, not
just a wording one, that wasn't explicitly authorized this round either).

The confirmation email fix (`demo_professional_ro`'s `email_template.body`)
extends this decision's own reasoning one channel over: it's a render site
found during the original audit (noted then as a Finding, out of scope
because the client-config restriction named only `confirmation_message`),
fixed once that restriction was explicitly lifted for this one field this
round. Every other client's `email_template` was checked for the same
defect and found already formal or not RO — `demo_professional_ro` was the
only informal one, so no other config needed the same fix.

**Addendum 2 (same session, round 3) — the last two keys closed out.** Dobre
approved wiring `phone` into all three blocked call sites (`chat.py:1157`,
`1451`, `2011`) rather than supplying phone-free text, matching the exact
pattern every other `{phone}`-rendering site already uses:
`(client.contact or {}).get("phone", "")`, then `.format(phone=...)`. Both
keys now carry the approved text verbatim. Proven with a dedicated harness
file (`tests/harness/test_fix_c_phone_placeholder_wiring.py`) that neither
key ever renders a literal `"{phone}"` — with a phone configured, and
without one. Reported behavior with no phone configured (asked for
explicitly, not assumed to be fine): the sentence degrades to a trailing
empty value before the final period (e.g. "...sunați la ."), never a crash
and never the literal placeholder token — the same shape every other
`{phone}` site already produces when a client has no phone on file, so this
is pre-existing behavior extended to two more keys, not a new failure mode
introduced by this fix.

---

## D56 — FIX-D: the greeting instruction (and the emoji allowance riding along with it) had no idea what turn it was on

**Decided.** Real transcripts showed GPT re-greeting and re-introducing
itself at messages 3, 5, and 7 of the same conversation, and using its "max
2 emoji" allowance on every reply, not just the opening. Root cause,
verified by reading `build_system_prompt()` directly rather than assumed:
the prompt handed GPT the **literal, quoted greeting template text** every
single turn ('Template salutare: "Bună ziua! ..."'), paired with an
instruction to use it whenever the conversation looks like it should open
warmly ('Salutări (...): răspunde prietenos ... folosind acest template').
The only thing telling GPT NOT to do this was one static, generic line
present on every turn regardless of position ("Mesajul de bun-venit a fost
deja afișat. NU te prezenta din nou.") — never reinforced, never made more
specific or more forceful on turn 3 than on turn 1, and directly undercut a
few lines later by the literal template text sitting right there to copy.
`chat_history` (whether this is the first message of the conversation or
not) was available at all three `build_system_prompt()` call sites in
`chat.py` and used by none of them for this — the function had no way to
know it wasn't turn 1.

Fix: a new `is_first_turn` parameter (`not chat_history`, computed once per
call site — `chat_history` was already in scope everywhere it's needed).
On the first turn, nothing changes (greeting template still shown, up to 2
emoji still allowed — a customer's own opening "salut" still needs GPT to
have the real template to answer with). On any later turn: the greeting
template text is not shown to GPT at all (nothing left to copy), replaced
with an explicit, unconditional "the conversation is already in progress,
do not greet or introduce yourself again, no matter what the user writes" —
and emoji drop from "max 2" to "none", per Dobre's own stated preference
("one in the opening is fine, every message is noise"). The existing static
"don't introduce yourself again" line is left in place, not removed — the
new instruction is additive reinforcement at the exact place the old one
was evidently not enough, not a replacement for it.

**The emoji fix shares this exact cause, not a separate one.** "Max 2
emoji" was never scoped to the opening message specifically — it applied
uniformly to every GPT-authored reply because, like the greeting
instruction, nothing in the prompt distinguished turn 1 from turn 7. Same
mechanism, same fix, applied via the same `is_first_turn` branch.

**The booking re-offer does NOT share this cause — a separate, content gap
in D20's own instruction, fixed separately.** A third transcript defect: a
price question answered mid-booking, followed by GPT re-offering to start a
booking that was already in progress ("Vă pot ajuta cu o programare? Pe ce
adresă de email...", even asking for the next field itself). D20's
`answering_question=True` prompt already forbids GPT from asking for the
next field itself — and that half of the transcript's own defect was
already covered — but never said anything about re-offering to START a
booking, a different overreach entirely. This isn't a turn-position problem
(it's just as wrong on the very first mid-booking question as the
seventh) — it's a content gap in the instruction's own scope. Fixed by
adding an explicit sentence to `_build_booking_instruction()`'s
`answering_question=True` branch: "A booking is already in progress — do
NOT offer to book an appointment or ask if they would like one, they
already do." Applied unconditionally (not gated on `is_first_turn`),
because the defect it targets isn't turn-position-dependent.

**Why.** A single generic, always-present instruction ("don't introduce
yourself again") had already been tried and evidently doesn't reliably
override a more specific, more salient instruction three lines later that
hands GPT the exact text to reproduce. Removing the bait (the literal
greeting text) on later turns, rather than just repeating the prohibition
more emphatically, addresses the actual mechanism: GPT can't copy text it
was never shown. The emoji allowance is folded into the same conditional
because it's the same defect class (a first-turn-only rule applied
turn-agnostically) — a second `is_first_turn` check for one line would have
been a needless second mechanism for an identical problem.

**Rejected.** A pure prompt-wording fix that keeps the greeting template
visible on every turn but adds a stronger "unless this is a later turn"
caveat around it — rejected because it keeps the bait in the prompt and
relies entirely on GPT correctly applying a conditional it has already
failed to apply once (the existing "don't introduce yourself again" line is
exactly this kind of caveat, and it wasn't enough). Folding the booking
re-offer fix into the `is_first_turn` mechanism too, on the theory that
"any prompt problem gets the same treatment" — rejected because the
transcript evidence doesn't support a turn-position cause there; gating an
unrelated fix behind `is_first_turn` would have left it silently inactive
on the very first mid-booking question, which is exactly where the real
transcript showed it happening.

**Revisit if.** A future transcript shows GPT still re-greeting on a later
turn despite `is_first_turn=False` correctly reaching `build_system_prompt()`
— would mean GPT is inferring a greeting from context elsewhere in the
prompt (the knowledge base, the tone examples) rather than the removed
template text, a different mechanism needing its own investigation. A
"welcome back" or session-resumption feature is ever built (a customer
returning after the 30-minute session TTL expires) — `is_first_turn` as
defined here (`not chat_history`, i.e. "not the first message of this
session") would need to be reconsidered against "first message since the
customer was last active," a different question.

---

## Template

```
## Dn — <one-line decision>

**Decided.**

**Why.**

**Rejected.**

**Revisit if.**
```
