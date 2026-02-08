"""
FlowzyAI v5.0 - Main Application
Production-ready FastAPI application with all integrations
"""

import os
import asyncio
import uuid
import re
from contextlib import asynccontextmanager
from pathlib import Path
from datetime import datetime

from fastapi import FastAPI, Request, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.security import APIKeyHeader

# Admin API Key security
api_key_header = APIKeyHeader(name="X-Admin-Key", auto_error=False)

async def verify_admin_key(api_key: str = Depends(api_key_header)):
    """Verify API key for admin/GDPR endpoints"""
    if not settings.ADMIN_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="Admin API key not configured"
        )
    if not api_key or api_key != settings.ADMIN_API_KEY:
        raise HTTPException(
            status_code=403,
            detail="Invalid or missing admin API key"
        )
    return True

from app.config import get_settings
from app.database import init_db, close_db, get_db_session
from app.routers import health_router, chat_router, clients_router, appointments_router
from app.services import sync_clients_on_startup
from app.utils.logger import get_logger, setup_logging
from app.middleware import RateLimitMiddleware

# Initialize logging
logger = setup_logging()
settings = get_settings()


# =============================================================================
# LIFESPAN (startup/shutdown)
# =============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan handler.
    Runs on startup and shutdown.
    """
    # STARTUP
    logger.info("=" * 60)
    logger.info(f"🚀 {settings.APP_NAME} v{settings.APP_VERSION}")
    logger.info("=" * 60)
    logger.info(f"Environment: {settings.ENVIRONMENT}")
    logger.info(f"Debug: {settings.DEBUG}")
    
    # Initialize database
    await init_db()
    
    # Sync clients from folders
    async with get_db_session() as db:
        stats = await sync_clients_on_startup(db)
        logger.info(f"📁 Client sync: created={stats['created']}, updated={stats['updated']}")
    
    # Start background tasks
    # TODO: Add scheduler for backups, reminders, etc.
    
    # Start session cleanup task
    from app.routers.chat import cleanup_expired_sessions
    asyncio.create_task(cleanup_expired_sessions())
    
    logger.info("=" * 60)
    logger.info("✅ Server ready!")
    logger.info("=" * 60)
    
    yield
    
    # SHUTDOWN
    logger.info("🛑 Shutting down...")
    
    # Close thread pool executors
    try:
        from app.services.email_service import executor
        executor.shutdown(wait=True)
        logger.info("✅ Email executor shutdown")
    except Exception as e:
        logger.warning(f"Email executor shutdown warning: {e}")
    
    await close_db()
    logger.info("👋 Goodbye!")


# =============================================================================
# CREATE APP
# =============================================================================

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Production-ready AI Chatbot SaaS Platform",
    lifespan=lifespan
)

# =============================================================================
# MIDDLEWARE
# =============================================================================

# Rate limiting middleware
app.add_middleware(
    RateLimitMiddleware,
    requests_per_minute=settings.RATE_LIMIT_REQUESTS_PER_MINUTE,
    requests_per_hour=settings.RATE_LIMIT_REQUESTS_PER_HOUR
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-Admin-Key", "X-Request-ID"],
)


# Request logging middleware
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log all requests with timing and request ID for tracing"""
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


# =============================================================================
# ROUTERS
# =============================================================================

app.include_router(health_router)
app.include_router(chat_router)
app.include_router(clients_router)
app.include_router(appointments_router)


# =============================================================================
# STATIC FILES & DEMO
# =============================================================================

# Mount static files if exists
static_path = Path(settings.STATIC_PATH)
if static_path.exists():
    app.mount("/static", StaticFiles(directory=str(static_path)), name="static")


@app.get("/widget.js")
async def widget_js():
    """Serve widget JavaScript"""
    widget_file = static_path / "widget.js"
    if widget_file.exists():
        return FileResponse(widget_file, media_type="application/javascript")
    return JSONResponse({"error": "Widget not found"}, status_code=404)


@app.get("/demo/{client_id}", response_class=HTMLResponse)
async def demo_page(client_id: str):
    """
    Demo page for testing chatbot widget.
    """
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
        
        # Check for custom demo.html
        demo_file = static_path / "demo.html"
        if demo_file.exists():
            html = demo_file.read_text(encoding='utf-8')
            # Replace placeholders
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
        
        # Default demo page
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
        <p>Plan: {client.plan.upper()}</p>
        <p>Widget should appear in bottom-right corner.</p>
    </div>
    
    <script src="/widget.js" data-client-id="{client_id}"></script>
</body>
</html>
        """)


# =============================================================================
# LEGAL & COMPLIANCE PAGES - Hosted on flowzyai.ro
# =============================================================================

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
    """Privacy policy page - Hosted on flowzyai.ro"""
    return PRIVACY_POLICY_HTML


@app.get("/terms-of-service", response_class=HTMLResponse)
async def terms_of_service():
    """Terms of service page - Hosted on flowzyai.ro"""
    return TERMS_OF_SERVICE_HTML


# =============================================================================
# GDPR COMPLIANCE API ENDPOINTS
# =============================================================================


@app.get("/gdpr/data-export/{client_id}")
async def gdpr_data_export(client_id: str, _: bool = Depends(verify_admin_key)):
    """
    GDPR Data Export - Export all client data
    Requires X-Admin-Key header for authentication
    """
    from app.database import AsyncSessionLocal
    from app.services import ClientService, AppointmentService
    
    async with AsyncSessionLocal() as db:
        client_svc = ClientService(db)
        appt_svc = AppointmentService(db)
        
        # Get client
        client = await client_svc.get_client(client_id)
        if not client:
            return JSONResponse({"error": "Client not found"}, status_code=404)
        
        # Get appointments
        appointments = await appt_svc.get_client_appointments(client_id)
        
        # Build export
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
            "export_date": datetime.utcnow().isoformat(),
            "note": "This is your personal data export. Keep it safe."
        }
        
        return JSONResponse(
            content=export_data,
            media_type="application/json",
            headers={"Content-Disposition": f"attachment; filename=flowzyai-export-{client_id}.json"}
        )


@app.delete("/gdpr/delete-customer/{client_id}/{email}")
async def gdpr_delete_customer(client_id: str, email: str, _: bool = Depends(verify_admin_key)):
    """
    GDPR Data Deletion - Delete customer data
    Requires X-Admin-Key header for authentication
    """
    from app.database import AsyncSessionLocal
    from app.services import AppointmentService
    
    async with AsyncSessionLocal() as db:
        appt_svc = AppointmentService(db)
        
        # Delete all appointments for this email
        deleted_count = await appt_svc.delete_customer_data(client_id, email)
        
        logger.info(f"🗑️ GDPR deletion: {deleted_count} appointments deleted for {email}")
        
        return JSONResponse({
            "success": True,
            "message": f"{deleted_count} appointments deleted",
            "note": "All personal data has been permanently removed."
        })

# =============================================================================
# ERROR HANDLERS
# =============================================================================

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


# =============================================================================
# MAIN
# =============================================================================

if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", 8000)),
        reload=settings.DEBUG,
        workers=1 if settings.DEBUG else 4
    )
