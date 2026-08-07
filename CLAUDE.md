# FlowzyAI v5.0 — CLAUDE.md

## Stack (brief)
FastAPI + SQLAlchemy 2.0 async | SQLite (local) / PostgreSQL (prod) | OpenAI gpt-4o-mini | Google Calendar API | SMTP email | Railway deploy

---

## ⚡ LOW USAGE MODE (MANDATORY)
- NEVER read the entire project
- Read ONLY files required for the current task (max 1–2 at a time)
- NEVER reread the same file — summarize once, reuse
- Keep responses concise (max ~200 words unless task demands more)
- Do NOT output large code blocks unless explicitly requested

---

## 🧠 STEP-BY-STEP WORKFLOW (STRICT)
1. **Analyze** — identify what needs to change and why
2. **Propose** — short solution summary (no code yet)
3. **Wait** — confirm with user before implementing
4. **Implement** — make the change
5. **Test** — only if meaningful change was made

RULE: NEVER implement everything at once. Break large tasks into steps.

---

## 🐞 DEBUGGING RULES
- Identify the **exact failing step** first
- Isolate the issue to the smallest scope
- Fix ONLY that part — do not touch unrelated code
- Do NOT refactor unless explicitly asked
- Do NOT rewrite working code to fix a bug

---

## 🚫 FORBIDDEN BEHAVIORS
- No full project rewrites
- No unnecessary file reads
- No repeating instructions already given
- No long explanations unless asked
- No large diffs unless requested
- No overengineering simple fixes

---

## ⚙️ PERFORMANCE PRIORITY
- Prefer simple solutions over complex ones
- Prioritize token efficiency over verbosity
- Avoid abstractions for one-time operations
- Do not add features, comments, or error handling beyond what's asked

---

## 📂 Project Structure (key files only)
```
main.py                        # App entry, middleware, GDPR routes
app/
  config.py                    # Settings via pydantic-settings + .env
  database.py                  # Async engine + session factory
  middleware.py                # Rate limiting (IP-based)
  models/client.py             # Client: config, plan, widget, calendar, email
  models/appointment.py        # Appointment + status enum
  models/usage.py              # Usage counters + RateLimit
  routers/chat.py              # POST /api/chat/{client_id}
  routers/clients.py           # GET /api/clients, widget-config, usage
  routers/appointments.py      # GET/POST /api/appointments
  routers/health.py            # /health, /health/detailed
  services/ai_service.py       # OpenAI calls, prompt building, [PROGRAMARE:] parsing
  services/client_service.py   # Client CRUD, folder sync
  services/appointment_service.py
  services/calendar_service.py # Google Calendar integration
  services/email_service.py    # SMTP confirmation emails
  services/session_service.py  # In-memory chat history (30min TTL)
clients/{client_id}/
  config.json                  # Business config
  knowledge.txt                # AI system prompt knowledge base
migrations/versions/           # Alembic migrations
tests/conftest.py              # In-memory SQLite fixtures
```

---

## 🧩 Booking Flow (STRICT)
- Python code controls the **entire booking flow**
- GPT is used ONLY for: idle chat, off-topic replies
- GPT is NEVER used for: field extraction, confirmations, scheduling logic
- Appointment detected via `[PROGRAMARE: ...]` tag in AI response
- On appointment: DB record → Google Calendar → Email confirmation

---

## 🏗️ Architecture Rules
- All DB ops are `async` — `await session.execute(...)` everywhere
- Services receive `AsyncSession` in `__init__` — never import session factory directly
- Routers use `Depends(get_db)` for session injection
- Settings via `get_settings()` (`@lru_cache`)
- Logging via `get_logger(__name__)` from `app.utils.logger`
- Pydantic v2 — schemas defined inline in routers
- Models expose `to_dict()` for serialization
- Client IDs: `^[a-zA-Z0-9_-]+$`
- Appointment IDs: `APT-{8 hex uppercase}` via `Appointment.generate_id()`

---

## 🔑 Key Env Vars
```
OPENAI_API_KEY=sk-...
DATABASE_URL=sqlite:///./data/flowzy.db   # or postgres in prod
ADMIN_API_KEY=...
CORS_ORIGINS=*
SMTP_USER=...  SMTP_PASS=...
GOOGLE_CREDENTIALS_PATH=credentials/credentials.json
```

---

## 🧪 Testing
- Run tests ONLY after meaningful changes
- Do NOT rerun tests repeatedly
- Summarize results — no full logs
```bash
pytest                          # all tests
pytest tests/test_api.py -v     # specific file
pytest -m api                   # by marker
```

---

## 🔑 Key Endpoints (reference only)
| Method | Path | Description |
|---|---|---|
| POST | `/api/chat/{client_id}` | Send message |
| GET | `/api/clients` | List clients |
| GET | `/api/widget-config/{client_id}` | Widget config |
| GET | `/api/appointments/{client_id}` | List appointments |
| POST | `/api/appointments/{id}/cancel` | Cancel |
| POST | `/api/sync-clients` | Sync from folders |
| GET | `/health` | Health check |

---

## Adding a Client
1. Create `clients/{client_id}/config.json` + `knowledge.txt`
2. Restart or call `POST /api/sync-clients`

## Migrations
```bash
alembic revision --autogenerate -m "description"
alembic upgrade head
```
