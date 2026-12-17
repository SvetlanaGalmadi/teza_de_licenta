"""Слой доступа к данным: весь SQL приложения собран здесь.

Функции принимают курсор (RealDictCursor) первым аргументом; фиксирует транзакцию (commit) вызывающий код.
Наружу тест отдаётся словарём того же вида, что раньше хранился в JSONB:
    test["bilete"][i]["intrebari"] - вопросы в «каноническом формате» intrebari.py (+ ключ "id"),
    test["raspunsuri"]             - отправленные попытки (см. lista_raspunsuri).
Так модули intrebari.py, incercari.py и шаблоны работают без изменений.
"""
from datetime import datetime

FORMAT_DATA_FORMULAR = "%Y-%m-%dT%H:%M"     # как в <input type="datetime-local">
FORMAT_DATA_TEXT = "%Y-%m-%d %H:%M:%S"


def _data(valoare):
    """Строка из формы ('2026-12-10T10:00' или с пробелом) или datetime -> datetime."""
    if isinstance(valoare, datetime):
        return valoare
    return datetime.fromisoformat(str(valoare).strip().replace(" ", "T"))


def _limbi_text(limbi):
    l = [x for x in ("ro", "ru") if x in (limbi or [])]
    return ",".join(l) or None


def _limbi_lista(text):
    return text.split(",") if text else None


# ======================================================================
# Пользователи
# ======================================================================
def user_dupa_email(cur, email):
    cur.execute("SELECT id, email, nume, parola, rol FROM users WHERE email = %s", (email,))
    r = cur.fetchone()
    return dict(r) if r else None


def creeaza_user(cur, email, nume, parola_hash, rol):
    cur.execute("INSERT INTO users (email, nume, parola, rol) VALUES (%s, %s, %s, %s) RETURNING id",
                (email, nume, parola_hash, rol))
    return cur.fetchone()["id"]


def schimba_parola(cur, user_id, parola_hash):
    cur.execute("UPDATE users SET parola = %s WHERE id = %s", (parola_hash, user_id))


# ======================================================================
# Тесты, билеты, вопросы
# ======================================================================
def _insereaza_intrebari(cur, ticket_id, intrebari):
    """Записывает вопросы билета (канонический формат) в questions и options."""
    for poz, q in enumerate(intrebari):
        tip, corect = q["tip"], q.get("corect")
        cur.execute(
            """INSERT INTO questions (ticket_id, pozitie, tip, text, explicatie, corect_text, corect_bool)
               VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (ticket_id, poz, tip, q["text"], q.get("explicatie") or "",
             (corect or "") if tip == "deschis" else None,
             bool(corect) if tip == "adevarat_fals" else None))
        qid = cur.fetchone()["id"]
        if tip in ("unul", "multiplu"):
            corecte = {corect} if tip == "unul" else set(corect or [])
            variante = [(i, text, i in corecte) for i, text in enumerate(q.get("optiuni") or [])]
        elif tip == "scurt":
            variante = [(i, text, True) for i, text in enumerate(corect or [])]
        else:
            variante = []
        for poz_o, text, este in variante:
            cur.execute("INSERT INTO options (question_id, pozitie, text, este_corecta) VALUES (%s, %s, %s, %s)",
                        (qid, poz_o, text, este))


def creeaza_test(cur, profesor_id, date, bilete):
    """Создаёт тест с билетами и вопросами. Возвращает id теста."""
    cur.execute(
        """INSERT INTO tests (profesor_id, disciplina, grupa, cod_acces, data_deschidere, data_inchidere,
                              timp_limita, incercari_max, limbi, fisier_sursa, data_creare)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
        (profesor_id, date["disciplina"], date.get("grupa"), date["cod_acces"],
         _data(date["data_deschidere"]), _data(date["data_inchidere"]),
         date.get("timp_limita") or 60, date.get("incercari_max") or 1,
         _limbi_text(date.get("limbi")), date.get("fisier_sursa"),
         # время приложения (как у попыток), а не часы сервера БД: в Docker это UTC
         _data(date["data_creare"]) if date.get("data_creare") else datetime.now().replace(microsecond=0)))
    test_id = cur.fetchone()["id"]
    for numar, bilet in enumerate(bilete, start=1):
        cur.execute("INSERT INTO tickets (test_id, numar, cod_acces, avertisment) VALUES (%s, %s, %s, %s) RETURNING id",
                    (test_id, numar, bilet.get("cod_acces") or "", bilet.get("avertisment")))
        _insereaza_intrebari(cur, cur.fetchone()["id"], bilet["intrebari"])
    return test_id


def _intrebare_canonica(q, variante):
    """Строка questions + её варианты -> вопрос в каноническом формате intrebari.py."""
    tip = q["tip"]
    out = {"tip": tip, "text": q["text"], "optiuni": [], "corect": None, "explicatie": q["explicatie"], "id": q["id"]}
    if tip in ("unul", "multiplu"):
        out["optiuni"] = [v["text"] for v in variante]
        corecte = [v["pozitie"] for v in variante if v["este_corecta"]]
        out["corect"] = (corecte[0] if corecte else None) if tip == "unul" else corecte
    elif tip == "scurt":
        out["corect"] = [v["text"] for v in variante]
    elif tip == "adevarat_fals":
        out["corect"] = q["corect_bool"]
    else:
        out["corect"] = q["corect_text"] or ""
    return out


def _bilete(cur, test_id, limbi):
    cur.execute("SELECT id, numar, cod_acces, avertisment FROM tickets WHERE test_id = %s ORDER BY numar", (test_id,))
    bilete = []
    for t in cur.fetchall():
        b = {"id": t["id"], "numar": t["numar"], "titlu": f"Biletul {t['numar']}", "cod_acces": t["cod_acces"],
             "limbi": limbi or [], "intrebari": []}
        if t["avertisment"] is not None:
            b["avertisment"] = t["avertisment"]
        bilete.append(b)
    cur.execute("""SELECT q.* FROM questions q JOIN tickets t ON t.id = q.ticket_id
                   WHERE t.test_id = %s ORDER BY q.ticket_id, q.pozitie""", (test_id,))
    intrebari = cur.fetchall()
    cur.execute("""SELECT o.* FROM options o JOIN questions q ON q.id = o.question_id JOIN tickets t ON t.id = q.ticket_id
                   WHERE t.test_id = %s ORDER BY o.question_id, o.pozitie""", (test_id,))
    variante = {}
    for o in cur.fetchall():
        variante.setdefault(o["question_id"], []).append(o)
    dupa_id = {b["id"]: b for b in bilete}
    for q in intrebari:
        dupa_id[q["ticket_id"]]["intrebari"].append(_intrebare_canonica(q, variante.get(q["id"], [])))
    return bilete


def _test_din_rand(cur, r):
    test = {
        "id": r["id"], "profesor_id": r["profesor_id"], "profesor": r["profesor"], "profesor_nume": r["profesor_nume"],
        "disciplina": r["disciplina"], "grupa": r["grupa"], "cod_acces": r["cod_acces"],
        "data_deschidere": r["data_deschidere"].strftime(FORMAT_DATA_FORMULAR),
        "data_inchidere": r["data_inchidere"].strftime(FORMAT_DATA_FORMULAR),
        "data_creare": r["data_creare"].strftime(FORMAT_DATA_TEXT),
        "timp_limita": r["timp_limita"], "incercari_max": r["incercari_max"],
        "limbi": _limbi_lista(r["limbi"]), "fisier_sursa": r["fisier_sursa"],
    }
    test["bilete"] = _bilete(cur, r["id"], test["limbi"])
    test["raspunsuri"] = lista_raspunsuri(cur, r["id"])
    return test


_SELECT_TEST = """SELECT t.*, u.email AS profesor, u.nume AS profesor_nume
                  FROM tests t JOIN users u ON u.id = t.profesor_id"""


def incarca_test(cur, test_id=None, cod_acces=None, blocheaza=False):
    """Тест целиком (билеты, вопросы, отправленные ответы) по id или коду доступа; None, если нет.
    blocheaza=True блокирует строку теста до конца транзакции (одновременные входы/отправки)."""
    if test_id is not None:
        cond, param = "t.id = %s", test_id
    else:
        cond, param = "t.cod_acces = %s", cod_acces
    cur.execute(f"{_SELECT_TEST} WHERE {cond}" + (" FOR UPDATE OF t" if blocheaza else ""), (param,))
    r = cur.fetchone()
    return _test_din_rand(cur, r) if r else None


def teste_profesor(cur, profesor_id):
    cur.execute(f"{_SELECT_TEST} WHERE t.profesor_id = %s ORDER BY t.data_creare, t.id", (profesor_id,))
    return {r["id"]: _test_din_rand(cur, r) for r in cur.fetchall()}


def toate_testele(cur):
    """Только данные самих тестов (без вопросов) - для панели студента."""
    cur.execute("""SELECT t.id, t.disciplina, t.grupa, t.cod_acces, t.timp_limita, t.data_deschidere, t.data_inchidere,
                          u.nume AS profesor_nume
                   FROM tests t JOIN users u ON u.id = t.profesor_id ORDER BY t.data_creare, t.id""")
    return [dict(r) for r in cur.fetchall()]


def are_incercari(cur, test_id):
    cur.execute("SELECT EXISTS (SELECT 1 FROM attempts WHERE test_id = %s) AS e", (test_id,))
    return cur.fetchone()["e"]


def inlocuieste_intrebari(cur, test_id, bilete):
    """Заменяет вопросы билетов теста (редактирование до начала тестирования)."""
    for bilet in bilete:
        cur.execute("UPDATE tickets SET avertisment = %s WHERE id = %s AND test_id = %s RETURNING id",
                    (bilet.get("avertisment"), bilet["id"], test_id))
        if not cur.fetchone():
            raise ValueError("Biletul nu aparține testului.")
        cur.execute("DELETE FROM questions WHERE ticket_id = %s", (bilet["id"],))
        _insereaza_intrebari(cur, bilet["id"], bilet["intrebari"])


def sterge_test(cur, test_id):
    cur.execute("DELETE FROM tests WHERE id = %s", (test_id,))


# ======================================================================
# Попытки и ответы
# ======================================================================
def incercari_student(cur, test_id, student_id):
    """Попытки студента в формате incercari.py: {"id", "nr", "bilet_id", "inceput" (ISO), "trimis"}."""
    cur.execute("""SELECT id, nr, ticket_id, inceput, trimis_la FROM attempts
                   WHERE test_id = %s AND student_id = %s ORDER BY nr""", (test_id, student_id))
    return [{"id": r["id"], "nr": r["nr"], "bilet_id": r["ticket_id"],
             "inceput": r["inceput"].isoformat(timespec="seconds"), "trimis": r["trimis_la"] is not None}
            for r in cur.fetchall()]


def adauga_incercare(cur, test_id, student_id, inc):
    """Сохраняет новую попытку, созданную incercari.porneste(); записывает её id в inc["id"]."""
    cur.execute("SELECT COALESCE(MAX(nr), 0) + 1 AS nr FROM attempts WHERE test_id = %s AND student_id = %s",
                (test_id, student_id))
    nr = cur.fetchone()["nr"]
    cur.execute("""INSERT INTO attempts (test_id, ticket_id, student_id, nr, inceput)
                   VALUES (%s, %s, %s, %s, %s) RETURNING id""",
                (test_id, inc["bilet_id"], student_id, nr, _data(inc["inceput"])))
    inc["id"], inc["nr"] = cur.fetchone()["id"], nr
    return inc["id"]


def marcheaza_trimisa(cur, attempt_id, cand):
    cur.execute("UPDATE attempts SET trimis_la = %s WHERE id = %s", (cand, attempt_id))


def salveaza_raspunsuri(cur, attempt_id, intrebari, brute, evaluari, feedback_general, limbi=None):
    """Записывает ответы попытки: сырые значения студента + оценку и отзыв по каждому вопросу."""
    from intrebari import _bool, _indice   # те же правила разбора, что при проверке ответа
    for q, raw, ev in zip(intrebari, brute, evaluari):
        tip = q["tip"]
        text = bool_ = None
        alese = []
        if tip == "unul":
            i = _indice(raw, len(q["optiuni"])) if raw not in (None, "") else None
            alese = [i] if i is not None else []
        elif tip == "multiplu":
            n = len(q["optiuni"])
            alese = sorted({i for i in (_indice(x, n) for x in (raw or [])) if i is not None})
        elif tip == "adevarat_fals":
            bool_ = _bool(raw) if raw else None
        else:
            text = str(raw or "").strip() or None
        cur.execute("""INSERT INTO answers (attempt_id, question_id, raspuns_text, raspuns_bool, nota, feedback, verificare_manuala)
                       VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                    (attempt_id, q["id"], text, bool_, ev["nota"], ev.get("feedback") or "", bool(ev.get("verificare_manuala"))))
        answer_id = cur.fetchone()["id"]
        if alese:
            cur.execute("""INSERT INTO answer_options (answer_id, option_id)
                           SELECT %s, id FROM options WHERE question_id = %s AND pozitie = ANY(%s)""",
                        (answer_id, q["id"], alese))
    cur.execute("UPDATE attempts SET feedback_general = %s, corectat_automat = TRUE WHERE id = %s",
                (feedback_general or "", attempt_id))


def _text_raspuns(tip, r, alese, limbi):
    """Ответ студента в читаемом виде - так же, как его формирует intrebari.evalueaza()."""
    from intrebari import LITERE, msg
    if tip in ("unul", "multiplu"):
        text = "; ".join(f"{LITERE[o['pozitie']]}) {o['text']}" for o in alese)
    elif tip == "adevarat_fals":
        text = "" if r["raspuns_bool"] is None else msg("adevarat" if r["raspuns_bool"] else "fals", limbi)
    else:
        text = r["raspuns_text"] or ""
    return text or msg("fara_raspuns", limbi)


def _numar(x):
    return float(x) if x is not None else None


def lista_raspunsuri(cur, test_id, student_id=None):
    """Отправленные попытки теста (или одного студента) в формате прежних записей tests.raspunsuri."""
    cur.execute("SELECT limbi FROM tests WHERE id = %s", (test_id,))
    rand = cur.fetchone()
    if not rand:
        return []
    limbi = _limbi_lista(rand["limbi"])
    filtru = " AND student_id = %s" if student_id is not None else ""
    cur.execute(f"""SELECT * FROM v_rezultate WHERE test_id = %s AND trimis_la IS NOT NULL{filtru}
                    ORDER BY trimis_la, attempt_id""", (test_id, student_id) if filtru else (test_id,))
    incercari = cur.fetchall()
    if not incercari:
        return []
    ids = [i["attempt_id"] for i in incercari]
    cur.execute("""SELECT a.*, q.tip FROM answers a JOIN questions q ON q.id = a.question_id
                   WHERE a.attempt_id = ANY(%s) ORDER BY a.attempt_id, q.pozitie""", (ids,))
    raspunsuri = cur.fetchall()
    cur.execute("""SELECT ao.answer_id, o.pozitie, o.text FROM answer_options ao
                   JOIN options o ON o.id = ao.option_id JOIN answers a ON a.id = ao.answer_id
                   WHERE a.attempt_id = ANY(%s) ORDER BY ao.answer_id, o.pozitie""", (ids,))
    alese = {}
    for o in cur.fetchall():
        alese.setdefault(o["answer_id"], []).append(o)
    pe_incercare = {}
    for r in raspunsuri:
        pe_incercare.setdefault(r["attempt_id"], []).append(r)

    lista = []
    for i in incercari:
        rs = pe_incercare.get(i["attempt_id"], [])
        lista.append({
            "id": i["attempt_id"], "test_id": i["test_id"], "bilet_id": i["ticket_id"],
            "bilet_titlu": f"Biletul {i['numar_bilet']}",
            "email_student": i["email_student"], "nume_student": i["nume_student"],
            "data_trimitere": i["trimis_la"].strftime(FORMAT_DATA_TEXT), "trimis": True,
            "nota": _numar(i["nota"]),
            "note_individuale": [_numar(r["nota"]) for r in rs],
            "feedback_individual": [r["feedback"] for r in rs],
            "raspunsuri": {f"Întrebarea {k + 1}": _text_raspuns(r["tip"], r, alese.get(r["id"], []), limbi)
                           for k, r in enumerate(rs)},
            "feedback_general": i["feedback_general"],
            "verificare_manuala": i["verificare_manuala"],
            "corectat_automat": i["corectat_automat"],
        })
    return lista


def raspuns_pentru_profesor(cur, attempt_id, profesor_id):
    """(test, raspuns) для страницы исправления; None, если попытка не отправлена или тест чужой."""
    cur.execute("""SELECT a.test_id FROM attempts a JOIN tests t ON t.id = a.test_id
                   WHERE a.id = %s AND t.profesor_id = %s AND a.trimis_la IS NOT NULL""", (attempt_id, profesor_id))
    r = cur.fetchone()
    if not r:
        return None
    test = incarca_test(cur, r["test_id"])
    raspuns = next(x for x in test["raspunsuri"] if x["id"] == attempt_id)
    return test, raspuns


def salveaza_corectare(cur, attempt_id, note, feedback, feedback_general):
    """Оценки и отзывы преподавателя по каждому вопросу (в порядке вопросов билета)."""
    cur.execute("""SELECT a.id FROM answers a JOIN questions q ON q.id = a.question_id
                   WHERE a.attempt_id = %s ORDER BY q.pozitie""", (attempt_id,))
    for answer_id, nota, fb in zip([r["id"] for r in cur.fetchall()], note, feedback):
        cur.execute("UPDATE answers SET nota = %s, feedback = %s WHERE id = %s", (nota, fb, answer_id))
    cur.execute("UPDATE answers SET verificare_manuala = FALSE WHERE attempt_id = %s", (attempt_id,))
    cur.execute("UPDATE attempts SET feedback_general = %s, corectat_automat = FALSE WHERE id = %s",
                (feedback_general or "", attempt_id))


def teste_student(cur, student_id):
    """Тесты, к которым студент приступал: статус, оценка и дата последней отправленной попытки."""
    cur.execute("""SELECT t.id, t.disciplina, t.cod_acces, t.timp_limita, t.data_inchidere, u.nume AS profesor_nume,
                          v.trimis_la, v.nota
                   FROM v_rezultate v JOIN tests t ON t.id = v.test_id JOIN users u ON u.id = t.profesor_id
                   WHERE v.student_id = %s ORDER BY t.id, v.nr""", (student_id,))
    teste = {}
    for r in cur.fetchall():
        t = teste.setdefault(r["id"], {
            "id": r["id"], "disciplina": r["disciplina"], "profesor_nume": r["profesor_nume"],
            "cod_acces": r["cod_acces"], "timp_limita": r["timp_limita"], "data_inchidere": r["data_inchidere"],
            "status": "in progres", "nota": None, "data_trimitere": None})
        if r["trimis_la"] is not None:
            t.update(status="completat", nota=_numar(r["nota"]), data_trimitere=r["trimis_la"].strftime(FORMAT_DATA_TEXT))
    return list(teste.values())
