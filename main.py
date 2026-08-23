import os
import asyncio
import uuid
import re
import hmac
from contextlib import asynccontextmanager
from pathlib import Path
from datetime import datetime

from fastapi import FastAPI, Request, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse

from app.config import get_settings
from app.auth import verify_admin_key, validate_client_id_shape
from app.database import init_db, close_db, get_db_session
from app.routers import health_router, chat_router, clients_router, appointments_router
from app.services import sync_clients_on_startup
from app.utils.logger import get_logger, setup_logging
from app.middleware import RateLimitMiddleware

logger = setup_logging()
settings = get_settings()


async def _verify_credential_encryption(db) -> None:
    """T8 (D50): CREDENTIAL_ENCRYPTION_KEY's format is validated at Settings
    construction (app/config.py) - that catches missing/malformed keys
    before this ever runs. It cannot catch a well-formed but WRONG key
    (rotated, rolled back) - that can only be found by trying it against
    real stored data, which is what this does, once, at startup.

    Bounded failure rule (D50): every client's google_token/email_config is
    read through the normal ORM (EncryptedText/EncryptedJSON already
    decrypt-or-sentinel each one). If NONE of the stored credentials decrypt
    and at least one exists, the key itself is wrong - abort startup, since
    booting with a key that can't read any of its own data is worse than
    refusing to boot. If SOME decrypt and some don't, the key is fine and
    specific rows are damaged (e.g. an interrupted write, a manual DB edit)
    - refusing to boot over one bad row would take every other client
    offline for it, so instead: log each one at ERROR and notify its
    owner (same mechanism a live booking already uses for the equivalent
    per-booking failure - see AppointmentService), then start normally.

    This is a decision, not the only defensible one: at this app's current
    scale (a handful of clients), "all failed" is a weaker statistical
    signal than it would be at hundreds - one client with one bad row IS
    100% of a 1-credential sample. Accepted anyway, per D50: the
    alternative (never aborting) can't distinguish a wrong key from mass
    corruption at all, which is the more dangerous blind spot of the two.
    """
    from sqlalchemy import select
    from app.models import Client
    from app.utils.crypto import DECRYPTION_FAILED, CORRUPTED_JSON_MARKER
    from app.services.appointment_service import AppointmentService

    result = await db.execute(select(Client))
    clients = list(result.scalars().all())

    total_checked = 0
    failed: list = []  # (client, "calendar" | "email")

    for c in clients:
        if c.google_token:
            total_checked += 1
            if c.google_token == DECRYPTION_FAILED:
                failed.append((c, "calendar"))
        if c.email_config:
            total_checked += 1
            if isinstance(c.email_config, dict) and c.email_config.get(CORRUPTED_JSON_MARKER):
                failed.append((c, "email"))

    if total_checked == 0:
        return  # nothing encrypted exists yet - nothing to verify

    if len(failed) == total_checked:
        raise RuntimeError(
            f"CREDENTIAL_ENCRYPTION_KEY cannot decrypt ANY of {total_checked} "
            f"stored credential(s) across {len(clients)} client(s). This is "
            f"almost certainly the wrong key (rotated, rolled back, or "
            f"misconfigured) - refusing to start rather than run with every "
            f"calendar/email integration silently broken."
        )

    if failed:
        logger.error(
            f"⚠️ CREDENTIAL_ENCRYPTION_KEY verified OK ({total_checked - len(failed)}/"
            f"{total_checked} stored credentials decrypt) but {len(failed)} "
            f"row(s) are individually damaged - continuing startup, alerting "
            f"affected owners."
        )
        appt_svc = AppointmentService(db)
        for client, kind in failed:
            logger.error(f"❌ [{client.client_id}] {kind} credential could not be decrypted at startup")
            try:
                if kind == "email":
                    await appt_svc._notify_owner_email_credentials_corrupted(client)
                else:
                    await appt_svc._notify_owner_calendar_credentials_corrupted(client)
            except Exception as e:
                logger.error(f"❌ [{client.client_id}] Could not send credentials-corrupted alert: {e}")
    else:
        logger.info(f"✅ CREDENTIAL_ENCRYPTION_KEY verified against {total_checked} stored credential(s)")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("=" * 60)
    logger.info(f"🚀 {settings.APP_NAME} v{settings.APP_VERSION}")
    logger.info("=" * 60)
    logger.info(f"Environment: {settings.ENVIRONMENT}")
    logger.info(f"Debug: {settings.DEBUG}")

    _warn = []

    db_url = settings.DATABASE_URL
    db_type = "postgresql" if "postgresql" in db_url or "postgres" in db_url else "sqlite"
    logger.info(f"Database: {db_type}")
    if db_type == "sqlite" and settings.ENVIRONMENT == "production":
        _warn.append(
            "DATABASE_URL is SQLite in production — data will be lost on deploy. "
            "Set DATABASE_URL to a PostgreSQL connection string."
        )

    if not settings.ADMIN_API_KEY:
        _warn.append(
            "ADMIN_API_KEY is not set — GDPR endpoints (/gdpr/*) are disabled. "
            "Set ADMIN_API_KEY to enable them."
        )

    if not settings.cors_origins_list:
        _warn.append(
            "CORS_ORIGINS is not set — browser-based widget embeds will be blocked "
            "by CORS policy. Set CORS_ORIGINS to your allowed domains or '*'."
        )

    smtp_configured = bool(settings.SMTP_USER and settings.SMTP_PASS)
    logger.info(f"Email (global SMTP): {'configured' if smtp_configured else 'not configured (per-client or mock)'}")

    for warning in _warn:
        logger.warning(f"⚠️  CONFIG WARNING: {warning}")

    await init_db()

    async with get_db_session() as db:
        await _verify_credential_encryption(db)
        stats = await sync_clients_on_startup(db)
        logger.info(f"📁 Client sync: created={stats['created']}, updated={stats['updated']}")

    # TODO: Add scheduler for backups, reminders, etc.

    from app.routers.chat import cleanup_expired_sessions
    asyncio.create_task(cleanup_expired_sessions())

    logger.info("=" * 60)
    logger.info("✅ Server ready!")
    logger.info("=" * 60)

    yield

    logger.info("🛑 Shutting down...")

    try:
        from app.services.email_service import executor
        executor.shutdown(wait=True)
        logger.info("✅ Email executor shutdown")
    except Exception as e:
        logger.warning(f"Email executor shutdown warning: {e}")

    await close_db()
    logger.info("👋 Goodbye!")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="AI Chatbot SaaS Platform",
    lifespan=lifespan
)

app.add_middleware(
    RateLimitMiddleware,
    requests_per_minute=settings.RATE_LIMIT_REQUESTS_PER_MINUTE,
    requests_per_hour=settings.RATE_LIMIT_REQUESTS_PER_HOUR
)

# allow_credentials=True is only safe when combined with specific origins, never with "*".
# Pairing wildcard origins with credentials lets any site make authenticated cross-origin
# requests. We disable credentials when the origin list is empty or contains a wildcard.
_cors_origins = settings.cors_origins_list
_allow_credentials = bool(_cors_origins) and "*" not in _cors_origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=_allow_credentials,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-Admin-Key", "X-Request-ID"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    import time
    start = time.time()
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4())[:8])
    request.state.request_id = request_id
    response = await call_next(request)
    duration = (time.time() - start) * 1000
    response.headers["X-Request-ID"] = request_id
    if settings.DEBUG or not request.url.path.startswith("/health"):
        logger.debug(f"[{request_id}] {request.method} {request.url.path} — {response.status_code} ({duration:.0f}ms)")
    return response


app.include_router(health_router)
app.include_router(chat_router)
app.include_router(clients_router)
app.include_router(appointments_router)


static_path = Path(settings.STATIC_PATH)
if static_path.exists():
    app.mount("/static", StaticFiles(directory=str(static_path)), name="static")


@app.get("/widget.js")
async def widget_js():
    widget_file = static_path / "widget.js"
    if widget_file.exists():
        return FileResponse(widget_file, media_type="application/javascript")
    return JSONResponse({"error": "Widget not found"}, status_code=404)


@app.get("/demo/{client_id}", response_class=HTMLResponse)
async def demo_page(client_id: str):
    if not re.match(r'^[a-zA-Z0-9_-]+$', client_id):
        return HTMLResponse("<h1>Invalid client ID</h1>", status_code=400)
    from app.database import AsyncSessionLocal
    from app.services import ClientService

    async with AsyncSessionLocal() as db:
        client_svc = ClientService(db)
        client = await client_svc.get_active_client(client_id)

        if not client:
            return HTMLResponse("<h1>Client not found</h1>", status_code=404)

        widget = client.widget_config or {}

        demo_file = static_path / "demo.html"
        if demo_file.exists():
            html = demo_file.read_text(encoding='utf-8')
            replacements = {
                "{{CLIENT_ID}}": client_id,
                "{{BUSINESS_NAME}}": client.business_name,
                "{{PRIMARY_COLOR}}": widget.get("primary_color", "#10b981"),
                "{{BOT_NAME}}": client.bot_name,
                "{{BOT_AVATAR}}": widget.get("bot_avatar", "🤖")
            }
            for key, value in replacements.items():
                html = html.replace(key, str(value))
            return HTMLResponse(html)

        return HTMLResponse(f"""
<!DOCTYPE html>
<html lang="ro">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{client.business_name} - Chat Demo</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            margin: 0;
            padding: 40px;
            background: #f3f4f6;
        }}
        h1 {{ color: #1f2937; }}
        p {{ color: #6b7280; }}
        .info {{
            background: white;
            padding: 20px;
            border-radius: 8px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.1);
            max-width: 500px;
        }}
    </style>
</head>
<body>
    <div class="info">
        <h1>🤖 {client.business_name}</h1>
        <p>Bot: {client.bot_name}</p>
        <p>Widget should appear in bottom-right corner.</p>
    </div>

    <script src="/widget.js" data-client-id="{client_id}"></script>
</body>
</html>
        """)


PRIVACY_POLICY_HTML = """
<!DOCTYPE html>
<html lang="ro">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Politica de Confidențialitate - FlowzyAI</title>
    <style>
        body { font-family: Arial, sans-serif; max-width: 900px; margin: 0 auto; padding: 20px; line-height: 1.6; color: #333; }
        h1 { color: #1e40af; border-bottom: 3px solid #3b82f6; padding-bottom: 10px; }
        h2 { color: #1e3a8a; margin-top: 30px; }
        .section { background: #f0f9ff; padding: 15px; margin: 15px 0; border-left: 4px solid #3b82f6; }
        a { color: #3b82f6; text-decoration: none; }
        a:hover { text-decoration: underline; }
        .last-updated { color: #666; font-size: 0.9em; }
        footer { text-align: center; color: #888; margin-top: 50px; border-top: 1px solid #ddd; padding-top: 20px; }
    </style>
</head>
<body>
    <h1>🔒 Politica de Confidențialitate - FlowzyAI</h1>
    <p class="last-updated">Ultima actualizare: Ianuarie 2026</p>

    <div class="section">
        <h2>1. Introducere</h2>
        <p>FlowzyAI (denumit "noi", "nostru", "compania") respectă și protejează confidențialitatea dumneavoastră.
        Această politică explică cum colectăm, folosim și protejăm informațiile dumneavoastră personale.</p>
    </div>

    <div class="section">
        <h2>2. Ce date colectăm</h2>
        <p>Colectăm doar informații necesare pentru funcționarea serviciului:</p>
        <ul>
            <li><strong>Nume complet</strong> - pentru referință la programări</li>
            <li><strong>Email</strong> - pentru trimiterea confirmării de programare</li>
            <li><strong>Telefon (opțional)</strong> - pentru contact direct</li>
            <li><strong>Conversații chat</strong> - stocate temporar pentru context</li>
        </ul>
    </div>

    <div class="section">
        <h2>3. Cum folosim datele</h2>
        <ul>
            <li>✅ Creare și confirmare de programări</li>
            <li>✅ Trimitere emailuri de confirmare</li>
            <li>✅ Sincronizare cu calendarul dumneavoastră (Google Calendar)</li>
            <li>✅ Îmbunătățire a serviciului</li>
        </ul>
        <p><strong>NU facem:</strong> Vânzare de date, share cu terți, marketing neautorizat</p>
    </div>

    <div class="section">
        <h2>4. Retenție date</h2>
        <ul>
            <li>📧 Emailuri: 2 ani (pentru istoric)</li>
            <li>💬 Chat: 30 zile (apoi șterse automat)</li>
            <li>📅 Programări: 1 an după completare</li>
        </ul>
    </div>

    <div class="section">
        <h2>5. Drepturile voastre (GDPR)</h2>
        <p>Aveți dreptul să:</p>
        <ul>
            <li>📥 <strong>Accesați datele voastre</strong> - via GET /gdpr/data-export</li>
            <li>🗑️ <strong>Ștergere</strong> - via DELETE /gdpr/delete-customer</li>
            <li>✏️ <strong>Corectare</strong> - contact@flowzyai.ro</li>
            <li>📤 <strong>Portabilitate</strong> - export complet în JSON</li>
        </ul>
    </div>

    <div class="section">
        <h2>6. Securitate</h2>
        <ul>
            <li>🔐 HTTPS encryption în tranzit</li>
            <li>🔒 Parole criptate (bcrypt)</li>
            <li>👤 Acces restricționat la date</li>
            <li>📊 Backup-uri regulate</li>
        </ul>
    </div>

    <div class="section">
        <h2>7. Integrări externe</h2>
        <ul>
            <li><strong>Google Calendar</strong> - Sincronizare programări (cu DPA)</li>
            <li><strong>OpenAI</strong> - AI chatbot responses</li>
            <li><strong>Gmail SMTP</strong> - Trimitere emailuri (encrypted)</li>
        </ul>
    </div>

    <div class="section">
        <h2>8. Contact</h2>
        <p>📧 Email: <strong>privacy@flowzyai.ro</strong></p>
        <p>Orice întrebări privind datele voastre? Contactați-ne!</p>
    </div>

    <footer>
        <p>© 2026 FlowzyAI. Toate drepturile rezervate.<br>
        <a href="/">Acasă</a> | <a href="/terms-of-service">Termeni de Utilizare</a></p>
    </footer>
</body>
</html>
"""

TERMS_OF_SERVICE_HTML = """
<!DOCTYPE html>
<html lang="ro">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Termeni de Utilizare - FlowzyAI</title>
    <style>
        body { font-family: Arial, sans-serif; max-width: 900px; margin: 0 auto; padding: 20px; line-height: 1.6; color: #333; }
        h1 { color: #1e40af; border-bottom: 3px solid #3b82f6; padding-bottom: 10px; }
        h2 { color: #1e3a8a; margin-top: 30px; }
        .section { background: #f0f9ff; padding: 15px; margin: 15px 0; border-left: 4px solid #3b82f6; }
        footer { text-align: center; color: #888; margin-top: 50px; border-top: 1px solid #ddd; padding-top: 20px; }
    </style>
</head>
<body>
    <h1>⚖️ Termeni de Utilizare - FlowzyAI</h1>
    <p>Ultima actualizare: Ianuarie 2026</p>

    <div class="section">
        <h2>1. Acord general</h2>
        <p>Prin utilizarea serviciilor FlowzyAI, sunteți de acord cu acești termeni.</p>
    </div>

    <div class="section">
        <h2>2. Servicii oferite</h2>
        <p>FlowzyAI oferă chatbot-uri AI personalizate pentru:</p>
        <ul>
            <li>Gestionarea programărilor</li>
            <li>Customer support 24/7</li>
            <li>Integrare cu Google Calendar și Email</li>
        </ul>
    </div>

    <div class="section">
        <h2>3. Responsabilități utilizator</h2>
        <ul>
            <li>✅ Utilizare conform legii</li>
            <li>✅ Informații corecte în profil</li>
            <li>✅ Respectare confidențialitate</li>
            <li>❌ Fără spam, hacking, abuse</li>
        </ul>
    </div>

    <div class="section">
        <h2>4. Garanții</h2>
        <p><strong>Ce garantez:</strong></p>
        <ul>
            <li>✅ 99.5% uptime</li>
            <li>✅ Suport rapid</li>
            <li>✅ GDPR compliant</li>
        </ul>
        <p><strong>Ce NU garantez:</strong></p>
        <ul>
            <li>❌ Acuratete 100% AI (poate greși)</li>
            <li>❌ Downtime extern (Google, OpenAI)</li>
        </ul>
    </div>

    <div class="section">
        <h2>5. Plăți și anulare</h2>
        <ul>
            <li>💳 Plată: card, transfer bancar</li>
            <li>🔄 Refund: 14 zile după plată</li>
            <li>❌ Anulare: oricând din Dashboard</li>
        </ul>
    </div>

    <div class="section">
        <h2>6. Limitări responsabilitate</h2>
        <p>NU suntem responsabili pentru:</p>
        <ul>
            <li>Erori AI</li>
            <li>Pierderi de date din neglijență</li>
            <li>Daune indirecte</li>
        </ul>
    </div>

    <footer>
        <p>© 2026 FlowzyAI. Toate drepturile rezervate.<br>
        <a href="/">Acasă</a> | <a href="/privacy-policy">Politica de Confidențialitate</a></p>
    </footer>
</body>
</html>
"""


@app.get("/privacy-policy", response_class=HTMLResponse)
async def privacy_policy():
    return PRIVACY_POLICY_HTML


@app.get("/terms-of-service", response_class=HTMLResponse)
async def terms_of_service():
    return TERMS_OF_SERVICE_HTML


@app.get("/gdpr/data-export/{client_id}/{email}")
async def gdpr_data_export(
    client_id: str,
    email: str,
    _admin: bool = Depends(verify_admin_key),
    _shape: str = Depends(validate_client_id_shape),
):
    """GDPR data export for one customer — requires X-Admin-Key.

    T8.5 (D51): scoped to (client_id, email), matching
    /gdpr/delete-customer/{client_id}/{email}'s own shape - this used to
    take only client_id and return every customer's appointments for that
    tenant at once, which is a data breach in response to a compliance
    request. Covers exactly what erasure covers (appointments + chat
    sessions), via the same lookups erasure itself uses
    (AppointmentService.get_customer_appointments(),
    SessionService.get_customer_sessions()) - so the two can't disagree
    about what "this person's data" means.
    """
    from app.database import AsyncSessionLocal
    from app.services import ClientService, AppointmentService
    from app.services.session_service import SessionService

    async with AsyncSessionLocal() as db:
        client_svc = ClientService(db)
        appt_svc = AppointmentService(db)
        session_svc = SessionService(db)

        client = await client_svc.get_client(client_id)
        if not client:
            return JSONResponse({"error": "Client not found"}, status_code=404)

        appointments = await appt_svc.get_customer_appointments(client_id, email)
        sessions = await session_svc.get_customer_sessions(client_id, email)

        export_data = {
            "client": {
                "client_id": client.client_id,
                "business_name": client.business_name,
                "contact": client.contact,
                "created_at": str(client.created_at)
            },
            "appointments": [
                {
                    "appointment_id": a.appointment_id,
                    "customer_name": a.customer_name,
                    "customer_email": a.customer_email,
                    "service": a.service,
                    "date": str(a.appointment_date),
                    "time": str(a.appointment_time),
                    "status": a.status,
                    "created_at": str(a.created_at)
                }
                for a in appointments
            ],
            "chat_sessions": [
                {
                    "session_id": s.session_id,
                    "messages": s.messages or [],
                    "created_at": str(s.created_at),
                    "updated_at": str(s.updated_at),
                }
                for s in sessions
            ],
            "export_date": datetime.utcnow().isoformat(),
            "note": "This is your personal data export. Keep it safe."
        }

        return JSONResponse(
            content=export_data,
            media_type="application/json",
            headers={"Content-Disposition": f"attachment; filename=flowzyai-export-{client_id}.json"}
        )


@app.delete("/gdpr/delete-customer/{client_id}/{email}")
async def gdpr_delete_customer(
    client_id: str,
    email: str,
    _admin: bool = Depends(verify_admin_key),
    _shape: str = Depends(validate_client_id_shape),
):
    """
    Delete all personal data for a customer (GDPR right to erasure).
    Removes appointments and chat sessions containing the customer email.
    Requires X-Admin-Key.
    """
    from app.database import AsyncSessionLocal
    from app.services import AppointmentService
    from app.services.session_service import SessionService

    async with AsyncSessionLocal() as db:
        appt_svc = AppointmentService(db)
        session_svc = SessionService(db)

        deleted_appointments = await appt_svc.delete_customer_data(client_id, email)
        deleted_sessions = await session_svc.delete_customer_sessions(client_id, email)

        await db.commit()

        # T7.1 (D48): the customer's own email, in the erasure endpoint's
        # own log line - was already reaching logs/flowzy.log before this
        # session (main.py's logger is "flowzy" directly, never affected
        # by the hierarchy bug this session otherwise fixed). DEBUG only.
        logger.debug(
            f"🗑️ GDPR deletion for {email}: "
            f"{deleted_appointments} appointments, {deleted_sessions} sessions deleted"
        )

        return JSONResponse({
            "success": True,
            "message": f"Deleted {deleted_appointments} appointments and {deleted_sessions} chat sessions.",
            "deleted": {
                "appointments": deleted_appointments,
                "chat_sessions": deleted_sessions,
            },
            "note": "All personal data has been permanently removed.",
        })


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    request_id = getattr(request.state, 'request_id', 'unknown')
    logger.error(f"[{request_id}] Unhandled error: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "message": "Internal server error. Please try again later.",
            "request_id": request_id
        }
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", 8000)),
        reload=settings.DEBUG,
        workers=1 if settings.DEBUG else 4
    )
