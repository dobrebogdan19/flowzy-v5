# 🔧 GHID PENTRU TINE - SETUP DUPĂ PRIMIRE CREDENȚIALE

După ce clientul ți-a dat credențialele (App Password + OAuth JSON), urmează acești pași:

---

## PASUL 1: Primești de la client

Clientul o să-ți trimită:

```
1. App Password (16 caractere):
   xxxx xxxx xxxx xxxx

2. OAuth JSON file (email-ul cu "credentials")
   client_secret_XXXXX.json
```

---

## PASUL 2: Update config.json

Fișier: `clients/[client_id]/config.json`

Completeaza în secția email:

```json
"email_config": {
    "smtp_host": "smtp.gmail.com",
    "smtp_port": 587,
    "smtp_user": "client-email@gmail.com",      // ← Email clientului
    "smtp_pass": "xxxx xxxx xxxx xxxx",          // ← App Password primit
    "from_email": "noreply@client.ro"
}
```

---

## PASUL 3: Pune OAuth JSON în credentials/

1. Primești fișierul `client_secret_XXXXX.json` de la client
2. Rename-ază la `credentials.json`
3. Pune-l în folder: `credentials/`

```
credentials/
└── credentials.json  ← Pune-l aici
```

---

## PASUL 4: Prima Autorizare (IMPORTANT!)

Când rulezi app-ul prima dată:

```bash
python main.py
```

Google o să-ți deschidă browser cu un link de autorizare.

**Autorizează cu emailul CLIENTULUI** (exact cel care a generat OAuth-ul).

După autorizare, Google va crea:
```
credentials/
├── credentials.json      ← Fișierul original
└── token.pickle          ← Token-ul de acces (creat automat)
```

**GATA!** Calendar-ul e sincronizat.

---

## PASUL 5: Test

```bash
python main.py
# Deschide http://localhost:8000
# În widget chat:
#   "Aș dori o programare luni la 10:00 pentru [serviciu]"
# Bot o să:
#   1. Colecteze datele
#   2. Adauge în Google Calendar
#   3. Trimită email de confirmare
```

---

## 📝 CHECKLIST - DUPĂ PRIMIRE CREDENȚIALE

- [ ] App Password copiat în config.json
- [ ] OAuth JSON descărcat și pus în credentials/
- [ ] Rulat `python main.py` (și autorizat cu email client)
- [ ] token.pickle creat automat în credentials/
- [ ] Testat chatbot-ul și merge programarea
- [ ] Email de confirmare trimis automat
- [ ] Calendar-ul clientului are programarea

---

## 🚨 PROBLEME COMUNE

### Email nu se trimite
**Cauze:**
1. App Password greșit în config.json
2. SMTP user nu e complet ("email@gmail.com", nu "email")
3. Parola are spații în plus (copiere greșită)

**Fix:**
```json
"smtp_user": "contact@clinic.ro",  // ← EXACT cum a pus clientul
"smtp_pass": "xxxx xxxx xxxx xxxx"  // ← EXACT 16 caractere cu spații
```

### Calendar nu se sincronizează
**Cauze:**
1. OAuth JSON nu e pus în credentials/
2. Autorizarea nu s-a făcut (nu s-a deschis browser)
3. Calendar ID greșit

**Fix:**
1. Verifică dacă `credentials/credentials.json` e acolo
2. Șterge `credentials/token.pickle` și rulează din nou `python main.py`
3. Autorizează quando ti se deschide browserul

### "Invalid API key" error
→ OAuth nu e gata. Rulează `python main.py` și autorizează.

---

## 🔄 FLUXUL COMPLET

```
1. Demo call cu client
2. Client completează TEMPLATE_CLIENT_NOU.md
3. Tu adaugi clientul cu info (eu fac config+knowledge)
4. Tu trimiteți ghid EMAIL_CALENDAR către client
5. Client generează App Password + OAuth JSON
6. Tu primești credențialele
7. Tu update-ezi config.json cu App Password
8. Tu pui OAuth JSON în credentials/
9. Tu rulezi python main.py și autorizezi
10. TEST și GATA! ✅
```

---

## 💡 TIPS

- **Testează înainte de a livra:** Fă o programare în chat, verifi că email merge și calendar se actualizează
- **Backup credentials:** Ține o copie a OAuth JSON în caz de ceva
- **Revocă dacă ceva se-ntâmplă:** Client poate revoca din Google Account → Security dacă e problemi
- **Fiecare client = fișier diferit:** Dacă ai 5 clienți, ai 5 folders diferiți cu config-uri diferite
