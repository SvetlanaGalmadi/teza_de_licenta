from db_config import get_db_connection

conn = get_db_connection()
cur = conn.cursor()

cur.execute("SELECT COUNT(*) FROM users;")
if cur.fetchone()[0] == 0:
    cur.execute("""
    INSERT INTO users (username, email, role) VALUES
    ('profesor', 'profesor@test.ro', 'teacher'),
    ('elev', 'elev@test.ro', 'student');
    """)
    conn.commit()
    print("✅ Users have been seeded successfully.")
else:
    print("Users already exist.")

cur.close()
conn.close()