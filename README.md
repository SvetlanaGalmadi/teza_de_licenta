# AcademIQ — platformă de testare cu generare de întrebări prin AI

Aplicație web (Flask + PostgreSQL) pentru profesori și studenți: profesorul încarcă un material (`.txt`, `.pdf`, `.docx`),
AI-ul generează bilete cu întrebări de mai multe tipuri, studenții susțin testul pe baza unui cod de acces, iar răspunsurile
sunt verificate automat. Testele pot fi în română, rusă sau bilingve (RO / RU).

## Tipuri de întrebări
| Tip | Verificare |
|---|---|
| Un singur răspuns corect | automat (cod) |
| Mai multe răspunsuri corecte | automat, cu punctaj parțial |
| Adevărat / Fals | automat (cod) |
| Răspuns scurt | automat (ignoră majuscule, diacritice, forme articulate) |
| Răspuns deschis | AI, după răspunsul de referință; profesorul poate corecta nota |

## Structura proiectului
```
app.py           pornirea aplicației (configurare, CSRF, conectarea modulelor)
config.py        setări (dosarul uploads, extensii permise, cheia secretă)
db_config.py     conexiunea la PostgreSQL și crearea tabelelor din schema.sql
schema.sql       schema bazei de date în forma normală 3 (8 tabele + vederea v_rezultate)
repo.py          tot codul SQL al aplicației (acces la date)
migreaza.py      transferul datelor din schema veche (JSONB) în schema nouă
docs/            diagrama ER (er-diagrama.md / .png / .svg)
auth.py          autentificare, înregistrare, ieșire
profesor.py      panoul profesorului: creare, editare, ștergere teste, corectare, statistici
student.py       panoul studentului: acces la test, trimiterea și vizualizarea răspunsurilor
exporturi.py     exportul biletelor și al răspunsurilor (templates/export/)
fisiere.py       extragerea textului din fișierele încărcate
intrebari.py     generarea întrebărilor cu AI, validarea lor, verificarea răspunsurilor
incercari.py     timpul și numărul de încercări (controlate pe server)
templates/       paginile HTML (Jinja)       static/   CSS și imagini
tests/           testele automate
```

## Pornire rapidă cu Docker (recomandat pe alt calculator)
Este nevoie doar de [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Python nu trebuie instalat).
1. Copiați `.env.example` în `.env` și completați `AI_API_KEY` (opțional, dar fără cheie generarea întrebărilor este lentă).
   Tot acolo se pot schimba `TZ` (fusul orar, implicit `Europe/Chisinau`), `APP_PORT` (implicit 5000) și `DB_PORT_HOST` (implicit 5432).
2. În dosarul proiectului: `docker compose up -d --build`
3. Deschideți http://localhost:5000 — tabelele se creează automat la prima pornire.

Oprire: `docker compose down` (datele rămân). Ștergerea tuturor datelor: `docker compose down -v`.
Conturi de test: `docker compose exec app python seed_db.py` (profesor@test.ro / elev@test.ro, parola test1234).
Transferul unei baze vechi: `docker compose exec app python migreaza.py`.

## Instalare și pornire (fără Docker pentru aplicație)
1. `docker compose up -d db` — pornește doar PostgreSQL.
2. `py -m pip install -r requirements.txt`
3. Copiați `.env.example` în `.env` și completați `AI_API_KEY` (cheie Groq: https://console.groq.com/keys).
4. Tabelele se creează automat la prima pornire (`schema.sql`). Opțional: `py seed_db.py` — conturi de test.
   `py db_init.py --da` recreează schema de la zero (**șterge toate datele!**).
5. `py app.py` — aplicația pornește la http://127.0.0.1:5000

Setări opționale în `.env`: `AI_BASE_URL`, `AI_MODEL`, `SECRET_KEY`, `FLASK_DEBUG=1` (doar pentru dezvoltare), `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`.
Fără `AI_API_KEY` se folosește serviciul gratuit Pollinations (limitat la o cerere la 45 de secunde).

## Baza de date
Schema este în forma normală 3: `users`, `tests`, `tickets`, `questions`, `options`, `attempts`, `answers`,
`answer_options` și vederea `v_rezultate` (nota finală se calculează, nu se stochează). Diagrama ER și justificarea
normalizării: [docs/er-diagrama.md](docs/er-diagrama.md).

**Transferul unei baze vechi** (testele salvate înainte, în coloanele JSONB): opriți aplicația și rulați `py migreaza.py`.
Totul se execută într-o singură tranzacție; tabelele vechi rămân ca `users_vechi` și `tests_vechi` (copie de rezervă),
iar testele care nu pot fi transferate sunt afișate în raport. Până la transfer aplicația refuză să pornească pe schema veche.

## Teste
`py tests/run_all.py` rulează toate testele. Testele marcate „БД" lucrează cu o bază separată `edu_platform_test`
în PostgreSQL (`docker compose up -d db`; baza se creează automat, baza de lucru `edu_platform` nu este atinsă).
Fără PostgreSQL aceste teste sunt marcate ca omise. Internetul nu este necesar.
Verificarea conexiunii la AI: `py tests/test_ai.py`.

## Securitate
Parolele sunt stocate ca hash; protecție CSRF pe toate formularele; fiecare profesor are acces doar la testele proprii;
textul introdus de utilizatori este escapat în pagini; timpul și încercările sunt verificate pe server;
cheile și parolele nu se păstrează în cod (`.env`, `.secret_key` nu ajung în repository).
