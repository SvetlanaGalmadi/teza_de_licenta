"""Кабинет преподавателя: панель, создание/редактирование/удаление тестов, проверка ответов (Blueprint «profesor»)."""
from flask import Blueprint, current_app, redirect, render_template, request, send_file, session, url_for
import os
import random
import string
import uuid
import json
import copy
from datetime import datetime
from werkzeug.utils import secure_filename
from psycopg2.extras import RealDictCursor
from db_config import get_db_connection
from intrebari import genereaza_bilete, valideaza_intrebare, normalizeaza_intrebare
from fisiere import allowed_file, extract_text_from_file

bp = Blueprint('profesor', __name__)


def cod_acces_bilet():
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))


@bp.route('/profesor')
def profesor_dashboard():
    if 'email' not in session or session['rol'] != 'profesor': 
        return redirect(url_for('auth.login_page'))
    
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT * FROM tests WHERE profesor = %s", (session['email'],))
    teste_rows = cur.fetchall()
    
    teste_db = {row['id']: dict(row) for row in teste_rows}
    
    total_teste = len(teste_db)
    teste_active, total_raspunsuri, total_note, numar_note = 0, 0, 0, 0
    azi = datetime.now()
    
    for test in teste_db.values():
        try:
            data_deschidere = datetime.fromisoformat(test['data_deschidere'].replace('T', ' '))
            data_inchidere = datetime.fromisoformat(test['data_inchidere'].replace('T', ' '))
            if data_deschidere <= azi <= data_inchidere: 
                teste_active += 1
        except: pass
        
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
    
    cur.close()
    conn.close()
    return render_template('profesor.html', email=session['email'], nume=session['nume'], teste=teste_db, stats=statistici)


@bp.route('/statistici-avansate')
def statistici_avansate():
    if 'email' not in session or session['rol'] != 'profesor': 
        return redirect(url_for('auth.login_page'))
    
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT * FROM tests WHERE profesor = %s", (session['email'],))
    teste_db = {row['id']: dict(row) for row in cur.fetchall()}
    cur.close()
    conn.close()
    
    return render_template('statistici_avansate.html', nume=session['nume'], email=session['email'], teste=teste_db)


@bp.route('/creaza_test', methods=['GET', 'POST'])
def creaza_test():
    if 'email' not in session or session['rol'] != 'profesor': 
        return redirect(url_for('auth.login_page'))
    
    if request.method == 'POST':
        try:
            disciplina = request.form['disciplina']
            data_deschidere = request.form['data_deschidere']
            data_inchidere = request.form['data_inchidere']
            grupa = request.form['grupa']
            cod_acces = request.form['cod_acces']
            numar_bilete = int(request.form.get('numar_bilete', 5))
            timp_limita = int(request.form.get('timp_limita', 60))
            incercari_max = max(1, min(int(request.form.get('incercari_max', 1) or 1), 10))
            numar_intrebari = int(request.form.get('numar_intrebari', 5))
            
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
                limbi = request.form.getlist('limbi')  # [] = язык файла; ['ro'], ['ru'] или оба = двуязычный тест
                bilete = genereaza_bilete(text, numar_bilete, numar_intrebari, tipuri, cod_acces_fn=cod_acces_bilet, limbi=limbi)
                
                test_id = f"test_{uuid.uuid4().hex[:16]}"
                
                conn = get_db_connection()
                cur = conn.cursor()
                cur.execute("""
                    INSERT INTO tests (id, disciplina, data_deschidere, data_inchidere, grupa, cod_acces, timp_limita, profesor, profesor_nume, bilete, fisier_sursa, data_creare, raspunsuri, incercari_max)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (
                    test_id, disciplina, data_deschidere, data_inchidere, grupa, cod_acces, timp_limita, 
                    session['email'], session['nume'], json.dumps(bilete), saved_filename, 
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"), json.dumps([]), incercari_max
                ))
                conn.commit()
                cur.close()
                conn.close()
                
                return redirect(url_for('profesor.test_creat_succes', test_id=test_id))
            return "Format fișier nepermis", 400
        except ValueError as e:
            return str(e), 400
        except Exception as e: 
            import traceback
            traceback.print_exc()  # полная трассировка ошибки появится в терминале
            return f"Eroare: {str(e)}", 500
    
    return render_template('creaza_test.html', nume=session['nume'])


@bp.route('/test_creat_succes/<test_id>')
def test_creat_succes(test_id):
    if 'email' not in session or session['rol'] != 'profesor': 
        return redirect(url_for('auth.login_page'))
    
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT * FROM tests WHERE id = %s", (test_id,))
    test = cur.fetchone()
    cur.close()
    conn.close()
    
    if test and test['profesor'] == session['email']:
        return render_template('test_success.html', test=dict(test), test_id=test_id, nume=session['nume'])
    return "Testul nu a fost găsit", 404


@bp.route('/detalii-test/<test_id>')
def detalii_test(test_id):
    if 'email' not in session or session['rol'] != 'profesor': 
        return redirect(url_for('auth.login_page'))
        
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT * FROM tests WHERE id = %s", (test_id,))
    test = cur.fetchone()
    cur.close()
    conn.close()
    
    if not test or test['profesor'] != session['email']: return "Testul nu a fost găsit", 404
    test = dict(test)
    
    total_studenti = len(test.get('raspunsuri', []))
    total_trimise = len([r for r in test.get('raspunsuri', []) if r.get('trimis')])
    note = [r.get('nota', 0) for r in test.get('raspunsuri', []) if r.get('nota') is not None]
    medie = round(sum(note) / len(note), 2) if note else 0
    statistici = {'total_studenti_accesat': total_studenti, 'total_trimise': total_trimise, 'medie': medie}
    
    return render_template('detalii_test.html', test=test, test_id=test_id, statistici=statistici, raspunsuri_lista=test.get('raspunsuri', []), nume=session['nume'])


@bp.route('/sterge-test/<test_id>', methods=['POST'])
def sterge_test(test_id):
    if 'email' not in session or session['rol'] != 'profesor': 
        return redirect(url_for('auth.login_page'))
        
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT fisier_sursa, profesor FROM tests WHERE id = %s", (test_id,))
    test = cur.fetchone()
    
    if test and test['profesor'] == session['email']:
        if test['fisier_sursa']:
            fp = os.path.join(current_app.config['UPLOAD_FOLDER'], test['fisier_sursa'])
            if os.path.exists(fp): os.remove(fp)
            
        cur.execute("DELETE FROM tests WHERE id = %s", (test_id,))
        conn.commit()
        cur.close()
        conn.close()
        return redirect(url_for('profesor.profesor_dashboard'))
        
    cur.close()
    conn.close()
    return "Testul nu a fost găsit", 404


@bp.route('/corecteaza-raspuns/<raspuns_id>')
def corecteaza_raspuns(raspuns_id):
    if 'email' not in session or session['rol'] != 'profesor': 
        return redirect(url_for('auth.login_page'))
        
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT * FROM tests WHERE profesor = %s", (session['email'],))
    for row in cur.fetchall():
        test = dict(row)
        for raspuns in test.get('raspunsuri', []):
            if raspuns['id'] == raspuns_id:
                cur.close()
                conn.close()
                bilet = next((b for b in test['bilete'] if b['id'] == raspuns.get('bilet_id')), None)
                return render_template('corecteaza.html', test=test, raspuns=raspuns, bilet=bilet, test_id=test['id'], nume=session['nume'])
                
    cur.close()
    conn.close()
    return "Răspunsul nu a fost găsit", 404


@bp.route('/salveaza-corectare/<raspuns_id>', methods=['POST'])
def salveaza_corectare(raspuns_id):
    if 'email' not in session or session['rol'] != 'profesor': 
        return redirect(url_for('auth.login_page'))
        
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT * FROM tests WHERE profesor = %s", (session['email'],))
    
    for row in cur.fetchall():
        test = dict(row)
        raspunsuri_lista = test.get('raspunsuri', [])
        updated = False
        
        for raspuns in raspunsuri_lista:
            if raspuns['id'] == raspuns_id:
                note_individuale = [float(request.form[f'nota_{i}']) for i in range(len(raspuns.get('raspunsuri', {}))) if f'nota_{i}' in request.form]
                media_noua = round(sum(note_individuale) / len(note_individuale), 2) if note_individuale else 0
                raspuns['nota'] = media_noua
                raspuns['note_individuale'] = note_individuale
                raspuns['feedback_individual'] = [request.form.get(f'feedback_{i}', '') for i in range(len(note_individuale))]
                raspuns['feedback_general'] = request.form.get('feedback_general', '')
                raspuns['feedback'] = {'feedback_general': raspuns['feedback_general']}
                raspuns['verificare_manuala'] = False
                raspuns['corectat_automat'] = False
                updated = True
                break
                
        if updated:
            cur.execute("UPDATE tests SET raspunsuri = %s WHERE id = %s", (json.dumps(raspunsuri_lista), test['id']))
            conn.commit()
            cur.close()
            conn.close()
            return redirect(url_for('profesor.detalii_test', test_id=test['id']))
            
    cur.close()
    conn.close()
    return "Răspunsul nu a fost găsit", 404


@bp.route('/raspunsuri-corecte/<test_id>')
def raspunsuri_corecte(test_id):
    if 'email' not in session or session['rol'] != 'profesor': 
        return redirect(url_for('auth.login_page'))
        
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT * FROM tests WHERE id = %s", (test_id,))
    test = cur.fetchone()
    cur.close()
    conn.close()
    
    if test and test['profesor'] == session['email']:
        return render_template('raspuns_corect.html', test=dict(test), test_id=test_id, nume=session['nume'])
    return "Testul nu a fost găsit", 404


@bp.route('/vezi-document/<test_id>')
def vezi_document(test_id):
    if 'email' not in session or session['rol'] != 'profesor':
        return redirect(url_for('auth.login_page'))
    
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT fisier_sursa, profesor FROM tests WHERE id = %s", (test_id,))
    test = cur.fetchone()
    cur.close()
    conn.close()
    
    if not test or test['profesor'] != session['email']: return "Testul nu a fost găsit", 404
    if not test['fisier_sursa']: return "Documentul nu a fost găsit", 404
    
    filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], test['fisier_sursa'])
    if not os.path.exists(filepath): return "Fișierul nu mai există pe server.", 404
    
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


@bp.route('/editeaza-test/<test_id>', methods=['GET', 'POST'])
def editeaza_test(test_id):
    if 'email' not in session or session['rol'] != 'profesor':
        return redirect(url_for('auth.login_page'))

    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT * FROM tests WHERE id = %s FOR UPDATE", (test_id,))
    test = cur.fetchone()
    if not test or test['profesor'] != session['email']:
        cur.close(); conn.close()
        return "Testul nu a fost găsit", 404
    test = dict(test)
    # После начала тестирования вопросы менять нельзя: ответы студентов привязаны к ним
    blocat = bool(test.get('raspunsuri') or test.get('sesiuni'))
    eroare = None

    if request.method == 'POST':
        if blocat:
            cur.close(); conn.close()
            return "Testul nu mai poate fi modificat: studenții l-au început. / Тест уже начат студентами, вопросы менять нельзя.", 403
        try:
            bilete_noi = _citeste_bilete_din_formular(request.form, copy.deepcopy(test['bilete']))
        except ValueError as e:
            eroare = str(e)
        else:
            cur.execute("UPDATE tests SET bilete = %s WHERE id = %s", (json.dumps(bilete_noi), test_id))
            conn.commit()
            cur.close(); conn.close()
            return redirect(url_for('profesor.raspunsuri_corecte', test_id=test_id))

    cur.close()
    conn.close()
    return render_template('editeaza_test.html', test=test, test_id=test_id, nume=session['nume'], blocat=blocat, eroare=eroare)
