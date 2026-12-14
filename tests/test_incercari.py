"""Логика попыток и времени (без Flask и базы данных). Запуск: py tests/test_incercari.py"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # корень проекта
from datetime import datetime, timedelta
import incercari as X

ok = 0
def check(c, m):
    global ok
    assert c, "FAIL: " + m
    ok += 1

T0 = datetime(2026, 12, 10, 10, 0, 0)
bilete = [{"id": "ticket_1"}, {"id": "ticket_2"}]
alege_primul = lambda l: l[0]

s = {}
st, inc = X.porneste(s, "a@t.ro", bilete, 1, 30, T0, alege_primul)
check(st == "nou" and inc["bilet_id"] == "ticket_1" and s["a@t.ro"] == [inc], "prima incercare")
st2, inc2 = X.porneste(s, "a@t.ro", bilete, 1, 30, T0 + timedelta(minutes=10), alege=lambda l: l[1])
check(st2 == "reluat" and inc2 is inc and len(s["a@t.ro"]) == 1, "reintrare = aceeasi incercare")
check(X.secunde_ramase(inc, 30, T0 + timedelta(minutes=10)) == 1200, "timp ramas")
ok_, mesaj, i3 = X.valideaza_trimitere(s, "a@t.ro", 30, T0 + timedelta(minutes=29))
check(ok_ and i3["trimis"] is True, "trimitere in timp")
ok_, mesaj, _ = X.valideaza_trimitere(s, "a@t.ro", 30, T0 + timedelta(minutes=29))
check(not ok_ and "activă" in mesaj, "trimitere dubla respinsa")
check(X.porneste(s, "a@t.ro", bilete, 1, 30, T0 + timedelta(minutes=31))[0] == "epuizat", "1 incercare, epuizata")
check(X.porneste(s, "a@t.ro", bilete, 2, 30, T0 + timedelta(minutes=31), alege_primul)[0] == "nou", "2 incercari: a doua e noua")

# время: в запасе 2 минуты принимается, позже - нет
s = {}
X.porneste(s, "b@t.ro", bilete, 1, 30, T0, alege_primul)
check(X.valideaza_trimitere(s, "b@t.ro", 30, T0 + timedelta(minutes=31, seconds=59))[0], "in gratie (<2 min)")
s = {}
X.porneste(s, "b@t.ro", bilete, 1, 30, T0, alege_primul)
ok_, mesaj, _ = X.valideaza_trimitere(s, "b@t.ro", 30, T0 + timedelta(minutes=32, seconds=1))
check(not ok_ and "expirat" in mesaj and s["b@t.ro"][0]["trimis"] is False, "dupa gratie respins")
# просроченная неотправленная попытка тратит попытку
check(X.porneste(s, "b@t.ro", bilete, 1, 30, T0 + timedelta(hours=1))[0] == "epuizat", "incercarea expirata e consumata")
# нет записи
check(not X.valideaza_trimitere({}, "x@t.ro", 30, T0)[0], "fara incercare")
# значения по умолчанию для старых тестов
s = {}
inc = X.porneste(s, "c@t.ro", bilete, None, None, T0, alege_primul)[1]
check(X.secunde_ramase(inc, None, T0) == 3600 and X.porneste(s, "c@t.ro", bilete, None, None, T0 + timedelta(hours=2))[0] == "epuizat", "implicit: 60 min, 1 incercare")
# разные студенты независимы
s = {}
X.porneste(s, "d@t.ro", bilete, 1, 30, T0, alege_primul)
check(X.porneste(s, "e@t.ro", bilete, 1, 30, T0, alege_primul)[0] == "nou", "studenti independenti")
print(f"OK: {ok} проверок пройдено")
