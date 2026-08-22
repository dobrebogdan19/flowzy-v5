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
| SMTP credentials | `Client` | **no** — code comment falsely claims yes | account lifetime |
| Google OAuth token | `Client.google_token` | **no** — same false claim | account lifetime |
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
