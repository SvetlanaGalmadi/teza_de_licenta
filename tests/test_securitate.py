"""Проверка безопасности: доступ к чужим тестам, XSS, CSRF, случайные ID.
Запуск: py tests/test_securitate.py   (база данных и ИИ не нужны - подменяются)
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


import re as _re2
def token(cl, url="/login"):
    r=cl.get(url); m=_re2.search(r'name="csrf_token" value="([^"]+)"', r.data.decode()); return m.group(1) if m else None

def reg_login(cl, email, rol, nume):
    cl.post("/register",data=dict(nume=nume,email=email,parola="parola1",confirm_parola="parola1",rol=rol))
    r=cl.post("/login",data=dict(email=email,parola="parola1",rol=rol)); check(r.status_code==302, f"login {email}")

profA=A.app.test_client(); profB=A.app.test_client(); stud=A.app.test_client(); anon=A.app.test_client()
reg_login(profA,"a@t.ro","profesor","Prof A"); reg_login(profB,"b@t.ro","profesor","Prof B")
reg_login(stud,"s@t.ro","student","<script>alert(1)</script>")

txt=" ".join(f"Propoziția {n} explică un concept important despre sisteme de calcul și rețele." for n in range(30))
def creeaza(cl, cod):
    return cl.post("/creaza_test",data={"disciplina":"<b>Mate</b>","data_deschidere":"2020-01-01T10:00","data_inchidere":"2099-01-01T10:00","grupa":"G1","cod_acces":cod,"numar_bilete":"1","timp_limita":"30","numar_intrebari":"3","tipuri":["unul","scurt","deschis"],"fisier_teme":(io.BytesIO(txt.encode()),"m.txt")},content_type="multipart/form-data")
I.apel_ai=lambda p,**k: None   # fallback, nu conteaza continutul
check(creeaza(profA,"AAA001").status_code==302 and creeaza(profA,"AAA002").status_code==302 and creeaza(profB,"BBB001").status_code==302, "creare teste")
ids=id_teste(); check(len(set(ids))==3, f"trei teste {ids}")
tidA=[i for i in ids if test_db(i)["profesor"]=="a@t.ro"][0]
tidB=[i for i in ids if test_db(i)["profesor"]=="b@t.ro"][0]

# студент отправляет ответ с вредоносным именем (имя берётся из регистрации)
r=stud.post("/acceseaza-test",data={"cod_acces":"AAA001"}); check(r.status_code==200, "student acceseaza")
bilet=test_db(tidA)["bilete"][0]
stud.post("/trimite-raspunsuri",data={"test_id":tidA,"bilet_id":bilet["id"],"raspuns_0":"x","raspuns_1":"y","raspuns_2":"z"})
ridA=test_db(tidA)["raspunsuri"][0]["id"]

# --- B НЕ видит и не может менять тесты A ---
for url in (f"/detalii-test/{tidA}",f"/raspunsuri-corecte/{tidA}",f"/test_creat_succes/{tidA}",f"/vezi-document/{tidA}",
            f"/exporta-bilete-pdf/{tidA}",f"/exporta-raspunsuri-pdf/{tidA}",f"/corecteaza-raspuns/{ridA}"):
    r=profB.get(url); check(r.status_code==404, f"B GET {url} -> {r.status_code}")
before=json.dumps(test_db(tidA)["raspunsuri"],sort_keys=True)
r=profB.post(f"/salveaza-corectare/{ridA}",data={"nota_0":"10","nota_1":"10","nota_2":"10","feedback_general":"hack"}); check(r.status_code in (302,404), "B salveaza corectare")
check(json.dumps(test_db(tidA)["raspunsuri"],sort_keys=True)==before, "B nu a modificat notele lui A")
r=profB.post(f"/sterge-test/{tidA}"); check(tidA in id_teste(), f"B nu a sters testul lui A ({r.status_code})")
# ID - последовательные числа: подобранный чужой или несуществующий ID не открывает ничего
for url in ("/detalii-test/999999","/corecteaza-raspuns/999999","/exporta-bilete-pdf/999999","/raspunsuri-corecte/999999"):
    check(profB.get(url).status_code==404, f"inexistent {url}")
check(stud.get(f"/detalii-test-student/{tidB}").status_code==403, "student fara incercare: 403")
# панель и статистика B не содержат тестов A
pB=profB.get("/profesor").data.decode(); check(f"/detalii-test/{tidA}'" not in pB and "AAA001" not in pB and f"/detalii-test/{tidB}'" in pB, "dashboard B doar testele lui B")
sB=profB.get("/statistici-avansate").data.decode(); check("AAA001" not in sB and "BBB001" in sB, "statistici B fara testele lui A")
# владелец A по-прежнему всё может
for url in (f"/detalii-test/{tidA}",f"/raspunsuri-corecte/{tidA}",f"/test_creat_succes/{tidA}",f"/exporta-bilete-pdf/{tidA}",f"/exporta-raspunsuri-pdf/{tidA}",f"/corecteaza-raspuns/{ridA}"):
    check(profA.get(url).status_code==200, f"A GET {url}")
check(profA.post(f"/salveaza-corectare/{ridA}",data={"nota_0":"8","nota_1":"8","nota_2":"8","feedback_general":"ok"}).status_code==302 and test_db(tidA)["raspunsuri"][0]["nota"]==8.0, "A corecteaza")
# студент и аноним не видят страницу создания теста
for cl,nume in ((stud,"student"),(anon,"anonim")):
    r=cl.get(f"/test_creat_succes/{tidA}"); check(r.status_code==302, f"{nume} /test_creat_succes -> {r.status_code}")
    check(cl.get(f"/exporta-raspunsuri-pdf/{tidA}").status_code==302, f"{nume} export")

# --- XSS: имя студента и название дисциплины экранируются в экспорте ---
exp=profA.get(f"/exporta-raspunsuri-pdf/{tidA}").data.decode()
check("<script>alert(1)</script>" not in exp and "&lt;script&gt;alert(1)&lt;/script&gt;" in exp, "XSS: nume student escapat")
check("<b>Mate</b>" not in exp and "&lt;b&gt;Mate&lt;/b&gt;" in exp, "XSS: disciplina escapata")
exb=profA.get(f"/exporta-bilete-pdf/{tidA}").data.decode()
check("<b>Mate</b>" not in exb and "&lt;b&gt;Mate&lt;/b&gt;" in exb, "XSS bilete: disciplina")
sql("UPDATE questions SET text=%s WHERE id=%s",("Întrebare <img src=x onerror=alert(2)> de test?",test_db(tidA)["bilete"][0]["intrebari"][0]["id"]))
check("<img src=x" not in profA.get(f"/exporta-bilete-pdf/{tidA}").data.decode(), "XSS bilete: text intrebare")

# --- CSRF включён: POST без токена отклоняется ---
A.app.config["WTF_CSRF_ENABLED"]=True
c=A.app.test_client()
r=c.post("/login",data=dict(email="a@t.ro",parola="parola1",rol="profesor")); check(r.status_code==400, f"login fara token -> {r.status_code}")
tk=token(c); check(tk, "token in pagina de login")
r=c.post("/login",data=dict(email="a@t.ro",parola="parola1",rol="profesor",csrf_token=tk)); check(r.status_code==302, f"login cu token -> {r.status_code}")
r=c.post(f"/sterge-test/{tidA}"); check(r.status_code==400 and tidA in id_teste(), "stergere fara token respinsa")
dash=c.get("/profesor").data.decode(); tk2=_re2.search(r'name="csrf_token" value="([^"]+)"',dash)
check(tk2 is not None, "token in formularul de stergere (profesor)")
for pag in ("/creaza_test","/acceseaza-test-page"):
    pass
check(_re2.search(r'name="csrf_token"', c.get("/creaza_test").data.decode()), "token in formularul de creare")
# токен не истекает: сессия живёт дольше часа (студент решает тест)
check(A.app.config["WTF_CSRF_TIME_LIMIT"] is None, "token CSRF fara expirare")
A.app.config["WTF_CSRF_ENABLED"]=False

# --- конфигурация ---
src=open("app.py",encoding="utf-8").read()+open("config.py",encoding="utf-8").read()
check("get('FLASK_DEBUG', '0')" in src and "cheie_secreta_123" not in src and "dev-only-change-me" not in src, "debug oprit implicit, fara cheie in cod")
check(A.app.secret_key and len(A.app.secret_key)>=32, "secret_key puternica")
print("SECURITATE OK:",ok,"verificari")
