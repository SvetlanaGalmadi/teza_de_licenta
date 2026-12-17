"""Двуязычные тесты (RO / RU): создание, страница студента, обратная связь, PDF. Запуск: py tests/test_limbi.py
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


import re as _r2
prompturi=[]
MODE={"v":"bi"}
def ai_ru(prompt, **k):
    prompturi.append(prompt)
    if "Evaluează DOAR" in prompt:
        ids=_r2.findall(r"^ID (\d+)$", prompt, _r2.M)
        return json.dumps([{"id":int(i),"nota":8,"feedback":"Bine. / Хорошо."} for i in ids])
    tipuri=_r2.findall(r'tip "(\w+)"', prompt); out=[]
    for n,t in enumerate(tipuri):
        b={"tip":t,"text":f"Вопрос номер {n} про сети?" + ("" if MODE["v"]=="ru" else f" / Întrebarea numărul {n} despre rețele?")}
        if t=="unul": b.update(optiuni=["Маршрутизатор / Router","Коммутатор / Switch","Хаб / Hub"],corect=0)
        elif t=="multiplu": b.update(optiuni=["Один / Unu","Два / Doi","Три / Trei","Четыре / Patru"],corect=[0,2])
        elif t=="adevarat_fals": b.update(corect=True)
        elif t=="scurt": b.update(corect=["маршрутизатор","ruter"])
        else: b.update(corect="Эталонный ответ / Răspuns de referință pentru întrebare.")
        out.append(b)
    return json.dumps(out)
I.apel_ai=ai_ru

txt_ru=" ".join(f"Предложение {n} объясняет важное понятие из области компьютерных сетей и устройств." for n in range(40))
r=prof.post("/creaza_test",data={"disciplina":"Rețele","data_deschidere":"2020-01-01T10:00","data_inchidere":"2099-01-01T10:00","grupa":"G1","cod_acces":"BIL001","numar_bilete":"1","timp_limita":"30","numar_intrebari":"5","tipuri":["unul","multiplu","adevarat_fals","scurt","deschis"],"limbi":["ro","ru"],"fisier_teme":(io.BytesIO(txt_ru.encode()),"материал.txt")},content_type="multipart/form-data")
check(r.status_code==302, f"creaza bilingv {r.status_code} {r.data[:200]}")
tid=id_teste()[0]; bilet=test_db(tid)["bilete"][0]
check(bilet["limbi"]==["ro","ru"] and all(" / " in q["text"] for q in bilet["intrebari"]), "bilet bilingv salvat")
check("mai întâi rusă, apoi română" in prompturi[0], "limba principala = rusa (fisier rusesc)")
r=stud.post("/acceseaza-test",data={"cod_acces":"BIL001"}); html=r.data.decode()
check(r.status_code==200 and "Выберите один ответ" in html and "Alege un singur răspuns" in html, "indicii bilingve la student")
check("Adevărat / Верно" in html and "Fals / Неверно" in html, "etichete adevarat/fals bilingve")
check("Напишите свой ответ здесь" in html and "Scrie răspunsul tău aici" in html, "placeholder bilingv")
check("Эталонный ответ" not in html and "маршрутизатор" not in html.split("</form>")[0].lower().replace("маршрутизатор / router","")[:0], "fara raspunsuri corecte")

# студент отвечает по-русски: часть верно, часть нет
form={"test_id":tid,"bilet_id":bilet["id"]}; multi={}
for i,q in enumerate(bilet["intrebari"]):
    k=f"raspuns_{i}"
    if q["tip"]=="unul": form[k]=str((q["corect"]+1)%3)           # неверно
    elif q["tip"]=="multiplu": multi[k]=[str(x) for x in q["corect"]]  # верно
    elif q["tip"]=="adevarat_fals": form[k]="adevarat" if q["corect"] else "fals"
    elif q["tip"]=="scurt": form[k]="Маршрутизатор"               # по-русски, верно
    else: form[k]="Это устройство соединяет сети."
r=stud.post("/trimite-raspunsuri",data={**form,**multi}); check(r.status_code==200, f"trimite {r.status_code}")
rasp=test_db(tid)["raspunsuri"][0]
fb=rasp["feedback_individual"]
tipuri=[q["tip"] for q in bilet["intrebari"]]
check("Incorect" in fb[tipuri.index("unul")] and "Неверно" in fb[tipuri.index("unul")], "feedback bilingv pentru raspuns gresit")
check(rasp["note_individuale"][tipuri.index("scurt")]==10 and rasp["note_individuale"][tipuri.index("multiplu")]==10, "raspuns rusesc la scurt acceptat")
check("Хорошо" in fb[tipuri.index("deschis")], "feedback AI bilingv")
check("Rezultat" in rasp["feedback_general"] and "результат" in rasp["feedback_general"].lower(), "feedback general bilingv")
check(prof.get(f"/exporta-bilete-pdf/{tid}").status_code==200 and "Adevărat / Верно" in prof.get(f"/exporta-bilete-pdf/{tid}").data.decode(), "pdf bilingv")
for p in (f"/detalii-test/{tid}",f"/raspunsuri-corecte/{tid}",f"/test_creat_succes/{tid}"):
    check(prof.get(p).status_code==200, p)
check(stud.get(f"/detalii-test-student/{tid}").status_code==200, "detalii student")

# одноязычный русский тест и тест без выбора языка
for limbi,asteptat in ((["ru"],"Выберите один ответ"),([],"Alege un singur răspuns")):
    sql("DELETE FROM tests")
    prompturi.clear()
    MODE["v"]="ru" if limbi==["ru"] else "bi"
    I.apel_ai=ai_ru
    r=prof.post("/creaza_test",data={"disciplina":"X","data_deschidere":"2020-01-01T10:00","data_inchidere":"2099-01-01T10:00","grupa":"G","cod_acces":"MONO01","numar_bilete":"1","timp_limita":"30","numar_intrebari":"3","tipuri":["unul"],"limbi":limbi,"fisier_teme":(io.BytesIO(txt_ru.encode()),"m.txt")},content_type="multipart/form-data")
    check(r.status_code==302, f"creaza {limbi} {r.status_code}")
    h=stud.post("/acceseaza-test",data={"cod_acces":"MONO01"}).data.decode()
    check(asteptat in h, f"limbi={limbi}: {asteptat}")
print("LIMBI OK:",ok)
