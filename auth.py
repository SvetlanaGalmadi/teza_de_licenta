"""Вход, регистрация и выход (Blueprint «auth»)."""
from flask import Blueprint, flash, redirect, render_template, request, send_from_directory, session, url_for
from werkzeug.security import generate_password_hash, check_password_hash

import repo
from db_config import cursor_db

bp = Blueprint('auth', __name__)


def logat(rol):
    """Вошёл ли пользователь с данной ролью. Сессии без user_id (созданные до перехода на новую схему)
    считаются недействительными: пользователь входит заново."""
    return 'user_id' in session and session.get('rol') == rol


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

    valid = False
    with cursor_db() as cur:
        user = repo.user_dupa_email(cur, email)
        if user and user['rol'] == rol:
            stored = user['parola']
            if stored.startswith(('scrypt:', 'pbkdf2:')):
                valid = check_password_hash(stored, parola)
            elif stored == parola:
                # старый аккаунт с паролем открытым текстом: проверяем и сразу переводим на хеш
                valid = True
                repo.schimba_parola(cur, user['id'], generate_password_hash(parola))

    if valid:
        session.clear()
        session['user_id'] = user['id']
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
    elif rol not in ('profesor', 'student'):
        flash('Rol necunoscut!', 'error')
    else:
        with cursor_db() as cur:
            if repo.user_dupa_email(cur, email):
                flash('Acest email este deja înregistrat!', 'error')
            else:
                repo.creeaza_user(cur, email, nume, generate_password_hash(parola), rol)
                flash('Cont creat cu succes! Te poți autentifica.', 'success')
                return redirect(url_for('auth.login_page'))

    return redirect(url_for('auth.register_page'))


@bp.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('auth.login_page'))
