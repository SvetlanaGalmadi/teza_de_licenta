"""Серверный контроль времени и попыток, редактирование вопросов преподавателем.
Запуск: py tests/test_sesiuni.py   (база данных и ИИ не нужны - подменяются)
"""
import copy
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



import re as _re
from datetime import datetime, timedelta
def reg_login(cl, email, rol, nume):
    cl.post("/register",data=dict(nume=nume,email=email,parola="parola1",confirm_parola="parola1",rol=rol))
    r=cl.post("/login",data=dict(email=email,parola="parola1",rol=rol)); check(r.status_code==302, f"login {email}")
profA=A.app.test_client(); profB=A.app.test_client(); st1=A.app.test_client(); st2=A.app.test_client(); anon=A.app.test_client()
reg_login(profA,"a@t.ro","profesor","Prof A"); reg_login(profB,"b@t.ro","profesor","Prof B")
reg_login(st1,"s1@t.ro","student","Student Unu"); reg_login(st2,"s2@t.ro","student","Student Doi")

def fals_ai(prompt, **k):
    tipuri=_re.findall(r'tip "(\w+)"', prompt); out=[]
    for n,t in enumerate(tipuri):
        b={"tip":t,"text":f"Întrebare de test numărul {n} pentru tipul {t} din material?"}
        if t=="unul": b.update(optiuni=["Varianta A1","Varianta B2","Varianta C3","Varianta D4"],corect=1)
        elif t=="multiplu": b.update(optiuni=["Opt aaa","Opt bbb","Opt ccc","Opt ddd"],corect=[0,2])
        elif t=="adevarat_fals": b.update(corect=False)
        elif t=="scurt": b.update(corect=["ruter"])
        else: b.update(corect="Referința pentru întrebarea deschisă din material.")
        out.append(b)
    return json.dumps(out)
I.apel_ai=fals_ai
txt=" ".join(f"Propoziția {n} explică un concept important despre sisteme de calcul și rețele." for n in range(40))
r=profA.post("/creaza_test",data={"disciplina":"Retele","data_deschidere":"2020-01-01T10:00","data_inchidere":"2099-01-01T10:00","grupa":"G1","cod_acces":"TIME01","numar_bilete":"2","timp_limita":"30","incercari_max":"1","numar_intrebari":"4","tipuri":["unul","multiplu","adevarat_fals","scurt"],"fisier_teme":(io.BytesIO(txt.encode()),"m.txt")},content_type="multipart/form-data")
check(r.status_code==302, f"creare {r.status_code}")
tid=list(DB["tests"])[0]; T=DB["tests"][tid]
check(T["incercari_max"]==1 and T["sesiuni"]=={}, "incercari_max salvat, sesiuni goale")
def timer(html):
    m=_re.search(r"startTimer\((\d+)\)", html); return int(m.group(1)) if m else None
def raspunde(cl, bilet, extra=None):
    d={"test_id":tid,"bilet_id":bilet["id"]}
    for i,q in enumerate(bilet["intrebari"]):
        d[f"raspuns_{i}"]="0" if q["tip"] in ("unul",) else ("fals" if q["tip"]=="adevarat_fals" else "ruter")
        if q["tip"]=="multiplu": d[f"raspuns_{i}"]=["0","2"]
    d.update(extra or {}); return cl.post("/trimite-raspunsuri",data=d)
bilet_dupa_id=lambda bid: next(b for b in DB["tests"][tid]["bilete"] if b["id"]==bid)

# ================= ВРЕМЯ И ПОПЫТКИ =================
# студент, не открывавший тест, не может отправить ответы
r=raspunde(st1, DB["tests"][tid]["bilete"][0]); check(r.status_code==403 and not DB["tests"][tid]["raspunsuri"], "fara incercare activa -> respins")

h=st1.post("/acceseaza-test",data={"cod_acces":"TIME01"}); check(h.status_code==200, "acces")
inc=DB["tests"][tid]["sesiuni"]["s1@t.ro"]; check(len(inc)==1 and inc[0]["trimis"] is False, "incercare inregistrata")
t0=timer(h.data.decode()); check(t0 is not None and 1790<=t0<=1800, f"timer de pe server ~1800s: {t0}")
bid=inc[0]["bilet_id"]

# повторный вход: тот же билет, без новой попытки, время не сбрасывается
inc[0]["inceput"]=(datetime.now()-timedelta(seconds=600)).isoformat(timespec="seconds")
h2=st1.post("/acceseaza-test",data={"cod_acces":"TIME01"})
check(len(DB["tests"][tid]["sesiuni"]["s1@t.ro"])==1 and DB["tests"][tid]["sesiuni"]["s1@t.ro"][0]["bilet_id"]==bid, "reintrare = acelasi bilet")
t1=timer(h2.data.decode()); check(1190<=t1<=1200, f"timpul ramas dupa 10 minute ~1200s: {t1}")
for _ in range(5):
    st1.post("/acceseaza-test",data={"cod_acces":"TIME01"})
check(len(DB["tests"][tid]["sesiuni"]["s1@t.ro"])==1, "reintrarile repetate nu consuma incercari si nu schimba biletul")

# подмена билета в форме не работает, повторная отправка отклоняется
alt=next(b for b in DB["tests"][tid]["bilete"] if b["id"]!=bid)
r=raspunde(st1, bilet_dupa_id(bid), extra={"bilet_id":alt["id"]}); check(r.status_code==200, f"trimitere {r.status_code}")
rasp=DB["tests"][tid]["raspunsuri"]; check(len(rasp)==1 and rasp[0]["bilet_id"]==bid, "biletul ales de client e ignorat")
check(DB["tests"][tid]["sesiuni"]["s1@t.ro"][0]["trimis"] is True, "incercare marcata trimisa")
r=raspunde(st1, bilet_dupa_id(bid)); check(r.status_code==403 and len(DB["tests"][tid]["raspunsuri"])==1, "trimitere dubla respinsa")

# лимит попыток = 1
r=st1.post("/acceseaza-test",data={"cod_acces":"TIME01"}); check(r.status_code==403, f"incercari epuizate -> {r.status_code}")
# другой студент не зависит
check(st2.post("/acceseaza-test",data={"cod_acces":"TIME01"}).status_code==200, "alt student poate")

# 2 попытки: новая попытка; просроченная отправка отклоняется
DB["tests"][tid]["incercari_max"]=2
r=st1.post("/acceseaza-test",data={"cod_acces":"TIME01"}); check(r.status_code==200 and len(DB["tests"][tid]["sesiuni"]["s1@t.ro"])==2, "a doua incercare")
sess=DB["tests"][tid]["sesiuni"]["s1@t.ro"]; bid2=sess[1]["bilet_id"]
sess[1]["inceput"]=(datetime.now()-timedelta(seconds=30*60+121+5)).isoformat(timespec="seconds")
r=raspunde(st1, bilet_dupa_id(bid2)); check(r.status_code==403 and len(DB["tests"][tid]["raspunsuri"])==1, f"trimitere dupa expirare respinsa ({r.status_code})")
r=st1.post("/acceseaza-test",data={"cod_acces":"TIME01"}); check(r.status_code==403, "incercarea expirata nefolosita consuma o incercare")

# в пределах запаса (2 минуты) ответы принимаются
DB["tests"][tid]["incercari_max"]=3
r=st1.post("/acceseaza-test",data={"cod_acces":"TIME01"}); check(r.status_code==200, "a treia incercare")
sess=DB["tests"][tid]["sesiuni"]["s1@t.ro"]; bid3=sess[2]["bilet_id"]
sess[2]["inceput"]=(datetime.now()-timedelta(seconds=30*60+60)).isoformat(timespec="seconds")
r=raspunde(st1, bilet_dupa_id(bid3)); check(r.status_code==200 and len(DB["tests"][tid]["raspunsuri"])==2, "in limita de gratie se accepta")

# старые тесты (без новых колонок) работают: 1 попытка, 60 минут
DB["tests"]["vechi"]={**copy.deepcopy(DB["tests"][tid]),"id":"vechi","cod_acces":"OLD001","raspunsuri":[]}
DB["tests"]["vechi"].pop("sesiuni"); DB["tests"]["vechi"].pop("incercari_max"); DB["tests"]["vechi"]["timp_limita"]=None
h=st2.post("/acceseaza-test",data={"cod_acces":"OLD001"}); check(h.status_code==200 and 3590<=timer(h.data.decode())<=3600, "test vechi: 60 min implicit")

# ================= РЕДАКТИРОВАНИЕ ВОПРОСОВ =================
profA.post("/creaza_test",data={"disciplina":"Retele2","data_deschidere":"2020-01-01T10:00","data_inchidere":"2099-01-01T10:00","grupa":"G1","cod_acces":"EDIT01","numar_bilete":"2","timp_limita":"30","incercari_max":"1","numar_intrebari":"4","tipuri":["unul","multiplu","adevarat_fals","scurt"],"fisier_teme":(io.BytesIO(txt.encode()),"m2.txt")},content_type="multipart/form-data")
eid=[i for i,t in DB["tests"].items() if t["cod_acces"] if t.get("disciplina")=="Retele2"][0]
def formular(bilete, **mod):
    f={}
    for b,bl in enumerate(bilete):
        for i,q in enumerate(bl["intrebari"]):
            p=f"b{b}_q{i}_"; f[p+"text"]=q["text"]; f[p+"explicatie"]=q.get("explicatie","")
            if q["tip"] in ("unul","multiplu"):
                for k,o in enumerate(q["optiuni"]): f[p+f"opt{k}"]=o
                f[p+"corect"]=str(q["corect"]) if q["tip"]=="unul" else [str(x) for x in q["corect"]]
            elif q["tip"]=="adevarat_fals": f[p+"corect"]="adevarat" if q["corect"] else "fals"
            elif q["tip"]=="scurt": f[p+"corect"]="\n".join(q["corect"])
            else: f[p+"corect"]=q["corect"]
    for k,v in mod.items():
        if v is None: f.pop(k,None)
        else: f[k]=v
    return f
orig=copy.deepcopy(DB["tests"][eid]["bilete"])
tipuri_b0=[q["tip"] for q in orig[0]["intrebari"]]; iu=tipuri_b0.index("unul"); im=tipuri_b0.index("multiplu")

r=profA.get(f"/editeaza-test/{eid}"); check(r.status_code==200 and f"b0_q{iu}_text" in r.data.decode(), "pagina de editare")
# нормальная правка: текст, верный вариант, пояснение; порядок вариантов НЕ перемешивается
opt_inainte=orig[0]["intrebari"][iu]["optiuni"]
r=profA.post(f"/editeaza-test/{eid}",data=formular(orig,**{f"b0_q{iu}_text":"Întrebare corectată de profesor pentru test?",f"b0_q{iu}_corect":"3",f"b0_q{iu}_explicatie":"Explicație nouă"}))
check(r.status_code==302, f"salvare editare {r.status_code}")
nou=DB["tests"][eid]["bilete"][0]["intrebari"][iu]
check(nou["text"].startswith("Întrebare corectată") and nou["corect"]==3 and nou["optiuni"]==opt_inainte and nou["explicatie"]=="Explicație nouă", "editare aplicata fara amestecarea variantelor")
check(DB["tests"][eid]["bilete"][1]==orig[1], "celelalte bilete neschimbate")
# изменённый вопрос проверяется по новому ответу
q_nou=DB["tests"][eid]["bilete"][0]["intrebari"][iu]
check(I.evalueaza(q_nou,"3")["nota"]==10 and I.evalueaza(q_nou,"1")["nota"]==0, "evaluarea foloseste raspunsul corectat")

# некорректные правки отклоняются, данные не меняются
inainte=copy.deepcopy(DB["tests"][eid]["bilete"])
r=profA.post(f"/editeaza-test/{eid}",data=formular(inainte,**{f"b0_q{iu}_corect":None})); check(r.status_code==200 and "întrebarea" in r.data.decode() and DB["tests"][eid]["bilete"]==inainte, "unul fara raspuns corect -> eroare")
r=profA.post(f"/editeaza-test/{eid}",data=formular(inainte,**{f"b0_q{im}_corect":["1"]})); check(r.status_code==200 and DB["tests"][eid]["bilete"]==inainte, "multiplu cu 1 raspuns -> eroare")
r=profA.post(f"/editeaza-test/{eid}",data=formular(inainte,**{f"b0_q{iu}_opt1":""})); check(r.status_code==200 and DB["tests"][eid]["bilete"]==inainte, "varianta goala -> eroare")
r=profA.post(f"/editeaza-test/{eid}",data=formular(inainte,**{f"b0_q{iu}_text":"scurt"})); check(r.status_code==200 and DB["tests"][eid]["bilete"]==inainte, "text prea scurt -> eroare")
# удаление вопроса; нельзя удалить все вопросы билета
r=profA.post(f"/editeaza-test/{eid}",data=formular(inainte,**{f"b1_q0_sterge":"1"})); check(r.status_code==302 and len(DB["tests"][eid]["bilete"][1]["intrebari"])==len(inainte[1]["intrebari"])-1, "intrebare stearsa")
cur_b=copy.deepcopy(DB["tests"][eid]["bilete"])
toate={f"b1_q{i}_sterge":"1" for i in range(len(cur_b[1]["intrebari"]))}
r=profA.post(f"/editeaza-test/{eid}",data=formular(cur_b,**toate)); check(r.status_code==200 and "cel puțin o întrebare" in r.data.decode() and DB["tests"][eid]["bilete"]==cur_b, "nu se pot sterge toate intrebarile")

# чужой преподаватель и студент
check(profB.get(f"/editeaza-test/{eid}").status_code==404 and profB.post(f"/editeaza-test/{eid}",data=formular(cur_b)).status_code==404, "alt profesor: 404")
check(st1.get(f"/editeaza-test/{eid}").status_code==302 and anon.get(f"/editeaza-test/{eid}").status_code==302, "student/anonim: redirect")
# после начала тестирования - только чтение
st2.post("/acceseaza-test",data={"cod_acces":"EDIT01"})
r=profA.get(f"/editeaza-test/{eid}"); check(r.status_code==200 and "nu mai poate fi modificat" in r.data.decode() and "Salvează" not in r.data.decode(), "editare blocata dupa start")
snap=copy.deepcopy(DB["tests"][eid]["bilete"])
r=profA.post(f"/editeaza-test/{eid}",data=formular(snap,**{f"b0_q0_text":"Încercare de modificare după început?"})); check(r.status_code==403 and DB["tests"][eid]["bilete"]==snap, "POST blocat dupa start")
# ссылки на редактирование на страницах преподавателя
check(f"/editeaza-test/{eid}" in profA.get(f"/raspunsuri-corecte/{eid}").data.decode() and f"/editeaza-test/{eid}" in profA.get(f"/detalii-test/{eid}").data.decode(), "linkuri catre editare")
print("SESIUNI+EDITARE OK:",ok,"verificari")
