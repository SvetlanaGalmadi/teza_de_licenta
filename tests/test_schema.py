"""Ограничения целостности нормализованной схемы (CHECK, UNIQUE, внешние ключи, каскады, представление).
Запуск: py tests/test_schema.py   (нужен PostgreSQL: docker compose up -d; используется база edu_platform_test)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import baza_test  # noqa: E402  (ставит DB_NAME=edu_platform_test до подключения)

import psycopg2  # noqa: E402
from psycopg2 import errors  # noqa: E402

import db_config  # noqa: E402

ok = 0


def check(c, m):
    global ok
    assert c, "FAIL: " + m
    ok += 1


baza_test.pregateste()
sql = baza_test.sql


def eroare(query, params, tip):
    """Выполняет запрос и проверяет, что база отклонила его ошибкой нужного типа."""
    conn = db_config.get_db_connection()
    cur = conn.cursor()
    try:
        cur.execute(query, params)
        conn.commit()
    except tip:
        conn.rollback()
        return True
    except psycopg2.Error as e:
        conn.rollback()
        print("  неожиданная ошибка:", type(e).__name__, e)
        return False
    finally:
        cur.close()
        conn.close()
    return False


prof = sql("INSERT INTO users (email, nume, parola, rol) VALUES ('p@t.ro','Prof','h','profesor') RETURNING id")[0]["id"]
stud = sql("INSERT INTO users (email, nume, parola, rol) VALUES ('s@t.ro','Stud','h','student') RETURNING id")[0]["id"]
check(eroare("INSERT INTO users (email, nume, parola, rol) VALUES ('x@t.ro','X','h','admin')", (), errors.CheckViolation), "rol necunoscut respins")
check(eroare("INSERT INTO users (email, nume, parola, rol) VALUES ('p@t.ro','Dublu','h','student')", (), errors.UniqueViolation), "email unic")


def test_nou(cod, **extra):
    v = {"disciplina": "Retele", "grupa": "G1", "cod_acces": cod, "data_deschidere": "2020-01-01 10:00",
         "data_inchidere": "2099-01-01 10:00", "timp_limita": 30, "incercari_max": 1}
    v.update(extra)
    cols = ", ".join(v)
    return sql(f"INSERT INTO tests (profesor_id, {cols}) VALUES (%s, {', '.join(['%s'] * len(v))}) RETURNING id",
               (prof, *v.values()))[0]["id"]


t1 = test_nou("AAA001")
t2 = test_nou("BBB001")
check(eroare("INSERT INTO tests (profesor_id, disciplina, cod_acces, data_deschidere, data_inchidere) "
             "VALUES (%s,'X','AAA001','2020-01-01','2099-01-01')", (prof,), errors.UniqueViolation), "cod_acces unic")
check(eroare("INSERT INTO tests (profesor_id, disciplina, cod_acces, data_deschidere, data_inchidere, incercari_max) "
             "VALUES (%s,'X','CCC001','2020-01-01','2099-01-01', 11)", (prof,), errors.CheckViolation), "incercari_max <= 10")
check(eroare("INSERT INTO tests (profesor_id, disciplina, cod_acces, data_deschidere, data_inchidere) "
             "VALUES (%s,'X','CCC002','2099-01-01','2020-01-01')", (prof,), errors.CheckViolation), "inchidere dupa deschidere")
check(eroare("INSERT INTO tests (profesor_id, disciplina, cod_acces, data_deschidere, data_inchidere, limbi) "
             "VALUES (%s,'X','CCC003','2020-01-01','2099-01-01','en')", (prof,), errors.CheckViolation), "limbi din domeniu")

b1 = sql("INSERT INTO tickets (test_id, numar, cod_acces) VALUES (%s, 1, 'T1') RETURNING id", (t1,))[0]["id"]
b2 = sql("INSERT INTO tickets (test_id, numar, cod_acces) VALUES (%s, 1, 'T2') RETURNING id", (t2,))[0]["id"]
check(eroare("INSERT INTO tickets (test_id, numar, cod_acces) VALUES (%s, 1, 'T3')", (t1,), errors.UniqueViolation), "numar bilet unic in test")

q_unul = sql("INSERT INTO questions (ticket_id, pozitie, tip, text) VALUES (%s, 0, 'unul', 'Intrebare unul?') RETURNING id", (b1,))[0]["id"]
q_af = sql("INSERT INTO questions (ticket_id, pozitie, tip, text, corect_bool) VALUES (%s, 1, 'adevarat_fals', 'Afirmatie.', FALSE) RETURNING id", (b1,))[0]["id"]
q_d = sql("INSERT INTO questions (ticket_id, pozitie, tip, text, corect_text) VALUES (%s, 2, 'deschis', 'Explica?', 'Ref') RETURNING id", (b1,))[0]["id"]
check(eroare("INSERT INTO questions (ticket_id, pozitie, tip, text) VALUES (%s, 3, 'adevarat_fals', 'Fara raspuns.')", (b1,), errors.CheckViolation), "adevarat_fals cere corect_bool")
check(eroare("INSERT INTO questions (ticket_id, pozitie, tip, text) VALUES (%s, 4, 'eseu', 'Tip gresit?')", (b1,), errors.CheckViolation), "tip din domeniu")
check(eroare("INSERT INTO questions (ticket_id, pozitie, tip, text, corect_text) VALUES (%s, 0, 'deschis', 'Dublu?', 'r')", (b1,), errors.UniqueViolation), "pozitie unica in bilet")
o0 = sql("INSERT INTO options (question_id, pozitie, text, este_corecta) VALUES (%s, 0, 'A', TRUE) RETURNING id", (q_unul,))[0]["id"]
sql("INSERT INTO options (question_id, pozitie, text, este_corecta) VALUES (%s, 1, 'B', FALSE)", (q_unul,))

check(eroare("INSERT INTO attempts (test_id, ticket_id, student_id, nr, inceput) VALUES (%s, %s, %s, 1, now())", (t1, b2, stud),
             errors.ForeignKeyViolation), "biletul incercarii apartine testului")
a1 = sql("INSERT INTO attempts (test_id, ticket_id, student_id, nr, inceput, trimis_la) VALUES (%s, %s, %s, 1, now(), now()) RETURNING id",
         (t1, b1, stud))[0]["id"]
check(eroare("INSERT INTO attempts (test_id, ticket_id, student_id, nr, inceput) VALUES (%s, %s, %s, 1, now())", (t1, b1, stud),
             errors.UniqueViolation), "nr incercare unic pentru test+student")

ans = sql("INSERT INTO answers (attempt_id, question_id, nota, feedback, verificare_manuala) VALUES (%s, %s, 10, 'ok', FALSE) RETURNING id", (a1, q_unul))[0]["id"]
sql("INSERT INTO answer_options (answer_id, option_id) VALUES (%s, %s)", (ans, o0))
sql("INSERT INTO answers (attempt_id, question_id, raspuns_bool, nota, feedback, verificare_manuala) VALUES (%s, %s, TRUE, 5, '', FALSE)", (a1, q_af))
sql("INSERT INTO answers (attempt_id, question_id, raspuns_text, nota, feedback, verificare_manuala) VALUES (%s, %s, 'x', 0, '', TRUE)", (a1, q_d))
check(eroare("INSERT INTO answers (attempt_id, question_id, nota) VALUES (%s, %s, 10.5)", (a1, q_unul), errors.CheckViolation), "nota <= 10")
check(eroare("INSERT INTO answers (attempt_id, question_id, nota) VALUES (%s, %s, 3)", (a1, q_unul), errors.UniqueViolation), "un raspuns per intrebare")

r = sql("SELECT * FROM v_rezultate WHERE attempt_id = %s", (a1,))[0]
check(float(r["nota"]) == 5.0, f"v_rezultate: media notelor = 5.00 ({r['nota']})")
check(r["verificare_manuala"] is True and r["email_student"] == "s@t.ro" and r["nume_student"] == "Stud" and r["numar_bilet"] == 1,
      "v_rezultate: verificare manuala, student, bilet")
a2 = sql("INSERT INTO attempts (test_id, ticket_id, student_id, nr, inceput) VALUES (%s, %s, %s, 2, now()) RETURNING id", (t1, b1, stud))[0]["id"]
r2 = sql("SELECT * FROM v_rezultate WHERE attempt_id = %s", (a2,))[0]
check(r2["nota"] is None and r2["verificare_manuala"] is False, "incercare fara raspunsuri: nota NULL")

# каскадное удаление от теста вниз
sql("DELETE FROM tests WHERE id = %s", (t1,))
for tabel in ("tickets", "questions", "options", "attempts", "answers", "answer_options"):
    n = sql(f"SELECT count(*) AS n FROM {tabel}")[0]["n"]
    asteptat = 1 if tabel == "tickets" else 0   # остался билет теста t2
    check(n == asteptat, f"cascada: {tabel} = {n}")
check(eroare("DELETE FROM users WHERE id = %s", (prof,), errors.ForeignKeyViolation), "profesor cu teste nu poate fi sters")

# init_db: повторный запуск безопасен; старая схема останавливает приложение
db_config.init_db()
db_config.init_db()
check(sql("SELECT count(*) AS n FROM tests")[0]["n"] == 1, "init_db nu sterge date")
sql("ALTER TABLE tests ADD COLUMN bilete JSONB")
try:
    db_config.init_db()
    check(False, "init_db trebuia sa refuze schema veche")
except RuntimeError as e:
    check("migreaza.py" in str(e), "init_db: mesaj despre migreaza.py")
sql("ALTER TABLE tests DROP COLUMN bilete")

# защита рабочей базы
vechi = os.environ["DB_NAME"]
os.environ["DB_NAME"] = "edu_platform"
try:
    baza_test.pregateste()
    check(False, "pregateste() trebuia sa refuze baza de lucru")
except RuntimeError:
    check(True, "pregateste() refuza baza fara _test")
finally:
    os.environ["DB_NAME"] = vechi

print("SCHEMA OK:", ok, "verificari")
