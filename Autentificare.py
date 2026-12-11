from flask import Flask, render_template, request, redirect, url_for, session, send_from_directory, flash, send_file
import os
import random
import secrets
import string
import uuid
from datetime import datetime
from werkzeug.utils import secure_filename
from markupsafe import escape
from flask_wtf.csrf import CSRFProtect, CSRFError
import PyPDF2
import docx
import json
import requests
import psycopg2
from psycopg2.extras import RealDictCursor
from werkzeug.security import generate_password_hash, check_password_hash
from db_config import get_db_connection
import copy
from incercari import porneste, valideaza_trimitere, secunde_ramase
from intrebari import (genereaza_bilete, evalueaza_set, valideaza_intrebare, normalizeaza_intrebare, publica_bilet,
                       text_raspuns_corect, feedback_general as feedback_general_test, TIPURI, msg)

# Configurare aplicație
app = Flask(__name__, static_folder='static', template_folder='templates')
# Функции для шаблонов: nq() приводит вопрос (в т.ч. из старых тестов) к единому формату
app.jinja_env.globals.update(nq=normalizeaza_intrebare, rc=text_raspuns_corect, tipuri_ro=TIPURI, msg=msg)
def _cheie_secreta():
    """SECRET_KEY из переменной окружения; если не задан - создаётся один раз и хранится в файле .secret_key
    (он в .gitignore, поэтому в репозиторий не попадает)."""
    k = os.environ.get('SECRET_KEY', '').strip()
    if k:
        return k
    cale = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.secret_key')
    try:
        with open(cale, encoding='utf-8') as f:
            k = f.read().strip()
        if k:
            return k
    except OSError:
        pass
    k = secrets.token_hex(32)
    try:
        with open(cale, 'w', encoding='utf-8') as f:
            f.write(k)
    except OSError:
        pass
    return k


app.secret_key = _cheie_secreta()
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
# Токен CSRF живёт, пока жива сессия: студент может решать тест дольше часа и не должен потерять ответы
app.config['WTF_CSRF_TIME_LIMIT'] = None
csrf = CSRFProtect(app)


@app.errorhandler(CSRFError)
def eroare_csrf(e):
    return ("Sesiunea a expirat sau cererea nu este validă. Reîncărcați pagina și încercați din nou. / "
            "Сессия истекла или запрос недействителен. Обновите страницу и повторите."), 400


def esc(valoare):
    """Экранирование значений, которые вставляются в HTML-строки (экспорт в PDF)."""
    return str(escape(valoare))


UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'txt', 'pdf', 'doc', 'docx'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ========== ФУНКЦИИ АДМИНИСТРАТОРА (БАЗА ДАННЫХ) ==========
def init_db():
    """Создает таблицы, если их нет (для надежности)"""
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        email VARCHAR(120) PRIMARY KEY,
        nume VARCHAR(100) NOT NULL,
        parola VARCHAR(255) NOT NULL,
        rol VARCHAR(20) NOT NULL
    );
    """)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS tests (
        id VARCHAR(50) PRIMARY KEY,
        disciplina VARCHAR(100) NOT NULL,
        data_deschidere VARCHAR(50),
        data_inchidere VARCHAR(50),
        grupa VARCHAR(50),
        cod_acces VARCHAR(20) UNIQUE NOT NULL,
        timp_limita INTEGER,
        profesor VARCHAR(120),
        profesor_nume VARCHAR(100),
        bilete JSONB NOT NULL,
        fisier_sursa VARCHAR(255),
        data_creare VARCHAR(50),
        raspunsuri JSONB DEFAULT '[]'::jsonb,
        incercari_max INTEGER DEFAULT 1,
        sesiuni JSONB DEFAULT '{}'::jsonb
    );
    """)
    # Миграция: хеш пароля длиннее 100 символов
    cur.execute("ALTER TABLE users ALTER COLUMN parola TYPE VARCHAR(255);")
    cur.execute("ALTER TABLE tests ADD COLUMN IF NOT EXISTS incercari_max INTEGER DEFAULT 1;")
    cur.execute("ALTER TABLE tests ADD COLUMN IF NOT EXISTS sesiuni JSONB DEFAULT '{}'::jsonb;")
    conn.commit()
    cur.close()
    conn.close()

init_db()

# ========== ФУНКЦИИ АДМИНИСТРАТОРА (ФАЙЛЫ) ==========
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def extract_text_from_file(filepath):
    ext = filepath.rsplit('.', 1)[-1].lower()
    try:
        if ext == 'txt':
            with open(filepath, 'r', encoding='utf-8') as f:
                return f.read()
        elif ext == 'pdf':
            text = ""
            with open(filepath, 'rb') as f:
                pdf_reader = PyPDF2.PdfReader(f)
                for page in pdf_reader.pages:
                    text += page.extract_text()
            return text
        elif ext in ['doc', 'docx']:
            doc = docx.Document(filepath)
            return '\n'.join([paragraph.text for paragraph in doc.paragraphs])
    except Exception as e:
        print(f"Eroare la extragerea textului: {e}")
        return ""
    return ""

# ========== ГЕНЕРАЦИЯ БИЛЕТОВ: см. intrebari.py ==========
def cod_acces_bilet():
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))

# ========== RUTE ==========
@app.route('/')
def home():
    return send_from_directory('Page', 'Home.html')

@app.route('/login')
def login_page():
    return render_template('login.html')

@app.route('/login', methods=['POST'])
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
        return redirect(url_for('profesor_dashboard' if rol == 'profesor' else 'student_dashboard'))

    return render_template('login.html', error='Email sau parolă incorectă!')

@app.route('/register')
def register_page():
    return render_template('register.html')

@app.route('/register', methods=['POST'])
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
            return redirect(url_for('login_page'))
        cur.close()
        conn.close()
    
    return redirect(url_for('register_page'))

@app.route('/profesor')
def profesor_dashboard():
    if 'email' not in session or session['rol'] != 'profesor': 
        return redirect(url_for('login_page'))
    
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

@app.route('/statistici-avansate')
def statistici_avansate():
    if 'email' not in session or session['rol'] != 'profesor': 
        return redirect(url_for('login_page'))
    
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT * FROM tests WHERE profesor = %s", (session['email'],))
    teste_db = {row['id']: dict(row) for row in cur.fetchall()}
    cur.close()
    conn.close()
    
    return render_template('statistici_avansate.html', nume=session['nume'], email=session['email'], teste=teste_db)

@app.route('/student')
def student_dashboard():
    if 'email' not in session or session['rol'] != 'student': 
        return redirect(url_for('login_page'))
    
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

@app.route('/creaza_test', methods=['GET', 'POST'])
def creaza_test():
    if 'email' not in session or session['rol'] != 'profesor': 
        return redirect(url_for('login_page'))
    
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
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], saved_filename)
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
                
                return redirect(url_for('test_creat_succes', test_id=test_id))
            return "Format fișier nepermis", 400
        except ValueError as e:
            return str(e), 400
        except Exception as e: 
            import traceback
            traceback.print_exc()  # полная трассировка ошибки появится в терминале
            return f"Eroare: {str(e)}", 500
    
    return render_template('creaza_test.html', nume=session['nume'])

@app.route('/test_creat_succes/<test_id>')
def test_creat_succes(test_id):
    if 'email' not in session or session['rol'] != 'profesor': 
        return redirect(url_for('login_page'))
    
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT * FROM tests WHERE id = %s", (test_id,))
    test = cur.fetchone()
    cur.close()
    conn.close()
    
    if test and test['profesor'] == session['email']:
        return render_template('test_success.html', test=dict(test), test_id=test_id, nume=session['nume'])
    return "Testul nu a fost găsit", 404

@app.route('/acceseaza-test-page')
def acceseaza_test_page():
    if 'email' not in session or session['rol'] != 'student': 
        return redirect(url_for('login_page'))
    return render_template('acces_test.html', nume=session['nume'])

@app.route('/acceseaza-test', methods=['POST'])
def acceseaza_test():
    if 'email' not in session or session['rol'] != 'student': 
        return redirect(url_for('login_page'))
    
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

def get_feedback_by_grade(nota):
    if nota >= 9.5: return "🌟 Foarte bine! Răspunsul este complet, clar și bine structurat. Ai acoperit toate cerințele."
    elif nota >= 8.5: return "👍 Bine! Răspunsul este corect, dar lipsește un detaliu sau un exemplu suplimentar."
    elif nota >= 7.5: return "📝 Acceptabil! Ai răspuns la întrebare, dar formularea este incompletă sau parțial dezvoltată."
    elif nota >= 6.5: return "⚠️ Parțial corect! Ideea principală este prezentă, dar răspunsul e fragmentat sau lipsesc elemente esențiale."
    elif nota >= 5.5: return "📌 Minim! Răspunsul atinge subiectul, dar nu explică suficient și nu respectă cerința complet."
    else: return "❌ Insuficient! Răspunsul este greșit, incoerent sau nu răspunde la întrebare."

@app.route('/trimite-raspunsuri', methods=['POST'])
def trimite_raspunsuri():
    if 'email' not in session or session['rol'] != 'student':
        return redirect(url_for('login_page'))
    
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

@app.route('/detalii-test-student/<test_id>')
def detalii_test_student(test_id):
    if 'email' not in session or session['rol'] != 'student':
        return redirect(url_for('login_page'))
    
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

@app.route('/detalii-test/<test_id>')
def detalii_test(test_id):
    if 'email' not in session or session['rol'] != 'profesor': 
        return redirect(url_for('login_page'))
        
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

@app.route('/sterge-test/<test_id>', methods=['POST'])
def sterge_test(test_id):
    if 'email' not in session or session['rol'] != 'profesor': 
        return redirect(url_for('login_page'))
        
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT fisier_sursa, profesor FROM tests WHERE id = %s", (test_id,))
    test = cur.fetchone()
    
    if test and test['profesor'] == session['email']:
        if test['fisier_sursa']:
            fp = os.path.join(app.config['UPLOAD_FOLDER'], test['fisier_sursa'])
            if os.path.exists(fp): os.remove(fp)
            
        cur.execute("DELETE FROM tests WHERE id = %s", (test_id,))
        conn.commit()
        cur.close()
        conn.close()
        return redirect(url_for('profesor_dashboard'))
        
    cur.close()
    conn.close()
    return "Testul nu a fost găsit", 404

@app.route('/corecteaza-raspuns/<raspuns_id>')
def corecteaza_raspuns(raspuns_id):
    if 'email' not in session or session['rol'] != 'profesor': 
        return redirect(url_for('login_page'))
        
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

@app.route('/salveaza-corectare/<raspuns_id>', methods=['POST'])
def salveaza_corectare(raspuns_id):
    if 'email' not in session or session['rol'] != 'profesor': 
        return redirect(url_for('login_page'))
        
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
            return redirect(url_for('detalii_test', test_id=test['id']))
            
    cur.close()
    conn.close()
    return "Răspunsul nu a fost găsit", 404

@app.route('/raspunsuri-corecte/<test_id>')
def raspunsuri_corecte(test_id):
    if 'email' not in session or session['rol'] != 'profesor': 
        return redirect(url_for('login_page'))
        
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT * FROM tests WHERE id = %s", (test_id,))
    test = cur.fetchone()
    cur.close()
    conn.close()
    
    if test and test['profesor'] == session['email']:
        return render_template('raspuns_corect.html', test=dict(test), test_id=test_id, nume=session['nume'])
    return "Testul nu a fost găsit", 404

@app.route('/vezi-document/<test_id>')
def vezi_document(test_id):
    if 'email' not in session or session['rol'] != 'profesor':
        return redirect(url_for('login_page'))
    
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT fisier_sursa, profesor FROM tests WHERE id = %s", (test_id,))
    test = cur.fetchone()
    cur.close()
    conn.close()
    
    if not test or test['profesor'] != session['email']: return "Testul nu a fost găsit", 404
    if not test['fisier_sursa']: return "Documentul nu a fost găsit", 404
    
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], test['fisier_sursa'])
    if not os.path.exists(filepath): return f"Fișierul nu mai există pe server.", 404
    
    return send_file(filepath, as_attachment=False)

# ========== ЭКСПОРТ В PDF (ОСТАЛОСЬ БЕЗ ИЗМЕНЕНИЙ, ТОЛЬКО ДОБАВЛЕНЫ ЗАПРОСЫ К БД) ==========
@app.route('/exporta-bilete-pdf/<test_id>')
def exporta_bilete_pdf(test_id):
    if 'email' not in session or session['rol'] != 'profesor':
        return redirect(url_for('login_page'))
        
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT * FROM tests WHERE id = %s", (test_id,))
    test = cur.fetchone()
    cur.close()
    conn.close()
    
    if not test or test['profesor'] != session['email']: return "Testul nu a fost găsit", 404
    test = dict(test)
    
    html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>Bilete - {esc(test['disciplina'])}</title>
    <style>
        body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; margin: 40px; line-height: 1.6; color: #333; }}
        h1 {{ color: #8b5e3c; text-align: center; margin-bottom: 20px; font-size: 28px; border-bottom: 3px solid #d9b382; display: inline-block; width: auto; padding-bottom: 10px; }}
        .header {{ text-align: center; margin-bottom: 30px; }}
        .info {{ background: #fcf9f5; padding: 15px; border-radius: 10px; margin: 20px 0; border-left: 4px solid #d9b382; }}
        .info p {{ margin: 5px 0; }}
        h2 {{ color: #d9b382; border-bottom: 2px solid #d9b382; padding-bottom: 8px; margin-top: 30px; margin-bottom: 15px; }}
        .bilet {{ background: white; border-radius: 12px; padding: 20px; margin-bottom: 25px; page-break-inside: avoid; border: 1px solid #e0d5c8; box-shadow: 0 2px 5px rgba(0,0,0,0.05); }}
        .bilet-header {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 15px; padding-bottom: 10px; border-bottom: 2px solid #d9b382; }}
        .bilet-header h3 {{ margin: 0; color: #8b5e3c; font-size: 18px; }}
        .bilet-cod {{ background: #f0e0d0; padding: 4px 12px; border-radius: 20px; font-size: 12px; font-weight: bold; color: #8b5e3c; }}
        .intrebari {{ margin-top: 15px; }}
        .intrebare {{ margin: 12px 0; padding-left: 20px; }}
        .intrebare-numar {{ font-weight: bold; color: #d9b382; margin-right: 10px; }}
        .intrebare-text {{ color: #4a3729; }}
        .footer {{ text-align: center; margin-top: 50px; padding-top: 20px; font-size: 12px; color: #999; border-top: 1px solid #ecd9c5; }}
        .no-print {{ text-align: center; margin-bottom: 20px; }}
        .btn {{ background: #d9b382; color: white; border: none; padding: 10px 25px; border-radius: 30px; cursor: pointer; margin: 0 10px; font-size: 14px; font-weight: bold; }}
        .btn:hover {{ background: #c49a6c; }}
        @media print {{ .no-print {{ display: none; }} .bilet {{ page-break-inside: avoid; }} }}
    </style>
</head>
<body>
    <div class="no-print" style="text-align: center; margin-bottom: 20px;">
        <button class="btn" onclick="window.print()">🖨️ Imprimarea </button>
        <button class="btn" onclick="window.history.back()">◀ Înapoi</button>
    </div>
    <div class="header"><h1>📚 Bilete de examen</h1></div>
    <div class="info">
        <p><strong>📖 Disciplina:</strong> {esc(test['disciplina'])}</p>
        <p><strong>👥 Grupa:</strong> {esc(test['grupa'])}</p>
        <p><strong>🔑 Cod acces:</strong> <code style="background: #f0e0d0; padding: 3px 8px; border-radius: 5px;">{esc(test['cod_acces'])}</code></p>
        <p><strong>⏱️ Timp limită:</strong> {test['timp_limita']} minute</p>
        <p><strong>📅 Data generării:</strong> {datetime.now().strftime('%d.%m.%Y %H:%M')}</p>
    </div>
    <hr>
    """
    
    for idx, bilet in enumerate(test['bilete'], 1):
        html += f"""
    <div class="bilet">
        <div class="bilet-header"><h3>🎫 Biletul {idx}</h3><span class="bilet-cod">Cod: {esc(bilet['cod_acces'])}</span></div>
        <div class="intrebari">
        """
        if bilet.get('intrebari'):
            for i, intrebare in enumerate(bilet['intrebari'], 1):
                nq_ = normalizeaza_intrebare(intrebare)
                opt_html = ''.join(f'<div style="margin-left:30px;">{"ABCDEF"[k]}) {esc(o)}</div>' for k, o in enumerate(nq_['optiuni']))
                if nq_['tip'] == 'adevarat_fals':
                    opt_html = f'<div style="margin-left:30px;">☐ {msg("adevarat", bilet.get("limbi"))} &nbsp;&nbsp; ☐ {msg("fals", bilet.get("limbi"))}</div>'
                html += f'<div class="intrebare"><span class="intrebare-numar">{i}.</span><span class="intrebare-text">{esc(nq_["text"])}</span>{opt_html}</div>'
        else:
            html += '<p style="color: #999; font-style: italic;">Nu există întrebări pentru acest bilet.</p>'
        html += "</div></div>"
    
    html += f"""
    <div class="footer"><p>Document generat automat de platforma AcademIQ</p><p>© 2024 AcademIQ - Platformă educațională</p></div>
</body></html>
    """
    return html

@app.route('/exporta-raspunsuri-pdf/<test_id>')
def exporta_raspunsuri_pdf(test_id):
    if 'email' not in session or session['rol'] != 'profesor':
        return redirect(url_for('login_page'))
    
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT * FROM tests WHERE id = %s", (test_id,))
    test = cur.fetchone()
    cur.close()
    conn.close()
    
    if not test or test['profesor'] != session['email']: return "Testul nu a fost găsit", 404
    test = dict(test)
    
    html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>Răspunsuri - {esc(test['disciplina'])}</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 40px; line-height: 1.6; }}
        h1 {{ color: #8b5e3c; text-align: center; margin-bottom: 20px; }}
        h2 {{ color: #d9b382; border-bottom: 2px solid #d9b382; padding-bottom: 10px; margin-top: 30px; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 20px; margin-bottom: 30px; }}
        th, td {{ border: 1px solid #ddd; padding: 12px; text-align: left; vertical-align: top; }}
        th {{ background: #fcf3e9; color: #8b5e3c; font-weight: bold; }}
        tr:nth-child(even) {{ background: #f9f9f9; }}
        .nota {{ font-weight: bold; color: #27ae60; text-align: center; }}
        .footer {{ text-align: center; margin-top: 50px; font-size: 12px; color: #999; border-top: 1px solid #ddd; padding-top: 20px; }}
        .no-print {{ text-align: center; margin-bottom: 20px; }}
        .btn {{ background: #d9b382; color: white; border: none; padding: 10px 20px; border-radius: 30px; cursor: pointer; margin: 0 10px; font-size: 14px; }}
        .btn:hover {{ background: #c49a6c; }}
        @media print {{ .no-print {{ display: none; }} }}
    </style>
</head>
<body>
    <div class="no-print" style="text-align: center; margin-bottom: 20px;">
        <button class="btn" onclick="window.print()">🖨️ Imprimarea </button>
        <button class="btn" onclick="window.history.back()">◀ Înapoi</button>
    </div>
    <h1>📊 Răspunsurile studenților</h1>
    <p><strong>Test:</strong> {esc(test['disciplina'])} | <strong>Grupa:</strong> {esc(test['grupa'])}</p>
    <p><strong>Data generării:</strong> {datetime.now().strftime('%d.%m.%Y %H:%M')}</p>
    <p><strong>Total răspunsuri:</strong> {len(test.get('raspunsuri', []))}</p>
    <hr>
    """
    
    if test.get('raspunsuri'):
        html += """
        <table>
            <thead>
                <tr><th>Nr.</th><th>Student</th><th>Email</th><th>Bilet</th><th>Data trimitere</th><th>Nota</th></tr>
            </thead>
            <tbody>
        """
        for idx, r in enumerate(test.get('raspunsuri', []), 1):
            html += f"""
                <tr>
                    <td style="text-align: center;">{idx}</td>
                    <td>{esc(r.get('nume_student', 'N/A'))}</td>
                    <td>{esc(r.get('email_student', 'N/A'))}</td>
                    <td>{esc(r.get('bilet_titlu', 'N/A'))}</td>
                    <td>{esc(r.get('data_trimitere', 'N/A'))}</td>
                    <td class="nota" style="text-align: center;">{esc(r.get('nota', 'N/A'))}</td>
                </tr>
            """
        html += "</tbody></table>"
        
        note = [r.get('nota', 0) for r in test.get('raspunsuri', []) if r.get('nota')]
        if note:
            media = sum(note) / len(note)
            html += f"""
            <div style="margin-top: 30px; padding: 15px; background: #fcf9f5; border-radius: 10px;">
                <h3>📈 Statistici</h3>
                <p><strong>Media notelor:</strong> {media:.2f}</p>
                <p><strong>Nota maximă:</strong> {max(note):.2f}</p>
                <p><strong>Nota minimă:</strong> {min(note):.2f}</p>
                <p><strong>Total studenți:</strong> {len(note)}</p>
            </div>
            """
    else:
        html += '<p style="text-align: center; padding: 40px;">📭 Nu există încă răspunsuri pentru acest test.</p>'
    
    html += """
        <div class="footer"><p>Document generat automat de platforma AcademIQ</p><p>© 2024 AcademIQ - Platformă educațională</p></div>
    </body></html>
    """
    return html

# ========== РЕДАКТИРОВАНИЕ ВОПРОСОВ ПРЕПОДАВАТЕЛЕМ ==========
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


@app.route('/editeaza-test/<test_id>', methods=['GET', 'POST'])
def editeaza_test(test_id):
    if 'email' not in session or session['rol'] != 'profesor':
        return redirect(url_for('login_page'))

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
            return redirect(url_for('raspunsuri_corecte', test_id=test_id))

    cur.close()
    conn.close()
    return render_template('editeaza_test.html', test=test, test_id=test_id, nume=session['nume'], blocat=blocat, eroare=eroare)


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login_page'))

if __name__ == '__main__':
    print("=" * 50)
    print("🚀 Aplicație AcademIQ cu PostgreSQL pornită!")
    print("📍 Accesează: http://127.0.0.1:5000")
    print("=" * 50)
    app.run(debug=os.environ.get('FLASK_DEBUG', '0') == '1')