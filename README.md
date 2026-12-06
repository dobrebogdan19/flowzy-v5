# SomehowAI (formerly FlowzyAI)

AI booking assistant for small businesses in Romania: dental and dermatology clinics, physio, auto service shops, notaries. The business drops one script tag on its website and gets a chat widget that answers questions in Romanian, collects the customer's details and books the appointment straight into the business's Google Calendar, then sends a confirmation email.

I built it solo, backend and frontend, as a multi-tenant SaaS. One deployment serves many businesses, each with its own config, knowledge base, schedule and API key.

## What it does

- **Answers and books in Romanian**, in a formal tone, the way a receptionist would talk to a client
- **Real booking flow**, not just a chatbot: a state machine (idle → collecting → scheduling → done) makes sure name, phone, email, service and date are collected before anything is booked
- **Understands Romanian dates** like "mâine", "joi după-amiază" or "săptămâna viitoare" and checks them against the business's schedule and free slots
- **Google Calendar integration** over OAuth, plus email confirmation over SMTP
- **Embeddable widget**: `<script src=".../widget.js" data-client-id="CLIENT_ID"></script>`
- **Plans and quotas** (Starter / Professional) with per-client message and token limits

## Stack

Python, FastAPI, async SQLAlchemy, PostgreSQL in production (SQLite for local dev and tests), Alembic migrations, OpenAI (gpt-4o-mini), Google Calendar API, Fernet encryption for stored credentials, deployed on Railway with gunicorn + uvicorn workers.

## How it's tested

The project has 700+ automated tests, including:

- an end-to-end HTTP test harness that runs full conversations against the API with fake OpenAI and Calendar services
- behavioral scenarios for the tricky cases (repeated greetings, invalid emails, changing the date midway, and so on)
- tenant isolation tests, so one business can never see another one's data
- migration tests and credential encryption tests

Every architecture decision is written down in [`docs/BACKEND-DECISIONS.md`](docs/BACKEND-DECISIONS.md) (D1 to D56), with the reason behind it.

## Project structure

```
app/
  routers/     API endpoints (chat, appointments, clients, health)
  services/    AI, booking, calendar, email, sessions, usage limits
  models/      database models
  utils/       encryption, logging, Romanian text helpers
clients/       per-business config and knowledge base (demo clients)
static/        chat widget (widget.js) and demo page
migrations/    Alembic migrations
tests/         test suite and the end-to-end harness
docs/          decision log, roadmap, behavior scenarios
```

## Run it locally

```bash
pip install -r requirements.txt
cp .env.example .env        # add your OpenAI key
alembic upgrade head
python scripts/seed_demo.py # creates the demo clients
python main.py
```

Then open `static/demo.html` to talk to a demo business.

Run the tests with `pytest`.

## Status

The backend is in a hardening phase before launch (security, quotas, edge cases in the booking flow). The marketing site and outbound sales are being prepared in parallel.
