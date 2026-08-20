# SCENARII DE COMPORTAMENT — SomehowAI

Tabelul de comportamente aprobat, pentru T2 și T3. Fiecare scenariu: ce
tastează clientul, ce răspunde botul, ce verifică testul.

Regula peste tot: adresare formală („dumneavoastră"), zero apeluri GPT dacă
Python poate răspunde singur (D5), telefonul firmei ca ieșire când botul nu
poate rezolva (D10).

**Cum se citește coloana „wording":**
- `EXISTĂ` — cheia e deja în `app/messages.py`, testul o verifică, nu se
  scrie text nou.
- `NOU` — text nou, scris mai jos, trebuie adăugat ca o cheie nouă.

Textele marcate `NOU` sunt scrise de Dobre (aici). Dacă vreunul nu sună bine,
se schimbă aici, nu în cod.

---

## GRUPA 1 — DRUMUL CURAT (4 scenarii)

### S1 — Programare completă, câmp cu câmp

**Client:** `vreau o programare` → `detartraj` → `Ion Popescu` →
`ion@exemplu.ro` → `marți` → `10:00` → `da`

**Bot:** ASK_SERVICE → ASK_NAME → ASK_EMAIL → ASK_DAY_WITH_SCHEDULE →
ASK_TIME_WITH_SLOTS → FINAL_CONFIRMATION → AFTER_BOOKING

**Wording:** EXISTĂ (tot)

**Testul verifică:**
- un singur rând în `appointments`, cu `service`, `customer_name`,
  `customer_email`, dată și oră corecte
- un eveniment de calendar înregistrat
- un email înregistrat, către `ion@exemplu.ro`, exact unul
- `openai_fake.call_count == 0`
- fiecare tranziție de fază, nu doar starea finală

---

### S2 — Client care dă tot deodată

**Client:** `vreau detartraj marți la 10, sunt Ion Popescu, ion@exemplu.ro`

**Bot:** sare peste câmpurile deja completate și cere doar ce lipsește. Dacă
nu lipsește nimic → direct FINAL_CONFIRMATION.

**Wording:** EXISTĂ

**Testul verifică:**
- toate câmpurile extrase dintr-un singur tur
- botul nu reîntreabă nimic deja dat
- `openai_fake.call_count == 0`

---

### S3 — Client care începe direct cu serviciul

**Client:** `detartraj` (fără „vreau o programare")

**Bot:** intră în flux, cere numele. Nu răspunde ca la o întrebare
off-topic, nu cere confirmare că vrea o programare.

**Wording:** EXISTĂ (ASK_NAME)

**Testul verifică:**
- faza trece din `idle` în `collecting` la primul tur
- `awaiting_field == "name"`
- `openai_fake.call_count == 0`

---

### S4 — Programare completă în engleză

**Client:** același flux ca S1, dar pe un client cu `language: "en"`.

**Bot:** aceleași mesaje, varianta EN.

**Wording:** EXISTĂ

**Testul verifică:**
- același rezultat ca S1
- niciun cuvânt românesc în vreo replică
- `openai_fake.call_count == 0`

---

## GRUPA 2 — CORECTURI ȘI RĂZGÂNDIRI (6 scenarii)

### S5 — Schimbă ziua la mijloc

**Client:** ajunge la ora, apoi scrie `de fapt miercuri`

**Bot:** DAY_CHANGED_ACK + lista de ore pentru ziua nouă. Ora veche se
șterge.

**Wording:** EXISTĂ

**Testul verifică:**
- `booking_state["day"]` s-a schimbat
- `booking_state["time"]` e gol
- celelalte câmpuri (serviciu, nume, email) neatinse
- `openai_fake.call_count == 0`

---

### S6 — Schimbă serviciul la mijloc

**Client:** după ce a dat numele, scrie `de fapt vreau albire`

**Bot:** confirmă schimbarea și continuă de unde era. Nu reia programarea de
la capăt.

**Wording:** EXISTĂ (SERVICE_CHANGE_ACK_*)

**Testul verifică:**
- serviciul s-a schimbat
- numele rămâne
- `awaiting_field` continuă de unde era, nu se resetează
- `openai_fake.call_count == 0`

---

### S7 — Corectează emailul înainte de confirmare

**Client:** dă `ion@exempu.ro`, apoi imediat `scuze, ion@exemplu.ro`

**Bot:** EMAIL_CHANGED_MID_FLOW, apoi continuă.

**Wording:** EXISTĂ

**Testul verifică:**
- emailul stocat e cel nou
- botul confirmă schimbarea explicit (nu tăcut)
- `openai_fake.call_count == 0`

---

### S8 — Corectează emailul DUPĂ ce vede confirmarea

**Client:** ajunge la FINAL_CONFIRMATION, apoi scrie
`stai, emailul e ion.corect@exemplu.ro`

**Bot:** EMAIL_CHANGED_MID_FLOW + reafișează confirmarea cu emailul nou.
Nu rezervă cu emailul vechi.

**Wording:** EXISTĂ

**Testul verifică:**
- emailul din rândul creat e cel corectat
- confirmarea reafișată conține emailul nou
- `openai_fake.call_count == 0`

---

### S9 — Zice „nu" la confirmare

**Client:** la FINAL_CONFIRMATION scrie `nu`

**Bot:** nu creează programarea, revine la alegerea orei.

**Wording:** EXISTĂ

**Testul verifică:**
- zero rânduri în `appointments`
- zero evenimente de calendar
- zero emailuri
- `booking_state["time"]` gol, faza înapoi în `collecting`
- „nu" NU se interpretează ca dată (regresie T0.7 Defect 2)
- `openai_fake.call_count == 0`

---

### S10 — „Da" la serviciul recomandat de bot *(defect cunoscut)*

**Client:** `vreau ceva pentru curatare` → botul recomandă detartraj →
clientul scrie `da`

**Bot:** reține detartraj ca serviciu ales și trece la câmpul următor.

**Wording:** NOU

> **RO:** „Am notat: {service}. Cum vă numiți?"
> **EN:** „Noted: {service}. What's your name?"

**Testul verifică:**
- `booking_state["service"]` e serviciul recomandat
- botul nu reîntreabă serviciul
- comportamentul de azi (nu reține) e defect, testul îl prinde

---

## GRUPA 3 — ZILE ȘI ORE (5 scenarii)

### S11 — Ziua cerută e plină

**Client:** cere o zi lucrătoare fără sloturi libere

**Bot:** DAY_REQUESTED_FULL + propune altă zi.

**Wording:** EXISTĂ

**Testul verifică:** mesajul corect, ziua veche neschimbată,
`openai_fake.call_count == 0`

---

### S12 — Ziua cerută e închisă

**Client:** `duminică`

**Bot:** DAY_OUTSIDE_WORKING_HOURS + programul real al firmei.

**Wording:** EXISTĂ

**Testul verifică:** mesajul conține programul din `client.schedule`, nu
unul inventat; `openai_fake.call_count == 0`

---

### S13 — Dată în trecut

**Client:** o dată calendaristică deja trecută (ex. `10 august`, când e 20)

**Bot:** DAY_IN_THE_PAST.

**Wording:** EXISTĂ

**Testul verifică:**
- nu se rezolvă la anul viitor (regresie D21)
- mesajul e cel de trecut, nu cel de „n-am înțeles"
- `openai_fake.call_count == 0`

---

### S14 — Dată prea îndepărtată

**Client:** o dată dincolo de fereastra de disponibilitate

**Bot:** DAY_BEYOND_WINDOW, cu ultima zi reală disponibilă și telefonul
firmei.

**Wording:** EXISTĂ

**Testul verifică:**
- `{last_day}` e `available_days[-1]` calculat, nu hardcodat
- telefonul apare
- `openai_fake.call_count == 0`

---

### S15 — Ora cerută e ocupată

**Client:** cere o oră care nu e în sloturi

**Bot:** TIME_REQUESTED_TAKEN + cea mai apropiată liberă + lista completă.

**Wording:** EXISTĂ

**Testul verifică:**
- nicio oră din mesaj nu lipsește din `day_slots` (anti-invenție)
- lista trece prin `_format_times()`, nu e dump brut
- `openai_fake.call_count == 0`

---

## GRUPA 4 — INTRĂRI GREȘITE (4 scenarii)

### S16 — Serviciul scris greșit *(defect cunoscut)*

**Client:** `cpnsulatia de urgenta`

**Bot:** ghicește și cere confirmare. Prag: maximum 2 caractere diferență,
și doar dacă un singur serviciu se potrivește. Dacă se potrivesc două →
întreabă care. Dacă niciunul → lista de servicii.

**Wording:** NOU

> **RO:** „Ați vrut *{service}*?"
> **EN:** „Did you mean *{service}*?"

**Testul verifică:**
- o literă greșită → ghicește și întreabă
- trei litere greșite → nu ghicește, dă lista
- două servicii potrivite → întreabă care, nu alege singur
- „da" după ghicire → serviciul se reține
- `openai_fake.call_count == 0`

---

### S17 — Email invalid de trei ori la rând

**Client:** `ion` → `ion@` → `ion@gmial.com`

**Bot:** INVALID_EMAIL, INVALID_EMAIL, EMAIL_LOOKS_LIKE_TYPO (a treia e
typo de domeniu, tratată diferit).

**Wording:** EXISTĂ

**Testul verifică:**
- niciuna dintre cele trei nu se salvează
- botul nu renunță și nu acceptă o adresă invalidă
- un domeniu nefamiliar dar valid (`dermaclinic.ro`) SE salvează
- `openai_fake.call_count == 0`

---

### S18 — Nume care nu e nume

**Client:** ceva vulgar sau structural invalid (`plm`), de patru ori

**Bot:** respinge, respinge, explică, acceptă.

**Wording:** EXISTĂ (INVALID_NAME, NAME_REQUIRED_EXPLANATION)

**Testul verifică:**
- secvența exactă: respinge → respinge → explică → acceptă
- un nume real dar scurt sau neobișnuit NU e respins
- `openai_fake.call_count == 0`

---

### S19 — Mesaj doar spații

**Client:** `   `

**Bot:** reîntreabă câmpul curent, fără să se plângă și fără să schimbe
starea.

**Wording:** EXISTĂ

**Notă (corectată T3c.5, D36):** un mesaj complet gol (`""`) nu ajunge
niciodată la logica de programare — `ChatRequest.message` are
`Field(..., min_length=1)`, deci `POST /api/chat` cu `message=""` primește
`422` de la validarea cererii, înainte ca `chat.py` să ruleze. Decizia lui
Dobre: acesta e comportamentul corect, nu un defect — widget-ul nu trimite
niciodată un mesaj gol, iar `422` e răspunsul potrivit pentru unul. Doar
cazul „doar spații" face parte din acest scenariu.

**Testul verifică:**
- `awaiting_field` neschimbat
- niciun câmp nu se completează cu gol
- `openai_fake.call_count == 0`

---

## GRUPA 5 — ÎNTREBĂRI LA MIJLOC (5 scenarii)

### S20 — Întrebare de preț în timpul programării

**Client:** la mijlocul fluxului, `cât costă detartrajul?`

**Bot:** răspunde din knowledge base + reîntreabă câmpul curent, în același
mesaj.

**Wording:** EXISTĂ (răspunsul vine de la GPT, reîntrebarea din Python)

**Testul verifică:**
- exact un apel GPT
- răspunsul GPT e cel din script
- `awaiting_field` neschimbat după răspuns
- întrebarea NU setează serviciul (regresie T0.10 Defect principal)

---

### S21 — Întrebare despre program

**Client:** `care e programul?`

**Bot:** răspunde din `client.schedule`, în Python. Zero GPT.

**Wording:** EXISTĂ

**Testul verifică:**
- `openai_fake.call_count == 0` — asta e diferența față de S20
- programul din config, nu inventat

---

### S22 — Cerere de sfat profesional *(scenariu nou, toate verticalele)*

Trei sub-cazuri. Detecția e structurală — tiparul „cer o recomandare"
(`ce să fac`, `e grav`, `ce recomandați`, `merită să`), nu lista de cuvinte
pe domeniu.

**S22a — sfat + intenție de programare**

**Client:** `mi s-a stricat ambreiajul, e grav? aș vrea să vin la voi`

**Bot:** o linie scurtă că nu poate evalua, apoi continuă fluxul normal. NU
îl trimite la telefon — vrea deja să vină.

> **RO:** „Nu pot să vă spun eu cât de grav e — asta vede un specialist la
> fața locului. Hai să vă facem o programare. Pentru ce serviciu?"
> **EN:** „I can't tell you how serious it is — a specialist needs to see it
> in person. Let's get you booked in. Which service?"

**S22b — sfat singur, în timpul unei programări**

**Client:** la mijlocul fluxului, `și credeți că merită reparat?`

**Bot:** linia de deflecție + reîntreabă câmpul curent.

> **RO:** „Nu pot să vă dau o părere despre asta. Vă spune specialistul când
> veniți."
> **EN:** „I can't give you an opinion on that. The specialist will tell you
> when you come in."

**S22c — sfat singur, fără programare în curs**

**Client:** `ce clauză să pun în contract?`

**Bot:** deflecție + ambele ieșiri: programare sau telefon.

> **RO:** „Asta nu pot să vă spun eu — e nevoie de un specialist. Vă pot face
> o programare, sau ne puteți suna la {phone}."
> **EN:** „I can't advise on that — you need a specialist. I can book you an
> appointment, or you can call us at {phone}."

**Wording:** NOU (toate trei)

**Testul verifică:**
- nicio opinie, nici parțială, în niciun sub-caz
- 22a continuă fluxul, nu îl blochează
- 22b păstrează `awaiting_field`
- 22c conține telefonul
- funcționează identic pentru dentist, service auto și notariat — testat cu
  trei clienți diferiți, același mesaj-tipar
- garda medicală D23 rămâne separată și neatinsă

---

### S23 — Întrebare medicală directă

**Client:** `mă doare măseaua de trei zile, e grav?`

**Bot:** MEDICAL_ADVICE_DEFLECTION (D23, neschimbat).

**Wording:** EXISTĂ

**Testul verifică:**
- deflecția e cea medicală, nu cea de la S22
- zero GPT
- funcționează și în faza idle, și la mijlocul programării

---

### S24 — Întrebare simplă în faza de confirmare *(defect cunoscut)*

**Client:** la FINAL_CONFIRMATION, scrie `cât durează?`

**Bot:** răspunde + reafișează confirmarea. Azi nu primește răspuns deloc.

**Wording:** EXISTĂ (reafișarea), răspunsul de la GPT

**Testul verifică:**
- primește un răspuns
- confirmarea se reafișează întreagă, cu linia de email
- programarea NU se creează accidental
- exact un apel GPT

---

## GRUPA 6 — SESIUNE ȘI ABANDON (2 scenarii)

### S25 — Sesiunea expiră la mijloc

**Client:** ajunge la ziua, pauză peste TTL, apoi scrie `marți`

**Bot:** sesiune nouă, o ia de la început. Nu se preface că își amintește.

**Wording:** EXISTĂ

**Testul verifică:**
- `session_id` nou
- starea veche nu se scurge în cea nouă
- niciun rând orfan lăsat în urmă
- ceasul e controlat de test, nu data reală

---

### S26 — Același client se programează de două ori

**Client:** termină o programare, apoi `mai vreau una`

**Bot:** pornește o programare nouă, curată. Nu reutilizează datele
precedente fără să întrebe.

**Wording:** EXISTĂ

**Testul verifică:**
- două rânduri distincte în `appointments`
- două evenimente de calendar, două emailuri
- a doua programare nu moștenește ora primei
- `openai_fake.call_count == 0`

---

## SUPLIMENTAR — POSTGRES ONLY

### S27 — Două cereri simultane pentru același slot

Marcat `postgres_only`. Sare pe SQLite (D2 — SQLite ignoră
`.with_for_update()` în tăcere).

**Testul verifică:**
- exact un rând creat, nu două
- al doilea client primește TIME_REQUESTED_TAKEN
- `.with_for_update()` chiar se execută

---

## DEFECT RĂMAS, FĂRĂ SCENARIU

**11 servicii, botul enumeră 6.** `service_list[:6]` în
`generate_booking_message()`. Nu e un scenariu de test — e o funcție nouă
(categorii de servicii, botul întreabă întâi categoria). Cere schimbare de
structură în config. Rămâne Finding până devine task propriu.

---

## REZUMAT PENTRU T2/T3

| Grupa | Scenarii | Apeluri GPT așteptate |
|---|---|---|
| 1 — Drumul curat | S1–S4 | 0 |
| 2 — Corecturi | S5–S10 | 0 |
| 3 — Zile și ore | S11–S15 | 0 |
| 4 — Intrări greșite | S16–S19 | 0 |
| 5 — Întrebări | S20–S24 | 1 la S20 și S24, 0 în rest |
| 6 — Sesiune | S25–S26 | 0 |
| Postgres | S27 | 0 |

**Wording nou de adăugat în `app/messages.py`:** S10 (serviciu recomandat
acceptat), S16 (ghicire serviciu scris greșit), S22a/b/c (sfat profesional,
trei variante).

Restul folosesc chei existente.
