"""Тестовая база PostgreSQL для автотестов.

Импортируйте этот модуль ДО db_config/app: он направляет подключение в базу edu_platform_test
(рабочая база edu_platform не затрагивается). pregateste() создаёт базу при необходимости
и пересоздаёт в ней пустую схему.
"""
import os
import sys

os.environ.setdefault("DB_NAME", "edu_platform_test")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import psycopg2  # noqa: E402
from psycopg2 import sql as psql  # noqa: E402
from psycopg2.extras import RealDictCursor  # noqa: E402

import db_config  # noqa: E402


def _nume_baza():
    nume = os.environ.get("DB_NAME", "")
    if not nume.endswith("_test"):
        raise RuntimeError(f"Testele rulează doar pe o bază *_test, nu pe '{nume}'.")
    return nume


def disponibila():
    """Можно ли подключиться к серверу PostgreSQL."""
    try:
        _conectare_server().close()
        return True
    except psycopg2.Error:
        return False


def _conectare_server():
    return psycopg2.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", 5432)),
        dbname="postgres",
        user=os.environ.get("DB_USER", "edu_user"),
        password=os.environ.get("DB_PASSWORD", "edu_password"),
        connect_timeout=3,
    )


def pregateste(schema=True):
    """Создаёт тестовую базу (если её нет) и очищает её. schema=False - без таблиц (для теста миграции)."""
    nume = _nume_baza()
    conn = _conectare_server()
    conn.autocommit = True
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (nume,))
    if not cur.fetchone():
        cur.execute(psql.SQL("CREATE DATABASE {}").format(psql.Identifier(nume)))
    cur.close()
    conn.close()

    conn = db_config.get_db_connection()
    cur = conn.cursor()
    cur.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
    if schema:
        db_config.executa_schema(cur)
    conn.commit()
    cur.close()
    conn.close()


def test(test_id=None, cod=None):
    """Тест целиком из базы (как его видит приложение) - для проверок в тестах."""
    import repo
    conn = db_config.get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        return repo.incarca_test(cur, test_id, cod)
    finally:
        cur.close()
        conn.close()


def creeaza_test_vechi(email_profesor, cod_acces, intrebari_text, **date):
    """Тест в виде, в который migreaza.py переносит самые старые тесты: вопросы-строки -> открытые вопросы,
    время и число попыток по умолчанию. Возвращает id теста."""
    import repo
    from intrebari import normalizeaza_intrebare
    conn = db_config.get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        pid = repo.user_dupa_email(cur, email_profesor)["id"]
        d = {"disciplina": "Test vechi", "grupa": "G1", "cod_acces": cod_acces, "data_deschidere": "2020-01-01T10:00",
             "data_inchidere": "2099-01-01T10:00", "timp_limita": None, "incercari_max": None, "limbi": None,
             "fisier_sursa": None, **date}
        tid = repo.creeaza_test(cur, pid, d, [{"cod_acces": "X", "intrebari": [normalizeaza_intrebare(t) for t in intrebari_text]}])
        conn.commit()
        return tid
    finally:
        cur.close()
        conn.close()


def id_teste():
    return [r["id"] for r in sql("SELECT id FROM tests ORDER BY id")]


def sql(query, params=()):
    """Выполняет запрос в тестовой базе и возвращает строки как словари (для проверок в тестах)."""
    _nume_baza()
    conn = db_config.get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        cur.execute(query, params)
        rows = [dict(r) for r in cur.fetchall()] if cur.description else []
        conn.commit()
        return rows
    finally:
        cur.close()
        conn.close()
