# 🗂️ FlowzyAI v5.0 - Migrations, Tests & Scripts

Acest folder conține componentele adăugate pentru a face proiectul production-ready pe termen lung.

---

## 📦 Ce Conține

```
flowzy_complete/
├── alembic.ini              # Configurare Alembic
├── pytest.ini               # Configurare pytest
├── requirements.txt         # Dependențe actualizate
├── migrations/              # Database migrations
│   ├── env.py               # Alembic environment
│   ├── script.py.mako       # Template pentru migrații
│   └── versions/            # Fișierele de migrație
│       ├── 001_initial_schema.py
│       └── 002_example.py   # Exemplu (dezactivat)
├── tests/                   # Teste automate
│   ├── conftest.py          # Fixtures și configurare
│   ├── test_api.py          # Teste pentru API endpoints
│   └── test_services.py     # Teste pentru business logic
└── scripts/                 # Scripturi utile
    ├── seed_demo.py         # Creează clienți demo
    ├── backup_db.py         # Backup database
    ├── cleanup_usage.py     # Curăță date vechi
    └── manage_clients.py    # Gestionează clienți
```

---

## 🚀 Cum Să Folosești

### 1️⃣ Instalare Dependențe Noi

```bash
pip install alembic pytest pytest-asyncio httpx --break-system-packages
```

### 2️⃣ Setup Migrații

```bash
# Copiază fișierele în proiectul tău
cp alembic.ini /path/to/flowzy-v5/
cp -r migrations/ /path/to/flowzy-v5/

# Marchează baza de date existentă ca "migrată"
cd /path/to/flowzy-v5
alembic stamp 001_initial
```

### 3️⃣ Rulează Teste

```bash
# Copiază testele
cp pytest.ini /path/to/flowzy-v5/
cp -r tests/ /path/to/flowzy-v5/

# Rulează testele
cd /path/to/flowzy-v5
pytest
```

### 4️⃣ Folosește Scripturile

```bash
# Copiază scripturile
cp -r scripts/ /path/to/flowzy-v5/

# Creează clienți demo
python scripts/seed_demo.py

# Backup database
python scripts/backup_db.py --compress

# Listează clienți
python scripts/manage_clients.py list
```

---

## 📋 Comenzi Utile

### Migrații (Alembic)

```bash
# Creează migrație nouă (după ce modifici modelele)
alembic revision --autogenerate -m "descriere scurtă"

# Aplică toate migrațiile
alembic upgrade head

# Vezi starea curentă
alembic current

# Revert ultima migrație
alembic downgrade -1

# Vezi istoricul
alembic history
```

### Teste (Pytest)

```bash
# Rulează toate testele
pytest

# Rulează cu verbose
pytest -v

# Rulează doar testele API
pytest -m api

# Rulează doar testele unitare
pytest -m unit

# Cu coverage
pytest --cov=app --cov-report=html
```

### Scripturi

```bash
# Seed demo clients
python scripts/seed_demo.py              # Toate
python scripts/seed_demo.py --clean      # Șterge + recreează
python scripts/seed_demo.py --client demo_salon  # Doar unul

# Backup
python scripts/backup_db.py              # Backup simplu
python scripts/backup_db.py --compress   # Comprimat
python scripts/backup_db.py --list       # Listează backup-uri
python scripts/backup_db.py --full-export  # Export JSON complet

# Cleanup
python scripts/cleanup_usage.py          # Curăță date > 90 zile
python scripts/cleanup_usage.py --report # Raport usage
python scripts/cleanup_usage.py --reset-limits  # Reset rate limits

# Client management
python scripts/manage_clients.py list    # Listează clienți
python scripts/manage_clients.py show demo_salon  # Detalii client
python scripts/manage_clients.py upgrade demo_salon professional  # Upgrade
```

---

## ⚠️ Note Importante

### Pentru Migrații
- **NU rula** `alembic upgrade head` pe producție fără backup
- **ÎNTOTDEAUNA** testează migrațiile local înainte
- După prima rulare pe o bază de date existentă, folosește `alembic stamp head`

### Pentru Teste
- Testele folosesc o bază de date separată (`test_flowzy.db`)
- Setează `OPENAI_API_KEY` în environment pentru teste care necesită AI
- Unele teste sunt marcate ca `@pytest.mark.slow` - skip cu `-m "not slow"`

### Pentru Scripturi
- Scripturile rulează din root-ul proiectului
- Verifică `.env` înainte să rulezi pe producție
- Folosește `--dry-run` unde e disponibil pentru a testa

---

## 🔧 Integrare în Proiectul Existent

1. **Copiază fișierele** în directorul principal FlowzyAI v5
2. **Actualizează `requirements.txt`** să includă `alembic`, `pytest`, etc.
3. **Rulează** `alembic stamp 001_initial` pentru a marca baza existentă
4. **Testează** cu `pytest -v`
5. **Gata!** 🎉

---

## 📞 Suport

Dacă ai întrebări sau probleme, contactează-mă sau verifică documentația:
- [Alembic Docs](https://alembic.sqlalchemy.org/)
- [Pytest Docs](https://docs.pytest.org/)
