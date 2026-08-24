# BACKEND-FACTS.md

The factual base for the privacy policy, the DPA and every data claim on the
marketing site. This is not legal text. It is the inventory the legal text must
be written from.

**Rule: nothing in the privacy policy may state something this file does not
support.** If a number here says `TBD`, the policy does not get to guess it.

Last updated: at creation, before any task.

---

## 1. Roles

**Business account data** (the clinic's own contact details, credentials,
settings) — SomehowAI is the **controller**.

**End-customer data** (the patient who chats with the widget: name, email,
conversation content, appointment) — SomehowAI is the **processor**. The
business is the controller.

This split is why a DPA with each client is mandatory, and why that DPA must
list sub-processors.

---

## 2. Sub-processors

| Party | What it processes | Location | Status |
|-------|-------------------|----------|--------|
| Railway | Application hosting and the Postgres database — all stored data | TBD, must be confirmed and moved to EU | region unconfirmed |
| OpenAI | Full conversation content, including anything the customer types | US | DPA unsigned; no retention/training opt-out configured |
| Google (Calendar) | Customer name, email, service, date/time written into the event | depends on the client's own Google account | client-owned, always — decided, D12 |
| Google (Gmail SMTP) | Confirmation email content and recipient address | US/EU depending on account | client-supplied credentials required going forward — decided, D11 |

**Google Calendar note.** Decided (D12): we never host bookings in a
calendar we own — the calendar always belongs to the client, so Google is
*their* processor, not ours. We still write into it, so the DPA must
describe what we write and that it's visible to anyone with access to that
calendar.

**SMTP note.** Decided (D11): each client supplies their own SMTP
credentials (an app-specific password or their own domain mail server), so
Google is not our sub-processor for outbound mail. A shared fallback is a
documented exception, not the default. Caveat: D11 is go-forward policy —
the live SMTP configuration of any existing client has not been audited
against it.

---

## 3. Data inventory

### Business (controller: us)

| Field | Where | Encrypted | Retention |
|-------|-------|-----------|-----------|
| Contact details | `Client` | no | account lifetime |
| SMTP credentials | `Client.email_config` | **yes (T8, D50)** — Fernet, transparent at the column level (`app/utils/crypto.py`) | account lifetime |
| Google OAuth token | `Client.google_token` | **yes (T8, D50)** — same mechanism | account lifetime |
| Per-tenant config + knowledge base | `clients/{id}/` and DB | no | account lifetime |

### End customer (controller: the business)

| Field | Where | Retention today | Retention target |
|-------|-------|-----------------|------------------|
| `customer_name` | `Appointment` | 24 months from `appointment_date` | **Decided and enforced (D47, T7): 24 months from `appointment_date`.** |
| `customer_email` | `Appointment`, `ChatSession` | `Appointment` copy: 24 months from `appointment_date`. `ChatSession` copy: 30 days from `created_at` | **Both decided and enforced.** `Appointment`: D47, T7. `ChatSession`: D13, enforced T7. |
| `customer_phone` | `Appointment` | column exists, never populated | see D4 |
| service, date, time | `Appointment` | 24 months from `appointment_date` | Decided and enforced (D47, T7) |
| `session_id`, `calendar_event_id` | `Appointment` | 24 months from `appointment_date` | Decided and enforced (D47, T7) |
| Full conversation JSON | `ChatSession` | 30 days from `created_at` (T7 — see below, this changed the *trigger*, not just added a job) | Decided and enforced (D13, T7) |
| Raw message text | not written to `logs/*.log` at INFO — 4 sites that used to (`chat.py` x3, `ai_service.py` x1) are `.debug()` as of T7. See §7 for the separate, larger, still-open logging-hierarchy defect this uncovered. | rotation: 10MB × 5 backups per file (`flowzy.log`, `errors.log`) — pre-existing, not new in T7 | rotation cap argued in D47; no retention *period* claim needed for raw message text specifically since it is no longer logged at a level that reaches output by default |
| IP address | rate-limit middleware | transient, not persisted | — |

**Before T7, `ChatSession` retention was NOT "1 hour TTL, hourly cleanup" as this table used to say** — the hourly job deleted rows the moment `expires_at` (1 hour of inactivity) passed, which is a *usability* TTL, not what D13 decided. T7 changed the hourly job's deletion trigger from `expires_at < now` to `created_at < now - 30 days`; `expires_at` still gates whether a session is resumable, unchanged. See D47.

### What the widget does *not* do

No cookies, no localStorage, no sessionStorage. `sessionId` lives in a JS
closure and resets on page load. No IP, user-agent, URL or referrer captured
client-side. This is genuinely good and the cookie policy should say so plainly.

The widget does fire `GET /api/widget-config/{CLIENT_ID}` on page load, before
any user interaction — a server request happens whether or not the visitor
engages.

---

## 4. Facts the current site contradicts

Fix the site, not the facts.

| Site says | Reality |
|-----------|---------|
| "data does not leave the EU" (3 places) | Full conversation text goes to OpenAI in the US on every message |
| "restricted access to data" (privacy-policy.html) | Three appointment endpoints are currently unauthenticated |
| Legal pages name Stripe and Google Cloud | Google Cloud does not exist and never will; Stripe is planned, not integrated |
| Legal pages omit Railway, OpenAI, Google Calendar | All three process real data |
| `CLAUDE.md`: sessions in-memory, 30 min | DB-persisted, 1 hour TTL |

Also worth stating explicitly somewhere the client will read it: **customer name
and email are written into the calendar event title and description**, visible to
anyone with access to that calendar. For a clinic with shared staff calendars,
that is a real disclosure.

---

## 5. Special category data

For dental and aesthetic clinics, the fact that a person has an appointment is
an inference about health — Article 9 territory. Veterinary is not (the data
concerns the animal). Auto services and salons are not.

Two consequences:
- the DPA must be tighter than a generic template
- sending conversation content to the US needs an explicit transfer basis and
  mechanism, not a footnote

---

## 6. Open questions blocking the legal text

- [ ] Railway region — app
- [ ] Railway region — Postgres
- [ ] Railway Postgres backup retention (deleting a row means nothing if a
      backup holds it for 7 days — the policy must account for this)
- [ ] Railway log retention — could not be determined from the repo/config
      (no Railway log-retention setting is expressible in `railway.json` or
      any file in this repo; it is an account/project dashboard setting).
      Needs Dobre to check the Railway dashboard and report the number back
      here.
- [ ] OpenAI DPA signed?
- [ ] OpenAI zero-data-retention available on this account?
- [ ] OpenAI EU data residency available? If yes, part of the "stays in the EU"
      claim may be salvageable rather than deleted. Verify, do not assume.
- [x] SMTP: shared or per-client? **Decided (D11): per-client, going
      forward.** Still open in practice: no audit yet of whether any
      existing client is on a legacy shared mailbox.
- [x] Calendar: client-owned account, always? **Decided (D12): yes, always
      — we never host bookings in a calendar we own.**
- [ ] Phone: collect or drop? (D4)
- [x] Conversation (`ChatSession`) retention: **Decided (D13): 30 days from
      creation. Enforced as of T7** (Session 44) — see D47.
- [x] Appointment retention: **Decided (D47): 24 months from
      `appointment_date`. Enforced as of T7** (Session 44).

---

## 7. Infrastructure & deploy facts

Established by the `ENVIRONMENT`/`DEBUG`/backup/ephemeral-filesystem
investigation. Not data-inventory facts, but they bound what any retention
or availability claim in the legal text can honestly say.

**Backups: there are currently none.** `BACKUP_ENABLED`, `BACKUP_HOUR` and
`BACKUP_KEEP_DAYS` are declared in `app/config.py` but read by nothing —
grepped the whole codebase, zero references outside their own declaration.
No scheduler exists to use them; `main.py` has a literal
`# TODO: Add scheduler for backups, reminders, etc.` sitting in the startup
path. `scripts/backup_db.py` is the only real backup code, and it is
manual-only — nothing in this repo invokes it automatically — and it writes
to a local relative path (`./backups/`).

**Production database: SQLite, on an ephemeral filesystem.** `init_db()`
runs `Base.metadata.create_all()` on every boot. That's idempotent for an
existing file, but on an ephemeral filesystem a redeploy does not preserve
`data/flowzy.db` — the app silently boots against a brand-new, empty
database. Every client, every appointment, every usage counter, and every
stored Google token is gone, with no error raised anywhere.

**`credentials/credentials.json` is a deploy dependency, not part of the
codebase.** It's read at startup by the Calendar integration but is
`.gitignore`d (only `.gitkeep` is tracked). It must be provisioned onto the
server out of band on every fresh deploy, or Calendar auth fails entirely —
not just token refresh, the whole integration.

**`scripts/cleanup_usage.py` does not run in production, at all.** Confirmed
directly (T7, Session 44): it is absent from `Procfile`, `railway.json`,
there is no `.github/workflows/` and no `nixpacks.toml` that could invoke
it, and `main.py`'s `lifespan()` never imports or calls it. It is a
manual-only CLI script (`python scripts/cleanup_usage.py [--days N]
[--dry-run] [--reset-limits]`) — the only way it ever runs is someone
executing it by hand. This closes the question T5 (Session 41) left open.
T7 does not wire it in (T7.5's job-scheduler gate covers that decision);
`Usage`/`RateLimit` row cleanup remains something nobody is doing today.

**Log rotation predates T7 and is size-based, not age-based.**
`app/utils/logger.py`'s two `RotatingFileHandler`s (`logs/flowzy.log`,
`logs/errors.log`) cap each file at `LOG_MAX_SIZE` (10MB) with
`LOG_BACKUP_COUNT` (5) rotated backups — up to ~60MB per file, ~120MB
total, bounded (not unbounded growth). See D47 for the argument that this
cap is adequate as-is. Separately, and much more significant: most
`app/services`/`app/routers` logging (everything using `get_logger(__name__)`,
which is every module except `main.py` itself) never reaches these files at
all, at any level below WARNING, due to a logger-hierarchy defect described
in BACKEND.md's defect #3 correction and BACKEND-STATE.md Session 44
Findings. Not fixed in T7 — flagged as a Finding for a future task.

**`ENVIRONMENT`'s only real effect: console log format.** `"development"`
gets colored human-readable text; anything else gets structured JSON.
Nothing else in the codebase branches on this value in a way that changes
behavior.

**`DEBUG`'s only meaningful production effect: full SQL logging.**
`echo=True` on the SQLAlchemy engine when set — every SQL statement
executed gets logged.

**Production env values as they stand today:**

| Variable | Value | Note |
|---|---|---|
| `CORS_ORIGINS` | `*` | |
| `ENVIRONMENT` | `development` | production is running with the dev log formatter |
| `LOG_LEVEL` | `INFO` | |
| `PLAN_STARTER_MESSAGES` | `500` | pricing page sells 2000 |
| `PLAN_PROFESSIONAL_MESSAGES` | `2000` | pricing page sells 5000 |
| `PLAN_BUSINESS_MESSAGES` | `10000` | |

**Both the Starter and Professional message limits are wrong in
production** — not just one. Starter enforces 500 against a sold 2000;
Professional enforces 2000 against a sold 5000. Both are slated to be
corrected at the paid-plan migration.
- [ ] Real support address (currently `contact@DOMAIN_TBD`)

---

## 8. GDPR technical control audit (T8, 2026-08-23)

Read-only inventory of what exists today, with file:line evidence — not a
statement of what should exist. Nothing in this section was changed by this
task beyond the encryption work itself (§3's two rows above); everything
else here is exactly as found.

**Personal data stored, by table/column.**

| Data | Table.column | Notes |
|---|---|---|
| Customer name | `appointments.customer_name` | `app/models/appointment.py` |
| Customer email | `appointments.customer_email`, `chat_sessions.customer_email` | the `chat_sessions` copy is written by `AppointmentService.create_appointment()`'s `SessionService.tag_session_email()` call (`app/services/appointment_service.py:214-220`), specifically so GDPR erasure can find the session — see Erasure below |
| Customer phone | `appointments.customer_phone` | column exists, never populated (D4) |
| Service, date, time | `appointments.service`/`appointment_date`/`appointment_time` | |
| Full conversation content (whatever the customer typed) | `chat_sessions.messages` (JSON) | sent to OpenAI in full on every turn — see Sub-processors below |
| IP address | rate-limit middleware only, in-memory | `app/middleware.py` — not persisted to any table |

**Retention.** 24 months from `appointment_date` for `appointments` (D47), 30
days from `created_at` for `chat_sessions` (D13), both enforced by T7's
hourly cleanup job (verified still wired — `main.py`'s startup task; no
change this session). Not re-verified line-by-line this session beyond
confirming T8 touched no retention code; see D47 for the original proof.

**Erasure — `DELETE /gdpr/delete-customer/{client_id}/{email}`**
(`main.py:474-515`, `Depends(verify_admin_key)`). Deletes every
`Appointment` row and every `ChatSession` row matching `(client_id, email)`
(`AppointmentService.delete_customer_data()`,
`SessionService.delete_customer_sessions()`). This covers every table found
to hold customer PII above — no gap found. Per-tenant scoped (proven
directly by `tests/harness/test_t4_3_same_email_two_tenants_gdpr_erasure.py`,
T4): the same email at a second, unrelated `client_id` survives untouched.

**Export — `GET /gdpr/data-export/{client_id}/{email}`** (`main.py`,
`Depends(verify_admin_key)`). **[RESOLVED 2026-08-23, T8.5, D51]** Both
gaps T8's audit found are fixed. The route now takes `(client_id, email)`,
matching `/gdpr/delete-customer/{client_id}/{email}`'s own shape exactly,
and returns only that customer's data:
`AppointmentService.get_customer_appointments()` (same
`(client_id, customer_email)` filter `delete_customer_data()` already
used) plus a new `"chat_sessions"` key
(`SessionService.get_customer_sessions()`, sharing one lookup —
`_find_customer_sessions()` — with `delete_customer_sessions()`, so the two
endpoints structurally cannot disagree about what counts as "this
customer's data"). See D51 for the full design, including a related fix
T8.5 also made: a completed booking followed by a new one for a
*different* email now starts a fresh `ChatSession` row
(`app/routers/chat.py`'s `phase == "done"` handling), closing an exposure
where one browser session's row could otherwise hold two different
customers' content — which export/erasure's shared content-scan lookup
would then return/delete together.

**Access control.** Route-by-route, from `app/auth.py` and each router
(re-verified directly this session, not carried over from T4/T4.5 without
checking):
| Route | Auth | Evidence |
|---|---|---|
| `POST /api/chat/{client_id}` | none (public, by design — the widget) | `app/routers/chat.py:90` |
| `GET /api/widget-config/{client_id}` | none (public, by design) | `app/routers/clients.py:45` |
| `GET /demo/{client_id}` | none (public, same data class as widget-config) | `main.py` — Finding from T4, unchanged |
| `GET /api/appointments/{client_id}`, `/today`, `/upcoming` | `X-Client-Key` (or admin override) | `app/routers/appointments.py:31-89`, `Depends(verify_client_key)` |
| `POST /api/appointments/{id}/cancel`, `/complete` | `X-Client-Key` (or admin override) | `app/routers/appointments.py:107-139` — this is `verify_client_key`, present; T4's Session 39 log note about these having "zero credential requirement" predates T4.5, which added it (see git log, "T4 + T4.5: ... cancel/complete auth") |
| `GET /api/clients`, `/clients/{id}`, `/usage/{id}`, `/validate/{id}`, `POST /api/sync-clients` | `X-Admin-Key` | `app/routers/clients.py` |
| `GET/DELETE /gdpr/*` | `X-Admin-Key` | `main.py:425-478` |
| `GET /health*` | none (no PII returned) | `app/routers/health.py` |

No change from T4/T4.5's own inventory found — re-verification, not new
findings.

**Encryption, after this task.** `Client.google_token` and
`Client.email_config` (SMTP credentials) are encrypted at rest (T8, D50).
Customer PII itself — `appointments.customer_name`/`customer_email`,
`chat_sessions.messages` — is **not** encrypted at rest; T8's scope was
credentials (things that grant access to another system), not customer
data fields. Whether the underlying disk/database volume is encrypted at
rest independent of the application is a Railway platform question, not a
code question — same "unconfirmed" status as Railway's region (§6).

**Sub-processors.** Unchanged from §2 above — T8 doesn't add or remove one.
Worth restating here since it's adjacent: OpenAI still receives full
conversation content in the US on every message with no signed DPA (§2, §6
— unchanged); Google Calendar and the client's own SMTP server are
client-owned per D11/D12, so they're the *business's* sub-processors, not
ours, for those two.

**Logs.** T7.1 (D48) fixed the logger-hierarchy defect and removed the four
sites logging raw customer message content at INFO; two new tests
(`tests/harness/test_t71_no_pii_at_default_level.py`) prove no customer PII
reaches `logs/flowzy.log`/`errors.log` at the genuine default level — not
re-run as a fresh audit this session, but T8 added no new customer-PII log
call: every new log line this task added (`app/utils/crypto.py`,
`app/services/email_service.py`, `app/services/calendar_service.py`,
`main.py`'s `_verify_credential_encryption()`) logs only `client_id`,
static text, and type names — never token/password content or the
encryption key. Proven directly by
`tests/test_t08_credential_encryption.py::TestNoKeyMaterialInLogs`, which
asserts a real secret and the real key are absent from `caplog` across an
encrypt/decrypt/failure cycle.

---

## 9. Manual testing environment (local, PREP task, Session 49)

Reproducibility record only — not a data-inventory fact for the legal
text. How to bring the local Postgres manual-testing environment back up
without re-deriving it.

**Postgres.** Container `flowzy-pg` (Postgres 16), host port **5433** (not
5432 — see §7/T0.8). Database `flowzy_manual`, deliberately separate from
`flowzy_test` (the harness's database) so a test run can never touch what
a person is looking at by hand. User/password are the container's fixed
local dev credentials (`flowzy`/`flowzy` — not a secret, same container
T0.8 already documented). Connection string shape:
`postgresql+asyncpg://flowzy:flowzy@localhost:5433/flowzy_manual`.
Migration chain: `alembic upgrade head` reaches
`012_encrypt_client_credentials`.

**Required env vars beyond `DATABASE_URL`:** `CREDENTIAL_ENCRYPTION_KEY`
(T8, D50) — the app will not boot without a valid Fernet key here, on any
database. Generate with `python -c "from cryptography.fernet import
Fernet; print(Fernet.generate_key().decode())"`. Value lives in the local
`.env` only, not reproduced in any doc.

**Start command (port 8002 as of Session 53 — see below):**
```
$env:DATABASE_URL = "postgresql+asyncpg://flowzy:flowzy@localhost:5433/flowzy_manual"
$env:CREDENTIAL_ENCRYPTION_KEY = "<value from local .env>"
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8002
```
Run from the repository root (`flowzy-v5`) — if the working directory is
wrong (e.g. a shell still sitting in `system32`), `main` fails to import.
`--reload` is not optional for manual testing — without it the server
keeps serving old code from memory after an edit.

**Port 8001 is unusable, do not use it.** Session 52 found the live
process answering it was serving pre-Session-51 logic despite four clean
restarts; Session 53 found `netstat` reports six LISTENING entries on
8001 whose owning PIDs do not exist under any enumeration tool
(`Get-CimInstance`, `Get-Process`, `taskkill` all report "not found") —
orphaned kernel socket-table entries, not real processes, and Windows
still refuses new binds to the port because of them. Not fixed (would
need a reboot, which Dobre has declined) — worked around by moving to
**8002** instead. If 8002 is ever unavailable, try 8003, then 8080 (8080
was already occupied by unrelated `http.server` instances from other
sessions as of Session 53 — check with `netstat` before assuming any
port is free).

**Client under test:** `demo_professional_ro` only (DentPlus Clinic,
dental, plan `professional`, language `ro`). Widget URL:
`http://127.0.0.1:8002/demo/demo_professional_ro` (verified 200,
per T4's public-route inventory; path unchanged, only the port moved).

**Calendar/email, as of this session:** no `google_token` — availability
checks are unavailable, T6.5's fallback message applies, and any of the 27
manual scenarios past the day/time ask cannot be completed without
connecting a real Google account (not done here, per the task's own
instruction not to fabricate one). `email_config` for this client has
blank SMTP credentials, so confirmation emails fall back to the global
`SMTP_USER`/`SMTP_PASS` in `.env` (a real Gmail account) — emails sent
during manual testing of this client are real sends, not a no-op.

**Known local quirk:** `logs/flowzy.log` can get stuck at its 10MB
`RotatingFileHandler` cap with rotation permanently failing (`WinError
32`, cause not identified — see Session 49's log entry). If new requests
stop appearing in it, that's the symptom; clearing/archiving the file is
the workaround, not a code fix.
