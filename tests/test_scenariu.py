"""Основной сценарий: регистрация, вход, создание теста, прохождение студентом, проверка ответов,
страницы преподавателя, PDF, старые тесты. Запуск: py tests/test_scenariu.py
"""
import sys, json, re, io, copy
import os
Q = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # корень проекта
sys.path.insert(0, Q)
os.chdir(Q)

import baza_test
from baza_test import sql, id_teste, test as test_db
baza_test.pregateste()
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
check(sql("SELECT parola FROM users WHERE email=%s",("p@t.ro",))[0]["parola"].startswith("scrypt:"), "parola hash")
check(stud.post("/login",data=dict(email="s@t.ro",parola="gresita",rol="student")).status_code==200, "login gresit")

# создание теста
txt="Calculatorul are procesor, memorie și periferice. "*3+" ".join(f"Propoziția {n} explică un concept important despre sisteme de calcul." for n in range(30))
r=prof.post("/creaza_test",data={"disciplina":"Informatica","data_deschidere":"2020-01-01T10:00","data_inchidere":"2099-01-01T10:00","grupa":"G1","cod_acces":"TEST01","numar_bilete":"1","timp_limita":"30","numar_intrebari":"5","tipuri":["unul","multiplu","adevarat_fals","scurt","deschis"],"fisier_teme":(io.BytesIO(txt.encode()),"materie.txt")},content_type="multipart/form-data")
check(r.status_code==302, f"creaza_test {r.status_code} {r.data[:200]}")
tid=id_teste()[0]; bilet=test_db(tid)["bilete"][0]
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
rasp=test_db(tid)["raspunsuri"][0]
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
sql("UPDATE tests SET incercari_max=10 WHERE id=%s",(tid,))
for _ in range(3):
    # после первой отправки нужна новая попытка: студент снова вводит код
    stud.post("/acceseaza-test",data={"cod_acces":"TEST01"})
    stud.post("/trimite-raspunsuri",data={**bad,**badm})
    notes.add(test_db(tid)["raspunsuri"][-1]["nota"])
check(notes=={0.0}, f"toate gresite = 0, stabil: {notes}")

# страницы просмотра результатов
r=stud.get(f"/detalii-test-student/{tid}"); check(r.status_code==200, "detalii student")
rid=test_db(tid)["raspunsuri"][0]["id"]
r=prof.get(f"/corecteaza-raspuns/{rid}"); check(r.status_code==200 and "Răspuns corect" in r.data.decode(), "pagina corectare")
n=len(bilet["intrebari"])
form={f"nota_{i}":"7" for i in range(n)}; form.update({f"feedback_{i}":f"fb{i}" for i in range(n)}); form["feedback_general"]="Ok"
r=prof.post(f"/salveaza-corectare/{rid}",data=form); check(r.status_code==302, "salveaza corectare")
R0=test_db(tid)["raspunsuri"][0]; check(R0["nota"]==7.0 and R0["feedback_individual"][0]=="fb0", "corectare salvata")

# старые тесты (вопросы строками) продолжают работать
vid=baza_test.creeaza_test_vechi("p@t.ro","OLD001",["Ce este un procesor?","Ce este memoria?"])
r=stud.post("/acceseaza-test",data={"cod_acces":"OLD001"}); check(r.status_code==200 and "<textarea" in r.data.decode(), "test vechi afisat")
r=stud.post("/trimite-raspunsuri",data={"test_id":vid,"bilet_id":0,"raspuns_0":"Unitatea centrală","raspuns_1":"Stochează date"}); check(r.status_code==200, "test vechi trimis")
check(test_db(vid)["raspunsuri"][0]["verificare_manuala"] is True, "test vechi -> verificare manuala")
for p in (f"/detalii-test/{vid}",f"/raspunsuri-corecte/{vid}",f"/exporta-bilete-pdf/{vid}",f"/detalii-test-student/{vid}"):
    c=prof if "student" not in p else stud
    check(c.get(p).status_code==200, "vechi "+p)
print("INTEGRARE OK:",ok,"verificari")
for c,p in ((prof,f"/detalii-test/{tid}"),(prof,"/profesor"),(prof,"/statistici-avansate"),(stud,"/student"),(prof,f"/exporta-raspunsuri-pdf/{tid}")):
    r=c.get(p); check(r.status_code==200, f"{p} -> {r.status_code}")

# ================= некорректный ввод (раньше принимался строкой или давал 500) =================
def creeaza(**mod):
    d={"disciplina":"Informatica","data_deschidere":"2020-01-01T10:00","data_inchidere":"2099-01-01T10:00","grupa":"G1","cod_acces":"NOU001","numar_bilete":"1","timp_limita":"30","numar_intrebari":"2","tipuri":["unul"],"fisier_teme":(io.BytesIO(txt.encode()),"materie.txt")}
    d.update(mod); return prof.post("/creaza_test",data=d,content_type="multipart/form-data")
n0=len(id_teste())
r=creeaza(data_deschidere=""); check(r.status_code==400 and len(id_teste())==n0, f"data goala -> 400 ({r.status_code})")
r=creeaza(data_deschidere="2099-02-01T10:00"); check(r.status_code==400 and len(id_teste())==n0, f"inchidere inainte de deschidere -> 400 ({r.status_code})")
r=creeaza(cod_acces="TEST01"); check(r.status_code==400 and "deja folosit" in r.data.decode() and len(id_teste())==n0, f"cod duplicat -> 400 ({r.status_code})")
inainte=test_db(tid)["raspunsuri"][0]["note_individuale"]
for rau in ("11","abc","-1"):
    r=prof.post(f"/salveaza-corectare/{rid}",data={**{f"nota_{i}":"7" for i in range(n)},"nota_0":rau,"feedback_general":"x"})
    check(r.status_code==400 and test_db(tid)["raspunsuri"][0]["note_individuale"]==inainte, f"nota {rau} -> 400 ({r.status_code})")
# старая сессия (до обновления) без user_id -> повторный вход
veche=A.app.test_client()
with veche.session_transaction() as s:
    s.update(email="p@t.ro", rol="profesor", nume="Profesor")
r=veche.get("/profesor"); check(r.status_code==302 and "/login" in r.headers["Location"], f"sesiune veche -> login ({r.status_code})")
with veche.session_transaction() as s:
    s.update(email="s@t.ro", rol="student", nume="Student")
r=veche.get("/student"); check(r.status_code==302 and "/login" in r.headers["Location"], "sesiune veche student -> login")
# незавершённая попытка на панели студента ведёт на страницу ввода кода с подставленным кодом
check(creeaza(cod_acces="PROG01").status_code==302, "test PROG01")
check(stud.post("/acceseaza-test",data={"cod_acces":"PROG01"}).status_code==200, "incercare inceputa")
pan=stud.get("/student").data.decode()
check("/acceseaza-test-page?cod=PROG01" in pan and "/continua-test/" not in pan, "panou: link de continuare valid")
check('value="PROG01"' in stud.get("/acceseaza-test-page?cod=PROG01").data.decode(), "codul precompletat")
print("EXTRA OK")
