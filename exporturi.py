"""Экспорт билетов и ответов студентов в печатную форму (HTML-страницы templates/export/*.html, Blueprint «exporturi»)."""
from datetime import datetime

from flask import Blueprint, redirect, render_template, session, url_for

import repo
from auth import logat
from db_config import cursor_db

bp = Blueprint('exporturi', __name__)


def _test_al_profesorului(test_id):
    """Тест, принадлежащий вошедшему преподавателю, или None."""
    with cursor_db() as cur:
        test = repo.incarca_test(cur, test_id)
    if not test or test['profesor_id'] != session['user_id']:
        return None
    return test


@bp.route('/exporta-bilete-pdf/<int:test_id>')
def exporta_bilete_pdf(test_id):
    if not logat('profesor'):
        return redirect(url_for('auth.login_page'))
    test = _test_al_profesorului(test_id)
    if not test:
        return "Testul nu a fost găsit", 404
    return render_template('export/bilete.html', test=test, data_generare=datetime.now().strftime('%d.%m.%Y %H:%M'))


@bp.route('/exporta-raspunsuri-pdf/<int:test_id>')
def exporta_raspunsuri_pdf(test_id):
    if not logat('profesor'):
        return redirect(url_for('auth.login_page'))
    test = _test_al_profesorului(test_id)
    if not test:
        return "Testul nu a fost găsit", 404

    raspunsuri = test.get('raspunsuri') or []
    note = [r.get('nota', 0) for r in raspunsuri if r.get('nota')]
    statistici = {'media': sum(note) / len(note), 'maxim': max(note), 'minim': min(note), 'total': len(note)} if note else None
    return render_template('export/raspunsuri.html', test=test, raspunsuri=raspunsuri, statistici=statistici,
                           data_generare=datetime.now().strftime('%d.%m.%Y %H:%M'))
