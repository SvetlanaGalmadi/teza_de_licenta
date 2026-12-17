"""Тестовые аккаунты для разработки (пароль: test1234). Запуск: py seed_db.py"""
from werkzeug.security import generate_password_hash

import repo
from db_config import cursor_db, init_db

init_db()
with cursor_db() as cur:
    cur.execute("SELECT COUNT(*) AS n FROM users;")
    if cur.fetchone()["n"] == 0:
        repo.creeaza_user(cur, "profesor@test.ro", "Profesor Test", generate_password_hash("test1234"), "profesor")
        repo.creeaza_user(cur, "elev@test.ro", "Elev Test", generate_password_hash("test1234"), "student")
        print("Users have been seeded successfully.")
    else:
        print("Users already exist.")
