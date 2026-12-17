"""Загрузка материалов: .txt, .docx, имена файлов на кириллице/китайском, длинный текст, несколько билетов.
Запуск: py tests/test_fisiere.py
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
        return '{"nota": 9, "feedback": "Bun."}'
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


import docx as _docx
def mk_docx(paras):
    d=_docx.Document()
    for p in paras: d.add_paragraph(p)
    b=io.BytesIO(); d.save(b); b.seek(0); return b
long_txt=" ".join(f"Propoziția {n} explică un concept important despre sisteme de calcul, rețele și securitate informatică." for n in range(600))
cases={
 "txt lung 5 bilete": (io.BytesIO(long_txt.encode()),"m.txt","5","8"),
 "docx": (mk_docx(["Capitolul 1","Calculatorul este format din procesor și memorie. "*5]+[f"Paragraful {n}: rețelele conectează calculatoare între ele prin protocoale." for n in range(40)]),"документ.docx","3","5"),
 "docx scurt": (mk_docx(["Text foarte scurt dar peste cincizeci de caractere ca sa treaca de verificare."]),"测试 файл.docx","2","5"),
}
for nume,(f,fn,nb,ni) in cases.items():
    sql("DELETE FROM tests")
    r=prof.post("/creaza_test",data={"disciplina":"X","data_deschidere":"2020-01-01T10:00","data_inchidere":"2099-01-01T10:00","grupa":"G","cod_acces":"C1","numar_bilete":nb,"timp_limita":"30","numar_intrebari":ni,"tipuri":["unul","multiplu","adevarat_fals","scurt","deschis"],"fisier_teme":(f,fn)},content_type="multipart/form-data")
    check(r.status_code==302, f"{nume}: {r.status_code} {r.data[:150]}")

print("FISIERE OK:",ok,"verificari")
