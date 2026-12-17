"""Перенос данных из старой схемы (users + tests с JSONB-колонками bilete, raspunsuri, sesiuni)
в нормализованную схему (schema.sql).

Запуск: py migreaza.py
Всё выполняется в одной транзакции: при ошибке база остаётся как была.
Старые таблицы сохраняются как users_vechi и tests_vechi (резервная копия; удалить вручную, когда не нужны).
Тест, который нельзя перенести (например, испорченная дата), пропускается и попадает в отчёт.
"""
import json
import re
import sys
from datetime import datetime

from psycopg2.extras import RealDictCursor

import repo
from db_config import executa_schema, get_db_connection, schema_veche
from intrebari import normalizeaza_intrebare, normalizeaza_limbi, MESAJE


def _data(text):
    """'2026-12-10T10:00', '2026-12-10 10:00:00' -> datetime; ValueError, если это не дата."""
    if not text:
        raise ValueError("data lipsă")
    return datetime.fromisoformat(str(text).strip().replace(" ", "T"))


def _json(valoare, implicit):
    if valoare is None:
        return implicit
    if isinstance(valoare, str):
        valoare = json.loads(valoare)
    return valoare


def _redenumeste_vechi(cur):
    """users -> users_vechi, tests -> tests_vechi; их ограничения тоже переименовываются,
    иначе имена (users_pkey, tests_cod_acces_key...) заняты для новых таблиц."""
    for tabel in ("users", "tests"):
        cur.execute("""SELECT conname FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid
                       WHERE t.relname = %s AND t.relnamespace = current_schema()::regnamespace""", (tabel,))
        for nume in [r["conname"] for r in cur.fetchall()]:
            cur.execute(f'ALTER TABLE {tabel} RENAME CONSTRAINT "{nume}" TO "{nume}_vechi"')
        cur.execute(f"ALTER TABLE {tabel} RENAME TO {tabel}_vechi")


_FARA_RASPUNS = {MESAJE["fara_raspuns"]["ro"], MESAJE["fara_raspuns"]["ru"],
                 f'{MESAJE["fara_raspuns"]["ro"]} / {MESAJE["fara_raspuns"]["ru"]}'}


def _brut_din_text(q, text):
    """Сырое значение ответа из читаемого текста (для старых записей без raspunsuri_brute)."""
    text = str(text or "").strip()
    if not text or text in _FARA_RASPUNS:
        return [] if q["tip"] == "multiplu" else ""
    if q["tip"] in ("unul", "multiplu"):
        litere = re.findall(r"(?:^|; )([A-F])\) ", text)
        return litere if q["tip"] == "multiplu" else (litere[0] if litere else "")
    if q["tip"] == "adevarat_fals":
        prima = text.split(" / ")[0].strip()
        if prima in (MESAJE["adevarat"]["ro"], MESAJE["adevarat"]["ru"]):
            return "adevarat"
        if prima in (MESAJE["fals"]["ro"], MESAJE["fals"]["ru"]):
            return "fals"
        return ""
    return text


def _nota(lista, i):
    try:
        n = float(lista[i])
    except (IndexError, TypeError, ValueError):
        return None
    return min(max(n, 0.0), 10.0)


def _transfera_test(cur, t, id_user):
    """Переносит один старый тест со всеми попытками и ответами. ValueError - тест пропускается."""
    if t["profesor"] not in id_user:
        raise ValueError(f"profesorul {t['profesor']} nu există în users")
    try:
        deschidere, inchidere = _data(t["data_deschidere"]), _data(t["data_inchidere"])
    except ValueError:
        raise ValueError(f"date invalide ({t['data_deschidere']!r}, {t['data_inchidere']!r})")
    try:
        creare = _data(t["data_creare"])
    except ValueError:
        creare = None
    bilete_vechi = _json(t["bilete"], [])
    if not bilete_vechi:
        raise ValueError("testul nu are bilete")
    bilete = [{**b, "intrebari": [normalizeaza_intrebare(q) for q in b.get("intrebari") or []]} for b in bilete_vechi]
    try:
        timp = int(t["timp_limita"]) if t["timp_limita"] and int(t["timp_limita"]) > 0 else 60
    except (TypeError, ValueError):
        timp = 60
    incercari_max = min(max(int(t["incercari_max"] or 1), 1), 10)

    test_id = repo.creeaza_test(cur, id_user[t["profesor"]], {
        "disciplina": t["disciplina"], "grupa": t["grupa"], "cod_acces": t["cod_acces"],
        "data_deschidere": deschidere, "data_inchidere": inchidere, "timp_limita": timp,
        "incercari_max": incercari_max, "limbi": normalizeaza_limbi(bilete_vechi[0].get("limbi")),
        "fisier_sursa": t["fisier_sursa"], "data_creare": creare,
    }, bilete)
    nou = repo.incarca_test(cur, test_id)
    bilet_nou = {b_vechi.get("id"): b_nou for b_vechi, b_nou in zip(bilete_vechi, nou["bilete"])}

    # Попытки: k-я отправленная сессия студента соответствует k-й записи raspunsuri этого студента
    sesiuni = _json(t["sesiuni"], {}) or {}
    raspunsuri = _json(t["raspunsuri"], []) or []
    emailuri = list(dict.fromkeys(list(sesiuni) + [r.get("email_student") for r in raspunsuri]))
    n_incercari = n_raspunsuri = 0
    for email in emailuri:
        if email not in id_user:
            raise ValueError(f"studentul {email} nu există în users")
        ale_lui = [r for r in raspunsuri if r.get("email_student") == email]
        incercari = []
        for s in sesiuni.get(email) or []:
            r = ale_lui.pop(0) if s.get("trimis") and ale_lui else None
            incercari.append((_data(s["inceput"]), s.get("bilet_id"), bool(s.get("trimis")), r))
        for r in ale_lui:   # отправки до появления sesiuni
            incercari.append((_data(r["data_trimitere"]), r.get("bilet_id"), True, r))
        incercari.sort(key=lambda x: x[0])

        for inceput, bilet_vechi_id, trimis, r in incercari:
            bilet = bilet_nou.get(bilet_vechi_id)
            if bilet is None:
                raise ValueError(f"biletul {bilet_vechi_id} al studentului {email} nu există")
            inc = {"bilet_id": bilet["id"], "inceput": inceput.isoformat(timespec="seconds")}
            attempt_id = repo.adauga_incercare(cur, test_id, id_user[email], inc)
            n_incercari += 1
            if not trimis:
                continue
            trimis_la = max(_data(r["data_trimitere"]), inceput) if r else inceput
            repo.marcheaza_trimisa(cur, attempt_id, trimis_la)
            if not r:
                continue
            brute_vechi = r.get("raspunsuri_brute")
            texte = r.get("raspunsuri") or {}
            brute, evaluari = [], []
            for i, q in enumerate(bilet["intrebari"]):
                cheie = f"Întrebarea {i + 1}"
                brute.append(brute_vechi.get(cheie, "") if brute_vechi else _brut_din_text(q, texte.get(cheie)))
                feedback = r.get("feedback_individual") or []
                evaluari.append({"nota": _nota(r.get("note_individuale") or [], i),
                                 "feedback": feedback[i] if i < len(feedback) else "",
                                 "verificare_manuala": bool(r.get("verificare_manuala")) and q["tip"] == "deschis"})
            repo.salveaza_raspunsuri(cur, attempt_id, bilet["intrebari"], brute, evaluari,
                                     r.get("feedback_general") or "", nou["limbi"])
            cur.execute("UPDATE attempts SET corectat_automat = %s WHERE id = %s",
                        (r.get("corectat_automat", True) is not False, attempt_id))
            n_raspunsuri += len(bilet["intrebari"])
    return n_incercari, n_raspunsuri


def migreaza(conn):
    """Переносит данные; возвращает отчёт. Если старой схемы нет - {'deja': True} и ничего не меняет."""
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        if not schema_veche(cur):
            return {"deja": True}
        _redenumeste_vechi(cur)
        executa_schema(cur)

        raport = {"users": 0, "tests": 0, "attempts": 0, "answers": 0, "sarite": []}
        id_user = {}
        cur.execute("SELECT * FROM users_vechi ORDER BY email")
        for u in cur.fetchall():
            if u["rol"] not in ("profesor", "student"):
                raport["sarite"].append(f"utilizatorul {u['email']}: rol necunoscut {u['rol']!r}")
                continue
            id_user[u["email"]] = repo.creeaza_user(cur, u["email"], u["nume"], u["parola"], u["rol"])
            raport["users"] += 1

        cur.execute("SELECT * FROM tests_vechi ORDER BY data_creare NULLS FIRST, id")
        for t in cur.fetchall():
            cur.execute("SAVEPOINT test_vechi")
            try:
                n_inc, n_rasp = _transfera_test(cur, t, id_user)
            except Exception as e:   # один испорченный тест не должен останавливать перенос остальных
                cur.execute("ROLLBACK TO SAVEPOINT test_vechi")
                raport["sarite"].append(f"testul {t['id']} ({t['disciplina']}): {e}")
                continue
            cur.execute("RELEASE SAVEPOINT test_vechi")
            raport["tests"] += 1
            raport["attempts"] += n_inc
            raport["answers"] += n_rasp
        conn.commit()
        return raport
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()


if __name__ == "__main__":
    conn = get_db_connection()
    try:
        raport = migreaza(conn)
    finally:
        conn.close()
    if raport.get("deja"):
        print("Baza folosește deja schema nouă: nimic de transferat. / База уже в новой схеме: переносить нечего.")
        sys.exit(0)
    print(f"Transferat / перенесено: utilizatori {raport['users']}, teste {raport['tests']}, "
          f"încercări {raport['attempts']}, răspunsuri {raport['answers']}.")
    for s in raport["sarite"]:
        print("  SĂRIT / ПРОПУЩЕНО:", s)
    print("Tabelele vechi au rămas ca users_vechi și tests_vechi. / Старые таблицы сохранены как users_vechi и tests_vechi.")
