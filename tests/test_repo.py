"""Слой доступа к данным repo.py на настоящем PostgreSQL: запись и чтение тестов, попыток, ответов.
Запуск: py tests/test_repo.py   (нужен PostgreSQL: docker compose up -d; база edu_platform_test)
"""
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import baza_test  # noqa: E402

from psycopg2.extras import RealDictCursor  # noqa: E402

import db_config  # noqa: E402
import repo  # noqa: E402
from intrebari import normalizeaza_intrebare, publica_bilet  # noqa: E402

ok = 0


def check(c, m):
    global ok
    assert c, "FAIL: " + m
    ok += 1


baza_test.pregateste()
conn = db_config.get_db_connection()
cur = conn.cursor(cursor_factory=RealDictCursor)

# ---------------- пользователи ----------------
pid = repo.creeaza_user(cur, "p@t.ro", "Prof Unu", "hash1", "profesor")
pid2 = repo.creeaza_user(cur, "p2@t.ro", "Prof Doi", "hash2", "profesor")
sid = repo.creeaza_user(cur, "s@t.ro", "Student", "hash3", "student")
conn.commit()
u = repo.user_dupa_email(cur, "p@t.ro")
check(u == {"id": pid, "email": "p@t.ro", "nume": "Prof Unu", "parola": "hash1", "rol": "profesor"}, f"user_dupa_email {u}")
check(repo.user_dupa_email(cur, "nimeni@t.ro") is None, "user inexistent")
repo.schimba_parola(cur, pid, "hash_nou")
check(repo.user_dupa_email(cur, "p@t.ro")["parola"] == "hash_nou", "schimba_parola")

# ---------------- тесты ----------------
Q = [
    {"tip": "unul", "text": "Care este varianta corectă?", "optiuni": ["A1", "B2", "C3", "D4"], "corect": 2, "explicatie": "pentru că"},
    {"tip": "multiplu", "text": "Alege variantele corecte?", "optiuni": ["a", "b", "c", "d", "e"], "corect": [0, 3], "explicatie": ""},
    {"tip": "adevarat_fals", "text": "Afirmația este falsă.", "optiuni": [], "corect": False, "explicatie": "fals"},
    {"tip": "scurt", "text": "Cum se numește dispozitivul?", "optiuni": [], "corect": ["ruter", "router"], "explicatie": ""},
    {"tip": "deschis", "text": "Explică funcționarea?", "optiuni": [], "corect": "Referință pentru răspuns.", "explicatie": ""},
]
VECHE = normalizeaza_intrebare("Ce este un procesor?")
bilete = [
    {"id": "ticket_1", "titlu": "Biletul 1", "intrebari": copy.deepcopy(Q), "cod_acces": "AB12CD", "limbi": ["ro", "ru"]},
    {"id": "ticket_2", "titlu": "Biletul 2", "intrebari": [VECHE], "cod_acces": "EF34GH", "limbi": ["ro", "ru"], "avertisment": "x"},
]
date = {"disciplina": "Rețele", "grupa": "G1", "cod_acces": "TEST01", "data_deschidere": "2020-01-01T10:00",
        "data_inchidere": "2099-01-01T10:00", "timp_limita": 30, "incercari_max": 2, "limbi": ["ro", "ru"],
        "fisier_sursa": "m.txt"}
tid = repo.creeaza_test(cur, pid, date, bilete)
conn.commit()
t = repo.incarca_test(cur, tid)
fara_id = lambda qs: [{k: v for k, v in q.items() if k != "id"} for q in qs]
check(fara_id(t["bilete"][0]["intrebari"]) == Q, f"intrebari canonice identice: {t['bilete'][0]['intrebari']}")
check(fara_id(t["bilete"][1]["intrebari"]) == [VECHE], "intrebare veche (text) = deschis")
check(all(isinstance(q["id"], int) for q in t["bilete"][0]["intrebari"]), "intrebarile au id")
check([b["numar"] for b in t["bilete"]] == [1, 2] and t["bilete"][1]["titlu"] == "Biletul 2", "numar si titlu")
check(t["bilete"][1]["avertisment"] == "x" and "avertisment" not in t["bilete"][0], "avertisment")
check(t["bilete"][0]["limbi"] == ["ro", "ru"] and t["limbi"] == ["ro", "ru"], "limbi")
check(t["bilete"][0]["cod_acces"] == "AB12CD", "cod bilet")
check(t["data_deschidere"] == "2020-01-01T10:00" and t["data_inchidere"] == "2099-01-01T10:00", f"date {t['data_deschidere']}")
from datetime import datetime as _dt  # noqa: E402
_dc = _dt.strptime(t["data_creare"], "%Y-%m-%d %H:%M:%S")
check(abs((_dc - _dt.now()).total_seconds()) < 120, f"data_creare in ora locala a aplicatiei (ca data_trimitere): {t['data_creare']}")
check(t["profesor"] == "p@t.ro" and t["profesor_nume"] == "Prof Unu" and t["profesor_id"] == pid, "profesor")
check((t["disciplina"], t["grupa"], t["cod_acces"], t["timp_limita"], t["incercari_max"], t["fisier_sursa"]) ==
      ("Rețele", "G1", "TEST01", 30, 2, "m.txt"), "campurile testului")
check(t["raspunsuri"] == [], "fara raspunsuri")
check(repo.incarca_test(cur, cod_acces="TEST01")["id"] == tid, "cautare dupa cod")
check(repo.incarca_test(cur, 999999) is None and repo.incarca_test(cur, cod_acces="NUEXISTA") is None, "test inexistent")
check(repo.incarca_test(cur, tid, blocheaza=True)["id"] == tid, "incarca cu blocare")
conn.commit()

pub = publica_bilet(t["bilete"][0])
check(all("corect" not in q and "explicatie" not in q for q in pub["intrebari"]) and "ruter" not in str(pub), "bilet public fara raspunsuri")

# тест без выбора языка
d2 = dict(date, cod_acces="MONO01", limbi=None)
tid2 = repo.creeaza_test(cur, pid, d2, [{"intrebari": copy.deepcopy(Q[:1]), "cod_acces": "X", "limbi": []}])
conn.commit()
t2 = repo.incarca_test(cur, tid2)
check(t2["limbi"] is None and t2["bilete"][0]["limbi"] == [], "limbi NULL -> [] in bilet")

# редактирование вопросов
check(repo.are_incercari(cur, tid) is False, "fara incercari")
noi = copy.deepcopy(t["bilete"])
noi[0]["intrebari"][0]["text"] = "Text modificat de profesor?"
noi[0]["intrebari"].pop(1)
noi[1].pop("avertisment")
repo.inlocuieste_intrebari(cur, tid, noi)
conn.commit()
t = repo.incarca_test(cur, tid)
check(len(t["bilete"][0]["intrebari"]) == 4 and t["bilete"][0]["intrebari"][0]["text"] == "Text modificat de profesor?", "intrebari inlocuite")
check(t["bilete"][0]["intrebari"][1]["tip"] == "adevarat_fals", "ordinea dupa stergere")
check("avertisment" not in t["bilete"][1], "avertisment eliminat")

# списки
check(list(repo.teste_profesor(cur, pid)) == [tid, tid2], "teste_profesor")
check(repo.teste_profesor(cur, pid2) == {}, "alt profesor: niciun test")
toate = repo.toate_testele(cur)
check([x["id"] for x in toate] == [tid, tid2] and toate[0]["profesor_nume"] == "Prof Unu", "toate_testele")

repo.sterge_test(cur, tid2)
conn.commit()
check(repo.incarca_test(cur, tid2) is None, "sterge_test")

print("REPO TESTE OK:", ok, "verificari")

if os.environ.get("REPO_PARTEA") == "1":
    sys.exit(0)

# ======================= попытки и ответы (Task 3) =======================
import incercari as X  # noqa: E402
from datetime import datetime, timedelta  # noqa: E402

acum = datetime(2026, 12, 10, 10, 0, 0)
t = repo.incarca_test(cur, tid)
b0 = t["bilete"][0]
lista = repo.incercari_student(cur, tid, sid)
check(lista == [], "fara incercari la inceput")
sesiuni = {"s@t.ro": lista}
st, inc = X.porneste(sesiuni, "s@t.ro", [b0], t["incercari_max"], t["timp_limita"], acum)
check(st == "nou", "porneste nou")
aid = repo.adauga_incercare(cur, tid, sid, inc)
conn.commit()
check(inc["id"] == aid, "adauga_incercare scrie id")
lista = repo.incercari_student(cur, tid, sid)
check(len(lista) == 1 and lista[0]["bilet_id"] == b0["id"] and lista[0]["trimis"] is False and lista[0]["nr"] == 1
      and lista[0]["inceput"] == "2026-12-10T10:00:00" and lista[0]["id"] == aid, f"incercari_student {lista}")
check(repo.are_incercari(cur, tid) is True, "are_incercari")
st2, inc2 = X.porneste({"s@t.ro": lista}, "s@t.ro", [b0], t["incercari_max"], t["timp_limita"], acum + timedelta(minutes=5))
check(st2 == "reluat" and inc2["id"] == aid, "reluare din baza")
check(repo.teste_student(cur, sid)[0]["status"] == "in progres", "teste_student: in progres")

# ответы: unul верно (индекс 2), adevarat_fals, scurt, deschis
intrebari = b0["intrebari"]   # unul, adevarat_fals, scurt, deschis
brute = ["2", "fals", "Ruterul", "Răspuns deschis al studentului."]
evaluari = [{"nota": 10.0, "feedback": f"fb{i}", "verificare_manuala": i == 3, "raspuns_text": ""} for i in range(4)]
evaluari[3]["nota"] = 7.0
repo.marcheaza_trimisa(cur, aid, acum + timedelta(minutes=20))
repo.salveaza_raspunsuri(cur, aid, intrebari, brute, evaluari, "Rezultat bun.", t["limbi"])
conn.commit()
check(repo.incercari_student(cur, tid, sid)[0]["trimis"] is True, "marcheaza_trimisa")
rs = repo.lista_raspunsuri(cur, tid)
check(len(rs) == 1, "o incercare trimisa")
r = rs[0]
check(r["id"] == aid and r["bilet_id"] == b0["id"] and r["bilet_titlu"] == "Biletul 1", "antet raspuns")
check(r["email_student"] == "s@t.ro" and r["nume_student"] == "Student" and r["trimis"] is True, "student")
check(r["data_trimitere"] == "2026-12-10 10:20:00", f"data_trimitere {r['data_trimitere']}")
check(r["nota"] == 9.25 and r["note_individuale"] == [10.0, 10.0, 10.0, 7.0], f"note {r['nota']} {r['note_individuale']}")
check(r["feedback_individual"] == ["fb0", "fb1", "fb2", "fb3"] and r["feedback_general"] == "Rezultat bun.", "feedback")
check(r["verificare_manuala"] is True and r["corectat_automat"] is True, "verificare manuala")
check(r["raspunsuri"] == {"Întrebarea 1": "C) C3", "Întrebarea 2": "Fals / Неверно", "Întrebarea 3": "Ruterul",
                          "Întrebarea 4": "Răspuns deschis al studentului."}, f"texte {r['raspunsuri']}")
check(repo.incarca_test(cur, tid)["raspunsuri"] == rs, "incarca_test include raspunsurile")
check(repo.lista_raspunsuri(cur, tid, sid) == rs and repo.lista_raspunsuri(cur, tid, pid) == [], "filtru student")
ts = repo.teste_student(cur, sid)
check(len(ts) == 1 and ts[0]["status"] == "completat" and ts[0]["nota"] == 9.25 and ts[0]["disciplina"] == "Rețele"
      and ts[0]["profesor_nume"] == "Prof Unu" and ts[0]["cod_acces"] == "TEST01" and ts[0]["data_trimitere"] == "2026-12-10 10:20:00",
      f"teste_student {ts}")

# multiplu и подделанные значения: вторая попытка на билете с multiplu
t3id = repo.creeaza_test(cur, pid, dict(date, cod_acces="MULT01", limbi=None),
                         [{"intrebari": [copy.deepcopy(Q[1]), copy.deepcopy(Q[0]), copy.deepcopy(Q[0])], "cod_acces": "Y", "limbi": []}])
conn.commit()
t3 = repo.incarca_test(cur, t3id)
_, inc3 = X.porneste({}, "s@t.ro", t3["bilete"], 1, 30, acum)
a3 = repo.adauga_incercare(cur, t3id, sid, inc3)
repo.marcheaza_trimisa(cur, a3, acum + timedelta(minutes=1))
repo.salveaza_raspunsuri(cur, a3, t3["bilete"][0]["intrebari"], [["0", "3", "9", "x"], "9", "<script>"],
                         [{"nota": 10.0, "feedback": "", "verificare_manuala": False}, {"nota": 0.0, "feedback": "", "verificare_manuala": False},
                          {"nota": 0.0, "feedback": "", "verificare_manuala": False}], "", None)
conn.commit()
r3 = repo.lista_raspunsuri(cur, t3id)[0]
check(r3["raspunsuri"] == {"Întrebarea 1": "A) a; D) d", "Întrebarea 2": "(fără răspuns)", "Întrebarea 3": "(fără răspuns)"},
      f"multiplu si valori invalide {r3['raspunsuri']}")
n_opt = baza_test.sql("SELECT count(*) AS n FROM answer_options ao JOIN answers a ON a.id = ao.answer_id WHERE a.attempt_id = %s", (a3,))[0]["n"]
check(n_opt == 2, f"doar variantele valide salvate: {n_opt}")

# исправление преподавателем
check(repo.raspuns_pentru_profesor(cur, aid, pid2) is None, "alt profesor nu vede raspunsul")
tp, rp = repo.raspuns_pentru_profesor(cur, aid, pid)
check(tp["id"] == tid and rp["id"] == aid, "raspuns_pentru_profesor")
repo.salveaza_corectare(cur, aid, [8.0, 8.0, 8.0, 8.0], ["a", "b", "c", "d"], "Corectat.")
conn.commit()
r = repo.lista_raspunsuri(cur, tid)[0]
check(r["nota"] == 8.0 and r["note_individuale"] == [8.0] * 4 and r["feedback_individual"] == ["a", "b", "c", "d"], "corectare salvata")
check(r["verificare_manuala"] is False and r["corectat_automat"] is False and r["feedback_general"] == "Corectat.", "corectare: flaguri")

cur.close()
conn.close()
print("REPO OK:", ok, "verificari")
