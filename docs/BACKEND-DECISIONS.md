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

## Template

```
## Dn — <one-line decision>

**Decided.**

**Why.**

**Rejected.**

**Revisit if.**
```
