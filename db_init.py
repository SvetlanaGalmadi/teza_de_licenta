import psycopg2

try:
    print("Connecting to the database...")
    conn = psycopg2.connect(
        host="localhost",
        port=5432,
        dbname="edu_platform",
        user="edu_user",
        password="edu_password"
    )
    cur = conn.cursor()

  
    print("Deleting old tables...")
    cur.execute("DROP TABLE IF EXISTS users CASCADE;")
    cur.execute("DROP TABLE IF EXISTS tests CASCADE;")

   
    cur.execute("""
    CREATE TABLE users (
        email VARCHAR(120) PRIMARY KEY,
        nume VARCHAR(100) NOT NULL,
        parola VARCHAR(100) NOT NULL,
        rol VARCHAR(20) NOT NULL
    );
    """)

    
    cur.execute("""
    CREATE TABLE tests (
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
        raspunsuri JSONB DEFAULT '[]'::jsonb
    );
    """)

    conn.commit()
    cur.close()
    conn.close()
    print("✅ SUCCESS: Tables successfully recreated with correct columns!")
    
except Exception as e:
    print(f"❌ ERROR: {e}")