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
| Google (Calendar) | Customer name, email, service, date/time written into the event | depends on the client's own Google account | see note below |
| Google (Gmail SMTP) | Confirmation email content and recipient address | US/EU depending on account | depends on whether SMTP is shared or per-client |

**Google Calendar note.** If the calendar belongs to the client's own Google
account, Google is *their* processor, not ours — but we write into it, so the
DPA must describe what we write. If bookings ever land in a calendar we own,
Google becomes our sub-processor. Confirm which it is.

**SMTP note.** If confirmations are sent through one shared Gmail account, Google
is our sub-processor. If each client supplies their own SMTP, it is not. Confirm.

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
| `customer_name` | `Appointment` | indefinite | TBD — T7 |
| `customer_email` | `Appointment`, `ChatSession` | indefinite | TBD — T7 |
| `customer_phone` | `Appointment` | column exists, never populated | see D4 |
| service, date, time | `Appointment` | indefinite | TBD — T7 |
| `session_id`, `calendar_event_id` | `Appointment` | indefinite | TBD — T7 |
| Full conversation JSON | `ChatSession` | 1 hour TTL, hourly cleanup | confirm in T7 |
| Raw message text | `logs/*.log` and stdout, INFO level | **no rotation, no retention** | TBD — T7 |
| IP address | rate-limit middleware | transient, not persisted | — |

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
- [ ] Railway log retention
- [ ] OpenAI DPA signed?
- [ ] OpenAI zero-data-retention available on this account?
- [ ] OpenAI EU data residency available? If yes, part of the "stays in the EU"
      claim may be salvageable rather than deleted. Verify, do not assume.
- [ ] SMTP: shared or per-client in practice?
- [ ] Calendar: client-owned account, always?
- [ ] Phone: collect or drop? (D4)
- [ ] Final retention numbers from T7
- [ ] Real support address (currently `contact@DOMAIN_TBD`)
