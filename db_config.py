import os
import psycopg2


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


def init_db():
    """Создает таблицы, если их нет (для надежности)"""
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        email VARCHAR(120) PRIMARY KEY,
        nume VARCHAR(100) NOT NULL,
        parola VARCHAR(255) NOT NULL,
        rol VARCHAR(20) NOT NULL
    );
    """)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS tests (
        id VARCHAR(50) PRIMARY KEY,
        disciplina VARCHAR(100) NOT NULL,
        data_deschidere VARCHAR(50),
        data_inchidere VARCHAR(50),
        grupa VARCHAR(50),
        cod_acces VARCHAR(20) UNIQUE NOT NULL,
        timp_limita INTEGER,
        profesor VARCHAR(120),
        profesor_nume VARCHAR(100),
        bilete JSONB NOT NULL,
        fisier_sursa VARCHAR(255),
        data_creare VARCHAR(50),
        raspunsuri JSONB DEFAULT '[]'::jsonb,
        incercari_max INTEGER DEFAULT 1,
        sesiuni JSONB DEFAULT '{}'::jsonb
    );
    """)
    # Миграция: хеш пароля длиннее 100 символов
    cur.execute("ALTER TABLE users ALTER COLUMN parola TYPE VARCHAR(255);")
    cur.execute("ALTER TABLE tests ADD COLUMN IF NOT EXISTS incercari_max INTEGER DEFAULT 1;")
    cur.execute("ALTER TABLE tests ADD COLUMN IF NOT EXISTS sesiuni JSONB DEFAULT '{}'::jsonb;")
    conn.commit()
    cur.close()
    conn.close()
