import os
from contextlib import contextmanager

import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

load_dotenv()

SCHEMA_SQL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql")


def get_db_connection():
    """Единственное место, где задаются параметры подключения к PostgreSQL.
    Значения берутся из переменных окружения; по умолчанию - из docker-compose.yml."""
    return psycopg2.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", 5432)),
        dbname=os.environ.get("DB_NAME", "edu_platform"),
        user=os.environ.get("DB_USER", "edu_user"),
        password=os.environ.get("DB_PASSWORD", "edu_password"),
    )


@contextmanager
def cursor_db():
    """Курсор (строки как словари) в отдельной транзакции: commit при успехе, rollback при ошибке."""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    try:
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()
        conn.close()


def executa_schema(cur):
    """Выполняет schema.sql (создаёт недостающие таблицы и представление)."""
    with open(SCHEMA_SQL, encoding="utf-8") as f:
        cur.execute(f.read())


def schema_veche(cur):
    """True, если в базе старая схема (тесты с JSONB-колонкой bilete)."""
    cur.execute("""SELECT 1 FROM information_schema.columns
                   WHERE table_schema = current_schema() AND table_name = 'tests' AND column_name = 'bilete'""")
    return cur.fetchone() is not None


def init_db():
    """Создаёт таблицы новой схемы, если их нет. Старую схему не трогает: её переносит migreaza.py."""
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        if schema_veche(cur):
            raise RuntimeError("Baza folosește schema veche. Rulați: py migreaza.py / "
                               "База в старой схеме. Запустите: py migreaza.py")
        executa_schema(cur)
        conn.commit()
    finally:
        cur.close()
        conn.close()
