import psycopg2

def get_db_connection():
    return psycopg2.connect(
        host="localhost",
        port=5432,
        dbname="edu_platform",
        user="edu_user",
        password="edu_password"
    )