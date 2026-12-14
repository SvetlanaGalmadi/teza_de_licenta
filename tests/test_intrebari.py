"""Запуск: py tests/test_intrebari.py   (проверяет генерацию и проверку ответов без интернета и базы данных)"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # корень проекта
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

# ---------- повтор запроса при ограничении частоты (429) ----------
import importlib, types
importlib.reload(I)   # вернуть настоящий apel_ai (выше он подменялся)
pauze = []
I.time = types.SimpleNamespace(sleep=lambda x: pauze.append(x))
class R:
    def __init__(self, code, text="", headers=None, js=None):
        self.status_code, self.text, self.headers, self._js = code, text, headers or {}, js
    def json(self):
        if self._js is None: raise ValueError
        return self._js
raspunsuri = [R(429, "Too many requests"), R(429, "Too many requests", {"Retry-After": "20"}), R(200, "[]")]
I.requests = types.SimpleNamespace(post=lambda *a, **k: raspunsuri.pop(0))
check(I.apel_ai("x") == "[]" and len(pauze) == 2 and pauze[0] == 16 and pauze[1] == 20, f"429 -> pauza si repetare {pauze}")
raspunsuri = [R(429), R(429), R(429)]
pauze.clear()
check(I.apel_ai("x") is None and len(pauze) == 2, "429 de 3 ori -> None")
raspunsuri = [R(400, "bad")]
check(I.apel_ai("x") is None and not raspunsuri, "400 nu se repeta")
def cade(*a, **k): raise ConnectionError("fara net")
I.requests = types.SimpleNamespace(post=cade)
pauze.clear(); check(I.apel_ai("x") is None and len(pauze) == 2, "eroare retea -> repetari")
raspunsuri = [R(200, "", js={"choices": [{"message": {"content": "salut"}}]})]
I.requests = types.SimpleNamespace(post=lambda *a, **k: raspunsuri.pop(0))
check(I.apel_ai("x") == "salut", "format OpenAI")

# ---------- лимит бесплатного сервиса: 402 «Please wait 39 seconds» ----------
pauze.clear()
raspunsuri = [R(402, "Free limit reached: 1 reply every 45 seconds per IP. Please wait 39 seconds or get unlimited"), R(200, "ok")]
I.requests = types.SimpleNamespace(post=lambda *a, **k: raspunsuri.pop(0))
check(I.apel_ai("x") == "ok" and pauze == [41.0], f"402 -> asteapta {pauze}")
pauze.clear()
raspunsuri = [R(402, "Free limit reached"), R(200, "ok")]
check(I.apel_ai("x") == "ok" and pauze == [45], f"402 fara numar -> 45s {pauze}")

# ---------- мало запросов: 5 билетов x 5 вопросов = 25 вопросов -> 3 запроса, а не 5 ----------
importlib.reload(I)
cereri = []
def ai_numara(prompt, **k):
    cereri.append(1); return fals_ai(prompt)
I.apel_ai = ai_numara
b = I.genereaza_bilete(TEXT, 5, 5, ["unul", "multiplu", "adevarat_fals", "scurt", "deschis"])
check(len(cereri) == 3 and all(len(x["intrebari"]) == 5 for x in b), f"3 cereri pentru 25 intrebari: {len(cereri)}")
check(all("avertisment" not in x for x in b) and len({q["text"] for x in b for q in x["intrebari"]}) == 25, "25 intrebari unice")

# ---------- проверка набора: все открытые ответы - одним запросом ----------
cereri.clear()
def ai_nota(prompt, **k):
    cereri.append(1)
    return json.dumps([{"id": 1, "nota": 9, "feedback": "Bine."}, {"id": 3, "nota": 4, "feedback": "Incomplet."}])
I.apel_ai = ai_nota
qs = [q1, qd, q3, {"tip": "deschis", "text": "Ce este memoria RAM?", "corect": "Memoria RAM stochează temporar datele și programele în execuție."}]
rez = I.evalueaza_set(qs, ["1", "Sistemul de operare gestionează resursele", "fals", "Păstrează temporar date"])
check(len(cereri) == 1, "un singur apel AI pentru doua raspunsuri deschise")
check([r["nota"] for r in rez] == [10, 9, 10, 4] and not any(r["verificare_manuala"] for r in rez), f"note {[r['nota'] for r in rez]}")
cereri.clear()
rez = I.evalueaza_set([q1, q3], ["1", "fals"])
check(len(cereri) == 0, "fara raspunsuri deschise -> fara AI")
I.apel_ai = lambda *a, **k: None
rez = I.evalueaza_set(qs, ["1", "Sistemul de operare gestionează resursele hardware și oferă servicii programelor", "fals", ""])
check(rez[1]["verificare_manuala"] and rez[1]["nota"] >= 7 and rez[3]["nota"] == 0 and not rez[3]["verificare_manuala"], "AI cazut -> aproximativ + manual, gol = 0")

# ---------- Groq / любой OpenAI-совместимый сервис через AI_API_KEY ----------
import os as _os
importlib.reload(I)
I.time = types.SimpleNamespace(sleep=lambda x: pauze.append(x))
vazut = {}
def post_openai(url, json=None, headers=None, timeout=None):
    vazut.update(url=url, headers=headers, corp=json)
    return R(200, "", js={"choices": [{"message": {"content": "[1,2]"}}]})
I.requests = types.SimpleNamespace(post=post_openai)
_os.environ["AI_API_KEY"] = "gsk_test"
check(I.apel_ai("x") == "[1,2]", "raspuns OpenAI")
check(vazut["url"] == "https://api.groq.com/openai/v1/chat/completions" and vazut["headers"]["Authorization"] == "Bearer gsk_test", "url + cheie Groq")
check(vazut["corp"]["model"] == "openai/gpt-oss-120b" and vazut["corp"]["reasoning_effort"] == "low" and vazut["corp"]["max_tokens"] == 5500, "model implicit + reasoning low")
_os.environ.update(AI_BASE_URL="http://localhost:11434/v1/", AI_MODEL="qwen2.5")
I.apel_ai("x")
check(vazut["url"] == "http://localhost:11434/v1/chat/completions" and vazut["corp"]["model"] == "qwen2.5", "URL si model proprii (Ollama etc.)")
# Groq: «Please try again in 7.5s» -> ждём 9.5 с
pauze.clear()
raspunsuri = [R(429, '{"error":{"message":"Rate limit reached. Please try again in 7.5s."}}'), R(200, "", js={"choices": [{"message": {"content": "ok"}}]})]
I.requests = types.SimpleNamespace(post=lambda *a, **k: raspunsuri.pop(0))
check(I.apel_ai("x") == "ok" and pauze == [9.5], f"Groq 429 pauza {pauze}")
raspunsuri = [R(401, "Invalid API Key")]
check(I.apel_ai("x") is None and not raspunsuri, "401 nu se repeta")
# сервис не принимает reasoning_effort (400) -> повтор без него
trimise = []
def post_400(url, json=None, headers=None, timeout=None):
    trimise.append(dict(json))
    return R(400, "unknown field reasoning_effort") if "reasoning_effort" in json else R(200, "", js={"choices": [{"message": {"content": "ok"}}]})
I.requests = types.SimpleNamespace(post=post_400)
_os.environ["AI_MODEL"] = "openai/gpt-oss-120b"
check(I.apel_ai("x") == "ok" and "reasoning_effort" not in trimise[-1] and len(trimise) == 2, "400 -> repeta fara reasoning_effort")
for k in ("AI_API_KEY", "AI_BASE_URL", "AI_MODEL"): _os.environ.pop(k, None)

# ---------- языки: RO / RU / двуязычный тест ----------
importlib.reload(I)
check(I.limba_principala("Что такое маршрутизатор? Это сетевое устройство.") == "ru" and I.limba_principala("Ce este un router? Este un dispozitiv de rețea.") == "ro", "limba principala")
check(I.normalizeaza_limbi(["ru", "ro", "xx"]) == ["ro", "ru"] and I.normalizeaza_limbi([]) is None and I.normalizeaza_limbi(None) is None, "normalizeaza_limbi")
qb = {"tip": "unul", "text": "Ce este un router? / Что такое маршрутизатор?", "optiuni": ["Router / Маршрутизатор", "Switch / Коммутатор", "Hub / Концентратор"], "corect": 0}
check(I.valideaza_intrebare(qb, ["ro", "ru"]) and I.valideaza_intrebare(qb, None), "bilingv valid")
check(I.valideaza_intrebare({**qb, "text": "Ce este un router în rețea?"}, ["ro", "ru"]) is None, "bilingv cere ambele limbi")
check(I.valideaza_intrebare({**qb, "text": "Что такое маршрутизатор в сети?"}, ["ro"]) is None, "ro refuza rusa")
check(I.valideaza_intrebare({**qb, "text": "Ce este un router în rețea?"}, ["ru"]) is None, "ru refuza romana")
check(I.valideaza_intrebare({**qb, "text": "Что такое маршрутизатор в сети DNS?"}, ["ru"]) is not None, "ru accepta termeni latini")

TEXT_RU = " ".join(f"Предложение номер {n} описывает важное понятие из области компьютерных сетей и устройств." for n in range(40))
prompturi = []
def ai_bilingv(prompt, **k):
    prompturi.append(prompt)
    import re as _r
    tipuri = _r.findall(r'tip "(\w+)"', prompt); out = []
    for n, tp in enumerate(tipuri):
        # первый раз ИИ «забывает» язык (только русский) - код должен отклонить и спросить заново
        rus_doar = len(prompturi) == 1
        text = f"Вопрос номер {n} {'один' * (n + 1)} из материала?" + ("" if rus_doar else f" / Întrebarea numărul {n} {tp} din material?")
        b = {"tip": tp, "text": text}
        if tp == "unul": b.update(optiuni=["Маршрутизатор / Router", "Коммутатор / Switch", "Хаб / Hub"], corect=0)
        elif tp == "multiplu": b.update(optiuni=["Один / Unu", "Два / Doi", "Три / Trei", "Четыре / Patru"], corect=[0, 2])
        elif tp == "adevarat_fals": b.update(corect=True)
        elif tp == "scurt": b.update(corect=["маршрутизатор", "ruter"])
        else: b.update(corect="Эталонный ответ / Răspuns de referință pentru întrebare.")
        out.append(b)
    return json.dumps(out)
I.apel_ai = ai_bilingv
bl = I.genereaza_bilete(TEXT_RU, 1, 5, ["unul", "multiplu", "adevarat_fals", "scurt", "deschis"], limbi=["ro", "ru"])
check(len(prompturi) == 2, f"prima varianta (doar rusa) respinsa, a doua acceptata: {len(prompturi)} cereri")
check("TEST BILINGV" in prompturi[0] and "mai întâi rusă, apoi română" in prompturi[0], "promptul cere bilingv, principala = rusa")
check(bl[0]["limbi"] == ["ro", "ru"] and all(" / " in q["text"] for q in bl[0]["intrebari"]), "bilet bilingv cu limbi")
prompturi.clear()
b2 = I.genereaza_bilete(TEXT_RU, 1, 3, ["unul"])
check("TEST BILINGV" not in prompturi[0] and b2[0]["limbi"] == [], "fara limbi: limba fisierului")

qr = {"tip": "scurt", "text": "Какое устройство соединяет сети? / Ce dispozitiv conectează rețele?", "corect": ["маршрутизатор", "ruter"]}
check(I.evalueaza(qr, "Маршрутизатор")["nota"] == 10 and I.evalueaza(qr, "ruterul")["nota"] == 10, "scurt rusa/romana")
check(I.evalueaza(qr, "коммутатор", limbi=["ru"])["feedback"].startswith("❌ Неверно. Правильный ответ: маршрутизатор / ruter"), "feedback rusa")
check("Incorect" in I.evalueaza(qr, "x", limbi=["ro", "ru"])["feedback"] and "Неверно" in I.evalueaza(qr, "x", limbi=["ro", "ru"])["feedback"], "feedback bilingv")
check(I.evalueaza(qr, "")["raspuns_text"] == "(fără răspuns)" and I.evalueaza(qr, "", limbi=["ru"])["raspuns_text"] == "(нет ответа)", "text fara raspuns pe limbi")
check(I.text_raspuns_corect({"tip": "adevarat_fals", "corect": True}, ["ru"]) == "Верно", "AF rusa")
check("rusă" in I._limba_feedback(["ru"]) and "română și rusă" in I._limba_feedback(["ro", "ru"]), "limba feedback AI")

print(f"OK: {ok_count} проверок пройдено")
