"""Кабинет преподавателя: панель, создание/редактирование/удаление тестов, проверка ответов (Blueprint «profesor»)."""
from flask import Blueprint, current_app, redirect, render_template, request, send_file, session, url_for
import math
import os
import random
import string
import copy
from datetime import datetime
from werkzeug.utils import secure_filename
from psycopg2 import errors

import repo
from auth import logat
from db_config import cursor_db
from intrebari import genereaza_bilete, valideaza_intrebare, normalizeaza_intrebare
from fisiere import allowed_file, extract_text_from_file

bp = Blueprint('profesor', __name__)

COD_FOLOSIT = "Codul de acces este deja folosit de alt test. / Этот код доступа уже занят другим тестом."


def cod_acces_bilet():
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))


def _test_propriu(cur, test_id, blocheaza=False):
    """Тест вошедшего преподавателя или None (чужой и несуществующий тест неотличимы: 404)."""
    test = repo.incarca_test(cur, test_id, blocheaza=blocheaza)
    if not test or test['profesor_id'] != session['user_id']:
        return None
    return test


@bp.route('/profesor')
def profesor_dashboard():
    if not logat('profesor'):
        return redirect(url_for('auth.login_page'))

    with cursor_db() as cur:
        teste_db = repo.teste_profesor(cur, session['user_id'])

    total_teste = len(teste_db)
    teste_active, total_raspunsuri, total_note, numar_note = 0, 0, 0, 0
    azi = datetime.now()

    for test in teste_db.values():
        try:
            data_deschidere = datetime.fromisoformat(test['data_deschidere'].replace('T', ' '))
            data_inchidere = datetime.fromisoformat(test['data_inchidere'].replace('T', ' '))
            if data_deschidere <= azi <= data_inchidere:
                teste_active += 1
        except (TypeError, ValueError):
            pass

        for raspuns in test.get('raspunsuri', []):
            total_raspunsuri += 1
            if raspuns.get('nota'):
                total_note += raspuns['nota']
                numar_note += 1

    rata_promovare = round((sum(1 for test in teste_db.values() for r in test.get('raspunsuri', []) if r.get('nota') and r['nota'] >= 5) / numar_note) * 100, 1) if numar_note > 0 else 0
    statistici = {
        'total_teste': total_teste,
        'teste_active': teste_active,
        'total_raspunsuri': total_raspunsuri,
        'rata_promovare': rata_promovare,
        'trend_teste': f"+{total_teste-8}" if total_teste > 8 else str(total_teste-8),
        'nota_medie': round(total_note / numar_note, 2) if numar_note > 0 else 0
    }
    return render_template('profesor.html', email=session['email'], nume=session['nume'], teste=teste_db, stats=statistici)


@bp.route('/statistici-avansate')
def statistici_avansate():
    if not logat('profesor'):
        return redirect(url_for('auth.login_page'))
    with cursor_db() as cur:
        teste_db = repo.teste_profesor(cur, session['user_id'])
    return render_template('statistici_avansate.html', nume=session['nume'], email=session['email'], teste=teste_db)


def _date_test(form):
    """Поля теста из формы. ValueError с понятным текстом, если даты или числа некорректны."""
    try:
        deschidere = datetime.fromisoformat(form['data_deschidere'].strip())
        inchidere = datetime.fromisoformat(form['data_inchidere'].strip())
    except ValueError:
        raise ValueError("Datele de deschidere și închidere nu sunt valide. / Неверные даты открытия и закрытия.")
    if inchidere <= deschidere:
        raise ValueError("Data închiderii trebuie să fie după data deschiderii. / Дата закрытия должна быть позже даты открытия.")
    try:
        timp_limita = int(form.get('timp_limita', 60))
        incercari_max = max(1, min(int(form.get('incercari_max', 1) or 1), 10))
    except ValueError:
        raise ValueError("Timpul și numărul de încercări trebuie să fie numere. / Время и число попыток должны быть числами.")
    if timp_limita <= 0:
        raise ValueError("Timpul limită trebuie să fie pozitiv. / Время на тест должно быть положительным.")
    cod_acces = form['cod_acces'].strip()
    if not cod_acces:
        raise ValueError("Codul de acces este obligatoriu. / Код доступа обязателен.")
    return {
        'disciplina': form['disciplina'], 'grupa': form['grupa'], 'cod_acces': cod_acces,
        'data_deschidere': deschidere, 'data_inchidere': inchidere,
        'timp_limita': timp_limita, 'incercari_max': incercari_max,
        'limbi': form.getlist('limbi'),   # [] = язык файла; ['ro'], ['ru'] или оба = двуязычный тест
    }


@bp.route('/creaza_test', methods=['GET', 'POST'])
def creaza_test():
    if not logat('profesor'):
        return redirect(url_for('auth.login_page'))

    if request.method == 'POST':
        try:
            date = _date_test(request.form)
            numar_bilete = int(request.form.get('numar_bilete', 5))
            numar_intrebari = int(request.form.get('numar_intrebari', 5))
            # код проверяем до генерации вопросов: генерация через ИИ долгая
            with cursor_db() as cur:
                if repo.incarca_test(cur, cod_acces=date['cod_acces']):
                    return COD_FOLOSIT, 400

            file = request.files['fisier_teme']
            if file and allowed_file(file.filename):
                # secure_filename удаляет кириллицу и другие не-ASCII символы (из «документ.docx» остаётся «docx»
                # без точки), поэтому расширение берём из исходного имени, а имя собираем отдельно
                extensie = file.filename.rsplit('.', 1)[1].lower()
                baza = secure_filename(file.filename.rsplit('.', 1)[0]) or 'document'
                saved_filename = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{baza}.{extensie}"
                filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], saved_filename)
                file.save(filepath)
                text = extract_text_from_file(filepath)

                if not text or len(text) < 50:
                    return "Textul extras este prea scurt. Verifică fișierul.", 400

                tipuri = request.form.getlist('tipuri')
                bilete = genereaza_bilete(text, numar_bilete, numar_intrebari, tipuri, cod_acces_fn=cod_acces_bilet, limbi=date['limbi'])

                try:
                    with cursor_db() as cur:
                        test_id = repo.creeaza_test(cur, session['user_id'], {**date, 'fisier_sursa': saved_filename}, bilete)
                except errors.UniqueViolation:
                    return COD_FOLOSIT, 400   # код заняли, пока генерировались вопросы

                return redirect(url_for('profesor.test_creat_succes', test_id=test_id))
            return "Format fișier nepermis", 400
        except ValueError as e:
            return str(e), 400
        except Exception as e:
            import traceback
            traceback.print_exc()  # полная трассировка ошибки появится в терминале
            return f"Eroare: {str(e)}", 500

    return render_template('creaza_test.html', nume=session['nume'])


@bp.route('/test_creat_succes/<int:test_id>')
def test_creat_succes(test_id):
    if not logat('profesor'):
        return redirect(url_for('auth.login_page'))
    with cursor_db() as cur:
        test = _test_propriu(cur, test_id)
    if test:
        return render_template('test_success.html', test=test, test_id=test_id, nume=session['nume'])
    return "Testul nu a fost găsit", 404


@bp.route('/detalii-test/<int:test_id>')
def detalii_test(test_id):
    if not logat('profesor'):
        return redirect(url_for('auth.login_page'))
    with cursor_db() as cur:
        test = _test_propriu(cur, test_id)
    if not test:
        return "Testul nu a fost găsit", 404

    total_studenti = len(test.get('raspunsuri', []))
    total_trimise = len([r for r in test.get('raspunsuri', []) if r.get('trimis')])
    note = [r.get('nota', 0) for r in test.get('raspunsuri', []) if r.get('nota') is not None]
    medie = round(sum(note) / len(note), 2) if note else 0
    statistici = {'total_studenti_accesat': total_studenti, 'total_trimise': total_trimise, 'medie': medie}

    return render_template('detalii_test.html', test=test, test_id=test_id, statistici=statistici, raspunsuri_lista=test.get('raspunsuri', []), nume=session['nume'])


@bp.route('/sterge-test/<int:test_id>', methods=['POST'])
def sterge_test(test_id):
    if not logat('profesor'):
        return redirect(url_for('auth.login_page'))
    with cursor_db() as cur:
        test = _test_propriu(cur, test_id, blocheaza=True)
        if not test:
            return "Testul nu a fost găsit", 404
        repo.sterge_test(cur, test_id)   # билеты, вопросы, попытки и ответы удаляются каскадно
    if test['fisier_sursa']:
        fp = os.path.join(current_app.config['UPLOAD_FOLDER'], test['fisier_sursa'])
        if os.path.exists(fp):
            os.remove(fp)
    return redirect(url_for('profesor.profesor_dashboard'))


@bp.route('/corecteaza-raspuns/<int:raspuns_id>')
def corecteaza_raspuns(raspuns_id):
    if not logat('profesor'):
        return redirect(url_for('auth.login_page'))
    with cursor_db() as cur:
        gasit = repo.raspuns_pentru_profesor(cur, raspuns_id, session['user_id'])
    if not gasit:
        return "Răspunsul nu a fost găsit", 404
    test, raspuns = gasit
    bilet = next((b for b in test['bilete'] if b['id'] == raspuns.get('bilet_id')), None)
    return render_template('corecteaza.html', test=test, raspuns=raspuns, bilet=bilet, test_id=test['id'], nume=session['nume'])


@bp.route('/salveaza-corectare/<int:raspuns_id>', methods=['POST'])
def salveaza_corectare(raspuns_id):
    if not logat('profesor'):
        return redirect(url_for('auth.login_page'))
    with cursor_db() as cur:
        gasit = repo.raspuns_pentru_profesor(cur, raspuns_id, session['user_id'])
        if not gasit:
            return "Răspunsul nu a fost găsit", 404
        test, raspuns = gasit
        note = []
        for i in range(len(raspuns.get('raspunsuri', {}))):
            if f'nota_{i}' not in request.form:
                continue
            try:
                nota = float(request.form[f'nota_{i}'].replace(',', '.'))
            except ValueError:
                nota = -1
            if not (math.isfinite(nota) and 0 <= nota <= 10):
                return "Nota trebuie să fie un număr între 0 și 10. / Оценка должна быть числом от 0 до 10.", 400
            note.append(nota)
        feedback = [request.form.get(f'feedback_{i}', '') for i in range(len(note))]
        repo.salveaza_corectare(cur, raspuns_id, note, feedback, request.form.get('feedback_general', ''))
    return redirect(url_for('profesor.detalii_test', test_id=test['id']))


@bp.route('/raspunsuri-corecte/<int:test_id>')
def raspunsuri_corecte(test_id):
    if not logat('profesor'):
        return redirect(url_for('auth.login_page'))
    with cursor_db() as cur:
        test = _test_propriu(cur, test_id)
    if test:
        return render_template('raspuns_corect.html', test=test, test_id=test_id, nume=session['nume'])
    return "Testul nu a fost găsit", 404


@bp.route('/vezi-document/<int:test_id>')
def vezi_document(test_id):
    if not logat('profesor'):
        return redirect(url_for('auth.login_page'))
    with cursor_db() as cur:
        test = _test_propriu(cur, test_id)
    if not test:
        return "Testul nu a fost găsit", 404
    if not test['fisier_sursa']:
        return "Documentul nu a fost găsit", 404

    filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], test['fisier_sursa'])
    if not os.path.exists(filepath):
        return "Fișierul nu mai există pe server.", 404

    return send_file(filepath, as_attachment=False)


def _citeste_bilete_din_formular(form, bilete):
    """Собирает вопросы из формы редактирования; бросает ValueError, если вопрос некорректен."""
    rezultat = []
    for b, bilet in enumerate(bilete):
        noi = []
        for i, q in enumerate(bilet['intrebari']):
            q = normalizeaza_intrebare(q)
            p = f"b{b}_q{i}_"
            if form.get(p + "sterge"):
                continue
            tip = q['tip']
            raw = {"tip": tip, "text": form.get(p + "text", "").strip(), "explicatie": form.get(p + "explicatie", "").strip()}
            if tip in ('unul', 'multiplu'):
                optiuni, k = [], 0
                while f"{p}opt{k}" in form:
                    optiuni.append(form[f"{p}opt{k}"].strip())
                    k += 1
                raw["optiuni"] = optiuni
                alese = form.getlist(p + "corect")
                raw["corect"] = (alese[0] if alese else None) if tip == 'unul' else alese
            elif tip == 'adevarat_fals':
                raw["corect"] = form.get(p + "corect")
            elif tip == 'scurt':
                raw["corect"] = [l.strip() for l in form.get(p + "corect", "").splitlines() if l.strip()]
            else:
                raw["corect"] = form.get(p + "corect", "").strip()
            valid = valideaza_intrebare(raw, None, amesteca=False)
            if not valid:
                raise ValueError(f"Biletul {b + 1}, întrebarea {i + 1}: date incomplete sau incorecte. "
                                 "Verificați textul, toate variantele și răspunsul corect.")
            noi.append(valid)
        if not noi:
            raise ValueError(f"Biletul {b + 1} trebuie să conțină cel puțin o întrebare.")
        nou = {**bilet, 'intrebari': noi}
        nou.pop('avertisment', None)   # преподаватель проверил вопросы
        rezultat.append(nou)
    return rezultat


@bp.route('/editeaza-test/<int:test_id>', methods=['GET', 'POST'])
def editeaza_test(test_id):
    if not logat('profesor'):
        return redirect(url_for('auth.login_page'))

    eroare = None
    with cursor_db() as cur:
        test = _test_propriu(cur, test_id, blocheaza=True)
        if not test:
            return "Testul nu a fost găsit", 404
        # После начала тестирования вопросы менять нельзя: ответы студентов привязаны к ним
        blocat = repo.are_incercari(cur, test_id)

        if request.method == 'POST':
            if blocat:
                return "Testul nu mai poate fi modificat: studenții l-au început. / Тест уже начат студентами, вопросы менять нельзя.", 403
            try:
                bilete_noi = _citeste_bilete_din_formular(request.form, copy.deepcopy(test['bilete']))
            except ValueError as e:
                eroare = str(e)
            else:
                repo.inlocuieste_intrebari(cur, test_id, bilete_noi)
                return redirect(url_for('profesor.raspunsuri_corecte', test_id=test_id))

    return render_template('editeaza_test.html', test=test, test_id=test_id, nume=session['nume'], blocat=blocat, eroare=eroare)
