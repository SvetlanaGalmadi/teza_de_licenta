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
db_config.py     conexiunea la PostgreSQL și crearea tabelelor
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

## Instalare și pornire
1. `docker compose up -d` — pornește PostgreSQL.
2. `py -m pip install -r requirements.txt`
3. Copiați `.env.example` în `.env` și completați `AI_API_KEY` (cheie Groq: https://console.groq.com/keys).
4. `py db_init.py` — creează tabelele (**șterge datele existente!**). Opțional: `py seed_db.py` — conturi de test.
5. `py app.py` — aplicația pornește la http://127.0.0.1:5000

Setări opționale în `.env`: `AI_BASE_URL`, `AI_MODEL`, `SECRET_KEY`, `FLASK_DEBUG=1` (doar pentru dezvoltare), `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`.
Fără `AI_API_KEY` se folosește serviciul gratuit Pollinations (limitat la o cerere la 45 de secunde).

## Teste
`py tests/run_all.py` rulează toate testele (nu necesită baza de date și nici internet).
Verificarea conexiunii la AI: `py tests/test_ai.py`.

## Securitate
Parolele sunt stocate ca hash; protecție CSRF pe toate formularele; fiecare profesor are acces doar la testele proprii;
textul introdus de utilizatori este escapat în pagini; timpul și încercările sunt verificate pe server;
cheile și parolele nu se păstrează în cod (`.env`, `.secret_key` nu ajung în repository).
