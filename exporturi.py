"""Экспорт билетов и ответов студентов в печатную форму (HTML-страницы templates/export/*.html, Blueprint «exporturi»)."""
from datetime import datetime

from flask import Blueprint, redirect, render_template, session, url_for
from psycopg2.extras import RealDictCursor

from db_config import get_db_connection

bp = Blueprint('exporturi', __name__)


def _test_al_profesorului(test_id):
    """Тест, принадлежащий вошедшему преподавателю, или None."""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT * FROM tests WHERE id = %s", (test_id,))
    test = cur.fetchone()
    cur.close()
    conn.close()
    if not test or test['profesor'] != session['email']:
        return None
    return dict(test)


@bp.route('/exporta-bilete-pdf/<test_id>')
def exporta_bilete_pdf(test_id):
    if 'email' not in session or session['rol'] != 'profesor':
        return redirect(url_for('auth.login_page'))
    test = _test_al_profesorului(test_id)
    if not test:
        return "Testul nu a fost găsit", 404
    return render_template('export/bilete.html', test=test, data_generare=datetime.now().strftime('%d.%m.%Y %H:%M'))


@bp.route('/exporta-raspunsuri-pdf/<test_id>')
def exporta_raspunsuri_pdf(test_id):
    if 'email' not in session or session['rol'] != 'profesor':
        return redirect(url_for('auth.login_page'))
    test = _test_al_profesorului(test_id)
    if not test:
        return "Testul nu a fost găsit", 404

    raspunsuri = test.get('raspunsuri') or []
    note = [r.get('nota', 0) for r in raspunsuri if r.get('nota')]
    statistici = {'media': sum(note) / len(note), 'maxim': max(note), 'minim': min(note), 'total': len(note)} if note else None
    return render_template('export/raspunsuri.html', test=test, raspunsuri=raspunsuri, statistici=statistici,
                           data_generare=datetime.now().strftime('%d.%m.%Y %H:%M'))
