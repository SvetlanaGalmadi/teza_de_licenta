"""Вход, регистрация и выход (Blueprint «auth»)."""
from flask import Blueprint, flash, redirect, render_template, request, send_from_directory, session, url_for
from psycopg2.extras import RealDictCursor
from db_config import get_db_connection
from werkzeug.security import generate_password_hash, check_password_hash

bp = Blueprint('auth', __name__)


@bp.route('/')
def home():
    return send_from_directory('Page', 'Home.html')


@bp.route('/login')
def login_page():
    return render_template('login.html')


@bp.route('/login', methods=['POST'])
def login():
    email = request.form['email'].strip().lower()
    parola = request.form['parola'].strip()
    rol = request.form['rol']

    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT * FROM users WHERE email = %s AND rol = %s", (email, rol))
    user = cur.fetchone()

    valid = False
    if user:
        stored = user['parola']
        if stored.startswith(('scrypt:', 'pbkdf2:')):
            valid = check_password_hash(stored, parola)
        elif stored == parola:
            # старый аккаунт с паролем открытым текстом: проверяем и сразу переводим на хеш
            valid = True
            cur.execute("UPDATE users SET parola = %s WHERE email = %s",
                        (generate_password_hash(parola), email))
            conn.commit()
    cur.close()
    conn.close()

    if valid:
        session['email'] = user['email']
        session['rol'] = user['rol']
        session['nume'] = user['nume']
        return redirect(url_for('profesor.profesor_dashboard' if rol == 'profesor' else 'student.student_dashboard'))

    return render_template('login.html', error='Email sau parolă incorectă!')


@bp.route('/register')
def register_page():
    return render_template('register.html')


@bp.route('/register', methods=['POST'])
def register():
    nume = request.form['nume']
    email = request.form['email'].strip().lower()
    parola = request.form['parola']
    confirm = request.form['confirm_parola']
    rol = request.form['rol']
    
    if not all([nume, email, parola, confirm]): 
        flash('Toate câmpurile sunt obligatorii!', 'error')
    elif parola != confirm: 
        flash('Parolele nu coincid!', 'error')
    elif len(parola) < 6: 
        flash('Parola trebuie să aibă minim 6 caractere!', 'error')
    else:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT email FROM users WHERE email = %s", (email,))
        if cur.fetchone():
            flash('Acest email este deja înregistrat!', 'error')
        else:
            cur.execute(
                "INSERT INTO users (email, nume, parola, rol) VALUES (%s, %s, %s, %s)",
                (email, nume, generate_password_hash(parola), rol)
            )
            conn.commit()
            flash('Cont creat cu succes! Te poți autentifica.', 'success')
            cur.close()
            conn.close()
            return redirect(url_for('auth.login_page'))
        cur.close()
        conn.close()
    
    return redirect(url_for('auth.register_page'))


@bp.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('auth.login_page'))
