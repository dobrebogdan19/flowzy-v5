# Google Calendar Setup — Per Client

## Cum funcționează autentificarea

`CalendarService._authenticate()` folosește **doi pași** pentru a găsi token-ul:

| Prioritate | Locație | Când se folosește |
|---|---|---|
| 1. DB | `clients.google_token` (hex pickle) | Întotdeauna primul — supraviețuiește redeploy-urilor Railway |
| 2. Fișier | `credentials/token_{client_id}.pickle` | Fallback local dev |

Dacă nici unul nu există → `self.service = None` → calendar dezactivat (programările se fac fără Google Calendar).

După orice auth reușit, token-ul se salvează automat și în DB (coloana `google_token`), nu doar în fișier.

---

## `credentials.json` — global, nu per-client

Un singur fișier `credentials/credentials.json` pentru toată aplicația.
Se descarcă o singură dată din Google Cloud Console și nu se schimbă.
Fiecare client face OAuth separat (token diferit = cont Google diferit).

---

## Pasul 1 — Obține `credentials.json` (dacă nu există)

1. Mergi la [Google Cloud Console](https://console.cloud.google.com)
2. Selectează sau creează un proiect
3. **APIs & Services → Enable APIs** → caută și activează **Google Calendar API**
4. **APIs & Services → Credentials → Create Credentials → OAuth 2.0 Client IDs**
   - Application type: **Desktop app**
   - Nume: orice (ex. "FlowzyAI Local")
5. Download JSON → salvează ca `credentials/credentials.json`
6. **OAuth consent screen** → adaugă emailul Google al clientului ca **Test User** (dacă app e în modul test)

---

## Pasul 2 — Generează token per client

Rulează **o singură dată** per client, din directorul rădăcină:

```bash
python scripts/setup_google_calendar.py <client_id>
```

Exemple:
```bash
python scripts/setup_google_calendar.py demo_professional_ro
python scripts/setup_google_calendar.py salon_elena
python scripts/setup_google_calendar.py dentplus_cluj
```

Ce face scriptul:
1. Deschide browser → autentificare Google cu **contul clientului** (cel al cărui calendar primește programările)
2. Salvează token în `credentials/token_<client_id>.pickle`
3. Testează API-ul (listează primele 3 evenimente)
4. La pornirea serverului, `CalendarService` încarcă token-ul automat

---

## Pasul 3 — Salvează token-ul în DB (pentru Railway/producție)

Token-ul din pickle se sincronizează în DB **automat** la prima utilizare (când serverul face un apel calendar și refreshează token-ul). Dar dacă vrei să forțezi sincronizarea înainte de deploy:

```bash
python -c "
import asyncio, pickle, sys
from pathlib import Path
sys.path.insert(0, '.')

async def push_token(client_id):
    from app.database import AsyncSessionLocal
    from sqlalchemy import update, text
    from app.models import Client

    token_file = Path(f'credentials/token_{client_id}.pickle')
    if not token_file.exists():
        print(f'Token file not found: {token_file}')
        return

    token_bytes = token_file.read_bytes()
    token_hex = token_bytes.hex()

    async with AsyncSessionLocal() as db:
        await db.execute(
            update(Client)
            .where(Client.client_id == client_id)
            .values(google_token=token_hex)
        )
        await db.commit()
        print(f'Token saved to DB for {client_id}')

asyncio.run(push_token('demo_professional_ro'))
"
```

---

## Configurare calendar_id per client

Fiecare client poate folosi un calendar diferit (nu neapărat cel primar).

În `clients/<client_id>/config.json`:
```json
"calendar_config": {
    "calendar_id": "primary",
    ...
}
```

Valorile posibile pentru `calendar_id`:
- `"primary"` — calendarul principal al contului Google autentificat
- Un ID specific de calendar: `"abc123@group.calendar.google.com"` (găsit în Google Calendar → Settings → ID-ul calendarului)

---

## Starea curentă a demo_professional_ro

| Câmp | Valoare |
|---|---|
| `google_token` în DB | ❌ NULL — niciun token salvat |
| Token pickle | ❌ Nu există `credentials/token_demo_professional_ro.pickle` |
| `credentials.json` | ✅ Există la `credentials/credentials.json` |
| `calendar_id` configurat | ✅ `"primary"` (config.json) |

**Pentru a activa Google Calendar:**
```bash
python scripts/setup_google_calendar.py demo_professional_ro
```
Loghează-te cu contul Google ale cărui calendar să primească programările. Restartează serverul după.

---

## Troubleshooting

### "No valid credentials — calendar disabled"
→ Nu există token. Rulează `setup_google_calendar.py` pentru acel client.

### "Token refresh failed"
→ Token expirat și refresh_token invalid (de obicei după revocare manuală).
→ Șterge `credentials/token_<client_id>.pickle`, șterge `google_token` din DB, rulează setup din nou.

### "redirect_uri_mismatch"
→ Asigură-te că tipul aplicației OAuth este **Desktop app**, nu Web application.

### OAuth consent screen — "App not verified"
→ Click "Advanced" → "Go to [app name] (unsafe)" — OK pentru uz intern/test.
→ Sau adaugă emailul ca Test User în OAuth consent screen.

### Client nou pe Railway (fără acces la localhost)
→ Generează token-ul local cu `setup_google_calendar.py`, sincronizează în DB (Pasul 3), apoi deploy.
→ Railway încarcă token-ul din DB, nu din pickle.
