"""Основной сценарий: регистрация, вход, создание теста, прохождение студентом, проверка ответов,
страницы преподавателя, PDF, старые тесты. Запуск: py tests/test_scenariu.py
"""
import sys, json, re, io, copy
import os
Q = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # корень проекта
sys.path.insert(0, Q)
os.chdir(Q)

from fakedb import DB, Conn
import db_config
db_config.get_db_connection = lambda: Conn()
import intrebari as I

# ИИ подменён: генерирует по одному вопросу каждого типа и оценивает открытые
import re as _re
def fals_ai(prompt, **k):
    if "Evaluează DOAR" in prompt:
        ids=_re.findall(r"^ID (\d+)$", prompt, _re.M)
        return json.dumps([{"id":int(i),"nota":9,"feedback":"Bun."} for i in ids])
    tipuri=_re.findall(r'tip "(\w+)"', prompt); out=[]
    for n,t in enumerate(tipuri):
        b={"text":f"Întrebare de test numărul {n} pentru tipul {t} din material?"}
        if t=="unul": b.update(tip=t,optiuni=["Varianta A1","Varianta B2","Varianta C3","Varianta D4"],corect=1,explicatie="EXPLICATIE_SECRETA_UNUL")
        elif t=="multiplu": b.update(tip=t,optiuni=["Opt aaa","Opt bbb","Opt ccc","Opt ddd"],corect=[0,2],explicatie="EXPLICATIE_SECRETA_MULTIPLU")
        elif t=="adevarat_fals": b.update(tip=t,corect=False,text=f"Afirmația numărul {n} este falsă în material.")
        elif t=="scurt": b.update(tip=t,corect=["ruter"])
        else: b.update(tip=t,corect="Referința secretă pentru întrebarea deschisă.")
        out.append(b)
    return json.dumps(out)
I.apel_ai=fals_ai

import app as A
import tempfile
A.app.config["UPLOAD_FOLDER"]=tempfile.mkdtemp()   # тестовые файлы не попадают в вашу папку uploads
A.app.config["TESTING"]=True
A.app.config["WTF_CSRF_ENABLED"]=False
prof=A.app.test_client(); stud=A.app.test_client()
ok=0
def check(c,m):
    global ok; assert c, "FAIL: "+m; ok+=1

# регистрация и вход
for cl,em,rol in ((prof,"p@t.ro","profesor"),(stud,"s@t.ro","student")):
    cl.post("/register",data=dict(nume=rol.title(),email=em,parola="parola1",confirm_parola="parola1",rol=rol))
    r=cl.post("/login",data=dict(email=em,parola="parola1",rol=rol)); check(r.status_code==302, f"login {rol}")
check(DB["users"]["p@t.ro"]["parola"].startswith("scrypt:"), "parola hash")
check(stud.post("/login",data=dict(email="s@t.ro",parola="gresita",rol="student")).status_code==200, "login gresit")

# создание теста
txt="Calculatorul are procesor, memorie și periferice. "*3+" ".join(f"Propoziția {n} explică un concept important despre sisteme de calcul." for n in range(30))
r=prof.post("/creaza_test",data={"disciplina":"Informatica","data_deschidere":"2020-01-01T10:00","data_inchidere":"2099-01-01T10:00","grupa":"G1","cod_acces":"TEST01","numar_bilete":"1","timp_limita":"30","numar_intrebari":"5","tipuri":["unul","multiplu","adevarat_fals","scurt","deschis"],"fisier_teme":(io.BytesIO(txt.encode()),"materie.txt")},content_type="multipart/form-data")
check(r.status_code==302, f"creaza_test {r.status_code} {r.data[:200]}")
tid=list(DB["tests"])[0]; bilet=DB["tests"][tid]["bilete"][0]
check({q["tip"] for q in bilet["intrebari"]}=={"unul","multiplu","adevarat_fals","scurt","deschis"}, "toate tipurile in bilet")
check(prof.get(f"/test_creat_succes/{tid}").status_code==200, "success page")
check(prof.get(f"/detalii-test/{tid}").status_code==200, "detalii test")
r=prof.get(f"/raspunsuri-corecte/{tid}"); check(r.status_code==200 and b"Referin" in r.data, "raspunsuri corecte")
r=prof.get(f"/exporta-bilete-pdf/{tid}"); check(r.status_code==200 and b"Varianta" in r.data, "pdf bilete")

# студент открывает тест: правильных ответов в HTML нет
r=stud.post("/acceseaza-test",data={"cod_acces":"TEST01"}); html=r.data.decode()
check(r.status_code==200, f"acceseaza {r.status_code}")
check("EXPLICATIE_SECRETA" not in html and "Referința secretă" not in html and "ruter" not in html, "raspunsurile corecte NU apar la student")
check(html.count('type="radio"')>=4 and html.count('type="checkbox"')>=4 and 'type="text"' in html and "<textarea" in html, "inputuri pe tipuri")

# студент отвечает: всё верно
form={"test_id":tid,"bilet_id":bilet["id"]}; multi={}
for i,q in enumerate(bilet["intrebari"]):
    k=f"raspuns_{i}"
    if q["tip"]=="unul": form[k]=str(q["corect"])
    elif q["tip"]=="multiplu": multi[k]=[str(x) for x in q["corect"]]
    elif q["tip"]=="adevarat_fals": form[k]="adevarat" if q["corect"] else "fals"
    elif q["tip"]=="scurt": form[k]="Ruterul"
    else: form[k]="Un răspuns bun care explică conceptul din material."
data={**form,**multi}
r=stud.post("/trimite-raspunsuri",data=data); check(r.status_code==200, f"trimite {r.status_code} {r.data[:300]}")
rasp=DB["tests"][tid]["raspunsuri"][0]
check(rasp["note_individuale"]==[10.0,10.0,10.0,10.0,9.0][:0] or all(n>=9 for n in rasp["note_individuale"]), f"note {rasp['note_individuale']}")
check(rasp["nota"]>=9.8 and rasp["verificare_manuala"] is False, f"nota finala {rasp['nota']}")

# повтор: всё неверно -> 0, и ответ всегда одинаковый
bad={"test_id":tid,"bilet_id":bilet["id"]}; badm={}
for i,q in enumerate(bilet["intrebari"]):
    k=f"raspuns_{i}"
    if q["tip"]=="unul": bad[k]=str((q["corect"]+1)%len(q["optiuni"]))
    elif q["tip"]=="multiplu": badm[k]=[str(x) for x in range(len(q["optiuni"])) if x not in q["corect"]]
    elif q["tip"]=="adevarat_fals": bad[k]="fals" if q["corect"] else "adevarat"
    elif q["tip"]=="scurt": bad[k]="switch"
    else: bad[k]=""
I.apel_ai=lambda *a,**k: None
notes=set()
DB["tests"][tid]["incercari_max"]=10
for _ in range(3):
    # после первой отправки нужна новая попытка: студент снова вводит код
    stud.post("/acceseaza-test",data={"cod_acces":"TEST01"})
    stud.post("/trimite-raspunsuri",data={**bad,**badm})
    notes.add(DB["tests"][tid]["raspunsuri"][-1]["nota"])
check(notes=={0.0}, f"toate gresite = 0, stabil: {notes}")

# страницы просмотра результатов
r=stud.get(f"/detalii-test-student/{tid}"); check(r.status_code==200, "detalii student")
rid=DB["tests"][tid]["raspunsuri"][0]["id"]
r=prof.get(f"/corecteaza-raspuns/{rid}"); check(r.status_code==200 and "Răspuns corect" in r.data.decode(), "pagina corectare")
n=len(bilet["intrebari"])
form={f"nota_{i}":"7" for i in range(n)}; form.update({f"feedback_{i}":f"fb{i}" for i in range(n)}); form["feedback_general"]="Ok"
r=prof.post(f"/salveaza-corectare/{rid}",data=form); check(r.status_code==302, "salveaza corectare")
check(DB["tests"][tid]["raspunsuri"][0]["nota"]==7.0 and DB["tests"][tid]["raspunsuri"][0]["feedback_individual"][0]=="fb0", "corectare salvata")

# старые тесты (вопросы строками) продолжают работать
DB["tests"]["vechi"]={**DB["tests"][tid],"id":"vechi","cod_acces":"OLD001","raspunsuri":[],"bilete":[{"id":"ticket_1","titlu":"Biletul 1","cod_acces":"X","intrebari":["Ce este un procesor?","Ce este memoria?"]}]}
r=stud.post("/acceseaza-test",data={"cod_acces":"OLD001"}); check(r.status_code==200 and "<textarea" in r.data.decode(), "test vechi afisat")
r=stud.post("/trimite-raspunsuri",data={"test_id":"vechi","bilet_id":"ticket_1","raspuns_0":"Unitatea centrală","raspuns_1":"Stochează date"}); check(r.status_code==200, "test vechi trimis")
check(DB["tests"]["vechi"]["raspunsuri"][0]["verificare_manuala"] is True, "test vechi -> verificare manuala")
for p in (f"/detalii-test/vechi",f"/raspunsuri-corecte/vechi",f"/exporta-bilete-pdf/vechi",f"/detalii-test-student/vechi"):
    c=prof if "student" not in p else stud
    check(c.get(p).status_code==200, "vechi "+p)
print("INTEGRARE OK:",ok,"verificari")
for c,p in ((prof,f"/detalii-test/{tid}"),(prof,"/profesor"),(prof,"/statistici-avansate"),(stud,"/student"),(prof,f"/exporta-raspunsuri-pdf/{tid}")):
    r=c.get(p); check(r.status_code==200, f"{p} -> {r.status_code}")
print("EXTRA OK")
