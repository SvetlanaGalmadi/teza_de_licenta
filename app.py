"""Точка входа приложения AcademIQ: создаёт Flask-приложение, подключает модули (Blueprint-ы) и базу данных.
Запуск: py app.py"""
import os

from flask import Flask
from flask_wtf.csrf import CSRFProtect, CSRFError

import auth
import config
import exporturi
import profesor
import student
from db_config import init_db
from intrebari import normalizeaza_intrebare, text_raspuns_corect, TIPURI, msg


def create_app():
    app = Flask(__name__, static_folder='static', template_folder='templates')

    # Функции, доступные в шаблонах: nq() приводит вопрос (в т.ч. из старых тестов) к единому формату
    app.jinja_env.globals.update(nq=normalizeaza_intrebare, rc=text_raspuns_corect, tipuri_ro=TIPURI, msg=msg)

    app.secret_key = config.cheie_secreta()
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
    # Токен CSRF живёт, пока жива сессия: студент может решать тест дольше часа и не должен потерять ответы
    app.config['WTF_CSRF_TIME_LIMIT'] = None
    CSRFProtect(app)

    @app.errorhandler(CSRFError)
    def eroare_csrf(e):
        return ("Sesiunea a expirat sau cererea nu este validă. Reîncărcați pagina și încercați din nou. / "
                "Сессия истекла или запрос недействителен. Обновите страницу и повторите."), 400

    app.config['UPLOAD_FOLDER'] = config.UPLOAD_FOLDER
    app.config['MAX_CONTENT_LENGTH'] = config.MAX_CONTENT_LENGTH
    os.makedirs(config.UPLOAD_FOLDER, exist_ok=True)

    for modul in (auth, profesor, student, exporturi):
        app.register_blueprint(modul.bp)

    init_db()   # создаёт таблицы, если их нет, и добавляет новые колонки
    return app


app = create_app()


if __name__ == '__main__':
    print("=" * 50)
    print("🚀 Aplicație AcademIQ cu PostgreSQL pornită!")
    print("📍 Accesează: http://127.0.0.1:5000")
    print("=" * 50)
    app.run(debug=os.environ.get('FLASK_DEBUG', '0') == '1')
