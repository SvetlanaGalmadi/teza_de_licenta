import copy, json
DB = {"users": {}, "tests": {}}

class Cur:
    def __init__(self): self.rows = []
    def execute(self, sql, p=()):
        q = " ".join(sql.split()).replace(" FOR UPDATE", "")
        self.rows = []
        if q.startswith(("CREATE", "ALTER")): return
        if q.startswith("SELECT * FROM users WHERE email = %s AND rol = %s"):
            u = DB["users"].get(p[0]); self.rows = [copy.deepcopy(u)] if u and u["rol"] == p[1] else []
        elif q.startswith("SELECT email FROM users"):
            self.rows = [{"email": p[0]}] if p[0] in DB["users"] else []
        elif q.startswith("INSERT INTO users"):
            DB["users"][p[0]] = {"email": p[0], "nume": p[1], "parola": p[2], "rol": p[3]}
        elif q.startswith("UPDATE users SET parola"):
            DB["users"][p[1]]["parola"] = p[0]
        elif q.startswith("INSERT INTO tests"):
            cols = ["id","disciplina","data_deschidere","data_inchidere","grupa","cod_acces","timp_limita","profesor","profesor_nume","bilete","fisier_sursa","data_creare","raspunsuri","incercari_max"]
            t = dict(zip(cols, p)); t["bilete"] = json.loads(t["bilete"]); t["raspunsuri"] = json.loads(t["raspunsuri"]); t["sesiuni"] = {}
            DB["tests"][t["id"]] = t
        elif q.startswith("SELECT * FROM tests WHERE cod_acces"):
            self.rows = [copy.deepcopy(t) for t in DB["tests"].values() if t["cod_acces"] == p[0]]
        elif q.startswith("SELECT * FROM tests WHERE id"):
            self.rows = [copy.deepcopy(DB["tests"][p[0]])] if p[0] in DB["tests"] else []
        elif q.startswith("SELECT raspunsuri FROM tests WHERE id"):
            self.rows = [{"raspunsuri": copy.deepcopy(DB["tests"][p[0]]["raspunsuri"])}] if p[0] in DB["tests"] else []
        elif q.startswith("SELECT * FROM tests WHERE profesor"):
            self.rows = [copy.deepcopy(t) for t in DB["tests"].values() if t["profesor"] == p[0]]
        elif q.startswith("SELECT * FROM tests"):
            self.rows = [copy.deepcopy(t) for t in DB["tests"].values()]
        elif q.startswith("SELECT fisier_sursa"):
            t = DB["tests"].get(p[0]); self.rows = [{"fisier_sursa": t["fisier_sursa"], "profesor": t["profesor"]}] if t else []
        elif q.startswith("DELETE FROM tests"):
            DB["tests"].pop(p[0], None)
        elif q.startswith("UPDATE tests SET raspunsuri"):
            DB["tests"][p[1]]["raspunsuri"] = json.loads(p[0])
        elif q.startswith("UPDATE tests SET sesiuni"):
            DB["tests"][p[1]]["sesiuni"] = json.loads(p[0])
        elif q.startswith("UPDATE tests SET bilete"):
            DB["tests"][p[1]]["bilete"] = json.loads(p[0])
        else:
            raise RuntimeError("SQL neprevazut in test: " + q)
    def fetchone(self): return self.rows[0] if self.rows else None
    def fetchall(self): return self.rows
    def close(self): pass

class Conn:
    def cursor(self, **k): return Cur()
    def commit(self): pass
    def rollback(self): pass
    def close(self): pass
