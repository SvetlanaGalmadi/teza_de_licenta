"""Попытки и время теста - логика на сервере (браузерному таймеру верить нельзя).

Данные хранятся в колонке tests.sesiuni (JSONB):
    {"student@mail": [ {"bilet_id": "ticket_2", "inceput": "2026-12-10T10:00:00", "trimis": false}, ... ]}
Каждая запись - одна попытка. Попытку открыли = попытка потрачена (даже если ответ не отправлен).
"""
import random
from datetime import datetime

GRATIE_SECUNDE = 120   # запас на задержки сети и «спящие» вкладки браузера
TIMP_IMPLICIT_MIN = 60


def _limita(timp_limita_min):
    try:
        t = int(timp_limita_min)
    except (TypeError, ValueError):
        t = TIMP_IMPLICIT_MIN
    return (t if t > 0 else TIMP_IMPLICIT_MIN) * 60


def secunde_ramase(incercare, timp_limita_min, acum):
    inceput = datetime.fromisoformat(incercare["inceput"])
    return int(_limita(timp_limita_min) - (acum - inceput).total_seconds())


def porneste(sesiuni, email, bilete, incercari_max, timp_limita_min, acum, alege=random.choice):
    """Студент вводит код теста. Возвращает (статус, попытка):
       'reluat'  - неоконченная попытка ещё идёт: показываем тот же билет и оставшееся время;
       'nou'     - начата новая попытка (sesiuni изменён: сохраните его в базе);
       'epuizat' - попыток больше нет."""
    lista = sesiuni.setdefault(email, [])
    if lista and not lista[-1].get("trimis") and secunde_ramase(lista[-1], timp_limita_min, acum) > 0:
        return "reluat", lista[-1]
    try:
        maxim = max(1, int(incercari_max))
    except (TypeError, ValueError):
        maxim = 1
    if len(lista) >= maxim:
        return "epuizat", None
    bilet = alege(bilete)
    inc = {"bilet_id": bilet["id"], "inceput": acum.isoformat(timespec="seconds"), "trimis": False}
    lista.append(inc)
    return "nou", inc


def valideaza_trimitere(sesiuni, email, timp_limita_min, acum):
    """Проверка при отправке ответов. Возвращает (ok, сообщение, попытка).
    При ok=True попытка помечается отправленной (повторная отправка того же теста невозможна)."""
    lista = sesiuni.get(email) or []
    if not lista or lista[-1].get("trimis"):
        return False, "Nu există o încercare activă pentru acest test (poate a fost deja trimisă). / Нет активной попытки (возможно, тест уже отправлен).", None
    inc = lista[-1]
    if secunde_ramase(inc, timp_limita_min, acum) < -GRATIE_SECUNDE:
        return False, "Timpul alocat testului a expirat, răspunsurile nu au fost acceptate. / Время теста истекло, ответы не приняты.", None
    inc["trimis"] = True
    return True, "", inc
