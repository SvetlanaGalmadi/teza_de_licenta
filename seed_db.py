from werkzeug.security import generate_password_hash
from db_config import get_db_connection

conn = get_db_connection()
cur = conn.cursor()

cur.execute("SELECT COUNT(*) FROM users;")
if cur.fetchone()[0] == 0:
    # Тестовые аккаунты (пароль: test1234). Только для разработки!
    cur.execute(
        "INSERT INTO users (email, nume, parola, rol) VALUES (%s, %s, %s, %s), (%s, %s, %s, %s)",
        (
            "profesor@test.ro", "Profesor Test", generate_password_hash("test1234"), "profesor",
            "elev@test.ro", "Elev Test", generate_password_hash("test1234"), "student",
        ),
    )
    conn.commit()
    print("Users have been seeded successfully.")
else:
    print("Users already exist.")

cur.close()
conn.close()
