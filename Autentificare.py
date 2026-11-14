from flask import Flask, render_template, request, redirect, url_for, session, send_from_directory, flash, send_file
import os
import random
import string
from datetime import datetime
from werkzeug.utils import secure_filename
import PyPDF2
import docx
import json
import requests

# ========== BAZA DE DATE UTILIZATORI ==========
users_db = {} 

# ========== FUNCȚII PENTRU SALVARE UTILIZATORI ==========
USER_DATA_FILE = 'users.json'

def salveaza_utilizatori():
    try:
        with open(USER_DATA_FILE, 'w', encoding='utf-8') as f:
            json.dump(users_db, f, ensure_ascii=False, indent=4)
        print(f"✅ Utilizatori salvați în {USER_DATA_FILE}")
    except Exception as e:
        print(f"❌ Eroare la salvare utilizatori: {e}")

def incarca_utilizatori():
    global users_db
    try:
        if os.path.exists(USER_DATA_FILE):
            with open(USER_DATA_FILE, 'r', encoding='utf-8') as f:
                users_db = json.load(f)
            print(f"✅ Utilizatori încărcați din {USER_DATA_FILE}: {len(users_db)} utilizatori")
        else:
            users_db = {}
            salveaza_utilizatori()
    except Exception as e:
        print(f"❌ Eroare la încărcare utilizatori: {e}")
        users_db = {}

# ========== FUNCȚII PENTRU SALVARE DATE ==========
DATA_FILE = 'teste.json'

def salveaza_teste():
    try:
        with open(DATA_FILE, 'w', encoding='utf-8') as f:
            json.dump(teste_db, f, ensure_ascii=False, indent=4)
        print(f"✅ Teste salvate în {DATA_FILE}")
    except Exception as e:
        print(f"❌ Eroare la salvare: {e}")

def incarca_teste():
    global teste_db
    try:
        if os.path.exists(DATA_FILE):
            with open(DATA_FILE, 'r', encoding='utf-8') as f:
                teste_db = json.load(f)
            print(f"✅ Teste încărcate din {DATA_FILE}: {len(teste_db)} teste")
        else:
            print(f"📁 Fișierul {DATA_FILE} nu există, pornim cu dicționar gol")
            teste_db = {}
    except Exception as e:
        print(f"❌ Eroare la încărcare: {e}")
        teste_db = {}

incarca_teste()
incarca_utilizatori()

# Configurare aplicație
app = Flask(__name__, static_folder='static', template_folder='templates')
app.secret_key = 'cheie_secreta_123'

UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'txt', 'pdf', 'doc', 'docx'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ========== FUNCȚII AJUTĂTOARE ==========
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def extract_text_from_file(filepath):
    ext = filepath.rsplit('.', 1)[1].lower()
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

# ========== FUNCȚII PENTRU GENERARE BILETE ==========
def generate_tickets_with_pollinations(text, numar_bilete, numar_intrebari=5):
    """Generează bilete folosind AI cu întrebări complete"""
    try:
        numar_bilete = int(numar_bilete)
        numar_intrebari = int(numar_intrebari)
        text_limitat = text[:2000] if len(text) > 2000 else text
        
        prompt = f"""
        Pe baza acestui text:
        {text_limitat}
        
        Generează {numar_bilete} bilete de examen DIFERITE.
        Fiecare bilet trebuie să aibă {numar_intrebari} întrebări UNICE.
        
        REGULI:
        1. Întrebările trebuie să fie COMPLETE (fraze întregi, nu tăiate)
        2. Fiecare întrebare trebuie să se termine cu semnul întrebării "?"
        3. Nu repeta aceleași întrebări în bilete diferite
        4. Întrebările trebuie să fie CLARE și CONCISE
        
        FORMAT JSON:
        [
            {{
                "titlu": "Biletul 1",
                "intrebari": [
                    "Întrebarea completă 1?",
                    "Întrebarea completă 2?",
                    "Întrebarea completă 3?"
                ]
            }}
        ]
        """
        
        response = requests.post(
            "https://text.pollinations.ai/",
            json={
                "messages": [{"role": "user", "content": prompt}],
                "model": "openai",
                "temperature": 0.5,
                "max_tokens": 2500
            },
            timeout=45
        )
        
        if response.status_code == 200:
            data = response.json()
            if isinstance(data, dict) and 'choices' in data:
                raspuns_text = data['choices'][0].get('message', {}).get('content', '')
            else:
                raspuns_text = str(data)
            
            # Curăță răspunsul
            raspuns_curatat = raspuns_text.strip()
            if raspuns_curatat.startswith('```json'):
                raspuns_curatat = raspuns_curatat[7:]
            if raspuns_curatat.startswith('```'):
                raspuns_curatat = raspuns_curatat[3:]
            if raspuns_curatat.endswith('```'):
                raspuns_curatat = raspuns_curatat[:-3]
            
            bilete = json.loads(raspuns_curatat)
            if not isinstance(bilete, list):
                bilete = [bilete]
            
            for i, b in enumerate(bilete):
                b['id'] = f'ticket_{i+1}'
                b['cod_acces'] = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
                if 'intrebari' not in b:
                    b['intrebari'] = []
            
            print(f"✅ AI: {len(bilete)} bilete generate")
            return bilete
            
    except Exception as e:
        print(f"⚠️ AI error: {e}")
    
    return generate_tickets_fallback(text, numar_bilete, numar_intrebari)

def generate_tickets_fallback(text, numar_bilete, numar_intrebari=5):
    """Generează bilete cu întrebări UNICE și COMPLETE"""
    bilete = []
    
    # Curăță textul și extrage propoziții complete
    text = text.replace('\n', ' ').replace('\r', ' ')
    
    # Extrage propoziții complete (minim 60 caractere, maxim 200)
    propozitii = []
    for prop in text.split('.'):
        prop = prop.strip()
        if 60 < len(prop) < 200:
            propozitii.append(prop)
        elif len(prop) >= 200:
            # Împarte propozițiile prea lungi
            parts = [prop[i:i+150] for i in range(0, len(prop), 150)]
            propozitii.extend(parts[:3])
    
    # Dacă nu sunt suficiente, folosește întrebări generale
    if len(propozitii) < numar_intrebari * numar_bilete:
        intrebari_generale = [
            "Care sunt componentele principale ale unui calculator și ce rol are fiecare?",
            "Explicați diferența dintre hardware și software, oferind exemple pentru fiecare.",
            "Ce este un sistem de operare și care sunt funcțiile sale principale?",
            "Descrieți evoluția calculatoarelor de la primele mașini până în prezent.",
            "Ce este o rețea de calculatoare și ce tipuri de rețele cunoașteți?",
            "Explicați conceptul de securitate informatică și de ce este important.",
            "Ce este o bază de date și cum este utilizată în aplicații practice?",
            "Descrieți principiile de bază ale programării orientate pe obiecte."
        ]
        propozitii.extend(intrebari_generale)
    
    # Amestecă propozițiile pentru a evita repetarea
    random.shuffle(propozitii)
    
    # Generează bilete
    for i in range(numar_bilete):
        intrebari = []
        # Folosește un offset diferit pentru fiecare bilet
        offset = i * numar_intrebari
        
        for j in range(numar_intrebari):
            idx = (offset + j) % len(propozitii)
            # Formulează întrebarea complet
            subiect = propozitii[idx]
            # Asigură-te că întrebarea este completă
            if not subiect.endswith('?') and not subiect.endswith('.'):
                subiect = subiect + "?"
            
            intrebari.append(subiect)
        
        bilete.append({
            'id': f'ticket_{i+1}',
            'titlu': f'Biletul {i+1}',
            'intrebari': intrebari,
            'cod_acces': ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
        })
        
        print(f"✅ Bilet {i+1}: {len(intrebari)} întrebări")
    
    return bilete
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
    if email in users_db and users_db[email]['parola'] == parola and users_db[email]['rol'] == rol:
        session['email'] = email
        session['rol'] = rol
        session['nume'] = users_db[email]['nume']
        return redirect(url_for('profesor_dashboard' if rol == 'profesor' else 'student_dashboard'))
    return render_template('login.html', error='Email sau parolă incorectă!')

@app.route('/register')
def register_page():
    return render_template('register.html')

@app.route('/register', methods=['POST'])
def register():
    nume, email, parola, confirm, rol = request.form['nume'], request.form['email'], request.form['parola'], request.form['confirm_parola'], request.form['rol']
    if not all([nume, email, parola, confirm]): flash('Toate câmpurile sunt obligatorii!', 'error')
    elif parola != confirm: flash('Parolele nu coincid!', 'error')
    elif len(parola) < 6: flash('Parola trebuie să aibă minim 6 caractere!', 'error')
    elif email in users_db: flash('Acest email este deja înregistrat!', 'error')
    else:
        users_db[email] = {'parola': parola, 'rol': rol, 'nume': nume}
        salveaza_utilizatori()
        flash('Cont creat cu succes! Te poți autentifica.', 'success')
        return redirect(url_for('login_page'))
    return redirect(url_for('register_page'))

@app.route('/profesor')
def profesor_dashboard():
    if 'email' not in session or session['rol'] != 'profesor': return redirect(url_for('login_page'))
    total_teste, teste_active, total_raspunsuri, total_note, numar_note = len(teste_db), 0, 0, 0, 0
    azi = datetime.now()
    for test in teste_db.values():
        data_deschidere = datetime.fromisoformat(test['data_deschidere'].replace('T', ' '))
        data_inchidere = datetime.fromisoformat(test['data_inchidere'].replace('T', ' '))
        if data_deschidere <= azi <= data_inchidere: teste_active += 1
        for raspuns in test.get('raspunsuri', []):
            total_raspunsuri += 1
            if raspuns.get('nota'): total_note += raspuns['nota']; numar_note += 1
    rata_promovare = round((sum(1 for test in teste_db.values() for r in test.get('raspunsuri', []) if r.get('nota') and r['nota'] >= 5) / numar_note) * 100, 1) if numar_note > 0 else 0
    statistici = {'total_teste': total_teste, 'teste_active': teste_active, 'total_raspunsuri': total_raspunsuri, 'rata_promovare': rata_promovare, 'trend_teste': f"+{total_teste-8}" if total_teste > 8 else str(total_teste-8), 'nota_medie': round(total_note / numar_note, 2) if numar_note > 0 else 0}
    return render_template('profesor.html', email=session['email'], nume=session['nume'], teste=teste_db, stats=statistici)

@app.route('/statistici-avansate')
def statistici_avansate():
    if 'email' not in session or session['rol'] != 'profesor': return redirect(url_for('login_page'))
    return render_template('statistici_avansate.html', nume=session['nume'], email=session['email'], teste=teste_db)

@app.route('/student')
def student_dashboard():
    if 'email' not in session or session['rol'] != 'student': return redirect(url_for('login_page'))
    email_student = session['email']
    teste_student = []
    total_note, numar_note = 0, 0
    for test_id, test in teste_db.items():
        for raspuns in test.get('raspunsuri', []):
            if raspuns['email_student'] == email_student:
                status = "completat" if raspuns.get('trimis') else "in progres"
                data_inchidere = datetime.fromisoformat(test['data_inchidere'].replace('T', ' '))
                teste_student.append({'id': test_id, 'disciplina': test['disciplina'], 'profesor': test['profesor_nume'], 'status': status, 'nota': raspuns.get('nota'), 'data_trimitere': raspuns.get('data_trimitere'), 'timp_limita': test['timp_limita'], 'cod_acces': test['cod_acces'], 'termen_limita': data_inchidere.strftime("%d %B %Y")})
                if raspuns.get('trimis') and raspuns.get('nota'):
                    total_note += raspuns['nota']; numar_note += 1
                break
    media_generala = round(total_note / numar_note, 2) if numar_note > 0 else 0
    statistici = {'teste_active': len(teste_db) - len(teste_student), 'teste_noi': 0, 'media_generala': media_generala, 'media_luna_curenta': media_generala, 'rata_promovare': 0, 'total_teste_completate': len(teste_student)}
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
            numar_intrebari = int(request.form.get('numar_intrebari', 5))
            
            file = request.files['fisier_teme']
            if file and allowed_file(file.filename):
                filename = secure_filename(file.filename)
                saved_filename = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{filename}"
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], saved_filename)
                file.save(filepath)
                text = extract_text_from_file(filepath)
                if not text or len(text) < 50: 
                    return "Textul extras este prea scurt. Verifică fișierul.", 400
                
                # ========== AICI GENEREAZĂ BILETELE ==========
                bilete = generate_tickets_with_pollinations(text, numar_bilete, numar_intrebari)
                
                # ========== ADAUGĂ ACEST PRINT PENTRU DEBUG ==========
                print(f"Bilete generate: {len(bilete)}")
                for b in bilete:
                    print(f"  {b['titlu']}: {len(b.get('intrebari', []))} întrebări")
                # ================================================
                
                test_id = f"test_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
                teste_db[test_id] = {
                    'disciplina': disciplina, 
                    'data_deschidere': data_deschidere, 
                    'data_inchidere': data_inchidere, 
                    'grupa': grupa, 
                    'cod_acces': cod_acces, 
                    'timp_limita': timp_limita, 
                    'profesor': session['email'], 
                    'profesor_nume': session['nume'], 
                    'bilete': bilete, 
                    'fisier_sursa': saved_filename, 
                    'data_creare': datetime.now().strftime("%Y-%m-%d %H:%M:%S"), 
                    'raspunsuri': []
                }
                salveaza_teste()
                return redirect(url_for('test_creat_succes', test_id=test_id))
            return "Format fișier nepermis", 400
        except Exception as e: 
            return f"Eroare: {str(e)}", 500
    
    return render_template('creaza_test.html', nume=session['nume'])

@app.route('/test_creat_succes/<test_id>')
def test_creat_succes(test_id):
    if 'email' not in session: return redirect(url_for('login_page'))
    test = teste_db.get(test_id)
    return render_template('test_success.html', test=test, test_id=test_id, nume=session['nume']) if test else "Testul nu a fost găsit", 404

@app.route('/acceseaza-test-page')
def acceseaza_test_page():
    if 'email' not in session or session['rol'] != 'student': return redirect(url_for('login_page'))
    return render_template('acces_test.html', nume=session['nume'])

@app.route('/acceseaza-test', methods=['POST'])
def acceseaza_test():
    if 'email' not in session or session['rol'] != 'student': return redirect(url_for('login_page'))
    cod_acces = request.form['cod_acces'].upper().strip()
    for test_id, test in teste_db.items():
        if test['cod_acces'] == cod_acces:
            now = datetime.now()
            data_deschidere = datetime.fromisoformat(test['data_deschidere'].replace('T', ' '))
            data_inchidere = datetime.fromisoformat(test['data_inchidere'].replace('T', ' '))
            if now < data_deschidere: return "Testul nu este încă disponibil", 400
            if now > data_inchidere: return "Testul a expirat", 400
            bilet = random.choice(test['bilete'])
            session['test_curent'] = {'test_id': test_id, 'bilet_id': bilet['id'], 'start_time': datetime.now().isoformat()}
            return render_template('afisare_test.html', test=test, bilet=bilet, test_id=test_id, nume=session['nume'])
    return "Cod de acces invalid", 404

def get_feedback_by_grade(nota):
    """Returnează feedback automat în funcție de notă"""
    if nota >= 9.5:
        return "🌟 Foarte bine! Răspunsul este complet, clar și bine structurat. Ai acoperit toate cerințele."
    elif nota >= 8.5:
        return "👍 Bine! Răspunsul este corect, dar lipsește un detaliu sau un exemplu suplimentar."
    elif nota >= 7.5:
        return "📝 Acceptabil! Ai răspuns la întrebare, dar formularea este incompletă sau parțial dezvoltată."
    elif nota >= 6.5:
        return "⚠️ Parțial corect! Ideea principală este prezentă, dar răspunsul e fragmentat sau lipsesc elemente esențiale."
    elif nota >= 5.5:
        return "📌 Minim! Răspunsul atinge subiectul, dar nu explică suficient și nu respectă cerința complet."
    else:
        return "❌ Insuficient! Răspunsul este greșit, incoerent sau nu răspunde la întrebare."


@app.route('/trimite-raspunsuri', methods=['POST'])
def trimite_raspunsuri():
    if 'email' not in session or session['rol'] != 'student':
        return redirect(url_for('login_page'))
    
    test_id = request.form['test_id']
    bilet_id = request.form['bilet_id']
    
    # Colectează răspunsurile
    raspunsuri = {}
    for key in request.form:
        if key.startswith('raspuns_'):
            index = int(key.replace('raspuns_', ''))
            raspunsuri[f'Întrebarea {index+1}'] = request.form[key]
    
    test = teste_db.get(test_id)
    if not test:
        return "Testul nu a fost găsit", 404
    
    bilet = None
    for b in test['bilete']:
        if b['id'] == bilet_id:
            bilet = b
            break
    
    if not bilet:
        return "Biletul nu a fost găsit", 404
    
    # Calculează nota (simplu pentru demo)
    total_intrebari = len(bilet['intrebari'])
    note_individuale = []
    feedback_individual = []
    
    for i, raspuns_text in enumerate(raspunsuri.values()):
        if len(raspuns_text) > 50:
            nota = random.uniform(7, 10)
        elif len(raspuns_text) > 20:
            nota = random.uniform(5, 7)
        else:
            nota = random.uniform(0, 5)
        
        nota = round(nota, 1)
        note_individuale.append(nota)
        feedback_individual.append(get_feedback_by_grade(nota))
    
    media_finala = round(sum(note_individuale) / total_intrebari, 2)
    feedback_general = get_feedback_by_grade(media_finala)
    
    # Salvează răspunsul
    raspuns_id = f"raspuns_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    raspuns_data = {
        'id': raspuns_id,
        'test_id': test_id,
        'bilet_id': bilet_id,
        'bilet_titlu': bilet['titlu'],
        'email_student': session['email'],
        'nume_student': session['nume'],
        'raspunsuri': raspunsuri,
        'data_trimitere': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        'trimis': True,
        'nota': media_finala,
        'note_individuale': note_individuale,
        'feedback_individual': feedback_individual,
        'feedback_general': feedback_general,
        'corectat_automat': True
    }
    
    if 'raspunsuri' not in test:
        test['raspunsuri'] = []
    
    test['raspunsuri'].append(raspuns_data)
    salveaza_teste()
    
    return render_template('rezultat_test.html', 
                          nume=session['nume'],
                          test_id=test_id,
                          nota=media_finala,
                          feedback_general=feedback_general,
                          note_individuale=note_individuale,
                          feedback_individual=feedback_individual,
                          raspunsuri=raspunsuri,
                          intrebari=bilet['intrebari'])

@app.route('/detalii-test-student/<test_id>')
def detalii_test_student(test_id):
    if 'email' not in session or session['rol'] != 'student':
        return redirect(url_for('login_page'))
    
    test = teste_db.get(test_id)
    if not test:
        return "Testul nu a fost găsit", 404
    
    raspuns = None
    for r in test.get('raspunsuri', []):
        if r['email_student'] == session['email']:
            raspuns = r
            break
    
    if not raspuns:
        return "Nu ai acces la acest test", 403
    
    # Găsește biletul corespunzător pentru întrebări
    bilet = None
    for b in test['bilete']:
        if b['id'] == raspuns['bilet_id']:
            bilet = b
            break
    
    return render_template('detalii_test_student.html', 
                          test=test, 
                          raspuns=raspuns,
                          bilet=bilet,
                          nume=session['nume'])

@app.route('/detalii-test/<test_id>')
def detalii_test(test_id):
    if 'email' not in session or session['rol'] != 'profesor': return redirect(url_for('login_page'))
    test = teste_db.get(test_id)
    if not test: return "Testul nu a fost găsit", 404
    total_studenti = len(test.get('raspunsuri', []))
    total_trimise = len([r for r in test.get('raspunsuri', []) if r.get('trimis')])
    note = [r.get('nota', 0) for r in test.get('raspunsuri', []) if r.get('nota') is not None]
    medie = round(sum(note) / len(note), 2) if note else 0
    statistici = {'total_studenti_accesat': total_studenti, 'total_trimise': total_trimise, 'medie': medie}
    return render_template('detalii_test.html', test=test, test_id=test_id, statistici=statistici, raspunsuri_lista=test.get('raspunsuri', []), nume=session['nume'])

@app.route('/sterge-test/<test_id>', methods=['POST'])
def sterge_test(test_id):
    if 'email' not in session or session['rol'] != 'profesor': return redirect(url_for('login_page'))
    if test_id in teste_db:
        test = teste_db[test_id]
        if 'fisier_sursa' in test:
            fp = os.path.join(app.config['UPLOAD_FOLDER'], test['fisier_sursa'])
            if os.path.exists(fp): os.remove(fp)
        del teste_db[test_id]
        salveaza_teste()
        return redirect(url_for('profesor_dashboard'))
    return "Testul nu a fost găsit", 404

@app.route('/corecteaza-raspuns/<raspuns_id>')
def corecteaza_raspuns(raspuns_id):
    if 'email' not in session or session['rol'] != 'profesor': return redirect(url_for('login_page'))
    for test in teste_db.values():
        for raspuns in test.get('raspunsuri', []):
            if raspuns['id'] == raspuns_id:
                return render_template('corecteaza.html', test=test, raspuns=raspuns, nume=session['nume'])
    return "Răspunsul nu a fost găsit", 404

@app.route('/salveaza-corectare/<raspuns_id>', methods=['POST'])
def salveaza_corectare(raspuns_id):
    if 'email' not in session or session['rol'] != 'profesor': return redirect(url_for('login_page'))
    for test_id, test in teste_db.items():
        for raspuns in test.get('raspunsuri', []):
            if raspuns['id'] == raspuns_id:
                note_individuale = [float(v) for k, v in request.form.items() if k.startswith('nota_')]
                media_noua = round(sum(note_individuale) / len(note_individuale), 2)
                raspuns['nota'] = media_noua
                raspuns['feedback'] = {'feedback_general': request.form.get('feedback_general', '')}
                raspuns['corectat_automat'] = False
                salveaza_teste()
                return redirect(url_for('detalii_test', test_id=test_id))
    return "Răspunsul nu a fost găsit", 404

@app.route('/raspunsuri-corecte/<test_id>')
def raspunsuri_corecte(test_id):
    if 'email' not in session or session['rol'] != 'profesor': return redirect(url_for('login_page'))
    test = teste_db.get(test_id)
    return render_template('raspuns_corect.html', test=test, test_id=test_id, nume=session['nume']) if test else "Testul nu a fost găsit", 404

@app.route('/vezi-document/<test_id>')
def vezi_document(test_id):
    if 'email' not in session or session['rol'] != 'profesor':
        return redirect(url_for('login_page'))
    
    test = teste_db.get(test_id)
    if not test:
        return "Testul nu a fost găsit", 404
    
    if 'fisier_sursa' not in test:
        return "Documentul nu a fost găsit (nu există fișier asociat)", 404
    
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], test['fisier_sursa'])
    
    # Debug: afișează în terminal ce caută
    print(f"🔍 Caut fișierul: {filepath}")
    print(f"📁 Fișierul există: {os.path.exists(filepath)}")
    
    if not os.path.exists(filepath):
        return f"Fișierul nu mai există pe server. Cale căutată: {filepath}", 404
    
    return send_file(filepath, as_attachment=False)

@app.route('/exporta-bilete-pdf/<test_id>')
def exporta_bilete_pdf(test_id):
    if 'email' not in session or session['rol'] != 'profesor':
        return redirect(url_for('login_page'))
    
    test = teste_db.get(test_id)
    if not test:
        return "Testul nu a fost găsit", 404
    
    html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>Bilete - {test['disciplina']}</title>
    <style>
        body {{
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            margin: 40px;
            line-height: 1.6;
            color: #333;
        }}
        h1 {{
            color: #8b5e3c;
            text-align: center;
            margin-bottom: 20px;
            font-size: 28px;
            border-bottom: 3px solid #d9b382;
            display: inline-block;
            width: auto;
            padding-bottom: 10px;
        }}
        .header {{
            text-align: center;
            margin-bottom: 30px;
        }}
        .info {{
            background: #fcf9f5;
            padding: 15px;
            border-radius: 10px;
            margin: 20px 0;
            border-left: 4px solid #d9b382;
        }}
        .info p {{
            margin: 5px 0;
        }}
        h2 {{
            color: #d9b382;
            border-bottom: 2px solid #d9b382;
            padding-bottom: 8px;
            margin-top: 30px;
            margin-bottom: 15px;
        }}
        .bilet {{
            background: white;
            border-radius: 12px;
            padding: 20px;
            margin-bottom: 25px;
            page-break-inside: avoid;
            border: 1px solid #e0d5c8;
            box-shadow: 0 2px 5px rgba(0,0,0,0.05);
        }}
        .bilet-header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 15px;
            padding-bottom: 10px;
            border-bottom: 2px solid #d9b382;
        }}
        .bilet-header h3 {{
            margin: 0;
            color: #8b5e3c;
            font-size: 18px;
        }}
        .bilet-cod {{
            background: #f0e0d0;
            padding: 4px 12px;
            border-radius: 20px;
            font-size: 12px;
            font-weight: bold;
            color: #8b5e3c;
        }}
        .intrebari {{
            margin-top: 15px;
        }}
        .intrebare {{
            margin: 12px 0;
            padding-left: 20px;
        }}
        .intrebare-numar {{
            font-weight: bold;
            color: #d9b382;
            margin-right: 10px;
        }}
        .intrebare-text {{
            color: #4a3729;
        }}
        .footer {{
            text-align: center;
            margin-top: 50px;
            padding-top: 20px;
            font-size: 12px;
            color: #999;
            border-top: 1px solid #ecd9c5;
        }}
        .no-print {{
            text-align: center;
            margin-bottom: 20px;
        }}
        .btn {{
            background: #d9b382;
            color: white;
            border: none;
            padding: 10px 25px;
            border-radius: 30px;
            cursor: pointer;
            margin: 0 10px;
            font-size: 14px;
            font-weight: bold;
        }}
        .btn:hover {{
            background: #c49a6c;
        }}
        @media print {{
            .no-print {{
                display: none;
            }}
            .bilet {{
                page-break-inside: avoid;
            }}
        }}
    </style>
</head>
<body>
    <div class="no-print" style="text-align: center; margin-bottom: 20px;">
        <button class="btn" onclick="window.print()">🖨️ Imprimarea </button>
        <button class="btn" onclick="window.history.back()">◀ Înapoi</button>
    </div>

    <div class="header">
        <h1>📚 Bilete de examen</h1>
    </div>

    <div class="info">
        <p><strong>📖 Disciplina:</strong> {test['disciplina']}</p>
        <p><strong>👥 Grupa:</strong> {test['grupa']}</p>
        <p><strong>🔑 Cod acces:</strong> <code style="background: #f0e0d0; padding: 3px 8px; border-radius: 5px;">{test['cod_acces']}</code></p>
        <p><strong>⏱️ Timp limită:</strong> {test['timp_limita']} minute</p>
        <p><strong>📅 Data generării:</strong> {datetime.now().strftime('%d.%m.%Y %H:%M')}</p>
    </div>

    <hr>
    """
    
    for idx, bilet in enumerate(test['bilete'], 1):
        html += f"""
    <div class="bilet">
        <div class="bilet-header">
            <h3>🎫 Biletul {idx}</h3>
            <span class="bilet-cod">Cod: {bilet['cod_acces']}</span>
        </div>
        <div class="intrebari">
        """
        
        if bilet.get('intrebari'):
            for i, intrebare in enumerate(bilet['intrebari'], 1):
                html += f"""
            <div class="intrebare">
                <span class="intrebare-numar">{i}.</span>
                <span class="intrebare-text">{intrebare}</span>
            </div>
                """
        else:
            html += '<p style="color: #999; font-style: italic;">Nu există întrebări pentru acest bilet.</p>'
        
        html += """
        </div>
    </div>
        """
    
    html += f"""
    <div class="footer">
        <p>Document generat automat de platforma AcademIQ</p>
        <p>© 2024 AcademIQ - Platformă educațională</p>
    </div>
</body>
</html>
    """
    
    return html

@app.route('/exporta-raspunsuri-pdf/<test_id>')
def exporta_raspunsuri_pdf(test_id):
    if 'email' not in session or session['rol'] != 'profesor':
        return redirect(url_for('login_page'))
    
    test = teste_db.get(test_id)
    if not test:
        return "Testul nu a fost găsit", 404
    
    html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>Răspunsuri - {test['disciplina']}</title>
    <style>
        body {{
            font-family: Arial, sans-serif;
            margin: 40px;
            line-height: 1.6;
        }}
        h1 {{
            color: #8b5e3c;
            text-align: center;
            margin-bottom: 20px;
        }}
        h2 {{
            color: #d9b382;
            border-bottom: 2px solid #d9b382;
            padding-bottom: 10px;
            margin-top: 30px;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin-top: 20px;
            margin-bottom: 30px;
        }}
        th, td {{
            border: 1px solid #ddd;
            padding: 12px;
            text-align: left;
            vertical-align: top;
        }}
        th {{
            background: #fcf3e9;
            color: #8b5e3c;
            font-weight: bold;
        }}
        tr:nth-child(even) {{
            background: #f9f9f9;
        }}
        .nota {{
            font-weight: bold;
            color: #27ae60;
            text-align: center;
        }}
        .footer {{
            text-align: center;
            margin-top: 50px;
            font-size: 12px;
            color: #999;
            border-top: 1px solid #ddd;
            padding-top: 20px;
        }}
        .no-print {{
            text-align: center;
            margin-bottom: 20px;
        }}
        .btn {{
            background: #d9b382;
            color: white;
            border: none;
            padding: 10px 20px;
            border-radius: 30px;
            cursor: pointer;
            margin: 0 10px;
            font-size: 14px;
        }}
        .btn:hover {{
            background: #c49a6c;
        }}
        @media print {{
            .no-print {{
                display: none;
            }}
        }}
    </style>
</head>
<body>
    <div class="no-print" style="text-align: center; margin-bottom: 20px;">
        <button class="btn" onclick="window.print()">🖨️ Impremarea </button>
        <button class="btn" onclick="window.history.back()">◀ Înapoi</button>
    </div>

    <h1>📊 Răspunsurile studenților</h1>
    <p><strong>Test:</strong> {test['disciplina']} | <strong>Grupa:</strong> {test['grupa']}</p>
    <p><strong>Data generării:</strong> {datetime.now().strftime('%d.%m.%Y %H:%M')}</p>
    <p><strong>Total răspunsuri:</strong> {len(test.get('raspunsuri', []))}</p>
    <hr>
    """
    
    if test.get('raspunsuri'):
        html += """
        <table>
            <thead>
                <tr>
                    <th>Nr.</th>
                    <th>Student</th>
                    <th>Email</th>
                    <th>Bilet</th>
                    <th>Data trimitere</th>
                    <th>Nota</th>
                </tr>
            </thead>
            <tbody>
        """
        for idx, r in enumerate(test.get('raspunsuri', []), 1):
            html += f"""
                <tr>
                    <td style="text-align: center;">{idx}</td>
                    <td>{r.get('nume_student', 'N/A')}</td>
                    <td>{r.get('email_student', 'N/A')}</td>
                    <td>{r.get('bilet_titlu', 'N/A')}</td>
                    <td>{r.get('data_trimitere', 'N/A')}</td>
                    <td class="nota" style="text-align: center;">{r.get('nota', 'N/A')}</td>
                </tr>
            """
        html += """
            </tbody>
        </table>
        """
        
        # Adaugă statistici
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
        <div class="footer">
            <p>Document generat automat de platforma AcademIQ</p>
            <p>© 2024 AcademIQ - Platformă educațională</p>
        </div>
    </body>
    </html>
    """
    
    return html

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login_page'))

if __name__ == '__main__':
    print("=" * 50)
    print("🚀 Aplicație AcademIQ pornită!")
    print("📍 Accesează: http://127.0.0.1:5000")
    print("=" * 50)
    app.run(debug=False)