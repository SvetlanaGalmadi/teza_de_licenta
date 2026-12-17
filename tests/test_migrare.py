"""Перенос данных из старой схемы (JSONB в tests) в нормализованную: migreaza.py.
Запуск: py tests/test_migrare.py   (нужен PostgreSQL: docker compose up -d; база edu_platform_test)
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import baza_test  # noqa: E402
from baza_test import sql  # noqa: E402

from werkzeug.security import generate_password_hash  # noqa: E402

import db_config  # noqa: E402

ok = 0


def check(c, m):
    global ok
    assert c, "FAIL: " + m
    ok += 1


# ---------------- старая схема (как в прежнем db_init.py) ----------------
baza_test.pregateste(schema=False)
sql("""
CREATE TABLE users (email VARCHAR(120) PRIMARY KEY, nume VARCHAR(100) NOT NULL, parola VARCHAR(255) NOT NULL, rol VARCHAR(20) NOT NULL);
CREATE TABLE tests (
    id VARCHAR(50) PRIMARY KEY, disciplina VARCHAR(100) NOT NULL, data_deschidere VARCHAR(50), data_inchidere VARCHAR(50),
    grupa VARCHAR(50), cod_acces VARCHAR(20) UNIQUE NOT NULL, timp_limita INTEGER, profesor VARCHAR(120),
    profesor_nume VARCHAR(100), bilete JSONB NOT NULL, fisier_sursa VARCHAR(255), data_creare VARCHAR(50),
    raspunsuri JSONB DEFAULT '[]'::jsonb, incercari_max INTEGER DEFAULT 1, sesiuni JSONB DEFAULT '{}'::jsonb);
""")
sql("INSERT INTO users VALUES ('p@t.ro','Prof Vechi',%s,'profesor'), ('s@t.ro','Stud Vechi',%s,'student'), ('s2@t.ro','Stud Doi','parola2','student')",
    (generate_password_hash("parola1"), generate_password_hash("parola1")))

UNUL = {"tip": "unul", "text": "Care este varianta corectă?", "optiuni": ["Alfa", "Varianta", "Gamma"], "corect": 1, "explicatie": "ex"}
MULTI = {"tip": "multiplu", "text": "Alege variantele corecte?", "optiuni": ["a", "b", "c", "d"], "corect": [0, 2], "explicatie": ""}
AF = {"tip": "adevarat_fals", "text": "Afirmația este falsă.", "optiuni": [], "corect": False, "explicatie": ""}
SCURT = {"tip": "scurt", "text": "Cum se numește dispozitivul?", "optiuni": [], "corect": ["ruter", "router"], "explicatie": ""}
DESCHIS = {"tip": "deschis", "text": "Explică funcționarea?", "optiuni": [], "corect": "Referință.", "explicatie": ""}

bilete_a = [
    {"id": "ticket_1", "titlu": "Biletul 1", "cod_acces": "AB12CD", "limbi": ["ro", "ru"], "intrebari": [UNUL, MULTI, AF, SCURT, DESCHIS]},
    {"id": "ticket_2", "titlu": "Biletul 2", "cod_acces": "EF34GH", "limbi": ["ro", "ru"], "intrebari": [DESCHIS], "avertisment": "verificati"},
]
sesiuni_a = {"s@t.ro": [{"bilet_id": "ticket_1", "inceput": "2026-12-10T10:00:00", "trimis": True},
                        {"bilet_id": "ticket_2", "inceput": "2026-12-11T10:00:00", "trimis": False}]}
raspuns_a = {
    "id": "raspuns_abc", "test_id": "test_a", "bilet_id": "ticket_1", "bilet_titlu": "Biletul 1",
    "email_student": "s@t.ro", "nume_student": "Stud Vechi",
    "raspunsuri": {"Întrebarea 1": "B) Varianta", "Întrebarea 2": "A) a; C) c", "Întrebarea 3": "Fals / Неверно",
                   "Întrebarea 4": "Ruterul", "Întrebarea 5": "Un răspuns."},
    "raspunsuri_brute": {"Întrebarea 1": "1", "Întrebarea 2": ["0", "2"], "Întrebarea 3": "fals",
                         "Întrebarea 4": "Ruterul", "Întrebarea 5": "Un răspuns."},
    "data_trimitere": "2026-12-10 10:20:00", "trimis": True, "nota": 9.0,
    "note_individuale": [10.0, 10.0, 10.0, 10.0, 5.0], "feedback_individual": ["f1", "f2", "f3", "f4", "f5"],
    "feedback_general": "Bun.", "verificare_manuala": True, "corectat_automat": True,
}
sql("""INSERT INTO tests (id, disciplina, data_deschidere, data_inchidere, grupa, cod_acces, timp_limita, profesor, profesor_nume,
                          bilete, fisier_sursa, data_creare, raspunsuri, incercari_max, sesiuni)
       VALUES ('test_a','Rețele','2020-01-01T10:00','2099-01-01T10:00','G1','AAA001',30,'p@t.ro','Prof Vechi',%s,'f.txt',
               '2026-12-01 09:00:00',%s,2,%s)""", (json.dumps(bilete_a), json.dumps([raspuns_a]), json.dumps(sesiuni_a)))

# очень старый тест: вопросы-строки, нет sesiuni и incercari_max, ответ без raspunsuri_brute
bilete_b = [{"id": "ticket_1", "titlu": "Biletul 1", "cod_acces": "X", "intrebari": ["Ce este un procesor?", UNUL]}]
raspuns_b = {"id": "raspuns_old", "bilet_id": "ticket_1", "email_student": "s2@t.ro", "nume_student": "Stud Doi",
             "raspunsuri": {"Întrebarea 1": "Unitatea centrală", "Întrebarea 2": "B) Varianta"},
             "data_trimitere": "2025-05-05 12:00:00", "trimis": True, "nota": 7.5, "note_individuale": [5, 10],
             "feedback_individual": ["", ""], "feedback_general": "", "verificare_manuala": True}
sql("""INSERT INTO tests (id, disciplina, data_deschidere, data_inchidere, grupa, cod_acces, timp_limita, profesor, profesor_nume,
                          bilete, data_creare, raspunsuri, incercari_max, sesiuni)
       VALUES ('test_20250101_100000','Vechi','2025-01-01 10:00','2025-12-31 10:00','G2','OLD001',NULL,'p@t.ro','Prof Vechi',%s,
               '2025-01-01 09:00:00',%s,NULL,NULL)""", (json.dumps(bilete_b), json.dumps([raspuns_b])))

# тест с испорченной датой - пропускается с объяснением
sql("""INSERT INTO tests (id, disciplina, data_deschidere, data_inchidere, cod_acces, profesor, bilete)
       VALUES ('test_c','Rau','не дата','2099-01-01T10:00','CCC001','p@t.ro',%s)""", (json.dumps(bilete_b),))

# ---------------- перенос ----------------
import migreaza  # noqa: E402

conn = db_config.get_db_connection()
raport = migreaza.migreaza(conn)
conn.close()
print("raport:", raport)
check(raport["users"] == 3 and raport["tests"] == 2, f"numar transferat {raport}")
check(any("test_c" in s for s in raport["sarite"]), "test cu data gresita sarit, cu motiv")
check(raport["attempts"] == 3 and raport["answers"] == 7, f"incercari si raspunsuri {raport}")

import repo  # noqa: E402
from psycopg2.extras import RealDictCursor  # noqa: E402

conn = db_config.get_db_connection()
cur = conn.cursor(cursor_factory=RealDictCursor)
ta = repo.incarca_test(cur, cod_acces="AAA001")
fara_id = lambda qs: [{k: v for k, v in q.items() if k != "id"} for q in qs]
check(fara_id(ta["bilete"][0]["intrebari"]) == [UNUL, MULTI, AF, SCURT, DESCHIS], "intrebarile testului A identice")
check(ta["bilete"][1]["avertisment"] == "verificati" and ta["limbi"] == ["ro", "ru"] and ta["bilete"][1]["cod_acces"] == "EF34GH", "bilete A")
check((ta["incercari_max"], ta["timp_limita"], ta["fisier_sursa"], ta["data_creare"], ta["profesor_nume"]) ==
      (2, 30, "f.txt", "2026-12-01 09:00:00", "Prof Vechi"), "campurile testului A")
ra = ta["raspunsuri"]
check(len(ra) == 1 and ra[0]["nota"] == 9.0 and ra[0]["note_individuale"] == [10.0, 10.0, 10.0, 10.0, 5.0], f"nota A {ra}")
check(ra[0]["raspunsuri"] == raspuns_a["raspunsuri"], f"textele raspunsurilor A {ra[0]['raspunsuri']}")
check(ra[0]["feedback_individual"] == ["f1", "f2", "f3", "f4", "f5"] and ra[0]["feedback_general"] == "Bun.", "feedback A")
check(ra[0]["data_trimitere"] == "2026-12-10 10:20:00" and ra[0]["verificare_manuala"] is True, "data si verificare A")
sid = repo.user_dupa_email(cur, "s@t.ro")["id"]
inc = repo.incercari_student(cur, ta["id"], sid)
check([(i["nr"], i["trimis"], i["bilet_id"]) for i in inc] == [(1, True, ta["bilete"][0]["id"]), (2, False, ta["bilete"][1]["id"])],
      f"incercari A {inc}")
check(inc[1]["inceput"] == "2026-12-11T10:00:00", "inceput pastrat")

tb = repo.incarca_test(cur, cod_acces="OLD001")
check(tb["bilete"][0]["intrebari"][0]["tip"] == "deschis" and tb["bilete"][0]["intrebari"][0]["text"] == "Ce este un procesor?", "intrebare text -> deschis")
check(tb["incercari_max"] == 1 and tb["timp_limita"] == 60 and tb["data_deschidere"] == "2025-01-01T10:00", "valori implicite B")
rb = tb["raspunsuri"][0]
check(rb["raspunsuri"] == {"Întrebarea 1": "Unitatea centrală", "Întrebarea 2": "B) Varianta"} and rb["nota"] == 7.5, f"raspuns B {rb}")
n = sql("""SELECT count(*) AS n FROM answer_options ao JOIN answers a ON a.id = ao.answer_id
           JOIN attempts t ON t.id = a.attempt_id WHERE t.test_id = %s""", (tb["id"],))[0]["n"]
check(n == 1, "varianta aleasa restabilita din text")
check(repo.incarca_test(cur, cod_acces="CCC001") is None, "testul C nu a fost transferat")
cur.close()
conn.close()

# старые таблицы сохранены; повторный запуск ничего не меняет
check(sql("SELECT count(*) AS n FROM tests_vechi")[0]["n"] == 3 and sql("SELECT count(*) AS n FROM users_vechi")[0]["n"] == 3, "copii de rezerva *_vechi")
conn = db_config.get_db_connection()
r2 = migreaza.migreaza(conn)
conn.close()
check(r2.get("deja") is True and sql("SELECT count(*) AS n FROM tests")[0]["n"] == 2, f"a doua rulare: nimic {r2}")

# вход со старым паролем через приложение
import app as A  # noqa: E402
A.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
cl = A.app.test_client()
check(cl.post("/login", data=dict(email="p@t.ro", parola="parola1", rol="profesor")).status_code == 302, "login cu parola veche")
check(cl.get(f"/detalii-test/{tb['id']}").status_code == 200, "pagina testului transferat")
s2 = A.app.test_client()
check(s2.post("/login", data=dict(email="s2@t.ro", parola="parola2", rol="student")).status_code == 302, "parola text simplu -> login")
check(s2.get(f"/detalii-test-student/{tb['id']}").status_code == 200, "studentul vede rezultatul vechi")

print("MIGRARE OK:", ok, "verificari")
