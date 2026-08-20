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

## Template

```
## Dn — <one-line decision>

**Decided.**

**Why.**

**Rejected.**

**Revisit if.**
```
