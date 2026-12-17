"""Кабинет студента: доступ к тесту по коду, отправка ответов, просмотр результата (Blueprint «student»)."""
from flask import Blueprint, redirect, render_template, request, session, url_for
from datetime import datetime

import repo
from auth import logat
from db_config import cursor_db
from incercari import porneste, valideaza_trimitere, secunde_ramase
from intrebari import evalueaza_set, normalizeaza_intrebare, publica_bilet
from intrebari import feedback_general as feedback_general_test

bp = Blueprint('student', __name__)


@bp.route('/student')
def student_dashboard():
    if not logat('student'):
        return redirect(url_for('auth.login_page'))

    with cursor_db() as cur:
        numar_teste = len(repo.toate_testele(cur))
        teste_student = repo.teste_student(cur, session['user_id'])

    total_note, numar_note = 0, 0
    for test in teste_student:
        test['profesor'] = test.pop('profesor_nume')
        try:
            test['termen_limita'] = test.pop('data_inchidere').strftime("%d %B %Y")
        except AttributeError:
            test['termen_limita'] = "N/A"
        if test['status'] == 'completat' and test.get('nota'):
            total_note += test['nota']
            numar_note += 1

    media_generala = round(total_note / numar_note, 2) if numar_note > 0 else 0
    statistici = {
        'teste_active': numar_teste - len(teste_student),
        'teste_noi': 0,
        'media_generala': media_generala,
        'media_luna_curenta': media_generala,
        'rata_promovare': 0,
        'total_teste_completate': len(teste_student)
    }
    return render_template('student.html', email=session['email'], nume=session['nume'], stats=statistici, teste=teste_student)


@bp.route('/acceseaza-test-page')
def acceseaza_test_page():
    if not logat('student'):
        return redirect(url_for('auth.login_page'))
    return render_template('acces_test.html', nume=session['nume'], cod=request.args.get('cod', ''))


@bp.route('/acceseaza-test', methods=['POST'])
def acceseaza_test():
    if not logat('student'):
        return redirect(url_for('auth.login_page'))

    cod_acces = request.form['cod_acces'].upper().strip()
    now = datetime.now()

    # Строка теста блокируется до конца транзакции: два одновременных входа не создадут две попытки
    with cursor_db() as cur:
        test = repo.incarca_test(cur, cod_acces=cod_acces, blocheaza=True)
        if not test:
            return "Cod de acces invalid", 404

        data_deschidere = datetime.fromisoformat(test['data_deschidere'])
        data_inchidere = datetime.fromisoformat(test['data_inchidere'])
        if now < data_deschidere:
            return "Testul nu este încă disponibil", 400
        if now > data_inchidere:
            return "Testul a expirat", 400

        # Попытки и время ведёт сервер: тот же билет и оставшееся время при повторном входе, лимит попыток
        sesiuni = {session['email']: repo.incercari_student(cur, test['id'], session['user_id'])}
        status, incercare = porneste(sesiuni, session['email'], test['bilete'],
                                     test['incercari_max'], test['timp_limita'], now)
        if status == 'epuizat':
            return "Ai epuizat numărul de încercări permise pentru acest test. / Вы исчерпали число разрешённых попыток.", 403
        if status == 'nou':
            repo.adauga_incercare(cur, test['id'], session['user_id'], incercare)

    bilet = next(b for b in test['bilete'] if b['id'] == incercare['bilet_id'])
    ramas = max(1, secunde_ramase(incercare, test['timp_limita'], now))
    return render_template('afisare_test.html', test=test, bilet=publica_bilet(bilet), test_id=test['id'],
                           nume=session['nume'], ramas_secunde=ramas)


@bp.route('/trimite-raspunsuri', methods=['POST'])
def trimite_raspunsuri():
    if not logat('student'):
        return redirect(url_for('auth.login_page'))

    try:
        test_id = int(request.form.get('test_id', ''))
    except ValueError:
        return "Testul nu a fost găsit", 404

    # Шаг 1 (короткая блокировка строки теста): есть ли активная попытка и не вышло ли время.
    # Билет берём из записи сервера, а не из формы: подменить его в браузере нельзя.
    with cursor_db() as cur:
        test = repo.incarca_test(cur, test_id, blocheaza=True)
        if not test:
            return "Testul nu a fost găsit", 404
        sesiuni = {session['email']: repo.incercari_student(cur, test_id, session['user_id'])}
        acum = datetime.now()
        ok, motiv, incercare = valideaza_trimitere(sesiuni, session['email'], test['timp_limita'], acum)
        if not ok:
            return motiv, 403
        bilet = next((b for b in test['bilete'] if b['id'] == incercare['bilet_id']), None)
        if not bilet:
            return "Biletul nu a fost găsit", 404
        repo.marcheaza_trimisa(cur, incercare['id'], acum)
    # попытка отмечена как отправленная (commit): повторная отправка невозможна

    # Шаг 2: проверка ответов (открытые вопросы - через ИИ, может занять время) - без блокировок
    intrebari = [normalizeaza_intrebare(q) for q in bilet['intrebari']]
    brute = [request.form.getlist(f'raspuns_{i}') if q['tip'] == 'multiplu' else request.form.get(f'raspuns_{i}', '')
             for i, q in enumerate(intrebari)]
    limbi = bilet.get('limbi')
    evaluari = evalueaza_set(intrebari, brute, limbi)
    raspunsuri = {f'Întrebarea {i+1}': ev['raspuns_text'] for i, ev in enumerate(evaluari)}
    note_individuale = [ev['nota'] for ev in evaluari]
    feedback_individual = [ev['feedback'] for ev in evaluari]
    verificare_manuala = any(ev['verificare_manuala'] for ev in evaluari)

    media_finala = round(sum(note_individuale) / len(intrebari), 2) if intrebari else 0
    feedback_general = feedback_general_test(media_finala, verificare_manuala, limbi)

    # Шаг 3: записываем ответы попытки
    with cursor_db() as cur:
        repo.salveaza_raspunsuri(cur, incercare['id'], intrebari, brute, evaluari, feedback_general, limbi)

    return render_template('rezultat_test.html',
                           nume=session['nume'],
                           test_id=test_id,
                           nota=media_finala,
                           feedback_general=feedback_general,
                           note_individuale=note_individuale,
                           feedback_individual=feedback_individual,
                           raspunsuri=raspunsuri,
                           intrebari=intrebari)


@bp.route('/detalii-test-student/<int:test_id>')
def detalii_test_student(test_id):
    if not logat('student'):
        return redirect(url_for('auth.login_page'))

    with cursor_db() as cur:
        test = repo.incarca_test(cur, test_id)
        if not test:
            return "Testul nu a fost găsit", 404
        proprii = repo.lista_raspunsuri(cur, test_id, session['user_id'])

    if not proprii:
        return "Nu ai acces la acest test", 403
    raspuns = proprii[-1]   # последняя отправленная попытка
    bilet = next((b for b in test['bilete'] if b['id'] == raspuns['bilet_id']), None)
    test['raspunsuri'] = proprii   # ответы других студентов в страницу не передаются
    return render_template('detalii_test_student.html', test=test, raspuns=raspuns, bilet=bilet, nume=session['nume'])
