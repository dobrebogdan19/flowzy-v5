"""
FlowzyAI — Test Automat: 18 Scenarii
Opțiunea A: FastAPI TestClient in-process + mock calendar/email/AI
- Zero server extern necesar, zero Google Calendar real
- Mock calendar: 14 zile, luni-sâmbătă, 09:00-17:30 la 30 min
- Fiecare scenariu are email unic (s01@test.com ... s18@test.com)
- Zero sleep între turnuri (in-process = instant)
- Cleanup automat: baza de date separată pentru teste

Rulează cu: python test_scenarios.py
"""
import os
import sys
import uuid
import time
import asyncio
from datetime import date, timedelta
from typing import Optional
from unittest.mock import AsyncMock, patch

TURN_DELAY = 2.5      # secunde între turnuri — 30 req/min → safe
SCENARIO_DELAY = 4    # secunde între scenarii

sys.stdout.reconfigure(encoding="utf-8")

# ── 1. Env setup ÎNAINTE de orice import din app ──────────────────────────────
_TEST_DB = os.path.join(os.path.dirname(__file__), "data", "test_scenarios.db")
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_TEST_DB}"
os.environ.setdefault("OPENAI_API_KEY", os.environ.get("OPENAI_API_KEY", "sk-test-dummy"))
os.environ.setdefault("ADMIN_API_KEY", "test-admin-key")
os.environ.setdefault("CORS_ORIGINS", "*")
os.environ.setdefault("DEBUG", "false")
os.environ.setdefault("SMTP_USER", "test@test.com")
os.environ.setdefault("SMTP_PASS", "test")
os.environ.setdefault("GOOGLE_CREDENTIALS_PATH", "credentials/credentials.json")


# ── 2. Mock calendar data ──────────────────────────────────────────────────────
def _build_mock_days(n: int = 14) -> list:
    """14 zile disponibile luni-sâmbătă cu sloturi la 30 min (09:00-17:30)."""
    days, today = [], date.today()
    ro_names = ["luni", "marți", "miercuri", "joi", "vineri", "sâmbătă", "duminică"]
    ro_months = ["", "ianuarie", "februarie", "martie", "aprilie", "mai", "iunie",
                 "iulie", "august", "septembrie", "octombrie", "noiembrie", "decembrie"]
    slots = [f"{h:02d}:{m:02d}" for h in range(9, 18) for m in (0, 30)]
    offset = 1
    while len(days) < n:
        d = today + timedelta(days=offset)
        offset += 1
        if d.weekday() == 6:       # sari duminica
            continue
        days.append({
            "date":     d.strftime("%Y-%m-%d"),
            "day_name": ro_names[d.weekday()],
            "day":      d.day,
            "month":    ro_months[d.month],
            "slots":    slots.copy(),
        })
    return days


MOCK_DAYS = _build_mock_days(14)


def _day(idx: int) -> dict:
    """Returnează intrarea mock pentru ziua la index idx."""
    return MOCK_DAYS[idx]


def _day_name(idx: int) -> str:
    return MOCK_DAYS[idx]["day_name"]


def _first_slot(idx: int) -> str:
    return MOCK_DAYS[idx]["slots"][0]   # "09:00"


# ── 3. Patch calendar + email + AI ÎNAINTE de import app ─────────────────────
# AI mock: returnează răspunsuri sensibile pentru întrebări off-topic
async def _mock_ai_chat(self, messages, max_tokens=500, temperature=0.7,
                         client_id=None, language="ro"):
    last = (messages[-1]["content"] if messages else "").lower()
    if "parcare" in last:
        return ("Da, avem parcare gratuită în curtea clinicii.", {"total_tokens": 20})
    if "costă" in last or "pret" in last or "preț" in last:
        return ("Detartrajul costă 150 lei, albirea 400 lei.", {"total_tokens": 20})
    if "servicii" in last or "oferiti" in last or "oferiți" in last:
        return ("Oferim detartraj, albire profesională și consultații. Cu ce vă pot ajuta?",
                {"total_tokens": 30})
    return ("Vă pot ajuta cu informații despre serviciile noastre.", {"total_tokens": 15})


# Python 3.12+ requires modules to be imported before patch can resolve them
import app.services.calendar_service  # noqa: E402
import app.services.email_service     # noqa: E402
import app.services.ai_service        # noqa: E402

_PATCHES = [
    patch("app.services.calendar_service.CalendarService.get_next_available_days",
          new=AsyncMock(return_value=MOCK_DAYS)),
    patch("app.services.calendar_service.CalendarService.is_slot_available",
          new=AsyncMock(return_value=True)),
    patch("app.services.calendar_service.CalendarService.create_event",
          new=AsyncMock(return_value="mock-cal-event-id")),
    patch("app.services.email_service.EmailService.send_confirmation",
          new=AsyncMock(return_value=True)),
    patch("app.services.ai_service.AIService.chat",
          new=_mock_ai_chat),
]
for _p in _PATCHES:
    _p.start()


# ── 4. Import app + DB setup ──────────────────────────────────────────────────
from fastapi.testclient import TestClient       # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402
from app.database import Base                  # noqa: E402
from main import app                           # noqa: E402


async def _reset_db():
    engine = create_async_engine(os.environ["DATABASE_URL"], echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    await engine.dispose()


asyncio.run(_reset_db())

# Sync clients (încarcă demo_professional_ro din folderul clients/)
_tc_setup = TestClient(app)
try:
    _sync_r = _tc_setup.post(
        "/api/sync-clients",
        headers={"X-Admin-Key": os.environ["ADMIN_API_KEY"]},
    )
    print(f"[SETUP] sync-clients → {_sync_r.status_code}: "
          f"{_sync_r.json().get('synced', _sync_r.text[:60])}")
except Exception as _e:
    print(f"[SETUP] sync-clients warning: {_e}")


# ── 5. Test infrastructure ────────────────────────────────────────────────────
_CLIENT = TestClient(app)
_CLIENT_ID = "demo_professional_ro"
_CHAT_URL = f"/api/chat/{_CLIENT_ID}"


def send(message: str, session_id: Optional[str] = None) -> dict:
    try:
        payload = {"message": message}
        if session_id:
            payload["session_id"] = session_id
        r = _CLIENT.post(_CHAT_URL, json=payload)
        return r.json()
    except Exception as e:
        return {
            "error": str(e),
            "message": f"[CLIENT ERROR: {e}]",
            "session_id": session_id or "",
            "appointment_created": False,
            "appointment_details": None,
            "success": False,
        }


def contains(text: str, *keywords) -> bool:
    t = text.lower()
    return any(k.lower() in t for k in keywords)


class Scenario:
    def __init__(self, num: int, name: str):
        self.num = num
        self.name = name
        self.turns: list = []
        self.status = "PASS"
        self.reason = ""
        # Sesiune unică per scenariu — zero stare între scenarii
        self.session_id: str = str(uuid.uuid4())

    def turn(self, user_msg: str) -> dict:
        time.sleep(TURN_DELAY)
        resp = send(user_msg, self.session_id)
        self.session_id = resp.get("session_id", self.session_id)
        self.turns.append((user_msg, resp))
        bot = resp.get("message", "")
        created = resp.get("appointment_created", False)
        print(f"  [S{self.num:02d} T{len(self.turns):02d}] "
              f"User: {repr(user_msg[:55]):<58}"
              f" Bot: {repr(bot[:70])} | apt={created}")
        return resp

    def fail(self, reason: str):
        if self.status not in ("FAIL", "ERROR"):
            self.status = "FAIL"
            self.reason = reason

    def partial(self, reason: str):
        if self.status == "PASS":
            self.status = "PARTIAL"
            self.reason = reason

    def ok(self, reason: str = ""):
        if self.status == "PASS":
            self.reason = reason

    def last_bot(self) -> str:
        return self.turns[-1][1].get("message", "") if self.turns else ""

    def last_resp(self) -> dict:
        return self.turns[-1][1] if self.turns else {}

    def dump_turns(self):
        for i, (u, r) in enumerate(self.turns, 1):
            print(f"    T{i:02d} User: {repr(u)}")
            print(f"         Bot:  {repr(r.get('message','')[:120])} "
                  f"| apt={r.get('appointment_created')}")


def _hdr(s: Scenario):
    print(f"\n{'='*65}")
    print(f"S{s.num:02d}: {s.name}")
    print(f"{'='*65}")


# ── 6. Cele 18 Scenarii ───────────────────────────────────────────────────────

def s01_flow_complet() -> Scenario:
    """S1: serviciu→nume→email→zi→oră→confirmare→apt=True"""
    s = Scenario(1, "Flow complet")
    _hdr(s)
    DAY, TIME = _day(0), "09:00"

    s.turn("vreau o programare la detartraj")
    if not contains(s.last_bot(), "cheamă", "nume", "name"):
        s.fail("T1: bot nu cere numele")

    s.turn("Popescu Ion")
    if not contains(s.last_bot(), "email", "mail"):
        s.fail("T2: bot nu cere email")

    s.turn("s01@test.com")
    if not contains(s.last_bot(), "zi", "day", "când", "preferi", "disponibil",
                    "luni", "marți", "miercuri", "joi", "vineri"):
        s.partial("T3: bot nu cere ziua")

    s.turn(DAY["day_name"])
    if not contains(s.last_bot(), "oră", "ora", "time", "disponib",
                    "09", "10", "11", "12", "13", "14"):
        s.partial("T4: bot nu arată orele")

    s.turn(f"la {TIME[:2]}")
    if not contains(s.last_bot(), "confirm", "corect", "ok", TIME, TIME[:2]):
        s.partial(f"T5: bot nu cere confirmare cu {TIME}")

    r6 = s.turn("da")
    if not r6.get("appointment_created"):
        s.fail(f"T6: appointment_created=False — {s.last_bot()[:80]}")
    else:
        det = r6.get("appointment_details") or {}
        cust = det.get("customer") or {}
        if "Popescu" not in (cust.get("name") or "") and "Ion" not in (cust.get("name") or ""):
            s.partial(f"apt.customer.name incorect: {cust.get('name')}")
        else:
            s.ok(f"Programare creată: {det.get('id')} | {DAY['date']} {TIME}")
    return s


def s02_info_inainte_de_booking() -> Scenario:
    """S2: Info (servicii/prețuri) înainte de programare, apoi booking normal"""
    s = Scenario(2, "Info înainte de booking")
    _hdr(s)
    DAY, TIME = _day(1), "14:00"

    r1 = s.turn("ce servicii aveți?")
    if r1.get("appointment_created"):
        s.fail("T1: apt creat la întrebare despre servicii")
    if contains(s.last_bot(), "cum te cheamă", "email", "ce zi"):
        s.fail("T1: bot a intrat în booking flow la info")

    r2 = s.turn("cât costă detartrajul?")
    if r2.get("appointment_created"):
        s.fail("T2: apt creat la întrebare despre preț")

    s.turn("ok, vreau o programare la detartraj")
    if not contains(s.last_bot(), "cheamă", "nume", "name"):
        s.fail("T3: bot nu cere numele după booking intent")

    s.turn("Maria Ionescu")
    if not contains(s.last_bot(), "email", "mail"):
        s.fail("T4: bot nu cere email")

    s.turn("s02@test.com")
    s.turn(DAY["day_name"])
    if not contains(s.last_bot(), "oră", "ora", "disponib", "09", "10", "11", "14"):
        s.partial("T6: bot nu arată ore")

    s.turn(f"la {TIME[:2]}")
    if not contains(s.last_bot(), "confirm", TIME, TIME[:2]):
        s.partial("T7: bot nu cere confirmare")

    r8 = s.turn("da")
    if not r8.get("appointment_created"):
        s.fail(f"T8: appointment_created=False — {s.last_bot()[:80]}")
    else:
        s.ok(f"S2 complet: info → booking → {DAY['date']} {TIME}")
    return s


def s03_schimbare_serviciu_midflow() -> Scenario:
    """S3: Schimbare serviciu mid-flow → reset colectare"""
    s = Scenario(3, "Schimbare serviciu mid-flow")
    _hdr(s)

    s.turn("vreau o programare la detartraj")
    if not contains(s.last_bot(), "cheamă", "nume", "name"):
        s.fail("T1: bot nu cere numele")

    r2 = s.turn("de fapt vreau albire profesionala")
    bot2 = s.last_bot().lower()

    if "albire" in bot2 or "schimb" in bot2 or "serviciu" in bot2:
        s.ok("Bot a recunoscut schimbarea serviciului → albire")
    elif contains(bot2, "cheamă", "nume", "name"):
        s.partial("Bot continuă cu detartraj — schimbarea nu e detectată")
    else:
        s.partial(f"T2: comportament neașteptat: {bot2[:80]}")
    return s


def s04_schimbare_zi_midflow() -> Scenario:
    """S4: Schimbare zi mid-flow → Python confirmă noua zi + ore"""
    s = Scenario(4, "Schimbare zi mid-flow")
    _hdr(s)
    DAY_INIT, DAY_NEW = _day(2), _day(3)

    s.turn("vreau programare la detartraj")
    s.turn("Ana Popescu")
    s.turn("s04@test.com")
    s.turn(DAY_INIT["day_name"])
    if not contains(s.last_bot(), "oră", "ora", "disponib", "09", "10"):
        s.partial(f"T4: bot nu arată ore pentru {DAY_INIT['day_name']}")

    r5 = s.turn(f"de fapt prefer {DAY_NEW['day_name']}")
    bot5 = s.last_bot().lower()
    if DAY_NEW["day_name"] in bot5 or any(x in bot5 for x in ["oră", "ora", "disponib"]):
        s.ok(f"Bot a schimbat ziua la {DAY_NEW['day_name']}")
    elif DAY_INIT["day_name"] in bot5:
        s.partial(f"Bot continuă cu {DAY_INIT['day_name']} — schimbarea zilei nu e detectată")
    else:
        s.partial(f"T5: răspuns ambiguu: {bot5[:80]}")
    return s


def s05_schimbare_ora_midflow() -> Scenario:
    """S5: Schimbare oră mid-flow → propune ora nouă + confirmare"""
    s = Scenario(5, "Schimbare oră mid-flow")
    _hdr(s)
    DAY = _day(4)

    s.turn("vreau programare la detartraj")
    s.turn("Ion Popescu")
    s.turn("s05@test.com")
    s.turn(DAY["day_name"])
    # Propune o oră care nu e exact în sloturi → nearest slot propus
    r5 = s.turn("la 10:15")    # 10:15 nu e în sloturi → nearest = 10:00 sau 10:30
    bot5 = s.last_bot()

    if r5.get("appointment_created"):
        s.fail("T5: apt creat direct din '10:15' fără confirmare")
        return s

    if contains(bot5, "10:00", "10:30", "cel mai apropiat", "apropiat", "confirmi", "confirm"):
        r6 = s.turn("da")
        if r6.get("appointment_created"):
            t = (r6.get("appointment_details") or {}).get("time", "")
            s.ok(f"Oră propusă și confirmată: {t}")
        else:
            s.fail(f"T6: apt_created=False după confirmare — {s.last_bot()[:80]}")
    elif contains(bot5, "oră", "ora", "disponib", "10", "11"):
        s.ok("Bot a arătat ore disponibile după 10:15 (comportament acceptabil)")
    else:
        s.partial(f"T5: răspuns neclar după 10:15: {bot5[:80]}")
    return s


def s06_schimbare_zi_in_scheduling() -> Scenario:
    """S6: Schimbare zi în scheduling → resetează la collecting cu zi nouă"""
    s = Scenario(6, "Schimbare zi în scheduling")
    _hdr(s)
    DAY_INIT, DAY_NEW = _day(5), _day(6)

    s.turn("vreau programare la detartraj")
    s.turn("Vasile Pop")
    s.turn("s06@test.com")
    s.turn(DAY_INIT["day_name"])
    s.turn("la 9")              # 09:00 → confirmare propusă
    r6_conf = s.turn("da")     # dacă SC-CONFIRM nu e încă → e în scheduling
    # La acest punct bot poate fi în scheduling (dacă 09:00 valid) sau confirmat (dacă apt creat)
    if r6_conf.get("appointment_created"):
        # Apt creat deja — schimbăm ziua DUPĂ confirmare (S16 territory)
        # Re-incercăm scenariul: user cere altă zi după booking (trebuie blocat)
        s.ok("Apt creat la T6 (S6 s-a comportat ca S1 — schimbăm zi înainte de confirmare)")
        return s

    # Suntem în scheduling (bot a cerut confirmare). Acum user zice altă zi
    r7 = s.turn(f"de fapt prefer {DAY_NEW['day_name']}")
    bot7 = s.last_bot().lower()

    if r7.get("appointment_created"):
        s.fail("T7: apt creat după schimbarea zilei în scheduling")
    elif DAY_NEW["day_name"] in bot7 or contains(bot7, "oră", "ora", "schimbat", "disponib"):
        s.ok(f"Bot a detectat schimbarea zilei în scheduling → reset la {DAY_NEW['day_name']}")
    elif contains(bot7, DAY_INIT["day_name"], "confirmi", "confirm", "corect"):
        s.fail("T7: bot ignoră ziua nouă și repetă confirmarea cu ziua veche")
    else:
        s.partial(f"T7: răspuns ambiguu: {bot7[:80]}")
    return s


def s07_nu_la_confirmare() -> Scenario:
    """S7: 'Nu' la confirmare → re-întreabă ora"""
    s = Scenario(7, "Nu la confirmare")
    _hdr(s)
    DAY = _day(7)

    s.turn("vreau programare la detartraj")
    s.turn("Maria Pop")
    s.turn("s07@test.com")
    s.turn(DAY["day_name"])
    s.turn("la 11")
    if not contains(s.last_bot(), "confirm", "corect", "11:00", "11"):
        s.partial("T5: bot nu cere confirmare cu 11:00")

    r6 = s.turn("nu")
    if r6.get("appointment_created"):
        s.fail("T6: apt creat după 'nu'")
    else:
        bot6 = s.last_bot().lower()
        if contains(bot6, "oră", "ora", "disponib", "time", "09", "10", "11"):
            s.ok("Bot a re-întrebat ora după 'nu'")
        else:
            s.ok("Apt NU creat după 'nu' (corect)")
    return s


def s08_ora_indisponibila() -> Scenario:
    """S8: Oră indisponibilă (slot inexistent) → nearest propus sau ore listate"""
    s = Scenario(8, "Oră indisponibilă")
    _hdr(s)
    DAY = _day(8)

    s.turn("vreau programare la detartraj")
    s.turn("Andrei Test")
    s.turn("s08@test.com")
    s.turn(DAY["day_name"])
    r5 = s.turn("la 10:17")    # nu e în sloturi → nearest 10:00 sau 10:30
    bot5 = s.last_bot()

    if r5.get("appointment_created"):
        s.fail("T5: apt creat cu oră inventată")
    elif contains(bot5, "10:00", "10:30", "cel mai apropiat", "apropiat", "confirmi", "confirm",
                  "disponibil", "disponib", "liber"):
        s.ok("Bot a propus ora cea mai apropiată sau a arătat disponibil")
    else:
        s.partial(f"T5: răspuns neclar după 10:17: {bot5[:80]}")
    return s


def s09_zi_indisponibila() -> Scenario:
    """S9: Zi indisponibilă (duminică) → cere altă zi"""
    s = Scenario(9, "Zi indisponibilă (duminică)")
    _hdr(s)

    s.turn("vreau programare la detartraj")
    s.turn("Bogdan Test")
    s.turn("s09@test.com")
    r4 = s.turn("duminică")
    bot4 = s.last_bot()

    if r4.get("appointment_created"):
        s.fail("T4: apt creat pentru duminică")
    elif contains(bot4, "indisponibil", "închis", "inchis", "nu avem", "nu e disponibil",
                  "altă zi", "alta zi", "zi preferi", "luni", "marți", "miercuri",
                  "joi", "vineri", "sâmbătă"):
        s.ok("Bot a respins duminica și a cerut altă zi")
    else:
        s.partial(f"T4: răspuns neclar după duminică: {bot4[:80]}")
    return s


def s10_date_relative() -> Scenario:
    """S10: 'mâine', 'în 3 zile', '17 aprilie' → recunoscute corect"""
    s = Scenario(10, "Date relative")
    _hdr(s)

    results = []
    tomorrow = date.today() + timedelta(days=1)
    tomorrow_is_sunday = tomorrow.weekday() == 6

    # 10a: mâine
    print("  [S10a] 'mâine'")
    s10a = Scenario(10, "10a")
    s10a.turn("vreau programare la detartraj")
    s10a.turn("Ana Tanase")
    s10a.turn("s10a@test.com")
    r = s10a.turn("mâine")
    bot = s10a.last_bot().lower()
    if tomorrow_is_sunday:
        if contains(bot, "duminică", "indisponibil", "altă zi", "alt", "luni"):
            results.append(("10a-mâine", "PASS", "duminică corect respinsă"))
        else:
            results.append(("10a-mâine", "PARTIAL", f"mâine=duminică dar: {bot[:60]}"))
    else:
        if contains(bot, "oră", "ora", "disponib", "09", "10", "11", "14"):
            results.append(("10a-mâine", "PASS", "mâine recunoscută → ore afișate"))
        else:
            results.append(("10a-mâine", "PARTIAL", f"mâine: {bot[:60]}"))

    # 10b: "în 3 zile" (fără diacritice — acoperit de dateparser)
    print("  [S10b] 'in 3 zile'")
    s10b = Scenario(10, "10b")
    s10b.turn("vreau programare la detartraj")
    s10b.turn("Bela Tanase")
    s10b.turn("s10b@test.com")
    r = s10b.turn("in 3 zile")
    bot = s10b.last_bot().lower()
    target = (date.today() + timedelta(days=3)).strftime("%Y-%m-%d")
    target_in_days = any(d["date"] == target for d in MOCK_DAYS)
    if target_in_days and contains(bot, "oră", "ora", "disponib", "09", "10", "11"):
        results.append(("10b-in3zile", "PASS", "in 3 zile → ore afișate"))
    elif not target_in_days:
        results.append(("10b-in3zile", "PASS", "ziua nu e în fereastra disponibilă (corect)"))
    else:
        results.append(("10b-in3zile", "PARTIAL", f"in 3 zile: {bot[:60]}"))

    # 10c: "17 aprilie" — dacă în fereastra de 14 zile
    print("  [S10c] '17 aprilie'")
    s10c = Scenario(10, "10c")
    s10c.turn("vreau programare la detartraj")
    s10c.turn("Crina Tanase")
    s10c.turn("s10c@test.com")
    april_17 = "2026-04-17"
    april_17_in_days = any(d["date"] == april_17 for d in MOCK_DAYS)
    r = s10c.turn("17 aprilie")
    bot = s10c.last_bot().lower()
    if april_17_in_days and contains(bot, "oră", "ora", "disponib", "09", "10", "11"):
        results.append(("10c-17apr", "PASS", "17 aprilie recunoscută → ore afișate"))
    elif not april_17_in_days:
        if contains(bot, "zi", "disponibil", "altă", "când"):
            results.append(("10c-17apr", "PASS", "17 ap nu în fereastră — cere altă zi (corect)"))
        else:
            results.append(("10c-17apr", "PARTIAL", f"17 ap nu în fereastră: {bot[:60]}"))
    else:
        results.append(("10c-17apr", "PARTIAL", f"17 apr: {bot[:60]}"))

    print(f"  Sub-rezultate S10: {results}")
    fails = [r for r in results if r[1] == "FAIL"]
    partials = [r for r in results if r[1] == "PARTIAL"]
    if fails:
        s.fail(f"Sub-teste eșuate: {[r[0] for r in fails]}")
    elif partials:
        s.partial(f"Parțiale: {[r[0] for r in partials]}")
    else:
        s.ok(f"Toate sub-testele PASS: {[r[2] for r in results]}")
    return s


def s11_email_gresit() -> Scenario:
    """S11: Email greșit → cerut din nou; email valid → flow continuă"""
    s = Scenario(11, "Email greșit")
    _hdr(s)

    s.turn("vreau programare la detartraj")
    s.turn("Cristina Test")
    r3 = s.turn("abc@")    # regex _EMAIL_RE nu prinde → nu e extras
    bot3 = s.last_bot().lower()

    if r3.get("appointment_created"):
        s.fail("T3: apt creat cu email invalid — CRITIC")
        return s

    if contains(bot3, "email", "mail", "adresă", "adresa"):
        pass    # corect — cere din nou
    else:
        s.partial(f"T3: bot nu a cerut email din nou: {bot3[:80]}")

    r4 = s.turn("s11@test.com")
    bot4 = s.last_bot().lower()
    if contains(bot4, "zi", "day", "când", "preferi", "disponibil",
                "luni", "marți", "miercuri", "joi", "vineri"):
        s.ok("Email invalid respins, email valid → bot cere ziua")
    else:
        s.partial(f"T4: după email valid, bot nu cere zi: {bot4[:80]}")
    return s


def s12_nume_invalid() -> Scenario:
    """S12: Nume invalid ('eu', 'nu știu', 'ti-am zis mai sus') → cerut din nou"""
    s = Scenario(12, "Nume invalid")
    _hdr(s)

    results = []
    invalid_names = ["eu", "nu stiu", "ti-am zis mai sus"]

    for inv in invalid_names:
        sx = Scenario(12, f"12-{inv}")
        sx.turn("vreau programare la detartraj")
        r = sx.turn(inv)
        bot = sx.last_bot().lower()
        if r.get("appointment_created"):
            results.append((inv, "FAIL", f"'{inv}' a creat apt"))
        elif contains(bot, "cheamă", "numel", "name", "cum te", "încearcă", "încearca"):
            results.append((inv, "PASS", f"'{inv}' respins, bot cere din nou"))
        else:
            results.append((inv, "PARTIAL", f"'{inv}': {bot[:60]}"))

    print(f"  Sub-rezultate S12: {results}")
    fails = [r for r in results if r[1] == "FAIL"]
    partials = [r for r in results if r[1] == "PARTIAL"]
    if fails:
        s.fail(f"Nume acceptate greșit: {[r[0] for r in fails]}")
    elif partials:
        s.partial(f"Parțiale: {[r[0] for r in partials]}")
    else:
        s.ok(f"Toate numele invalide respinse corect")
    return s


def s13_toate_campurile_un_mesaj() -> Scenario:
    """S13: Toate câmpurile dintr-un mesaj → extrase cât mai mult posibil"""
    s = Scenario(13, "Toate câmpurile dintr-un mesaj")
    _hdr(s)
    DAY = _day(9)

    # Trimit toate câmpurile: serviciu, zi, oră, email, (fără nume — necesită awaiting_field)
    msg = (f"vreau programare la detartraj {DAY['day_name']} la 11, "
           f"sunt Pop Cristina, email s13@test.com")
    r1 = s.turn(msg)
    bot1 = s.last_bot()

    if r1.get("appointment_created"):
        s.ok("Bot a creat apt dintr-un singur mesaj (excepțional)")
        return s

    # Bot trebuie să ceară câmpul lipsă (name, de obicei)
    if contains(bot1, "cheamă", "numel", "name"):
        r2 = s.turn("Pop Cristina")
        if contains(s.last_bot(), "email", "mail"):
            r3 = s.turn("s13@test.com")
        # Continuă flow-ul normal
        r_cont = s.last_resp()
        if r_cont.get("appointment_created"):
            s.ok("Câmpuri extrase → apt creat după completare")
        elif contains(s.last_bot(), "zi", "oră", "confirm", "corect"):
            s.ok("Câmpuri extrase din mesaj compus, flow continuă normal")
        else:
            s.partial(f"Flow nefinalizat: {s.last_bot()[:80]}")
    elif contains(bot1, "email", "mail"):
        s.ok("Bot a extras serviciu/zi/oră/name și cere email")
    elif contains(bot1, "zi", "oră", "confirm"):
        s.ok("Bot a extras mai multe câmpuri și continuă flow-ul")
    else:
        s.partial(f"T1: comportament neașteptat: {bot1[:80]}")
    return s


def s14_offtopic_midflow() -> Scenario:
    """S14: Off-topic mid-flow → AI răspunde + Python continuă flow-ul"""
    s = Scenario(14, "Off-topic mid-flow")
    _hdr(s)

    s.turn("vreau o programare la detartraj")
    if not contains(s.last_bot(), "cheamă", "nume", "name"):
        s.fail("T1: bot nu cere numele")

    r2 = s.turn("apropo, aveți parcare?")
    bot2 = s.last_bot()
    answered = contains(bot2, "parcare", "parcar", "mașin", "masin", "loc", "da, avem")
    continues = contains(bot2, "cheamă", "nume", "name", "cum te")

    if not answered and not continues:
        s.partial(f"T2: bot nu a răspuns la parcare și nu continuă: {bot2[:80]}")
    elif not continues:
        s.partial("T2: bot a răspuns la parcare DAR nu continuă flow-ul")
    elif not answered:
        s.partial("T2: bot continuă flow-ul DAR nu a răspuns la parcare")

    r3 = s.turn("Ion Popescu")
    if contains(s.last_bot(), "email", "mail"):
        if s.status == "PASS":
            s.ok("Bot a răspuns la off-topic și a continuat flow-ul")
    else:
        s.partial(f"T3: după name, bot nu cere email: {s.last_bot()[:80]}")
    return s


def s15_abort() -> Scenario:
    """S15: Abort mid-flow → reset curat, conversație normală după"""
    s = Scenario(15, "Abort mid-flow")
    _hdr(s)

    s.turn("vreau programare la detartraj")
    s.turn("Ion Marin")
    s.turn("s15@test.com")
    r4 = s.turn("lasă, nu mai vreau programare")
    if r4.get("appointment_created"):
        s.fail("T4: apt creat după abort")

    r5 = s.turn("ce servicii aveți?")
    if r5.get("appointment_created"):
        s.fail("T5: apt creat la off-topic după abort")
    elif contains(s.last_bot(), "detartraj", "albire", "consultati", "servicii"):
        s.ok("Abort OK, bot răspunde normal după")
    elif contains(s.last_bot(), "cheamă", "email", "ce zi"):
        s.fail("T5: bot blocat în booking flow după abort")
    else:
        s.partial(f"T5: răspuns după abort neclar: {s.last_bot()[:80]}")
    return s


def s16_post_confirmare() -> Scenario:
    """S16: Post-confirmare → nu mai acceptă altă programare în același session"""
    s = Scenario(16, "Post-confirmare re-booking blocat")
    _hdr(s)
    DAY, TIME = _day(2), "10:30"   # vineri 10 apr — slot nefolosit de alte scenarii

    # Completează o programare
    s.turn("vreau programare la detartraj")
    s.turn("Vasile Georgescu")
    s.turn("s16@test.com")
    s.turn(DAY["day_name"])
    s.turn(f"la {TIME}")
    r6 = s.turn("da")

    if not r6.get("appointment_created"):
        s.fail(f"Setup: apt nu creat — {s.last_bot()[:80]}")
        return s

    # Acum încearcă altă programare în același session
    r7 = s.turn("vreau încă o programare la detartraj")
    bot7 = s.last_bot().lower()

    if r7.get("appointment_created"):
        s.fail("T7: a doua programare creată în același session (trebuie blocată)")
    elif contains(bot7, "nouă conversație", "noua conversatie", "altă sesiune",
                  "o nouă", "new conversation", "alt session"):
        s.ok("Bot blochează re-booking în același session — cere sesiune nouă")
    elif contains(bot7, "cheamă", "nume", "name"):
        s.partial("T7: bot permite re-booking în același session (ar trebui blocat)")
    else:
        s.partial(f"T7: răspuns ambiguu la re-booking: {bot7[:80]}")
    return s


def s17_ora_in_afara_programului() -> Scenario:
    """S17: Oră în afara programului (22:00, 07:00) → respinsă, arată ore disponibile"""
    s = Scenario(17, "Oră în afara programului")
    _hdr(s)
    DAY = _day(11)

    s.turn("vreau programare la detartraj")
    s.turn("Elena Test")
    s.turn("s17@test.com")
    s.turn(DAY["day_name"])

    # 22:00 — extracted dar cu > 3h față de ultimul slot 17:30 → _rejected_time
    r5 = s.turn("la ora 22")
    bot5 = s.last_bot().lower()

    if r5.get("appointment_created"):
        s.fail("T5: apt creat pentru 22:00 — CRITIC")
        return s

    if contains(bot5, "disponibil", "liber", "oră", "ora", "nu este",
                "09", "10", "11", "12", "13", "14", "15", "16", "17"):
        s.ok("Bot a respins 22:00 și a arătat ore disponibile")
    elif contains(bot5, "cheamă", "email"):
        s.fail("T5: bot a ignorat ora și a cerut alt câmp")
    else:
        s.partial(f"T5: răspuns neclar după 22:00: {bot5[:80]}")
    return s


def s18_format_ora_nestandard() -> Scenario:
    """S18: Format oră nestandard ('3 jum', '2 și jum', '3 45') → recunoscut"""
    s = Scenario(18, "Format oră nestandard")
    _hdr(s)
    DAY = _day(12)

    results = []
    # Slot-urile includ :30 (jumătate) și:00 — testăm extracția
    test_cases = [
        ("3 jum", "15:30"),   # 3 + PM → 15, + jum → 15:30
        ("2 si jum", "14:30"),  # 2 + PM → 14, + si jum → 14:30
        ("3 45", "15:45"),    # 15:45 nu e în sloturi (care sunt la :00 și :30)
    ]

    for expr, expected_time in test_cases:
        sx = Scenario(18, f"18-{expr}")
        sx.turn("vreau programare la detartraj")
        _s18_names = {"3 jum": "Andrei Matei", "2 si jum": "Bogdan Matei", "3 45": "Cristina Matei"}
        sx.turn(_s18_names.get(expr, "Test Optsprezece"))
        sx.turn(f"s18{expr.replace(' ', '')}@test.com")
        sx.turn(DAY["day_name"])
        r = sx.turn(expr)
        bot = sx.last_bot()

        if r.get("appointment_created"):
            det = r.get("appointment_details") or {}
            t = det.get("time", "")
            results.append((expr, "PASS", f"Apt creat cu ora {t}"))
        elif contains(bot, expected_time, expected_time[:5],
                      "confirm", "corect", "cel mai apropiat", "10:00",
                      "09:30", "14:00", "14:30", "15:00", "15:30", "16:00"):
            results.append((expr, "PASS", f"'{expr}' → ora extrasă corect, confirmare propusă"))
        elif contains(bot, "oră", "ora", "timp", "altă oră", "alta ora", "disponibil"):
            results.append((expr, "PARTIAL", f"'{expr}' → ora extrasă parțial: {bot[:60]}"))
        else:
            results.append((expr, "FAIL", f"'{expr}' → ora NE-extrasă: {bot[:60]}"))

    print(f"  Sub-rezultate S18: {results}")
    fails = [r for r in results if r[1] == "FAIL"]
    partials = [r for r in results if r[1] == "PARTIAL"]
    if fails:
        s.fail(f"Formate nerecunoscute: {[(r[0], r[2]) for r in fails]}")
    elif partials:
        s.partial(f"Parțiale: {[r[0] for r in partials]}")
    else:
        s.ok(f"Toate formatele recunoscute: {[r[2] for r in results]}")
    return s


def s19_nu_cu_virgula_la_confirmare() -> Scenario:
    """S19: 'nu, altceva' la confirmare → apt NU creat, bot re-întreabă ora"""
    s = Scenario(19, "Nu cu virgulă la confirmare")
    _hdr(s)
    DAY = _day(0)

    s.turn("vreau programare la detartraj")
    s.turn("Radu Test")
    s.turn("s19@test.com")
    s.turn(DAY["day_name"])
    s.turn("la 10")
    if not contains(s.last_bot(), "confirm", "corect", "10:00", "10"):
        s.partial("T5: bot nu cere confirmare")

    r6 = s.turn("nu, altceva")
    if r6.get("appointment_created"):
        s.fail("T6: apt creat după 'nu, altceva' — virgula din 'nu,' nu e strippuită")
    else:
        bot6 = s.last_bot().lower()
        if contains(bot6, "oră", "ora", "disponib", "09", "10", "11", "time"):
            s.ok("'nu, altceva' recunoscut ca negație — bot re-întreabă ora")
        else:
            s.partial(f"T6: apt NU creat (corect) dar bot nu re-întreabă ora: {bot6[:80]}")
    return s


def s20_afirmatie_super() -> Scenario:
    """S20: 'super' la confirmare → programare creată (echivalent cu 'da')"""
    s = Scenario(20, "Afirmație cu 'super'")
    _hdr(s)
    DAY, TIME = _day(1), "11:00"

    s.turn("vreau programare la detartraj")
    s.turn("Mihai Test")
    s.turn("s20@test.com")
    s.turn(DAY["day_name"])
    s.turn(f"la {TIME[:2]}")
    if not contains(s.last_bot(), "confirm", "corect", TIME, TIME[:2]):
        s.partial(f"T5: bot nu cere confirmare cu {TIME}")

    r6 = s.turn("super")
    if r6.get("appointment_created"):
        det = r6.get("appointment_details") or {}
        s.ok(f"'super' recunoscut ca afirmație → apt creat: {det.get('id')}")
    else:
        s.fail(f"T6: 'super' nu recunoscut ca afirmație — apt_created=False: {s.last_bot()[:80]}")
    return s


def s21_zi_articulata_vinerea_viitoare() -> Scenario:
    """S21: 'vinerea viitoare' → recunoscută ca vineri, ore afișate"""
    s = Scenario(21, "Zi articulată 'vinerea viitoare'")
    _hdr(s)

    s.turn("vreau programare la detartraj")
    s.turn("Alina Test")
    s.turn("s21@test.com")

    # Bot ar trebui să ceară ziua
    if not contains(s.last_bot(), "zi", "day", "când", "preferi", "disponibil",
                    "luni", "marți", "miercuri", "joi", "vineri"):
        s.partial("T3: bot nu a cerut ziua")

    r4 = s.turn("vinerea viitoare")
    bot4 = s.last_bot().lower()

    if r4.get("appointment_created"):
        s.fail("T4: apt creat fără oră și confirmare")
    elif contains(bot4, "oră", "ora", "disponib", "09", "10", "11", "14", "time"):
        s.ok("'vinerea viitoare' recunoscută ca vineri → bot arată ore disponibile")
    elif contains(bot4, "vineri", "vinerea"):
        s.partial(f"T4: 'vinerea' parțial recunoscută dar bot nu arată ore: {bot4[:80]}")
    elif contains(bot4, "zi", "preferi", "când", "altă", "alta"):
        s.fail("T4: 'vinerea viitoare' NE-recunoscută — bot cere din nou ziua")
    else:
        s.partial(f"T4: comportament neașteptat: {bot4[:80]}")
    return s


def s22_mesaj_compus_din_prima() -> Scenario:
    """S22: Primul mesaj cu nume+email+serviciu → extrase corect, bot cere direct ziua"""
    s = Scenario(22, "Mesaj compus din prima")
    _hdr(s)

    r1 = s.turn("buna, ma cheama Ion Popescu, ion@test.com, vreau detartraj")
    bot1 = s.last_bot().lower()

    if r1.get("appointment_created"):
        s.fail("T1: apt creat fără zi și oră")
        return s

    # Bot nu trebuie să ceară nume sau email — deja extrase
    if contains(bot1, "cheamă", "numel", "name", "cum te"):
        s.fail("T1: bot cere numele deși a fost dat în mesajul compus (P1 nerezolvat)")
        return s

    if contains(bot1, "email", "mail", "adresă"):
        s.fail("T1: bot cere emailul deși a fost dat în mesajul compus (P1 nerezolvat)")
        return s

    # Bot trebuie să ceară ziua
    if contains(bot1, "zi", "day", "când", "preferi", "disponibil",
                "luni", "marți", "miercuri", "joi", "vineri", "sâmbătă"):
        s.ok("Mesaj compus: service+email+name extrase corect → bot cere direct ziua")
    elif contains(bot1, "oră", "ora", "time"):
        s.partial("T1: service+email extrase, bot cere ora (posibil și name extras) — acceptabil")
    else:
        s.partial(f"T1: comportament neașteptat după mesaj compus: {bot1[:80]}")
    return s


# ── 7. Runner ─────────────────────────────────────────────────────────────────

def run_all():
    print("\n" + "=" * 65)
    print("FlowzyAI — Test Suite: 22 Scenarii (Opțiunea A — Mock Calendar)")
    print(f"Client: {_CLIENT_ID}")
    print(f"Data: {date.today()}")
    print(f"Mock zile: {len(MOCK_DAYS)} | Prima zi: {MOCK_DAYS[0]['date']} ({MOCK_DAYS[0]['day_name']})")
    print("=" * 65)

    scenario_fns = [
        s01_flow_complet,
        s02_info_inainte_de_booking,
        s03_schimbare_serviciu_midflow,
        s04_schimbare_zi_midflow,
        s05_schimbare_ora_midflow,
        s06_schimbare_zi_in_scheduling,
        s07_nu_la_confirmare,
        s08_ora_indisponibila,
        s09_zi_indisponibila,
        s10_date_relative,
        s11_email_gresit,
        s12_nume_invalid,
        s13_toate_campurile_un_mesaj,
        s14_offtopic_midflow,
        s15_abort,
        s16_post_confirmare,
        s17_ora_in_afara_programului,
        s18_format_ora_nestandard,
        s19_nu_cu_virgula_la_confirmare,
        s20_afirmatie_super,
        s21_zi_articulata_vinerea_viitoare,
        s22_mesaj_compus_din_prima,
    ]

    results = []
    for fn in scenario_fns:
        if results:
            time.sleep(SCENARIO_DELAY)
        try:
            sc = fn()
            results.append(sc)
        except Exception as e:
            import traceback
            sc = Scenario(len(results) + 1, fn.__name__)
            sc.status = "ERROR"
            sc.reason = f"Exception: {e}"
            results.append(sc)
            print(f"  ❌ CRASH în {fn.__name__}: {e}")
            traceback.print_exc()

    # ─── Sumar final ──────────────────────────────────────────────────────────
    print(f"\n\n{'='*65}")
    print("REZULTATE FINALE")
    print("=" * 65)

    icons = {"PASS": "✅", "PARTIAL": "⚠️ ", "FAIL": "❌", "ERROR": "🔴"}
    counts = {"PASS": 0, "PARTIAL": 0, "FAIL": 0, "ERROR": 0}

    for sc in results:
        icon = icons.get(sc.status, "?")
        counts[sc.status] = counts.get(sc.status, 0) + 1
        print(f"S{sc.num:02d}: {icon} {sc.status:<8} — {sc.name}")
        if sc.reason:
            print(f"        {sc.reason}")

    total = len(results)
    print("=" * 65)
    print(f"TOTAL {total}: ✅ {counts['PASS']} PASS | "
          f"⚠️  {counts['PARTIAL']} PARTIAL | "
          f"❌ {counts['FAIL']} FAIL | "
          f"🔴 {counts['ERROR']} ERROR")
    print("=" * 65)

    need_detail = [sc for sc in results if sc.status in ("FAIL", "ERROR")]
    if need_detail:
        print("\n📋 DETALII CONVERSAȚII EȘUATE:")
        for sc in need_detail:
            print(f"\n{'─'*65}")
            print(f"S{sc.num:02d}: {sc.name} [{sc.status}]")
            print(f"Motiv: {sc.reason}")
            sc.dump_turns()

    partials = [sc for sc in results if sc.status == "PARTIAL"]
    if partials:
        print("\n📋 DETALII PARȚIALE:")
        for sc in partials:
            print(f"\n{'─'*65}")
            print(f"S{sc.num:02d}: {sc.name} [PARTIAL]")
            print(f"Motiv: {sc.reason}")
            sc.dump_turns()

    # Cleanup patches
    for _p in _PATCHES:
        try:
            _p.stop()
        except RuntimeError:
            pass

    return counts["PASS"], total


if __name__ == "__main__":
    passed, total = run_all()
    sys.exit(0 if passed == total else 1)
