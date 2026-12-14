"""Кабинет студента: доступ к тесту по коду, отправка ответов, просмотр результата (Blueprint «student»)."""
from flask import Blueprint, redirect, render_template, request, session, url_for
import uuid
import json
from datetime import datetime
from psycopg2.extras import RealDictCursor
from db_config import get_db_connection
from incercari import porneste, valideaza_trimitere, secunde_ramase
from intrebari import evalueaza_set, normalizeaza_intrebare, publica_bilet
from intrebari import feedback_general as feedback_general_test

bp = Blueprint('student', __name__)


@bp.route('/student')
def student_dashboard():
    if 'email' not in session or session['rol'] != 'student': 
        return redirect(url_for('auth.login_page'))
    
    email_student = session['email']
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT * FROM tests")
    teste_db = {row['id']: dict(row) for row in cur.fetchall()}
    cur.close()
    conn.close()
    
    teste_student = []
    total_note, numar_note = 0, 0
    for test_id, test in teste_db.items():
        for raspuns in test.get('raspunsuri', []):
            if raspuns.get('email_student') == email_student:
                status = "completat" if raspuns.get('trimis') else "in progres"
                try:
                    data_inchidere = datetime.fromisoformat(test['data_inchidere'].replace('T', ' '))
                    termen = data_inchidere.strftime("%d %B %Y")
                except:
                    termen = "N/A"
                    
                teste_student.append({
                    'id': test_id, 
                    'disciplina': test['disciplina'], 
                    'profesor': test['profesor_nume'], 
                    'status': status, 
                    'nota': raspuns.get('nota'), 
                    'data_trimitere': raspuns.get('data_trimitere'), 
                    'timp_limita': test['timp_limita'], 
                    'cod_acces': test['cod_acces'], 
                    'termen_limita': termen
                })
                if raspuns.get('trimis') and raspuns.get('nota'):
                    total_note += raspuns['nota']
                    numar_note += 1
                break
                
    media_generala = round(total_note / numar_note, 2) if numar_note > 0 else 0
    statistici = {
        'teste_active': len(teste_db) - len(teste_student), 
        'teste_noi': 0, 
        'media_generala': media_generala, 
        'media_luna_curenta': media_generala, 
        'rata_promovare': 0, 
        'total_teste_completate': len(teste_student)
    }
    return render_template('student.html', email=email_student, nume=session['nume'], stats=statistici, teste=teste_student)


@bp.route('/acceseaza-test-page')
def acceseaza_test_page():
    if 'email' not in session or session['rol'] != 'student': 
        return redirect(url_for('auth.login_page'))
    return render_template('acces_test.html', nume=session['nume'])


@bp.route('/acceseaza-test', methods=['POST'])
def acceseaza_test():
    if 'email' not in session or session['rol'] != 'student': 
        return redirect(url_for('auth.login_page'))
    
    cod_acces = request.form['cod_acces'].upper().strip()
    
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT * FROM tests WHERE cod_acces = %s FOR UPDATE", (cod_acces,))
    test = cur.fetchone()
    
    if not test:
        cur.close()
        conn.close()
        return "Cod de acces invalid", 404

    test = dict(test)
    now = datetime.now()
    try:
        data_deschidere = datetime.fromisoformat(test['data_deschidere'].replace('T', ' '))
        data_inchidere = datetime.fromisoformat(test['data_inchidere'].replace('T', ' '))
    except (TypeError, ValueError, KeyError):
        data_deschidere = data_inchidere = None
    if data_deschidere and now < data_deschidere:
        cur.close(); conn.close()
        return "Testul nu este încă disponibil", 400
    if data_inchidere and now > data_inchidere:
        cur.close(); conn.close()
        return "Testul a expirat", 400

    # Попытки и время ведёт сервер: тот же билет и оставшееся время при повторном входе, лимит попыток
    sesiuni = test.get('sesiuni') or {}
    status, incercare = porneste(sesiuni, session['email'], test['bilete'],
                                 test.get('incercari_max') or 1, test.get('timp_limita'), now)
    if status == 'epuizat':
        cur.close(); conn.close()
        return "Ai epuizat numărul de încercări permise pentru acest test. / Вы исчерпали число разрешённых попыток.", 403
    if status == 'nou':
        cur.execute("UPDATE tests SET sesiuni = %s WHERE id = %s", (json.dumps(sesiuni), test['id']))
        conn.commit()
    cur.close()
    conn.close()

    bilet = next(b for b in test['bilete'] if b['id'] == incercare['bilet_id'])
    ramas = max(1, secunde_ramase(incercare, test.get('timp_limita'), now))
    return render_template('afisare_test.html', test=test, bilet=publica_bilet(bilet), test_id=test['id'],
                           nume=session['nume'], ramas_secunde=ramas)


@bp.route('/trimite-raspunsuri', methods=['POST'])
def trimite_raspunsuri():
    if 'email' not in session or session['rol'] != 'student':
        return redirect(url_for('auth.login_page'))
    
    test_id = request.form.get('test_id', '')
    
    # Шаг 1 (короткая блокировка строки теста): есть ли активная попытка и не вышло ли время.
    # Билет берём из записи сервера, а не из формы: подменить его в браузере нельзя.
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT * FROM tests WHERE id = %s FOR UPDATE", (test_id,))
    test = cur.fetchone()
    if not test:
        cur.close(); conn.close()
        return "Testul nu a fost găsit", 404
    test = dict(test)

    sesiuni = test.get('sesiuni') or {}
    ok, motiv, incercare = valideaza_trimitere(sesiuni, session['email'], test.get('timp_limita'), datetime.now())
    if not ok:
        cur.close(); conn.close()
        return motiv, 403
    bilet_id = incercare['bilet_id']
    bilet = next((b for b in test['bilete'] if b['id'] == bilet_id), None)
    if not bilet:
        cur.close(); conn.close()
        return "Biletul nu a fost găsit", 404
    cur.execute("UPDATE tests SET sesiuni = %s WHERE id = %s", (json.dumps(sesiuni), test_id))
    conn.commit()   # попытка отмечена как отправленная: повторная отправка невозможна
    cur.close()
    conn.close()
    
    intrebari = [normalizeaza_intrebare(q) for q in bilet['intrebari']]
    raspunsuri = {}          # читаемые ответы студента (для страниц просмотра)
    raspunsuri_brute = {}    # сырые значения формы
    note_individuale = []
    feedback_individual = []
    verificare_manuala = False

    brute = [request.form.getlist(f'raspuns_{i}') if q['tip'] == 'multiplu' else request.form.get(f'raspuns_{i}', '')
             for i, q in enumerate(intrebari)]
    limbi = bilet.get('limbi')
    for i, ev in enumerate(evalueaza_set(intrebari, brute, limbi)):
        raspunsuri[f'Întrebarea {i+1}'] = ev['raspuns_text']
        raspunsuri_brute[f'Întrebarea {i+1}'] = brute[i]
        note_individuale.append(ev['nota'])
        feedback_individual.append(ev['feedback'])
        verificare_manuala = verificare_manuala or ev['verificare_manuala']

    media_finala = round(sum(note_individuale) / len(intrebari), 2) if intrebari else 0
    feedback_general = feedback_general_test(media_finala, verificare_manuala, limbi)

    raspuns_data = {
        'id': f"raspuns_{uuid.uuid4().hex[:16]}",
        'test_id': test_id,
        'bilet_id': bilet_id,
        'bilet_titlu': bilet['titlu'],
        'email_student': session['email'],
        'nume_student': session['nume'],
        'raspunsuri': raspunsuri,
        'raspunsuri_brute': raspunsuri_brute,
        'data_trimitere': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        'trimis': True,
        'nota': media_finala,
        'note_individuale': note_individuale,
        'feedback_individual': feedback_individual,
        'feedback_general': feedback_general,
        'verificare_manuala': verificare_manuala,
        'corectat_automat': True
    }
    
    # Шаг 3: записываем результат под блокировкой строки, чтобы одновременные отправки не затирали друг друга
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT raspunsuri FROM tests WHERE id = %s FOR UPDATE", (test_id,))
    rand = cur.fetchone()
    raspunsuri_lista = (rand or {}).get('raspunsuri') or []
    if not isinstance(raspunsuri_lista, list): raspunsuri_lista = []
    raspunsuri_lista.append(raspuns_data)
    
    cur.execute("UPDATE tests SET raspunsuri = %s WHERE id = %s", (json.dumps(raspunsuri_lista), test_id))
    conn.commit()
    cur.close()
    conn.close()
    
    return render_template('rezultat_test.html', 
                          nume=session['nume'],
                          test_id=test_id,
                          nota=media_finala,
                          feedback_general=feedback_general,
                          note_individuale=note_individuale,
                          feedback_individual=feedback_individual,
                          raspunsuri=raspunsuri,
                          intrebari=intrebari)


@bp.route('/detalii-test-student/<test_id>')
def detalii_test_student(test_id):
    if 'email' not in session or session['rol'] != 'student':
        return redirect(url_for('auth.login_page'))
    
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT * FROM tests WHERE id = %s", (test_id,))
    test = cur.fetchone()
    cur.close()
    conn.close()
    
    if not test: return "Testul nu a fost găsit", 404
    test = dict(test)
    
    raspuns = None
    for r in test.get('raspunsuri', []):
        if r['email_student'] == session['email']:
            raspuns = r
            break
    
    if not raspuns: return "Nu ai acces la acest test", 403
    
    bilet = None
    for b in test['bilete']:
        if b['id'] == raspuns['bilet_id']:
            bilet = b
            break
    
    return render_template('detalii_test_student.html', test=test, raspuns=raspuns, bilet=bilet, nume=session['nume'])
