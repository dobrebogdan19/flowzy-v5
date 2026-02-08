# 🔐 GHID - CONFIGURARE EMAIL & CALENDAR (PENTRU CLIENȚI)

Trimite acest ghid clientului după ce i-ai luat informațiile. Ei vor face setup-ul fără să-ți dea parole.

---

## 📧 PART 1: EMAIL (GMAIL APP PASSWORD)

### De ce asta?
- Clinica trimite emailuri automate de confirmare
- Fără a risca parola principală de Gmail
- Se poate revoca oricând

### Pas cu pas (clientul face asta):

#### PASUL 1: Intră pe Google Account
1. Mergi pe https://myaccount.google.com/
2. Login cu emailul tău (cel care trebuie sa trimit emailurile)
3. Stânga sus → caută **Security** (Securitate)

#### PASUL 2: Activează 2-Factor Authentication
1. Din meniu → **2-Step Verification** (Verificare în 2 pași)
2. Click **Get started**
3. Confirmă telefon
4. De acum e activat ✅

*(Dacă e deja activat, mergi direct la PASUL 3)*

#### PASUL 3: Generează App Password
1. Mergi din nou pe https://myaccount.google.com/
2. **Security** → scroll jos
3. Caută **App passwords** (Parole aplicații)
   - ⚠️ Dacă nu o vezi: 2FA nu e bine activat
4. Selectează:
   - App: **Mail**
   - Device: **Windows** (sau ce folosiți)
5. Click **Create**
6. Google o să-ți dea o **parolă de 16 caractere**

#### PASUL 4: Copiază parola
```
xxxx xxxx xxxx xxxx
```

**IMPORTANT:** Aceasta e parola pentru app, NU pentru Gmail-ul tău principal!

#### PASUL 5: Trimite-mi parolele
Trimite-mi pe Slack/email:
```
smtp_user: your-email@gmail.com
smtp_pass: xxxx xxxx xxxx xxxx
```

---

## 📅 PART 2: GOOGLE CALENDAR (OAUTH - FĂRĂ PAROLE)

### De ce asta?
- Calendar-ul tău se sincronizează automat cu bot
- Programările se adaugă instant
- Nu dați niciunei parole

### Pas cu pas (clientul face asta):

#### PASUL 1: Creează Google Cloud Project
1. Mergi pe https://console.cloud.google.com/
2. Login cu **ACELAȘI email ca Gmail-ul**
3. Top-sus, lângă logo → **Selectează proiect** → **New Project**
4. Numele: `FlowzyAI` (sau orice)
5. Click **Create**
6. Asteaptă 30 sec sa se creeze

#### PASUL 2: Activează Google Calendar API
1. **APIs & Services** (din meniu stânga)
2. **Library** (librărie)
3. Search bar → `Google Calendar API`
4. Click pe rezultat
5. Blue button → **Enable**
6. Asteaptă să se incarcă

#### PASUL 3: Creează OAuth 2.0 Credentials
1. **APIs & Services** → **Credentials** (din stânga)
2. Blue button → **Create Credentials** → **OAuth 2.0 Client ID**
3. Selectează: **Desktop application**
4. Click **Create**
5. Download JSON (small button right side)

#### PASUL 4: Trimite-mi fișierul
Mi-ai descărcat un fișier `client_secret_XXXXX.json`

**Trimite-mi acel fișier** pe Slack/email și voi pune-l în sistemul tău.

---

## ✅ CHECKLIST PENTRU CLIENT

- [ ] Gmail 2-Factor Verification activat
- [ ] App Password generat și copiat
- [ ] Google Cloud Project creat
- [ ] Google Calendar API enabled
- [ ] OAuth Credentials descărcat
- [ ] Mi-ai trimis credențialele

---

## 🔒 SECURITATE - CE NU TREBUIE SĂ FACĂ

❌ **NU dați:**
- Parola principală de Gmail
- Parola de Google Account
- Backup codes

✅ **Doar dați:**
- App Password (special pentru email)
- OAuth credentials JSON (doar pentru calendar)

Ambele se pot revoca oricând din Google Account → Security.

---

## 📝 EMAIL TEMPLATE PENTRU CLIENT

Puteți copia și trimite asta clientului:

---

### 📧 Mesaj pentru client:

*Salut [Nume Client],*

*Pentru a finaliza setup-ul chatbot-ului, trebuiesc:*

**1. App Password Gmail (pentru emailuri automate)**
- Mergi pe https://myaccount.google.com/
- Security → 2-Step Verification (dacă nu e activat)
- Security → App passwords
- Selectează Mail & Windows
- Copiază parola de 16 caractere și trimite-mi

**2. Google Calendar OAuth (pentru sincronizare programări)**
- Mergi pe https://console.cloud.google.com/
- New Project → Creezi proiect
- APIs & Services → Library → Google Calendar API → Enable
- Credentials → Create OAuth 2.0 Client ID (Desktop)
- Download JSON → Trimite-mi fișierul

**Nu dați niciodată parola principală!** Doar aceste 2 lucruri de mai sus.

Orice problemă → mă suni pe [telefon tău]

---

## 🛠️ CE FAC EU DUPĂ CE PRIMESC CREDENȚIALELE

1. ✔️ Pun App Password în config.json (emailuri automate)
2. ✔️ Pun OAuth JSON în credentials/ (calendar sincronizare)
3. ✔️ Testez că merge emailurile și calendar-ul
4. ✔️ Ți dau status și link la chatbot tău

---

## ⚠️ TROUBLESHOOTING

### "Nu văd App passwords"
→ 2-Step Verification nu e activat. Mergi inapoi la PASUL 2 din Part 1.

### "Google Cloud console e prea complicat"
→ Normal, e puțin, dar e necesar o singură dată.

### "Nu vreau să activez 2FA"
→ Trebuie obligatoriu pentru App passwords. E pentru securitate.

### "Pot să-ți dau parola de Gmail"
→ NU! Nu o ia. Doar App Password și OAuth JSON.

---

## 📞 CONTACT PENTRU AJUTOR

Dacă clientul are probleme cu aceste pași, el poate să vă sune pe voi, și voi mă sunați pe mine. Nu dați Google credentials direct clienților! 🔒
