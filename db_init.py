"""Пересоздаёт схему базы данных с нуля (УДАЛЯЕТ ВСЕ ДАННЫЕ базы DB_NAME).
Запуск: py db_init.py --da
Чтобы перенести существующие тесты из старой схемы, используйте migreaza.py, а не этот скрипт."""
import os
import sys

from db_config import executa_schema, get_db_connection

TABELE = ("answer_options", "answers", "attempts", "options", "questions", "tickets", "tests", "users")

if __name__ == "__main__":
    baza = os.environ.get("DB_NAME", "edu_platform")
    if "--da" not in sys.argv:
        print(f"ATENȚIE: scriptul șterge toate datele din baza '{baza}'. Pentru confirmare rulați: py db_init.py --da")
        print(f"ВНИМАНИЕ: скрипт удалит все данные базы '{baza}'. Для подтверждения запустите: py db_init.py --da")
        sys.exit(1)
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("DROP VIEW IF EXISTS v_rezultate;")
        for tabel in TABELE:
            cur.execute(f"DROP TABLE IF EXISTS {tabel} CASCADE;")
        executa_schema(cur)
        conn.commit()
        cur.close()
        conn.close()
        print("SUCCESS: schema a fost recreată / схема пересоздана.")
    except Exception as e:
        print(f"ERROR: {e}")
        sys.exit(1)
