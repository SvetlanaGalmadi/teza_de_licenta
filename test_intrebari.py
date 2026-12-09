"""Запуск: py test_intrebari.py   (проверяет генерацию и проверку ответов без интернета и базы данных)"""
import json
import intrebari as I

ok_count = 0
def check(cond, msg):
    global ok_count
    assert cond, "FAIL: " + msg
    ok_count += 1

# ---------- проверка закрытых вопросов ----------
q1 = {"tip": "unul", "text": "Care este capitala Moldovei?", "optiuni": ["Bălți", "Chișinău", "Cahul"], "corect": 1, "explicatie": "Capitala este Chișinău."}
check(I.evalueaza(q1, "1")["nota"] == 10, "unul corect")
check(I.evalueaza(q1, "0")["nota"] == 0, "unul gresit")
check(I.evalueaza(q1, None)["nota"] == 0, "unul fara raspuns")
check("Chișinău" in I.evalueaza(q1, "0")["feedback"], "feedback arata raspunsul corect")

q2 = {"tip": "multiplu", "text": "Care sunt limbaje de programare?", "optiuni": ["Python", "HTML", "Java", "CSS"], "corect": [0, 2]}
check(I.evalueaza(q2, ["0", "2"])["nota"] == 10, "multiplu toate")
check(I.evalueaza(q2, ["0"])["nota"] == 5, "multiplu partial")
check(I.evalueaza(q2, ["0", "1"])["nota"] == 0, "multiplu 1 buna 1 rea = 0")
check(I.evalueaza(q2, ["0", "2", "1"])["nota"] == 5, "multiplu extra gresit scade")
check(I.evalueaza(q2, [])["nota"] == 0, "multiplu gol")

q3 = {"tip": "adevarat_fals", "text": "Python este un limbaj compilat.", "corect": False}
check(I.evalueaza(q3, "fals")["nota"] == 10, "af corect")
check(I.evalueaza(q3, "adevarat")["nota"] == 0, "af gresit")
check(I.evalueaza(q3, "")["raspuns_text"] == "(fără răspuns)", "af gol")

q4 = {"tip": "scurt", "text": "Ce protocol traduce nume în adrese IP?", "corect": ["DNS", "Domain Name System"]}
check(I.evalueaza(q4, " dns ")["nota"] == 10, "scurt spatii/caz")
check(I.evalueaza(q4, "domain name system")["nota"] == 10, "scurt varianta")
check(I.evalueaza(q4, "DHCP")["nota"] == 0, "scurt gresit")
q5 = {"tip": "scurt", "text": "Câți biți are o adresă IPv4?", "corect": ["32"]}
check(I.evalueaza(q5, "32")["nota"] == 10 and I.evalueaza(q5, "32,0")["nota"] == 10, "scurt numar")
check(I.evalueaza(q5, "64")["nota"] == 0, "scurt numar gresit")
q6 = {"tip": "scurt", "text": "Ce dispozitiv conectează rețele diferite?", "corect": ["ruter"]}
check(I.evalueaza(q6, "Ruter")["nota"] == 10 and I.evalueaza(q6, "ruterul")["nota"] == 10, "scurt fuzzy")
q7 = {"tip": "scurt", "text": "Ce versiune IP are adrese de 128 biți?", "corect": ["IPv6"]}
check(I.evalueaza(q7, "IPv4")["nota"] == 0, "ipv4 != ipv6")
check(I.evalueaza({"tip":"scurt","text":"Cum se numește litera ș?","corect":["Șarpe"]}, "sarpe")["nota"] == 10, "diacritice")

# ---------- открытые вопросы: никакой случайности ----------
qd = {"tip": "deschis", "text": "Ce este un sistem de operare?", "corect": "Sistemul de operare gestionează resursele hardware și oferă servicii programelor."}
I.apel_ai = lambda *a, **k: None   # ИИ недоступен -> запасной вариант
r1 = [I.evalueaza(qd, "Sistemul de operare gestionează resursele hardware și oferă servicii programelor") for _ in range(5)]
check(len({x["nota"] for x in r1}) == 1, "deschis fallback deterministic")
check(r1[0]["verificare_manuala"] is True and r1[0]["nota"] >= 7, "deschis fallback bun + manual")
check(I.evalueaza(qd, "Nu știu")["nota"] < 4, "deschis fallback slab")
check(I.evalueaza(qd, "")["nota"] == 0, "deschis gol")
I.apel_ai = lambda *a, **k: '```json\n{"nota": 8.5, "feedback": "Bine."}\n```'
r = I.evalueaza(qd, "Gestionează resursele")
check(r["nota"] == 8.5 and r["verificare_manuala"] is False, "deschis AI")
I.apel_ai = lambda *a, **k: '{"nota": 99, "feedback": "x"}'
check(I.evalueaza(qd, "Gestionează resursele")["verificare_manuala"] is True, "nota AI invalida -> fallback")
old = I.normalizeaza_intrebare("Întrebare veche fără răspuns de referință?")
I.apel_ai = lambda *a, **k: None
r = I.evalueaza(old, "ceva")
check(r["nota"] == 0 and r["verificare_manuala"], "intrebare veche fara referinta -> manual")

# ---------- публичная версия билета не содержит ответов ----------
pub = I.publica_bilet({"id": "t1", "intrebari": [q1, q2, q3, q4, qd, "veche?"]})
check(all("corect" not in x and "explicatie" not in x for x in pub["intrebari"]), "publica_bilet fara raspunsuri")
check(len(pub["intrebari"]) == 6 and pub["intrebari"][5]["tip"] == "deschis", "publica_bilet normalizeaza vechi")

# ---------- валидация того, что вернул ИИ ----------
V = I.valideaza_intrebare
check(V({"tip": "unul", "text": "Ce este o variabilă?", "optiuni": ["a1", "b2", "c3", "d4"], "corect": 2}) is not None, "valid unul")
check(V({"tip": "unul", "text": "Ce este o variabilă?", "optiuni": ["a1", "b2", "c3", "d4"], "corect": 7}) is None, "unul indice invalid")
check(V({"tip": "unul", "text": "Ce este o variabilă?", "optiuni": ["a1", "a1", "c3"], "corect": 0}) is None, "optiuni duplicate")
check(V({"tip": "unul", "text": "Ce este o variabilă?", "optiuni": ["a1", "b2", "Toate de mai sus"], "corect": 0}) is None, "toate de mai sus")
check(V({"tip": "unul", "text": "Ce este o variabilă?", "optiuni": ["a1", "b2", "c3"], "corect": "B"})["corect"] in (0,1,2), "litera -> indice")
check(V({"tip": "multiplu", "text": "Alege limbajele corecte:", "optiuni": ["a1", "b2", "c3", "d4"], "corect": [0]}) is None, "multiplu cu 1 corect respins")
check(V({"tip": "multiplu", "text": "Alege limbajele corecte:", "optiuni": ["a1", "b2", "c3", "d4"], "corect": [0, 1, 2, 3]}) is None, "multiplu toate corecte respins")
check(V({"tip": "adevarat_fals", "text": "Afirmație despre rețele.", "corect": "Adevărat"})["corect"] is True, "af string")
check(V({"tip": "adevarat_fals", "text": "Afirmație despre rețele.", "corect": "poate"}) is None, "af invalid")
check(V({"tip": "scurt", "text": "Ce este DNS-ul?", "corect": "DNS"})["corect"] == ["DNS"], "scurt string -> lista")
check(V({"tip": "deschis", "text": "Explică modelul OSI.", "corect": "scurt"}) is None, "deschis referinta prea scurta")
check(V({"tip": "xyz", "text": "Întrebare necunoscută aici?"}) is None, "tip necunoscut")
check(V("text simplu") is None, "nu dict")
# перемешивание не ломает правильный ответ
for _ in range(200):
    v = V({"tip": "multiplu", "text": "Alege limbajele de programare:", "optiuni": ["Python", "HTML", "Java", "CSS"], "corect": [0, 2]})
    check(sorted(v["optiuni"][i] for i in v["corect"]) == ["Java", "Python"], "shuffle pastreaza raspunsul corect")
    v = V({"tip": "unul", "text": "Care este capitala Moldovei?", "optiuni": ["Bălți", "Chișinău", "Cahul"], "corect": 1})
    check(v["optiuni"][v["corect"]] == "Chișinău", "shuffle unul")

# ---------- генерация (ИИ подменён) ----------
TEXT = " ".join(f"Propoziția numărul {n} descrie un concept important din domeniul calculatoarelor și rețelelor." for n in range(40))
def fals_ai(prompt, **k):
    # Читаем из промпта, какие типы просят, и возвращаем по одному вопросу каждого типа (+ один неправильный)
    import re
    tipuri = re.findall(r'tip "(\w+)"', prompt)
    out = []
    for n, t in enumerate(tipuri):
        base = {"text": f"Întrebare generată numărul {n} pentru {t}, versiunea {len(prompt)}?"}
        if t == "unul": base.update(tip=t, optiuni=["a1", "b2", "c3", "d4"], corect=1)
        elif t == "multiplu": base.update(tip=t, optiuni=["a1", "b2", "c3", "d4"], corect=[0, 2])
        elif t == "adevarat_fals": base.update(tip=t, corect=True, text=f"Afirmație numărul {n}, versiunea {len(prompt)}.")
        elif t == "scurt": base.update(tip=t, corect=["ceva"])
        else: base.update(tip=t, corect="Un răspuns de referință suficient de lung.")
        out.append(base)
    out.append({"tip": "unul", "text": "Întrebare stricată fără variante", "corect": 1})
    return "```json\n" + json.dumps(out) + "\n```"
I.apel_ai = fals_ai
bilete = I.genereaza_bilete(TEXT, 3, 5, ["unul", "multiplu", "adevarat_fals", "scurt"], cod_acces_fn=lambda: "ABC123")
check(len(bilete) == 3 and all(len(b["intrebari"]) == 5 for b in bilete), "3 bilete x 5 intrebari")
check(all("avertisment" not in b for b in bilete), "fara avertisment cand AI merge")
check(all(I.valideaza_intrebare(q) is not None for b in bilete for q in b["intrebari"]), "toate intrebarile valide")
tipuri_b1 = {q["tip"] for q in bilete[0]["intrebari"]}
check(tipuri_b1 == {"unul", "multiplu", "adevarat_fals", "scurt"}, "toate tipurile prezente")
check(len({q["text"] for b in bilete for q in b["intrebari"]}) == 15, "fara dubluri")

# ИИ недоступен -> запасной вариант, без долгого ожидания и с предупреждением
vazut = []
I.apel_ai = lambda *a, **k: vazut.append(1)  # возвращает None
bilete = I.genereaza_bilete(TEXT, 4, 3, ["unul"])
check(len(vazut) == 1, "AI cazut: un singur apel, nu asteptam timeout pe fiecare bilet")
check(all(len(b["intrebari"]) >= 1 and b.get("avertisment") for b in bilete), "fallback cu avertisment")

# слишком короткий материал -> понятная ошибка, а не пустые билеты
try:
    I.apel_ai = lambda *a, **k: None
    I.genereaza_bilete("Text scurt.", 2, 3)
    check(False, "text scurt trebuia sa dea eroare")
except ValueError:
    check(True, "text scurt -> ValueError")

# ИИ возвращает мусор -> 3 попытки, потом запасной вариант
I.apel_ai = lambda *a, **k: "nu pot ajuta"
bilete = I.genereaza_bilete(TEXT, 1, 2, ["scurt"])
check(bilete[0].get("avertisment"), "gunoi -> fallback")

print(f"OK: {ok_count} проверок пройдено")
