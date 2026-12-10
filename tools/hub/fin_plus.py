"""Finanças+: página das Finanças (administrador, conta de teste e membro).
Mês navegável, registo rápido, orçamentos por categoria, previsão do mês, movimentos editáveis,
despesas fixas com 'marcar pago', dívidas com progresso, metas, histórico de 6 meses e exportação CSV.
Textos em PT-PT; as traduções EN estão em i18n/en.json (secção web)."""
import calendar, csv, datetime, html, io, os

CATS = ["casa", "contas", "comida", "restaurantes", "transportes", "combustivel", "saude", "farmacia", "roupa", "lazer", "ginasio",
        "educacao", "tecnologia", "viagens", "prestacoes", "presentes", "trabalho", "salario", "outros"]
INCOME = ("salario", "trabalho", "presentes", "outros")
ICON = {"casa": "🏠", "contas": "💡", "comida": "🛒", "restaurantes": "🍽️", "transportes": "🚌", "combustivel": "⛽", "saude": "🩺",
        "farmacia": "💊", "roupa": "👕", "lazer": "🎉", "ginasio": "🏋️", "educacao": "📚", "tecnologia": "💻", "viagens": "✈️",
        "prestacoes": "💳", "presentes": "🎁", "trabalho": "💼", "salario": "💰", "outros": "📦"}
LABEL = {"casa": "Casa", "contas": "Contas", "comida": "Supermercado", "restaurantes": "Restaurantes", "transportes": "Transportes",
         "combustivel": "Combustível", "saude": "Saúde", "farmacia": "Farmácia", "roupa": "Roupa", "lazer": "Lazer", "ginasio": "Ginásio",
         "educacao": "Educação", "tecnologia": "Tecnologia", "viagens": "Viagens", "prestacoes": "Prestações", "presentes": "Presentes",
         "trabalho": "Trabalho", "salario": "Salário", "outros": "Outros"}
MES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]
MES3 = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
DIA = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
ROUTES = ("/add", "/mov/del", "/mov/edit", "/mov/dup", "/budget/set", "/recurring/add", "/recurring/del", "/recurring/pay", "/recurring/unpay",
          "/debt/add", "/debt/pay", "/debt/del", "/debt/due", "/acc/add", "/acc/set", "/acc/del", "/acc/transfer",
          "/import", "/import/undo", "/goal/add", "/goal/move", "/goal/del")
COLOR = {"casa": "#4a7bd0", "contas": "#50c0c0", "comida": "#70d080", "restaurantes": "#e0b050", "transportes": "#a070e0",
         "combustivel": "#c08040", "saude": "#e07090", "farmacia": "#f0a0c0", "roupa": "#8090f0", "lazer": "#f07070", "ginasio": "#40a0a0",
         "educacao": "#b0d060", "tecnologia": "#6070a0", "viagens": "#40c0f0", "prestacoes": "#d05050", "presentes": "#f0c0a0",
         "trabalho": "#909090", "salario": "#909090", "outros": "#808080"}
# palavras-chave da descrição bancária -> categoria (importação CSV)
KW = [("salario", "salário|salario|vencimento|ordenado|payroll|salary"), ("combustivel", "galp|repsol|bp |cepsa|prio |combust"),
      ("comida", "continente|pingo doce|lidl|aldi|minipreço|minipreco|intermarch|mercadona|auchan|supermerc|froiz|spar "),
      ("restaurantes", "restaur|mcdonald|burger king|kfc|telepizza|glovo|uber eats|ubereats|bolt food|café|cafe |pastelaria|padaria"),
      ("transportes", "uber|bolt|carris|metro|cp |comboio|navegante|via verde|portagem|brisa|parking|estaciona"),
      ("farmacia", "farmácia|farmacia|wells"), ("saude", "hospital|clínica|clinica|cuf |dentista|médico|medico"),
      ("contas", "edp|endesa|galp energia|epal|meo |nos comunica|vodafone|digi |nowo|iberdrola|goldenergy|água|agua "),
      ("lazer", "netflix|spotify|disney|hbo|cinema|steam|playstation|xbox|fnac|bilhete"),
      ("tecnologia", "worten|apple|google|amazon|aws|microsoft|adobe|pccomponentes"), ("roupa", "zara|primark|h&m|pull&bear|bershka|decathlon"),
      ("ginasio", "fitness|ginásio|ginasio|gym |solinca|holmes place"), ("viagens", "ryanair|tap air|easyjet|booking|airbnb|hotel"),
      ("casa", "ikea|leroy|aki |renda|condomínio|condominio"), ("educacao", "escola|universidade|propina|curso|livraria|bertrand|wook")]

def anchor(path):
    for k, a in (("/mov/", "#mov"), ("/debt/", "#div"), ("/recurring/", "#fix"), ("/budget/", "#orc"), ("/acc/", "#contas"),
                 ("/import", "#imp"), ("/goal/", "#metas")):
        if k in path: return a
    return "#mov" if path.endswith("/add") else ""

def limit(path): return 3_000_000 if path.endswith("/import") else 10000

esc = html.escape
def eur(v): return f"{v:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")
def lab(c): return f'<span>{LABEL.get(c, esc(c))}</span>'
def amt(s):
    v = round(float(str(s).replace("€", "").replace(" ", "").replace(",", ".")), 2)
    if not 0 < v < 10_000_000: raise ValueError
    return v

def today(): return datetime.date.today()
def cur_ym(): return today().strftime("%Y-%m")
def ym_ok(s):
    try: datetime.date.fromisoformat((s or "")[:7] + "-01"); return s[:7]
    except ValueError: return cur_ym()
def shift(ym, n):
    y, m = map(int, ym.split("-")); m += n
    return f"{y + (m - 1) // 12:04d}-{(m - 1) % 12 + 1:02d}"
def ym_name(ym):
    y, m = map(int, ym.split("-")); return f"<span>{MES[m - 1]}</span> {y}"
def clamp_day(ym, day):
    y, m = map(int, ym.split("-")); return datetime.date(y, m, min(max(int(day), 1), calendar.monthrange(y, m)[1]))
def sig(x): return f"{x['date']}|{float(x['amount']):.2f}"

def acc_names(d): return [a["name"] for a in d.get("accounts", [])]
def acc_of(d, x, names=None):
    names = names if names is not None else acc_names(d)
    return x.get("acc") if x.get("acc") in names else (names[0] if names else None)
def acc_bal(d):
    names = acc_names(d); b = {a["name"]: float(a.get("start", 0)) for a in d.get("accounts", [])}
    if not b: return b
    for x in d.get("movements", []):
        v = float(x["amount"]); b[acc_of(d, x, names)] += v if x["type"] == "ganho" else -v
    for t in d.get("transfers", []):
        if t["from"] in b: b[t["from"]] -= float(t["amount"])
        if t["to"] in b: b[t["to"]] += float(t["amount"])
    return b
def _acc(d, f, key="acc"):
    a = (f.get(key) or "").strip(); return a if a in acc_names(d) else None

def num(s):
    """Valor de extrato: 1.234,56 · -12,30 · 12.30 · 1,234.56 · (12,30) · 12,30 € · 12,30-"""
    s = str(s).strip().replace("\u00a0", "").replace(" ", "").replace("€", "").replace("EUR", "").replace("+", "")
    neg = s.startswith("(") and s.endswith(")") or s.endswith("-") or s.startswith("-") or s.startswith("−")
    s = s.strip("()-−")
    if not s or not any(c.isdigit() for c in s): raise ValueError
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s: s = s.replace(".", "").replace(",", ".") if s.count(",") == 1 else s.replace(",", "")
    elif s.count(".") > 1: s = s.replace(".", "")                       # 1.234.567 (só pontos e mais de um: milhares)
    v = float(s); return -v if neg else v
def pdate(s):
    s = str(s).strip().split(" ")[0].split("T")[0]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%d-%m-%y", "%Y/%m/%d"):
        try: return datetime.datetime.strptime(s, fmt).date()
        except ValueError: pass
    raise ValueError
def guess(note, inc):
    n = " " + note.lower() + " "
    for c, words in KW:
        if any((" " + w) in n for w in words.split("|")):
            if inc and c != "salario": continue
            if not inc and c == "salario": continue
            return c
    return "outros"

def parse_csv(text):
    """Extratos de bancos (CGD, Millennium, Santander, Novo Banco, BPI, ActivoBank, Revolut, Wise…). Devolve [(data, valor_com_sinal, descrição)]."""
    text = text.lstrip("\ufeff"); lines = [l for l in text.splitlines() if l.strip()]
    if not lines: return []
    sample = "\n".join(lines[:30]); delim = max(";,\t|", key=sample.count)
    rows = list(csv.reader(lines, delimiter=delim))
    H = {"date": ("data mov", "data de mov", "data lanç", "data lanc", "data operação", "data operacao", "completed date", "started date", "date", "data", "fecha"),
         "desc": ("descri", "description", "movimento", "detalhe", "concept", "merchant", "referência", "referencia", "narrative"),
         "amt": ("montante", "amount", "importe", "valor"), "deb": ("débito", "debito", "debit", "saída", "saida", "levantamento"),
         "cred": ("crédito", "credito", "credit", "entrada", "depósito", "deposito")}
    col, start = {}, 0
    for ri, r in enumerate(rows[:40]):
        low = [c.strip().lower() for c in r]; found = {}
        for key, words in H.items():
            for w in words:
                hit = next((i for i, c in enumerate(low) if c.startswith(w) or (len(w) > 4 and w in c)), None)
                if hit is not None and key != "date" and any(z in low[hit] for z in ("data", "date", "fecha")): hit = None
                if hit is not None and hit not in found.values() and "saldo" not in low[hit] and "balance" not in low[hit]:
                    found[key] = hit; break
        if "date" in found and ("amt" in found or "deb" in found or "cred" in found):
            col, start = found, ri + 1; break
    out = []
    for r in rows[start:]:
        try:
            if col:
                dt = pdate(r[col["date"]])
                if "amt" in col and r[col["amt"]].strip(): v = num(r[col["amt"]])
                else:
                    de = r[col["deb"]].strip() if "deb" in col and col["deb"] < len(r) else ""
                    cr = r[col["cred"]].strip() if "cred" in col and col["cred"] < len(r) else ""
                    v = num(cr) if cr and num(cr) != 0 else -abs(num(de))
                desc = r[col["desc"]].strip() if "desc" in col and col["desc"] < len(r) else ""
            else:       # sem cabeçalho: 1.ª data, 1.º número com decimais, texto mais comprido
                dt = None; v = None
                for c in r:
                    if dt is None:
                        try: dt = pdate(c); continue
                        except ValueError: pass
                    if v is None and any(ch in c for ch in ",.") and any(ch.isdigit() for ch in c):
                        try: v = num(c)
                        except ValueError: pass
                if dt is None or v is None: continue
                desc = max(r, key=lambda c: len(c) if not any(ch.isdigit() for ch in c[:3]) else 0).strip()
            if not v: continue
            if "state" in [c.lower() for c in rows[start - 1]] if start else False:
                st = r[[c.lower() for c in rows[start - 1]].index("state")].upper()
                if st and st not in ("COMPLETED", "CONCLUÍDO", "CONCLUIDO"): continue
            out.append((dt, round(v, 2), " ".join(desc.split())[:120]))
        except (ValueError, IndexError):
            continue
    return out


# ---------- escrita ----------
def _mov(d, f):
    i = int(f["i"]); x = d["movements"][i]
    if sig(x) != f.get("sig"): raise ValueError       # a lista mudou entretanto: não mexer no movimento errado
    return i, x

def post(path, f, d):
    """Aplica a ação em d (já carregado). Devolve o mês (YYYY-MM) para onde voltar."""
    ym = ym_ok(f.get("ym", ""))
    d.setdefault("movements", []); d.setdefault("debts", [])
    try:
        if path == "/add":
            t = {"expense": "gasto", "income": "ganho"}.get(f.get("type"), f.get("type"))
            c = f.get("category")
            if t not in ("gasto", "ganho") or c not in CATS: raise ValueError
            date = datetime.date.fromisoformat(f["date"]).isoformat()
            mv = {"date": date, "type": t, "category": c, "amount": amt(f["amount"]), "note": f.get("note", "").strip()[:120]}
            if _acc(d, f): mv["acc"] = _acc(d, f)
            d["movements"].append(mv)
            return date[:7]
        if path in ("/mov/del", "/mov/edit", "/mov/dup"):
            i, x = _mov(d, f)
            if path == "/mov/del": del d["movements"][i]
            elif path == "/mov/dup":
                d["movements"].append(dict(x, date=today().isoformat())); return cur_ym()
            else:
                t, c = f.get("type"), f.get("category")
                if t not in ("gasto", "ganho") or c not in CATS: raise ValueError
                x.update(type=t, category=c, amount=amt(f["amount"]), date=datetime.date.fromisoformat(f["date"]).isoformat(),
                         note=f.get("note", "").strip()[:120])
                if _acc(d, f): x["acc"] = _acc(d, f)
                return x["date"][:7]
            return ym
        if path == "/budget/set":
            c = f.get("category"); b = d.setdefault("budgets", {})
            if c not in CATS: raise ValueError
            v = (f.get("amount") or "").strip()
            if v in ("", "0", "0,00", "0.00"): b.pop(c, None)
            else: b[c] = amt(v)
            return ym
        if path == "/recurring/add":
            day = int(f["day"]); t = "ganho" if f.get("type") == "ganho" else "gasto"; c = f.get("category")
            if not 1 <= day <= 31 or not f["name"].strip(): raise ValueError
            x = {"name": f["name"].strip()[:60], "amount": amt(f["amount"]), "day": day, "category": c if c in CATS else ("salario" if t == "ganho" else "outros")}
            if t == "ganho": x["type"] = "ganho"
            d.setdefault("recurring", []).append(x); return ym
        if path == "/recurring/del":
            del d.setdefault("recurring", [])[int(f["i"])]; return ym
        if path in ("/recurring/pay", "/recurring/unpay"):
            x = d.setdefault("recurring", [])[int(f["i"])]
            paid = x.setdefault("paid", [])
            if path == "/recurring/unpay":
                if ym in paid: paid.remove(ym)
                return ym
            if ym not in paid:
                day = clamp_day(ym, x["day"])
                if ym == cur_ym() and day > today(): day = today()
                d["movements"].append({"date": day.isoformat(), "type": "ganho" if x.get("type") == "ganho" else "gasto",
                                       "category": x.get("category", "outros") if x.get("category") in CATS else "outros",
                                       "amount": round(float(x["amount"]), 2), "note": str(x["name"])[:120]})
                paid.append(ym); x["paid"] = sorted(paid)[-24:]
            return ym
        if path == "/acc/add":
            n = " ".join(f["name"].split())[:40]
            if not n or n in acc_names(d) or len(acc_names(d)) >= 12: raise ValueError
            d.setdefault("accounts", []).append({"name": n, "start": 0.0})
            bal = (f.get("balance") or "").strip()
            if bal: d["accounts"][-1]["start"] = round(num(bal) - acc_bal(d)[n], 2)
            return ym
        if path == "/acc/set":         # acertar o saldo real: muda o saldo inicial para o saldo atual bater certo
            n = _acc(d, f) or ""; a = next(a for a in d["accounts"] if a["name"] == n)
            a["start"] = round(float(a.get("start", 0)) + num(f["balance"]) - acc_bal(d)[n], 2); return ym
        if path == "/acc/del":
            n = _acc(d, f) or ""; d["accounts"] = [a for a in d.get("accounts", []) if a["name"] != n]
            for x in d["movements"]:
                if x.get("acc") == n: x.pop("acc")
            return ym
        if path == "/acc/transfer":
            a, b = _acc(d, f, "from"), _acc(d, f, "to")
            if not a or not b or a == b: raise ValueError
            d.setdefault("transfers", []).append({"date": today().isoformat(), "from": a, "to": b, "amount": amt(f["amount"])}); return ym
        if path == "/import":
            rows = parse_csv(f.get("csv", "")); acc = _acc(d, f)
            have = {(x["date"], f"{float(x['amount']):.2f}", x["type"], x.get("note", "")) for x in d["movements"]}
            bid = datetime.datetime.now().strftime("%Y%m%d%H%M%S") + os.urandom(3).hex(); n = dup = 0; last = None
            for dt, v, desc in rows:
                t = "ganho" if v > 0 else "gasto"; k = (dt.isoformat(), f"{abs(v):.2f}", t, desc)
                if k in have: dup += 1; continue
                mv = {"date": dt.isoformat(), "type": t, "category": guess(desc, t == "ganho"), "amount": abs(v), "note": desc, "imp": bid}
                if acc: mv["acc"] = acc
                d["movements"].append(mv); have.add(k); n += 1; last = max(last or dt, dt)
            d["last_import"] = {"id": bid, "n": n, "dup": dup, "bad": not rows}
            return last.strftime("%Y-%m") if last else ym
        if path == "/import/undo":
            li = d.get("last_import") or {}
            if li.get("id"): d["movements"] = [x for x in d["movements"] if x.get("imp") != li["id"]]
            d.pop("last_import", None); return ym
        if path == "/goal/add":
            x = {"name": f["name"].strip()[:60], "target": amt(f["target"]), "deadline": (f.get("deadline") or "")[:10], "saved": 0.0}
            if not x["name"]: raise ValueError
            d.setdefault("goals", []).append(x); return ym
        if path == "/goal/del":
            del d.setdefault("goals", [])[int(f["i"])]; return ym
        if path == "/goal/move":       # pôr ou tirar dinheiro de uma meta; com conta escolhida, o saldo da conta acompanha
            x = d["goals"][int(f["i"])]; v = amt(f["amount"]); out = f.get("dir") == "out"
            v = min(v, float(x.get("saved", 0))) if out else v
            x["saved"] = round(float(x.get("saved", 0)) + (-v if out else v), 2)
            x.setdefault("log", []).append({"date": today().isoformat(), "amount": -v if out else v}); x["log"] = x["log"][-60:]
            acc, gname = _acc(d, f), "🎯 " + x["name"]
            if acc and v:
                d.setdefault("transfers", []).append({"date": today().isoformat(), "from": gname if out else acc, "to": acc if out else gname, "amount": v})
            return ym
        if path == "/debt/add":
            x = {"name": f["name"].strip()[:60], "amount": amt(f["amount"])}
            if not x["name"]: raise ValueError
            x["original"] = x["amount"]
            if (f.get("day") or "").strip():
                day = int(f["day"])
                if not 1 <= day <= 31: raise ValueError
                x["due_day"] = day
            d["debts"].append(x); return ym
        if path in ("/debt/pay", "/debt/del", "/debt/due"):
            i = int(f["i"]); x = d["debts"][i]
            if path == "/debt/del": del d["debts"][i]
            elif path == "/debt/due":
                day = (f.get("day") or "").strip()
                if day == "": x.pop("due_day", None)
                else:
                    day = int(day)
                    if not 1 <= day <= 31: raise ValueError
                    x["due_day"] = day
            else:
                p = amt(f["paid"]); before = float(x["amount"])
                x.setdefault("original", before)
                x["amount"] = round(before - p, 2)
                if f.get("log"):
                    d["movements"].append({"date": today().isoformat(), "type": "gasto", "category": "prestacoes",
                                           "amount": min(p, before), "note": ("Pagamento: " + str(x["name"]))[:120]})
                if x["amount"] <= 0.005: del d["debts"][i]
            return ym
    except (KeyError, ValueError, IndexError, TypeError, StopIteration):
        pass
    return ym


def export_csv(d, ym=None):
    out = io.StringIO(); w = csv.writer(out, delimiter=";")
    w.writerow(["data", "tipo", "categoria", "valor", "nota", "conta"])
    for x in sorted(d.get("movements", []), key=lambda x: x["date"]):
        if ym and not x["date"].startswith(ym): continue
        w.writerow([x["date"], x["type"], x["category"], f"{float(x['amount']):.2f}".replace(".", ","), x.get("note", ""), acc_of(d, x) or ""])
    return "﻿" + out.getvalue()


# ---------- leitura ----------
def month_tot(d, ym):
    g = r = 0.0; cats = {}
    for x in d.get("movements", []):
        if not x["date"].startswith(ym): continue
        v = float(x["amount"])
        if x["type"] == "gasto": g += v; cats[x["category"]] = cats.get(x["category"], 0) + v
        else: r += v
    return g, r, cats

def _bar(pct, col):
    return f'<div class="fb"><i style="width:{min(max(pct, 0), 100):.0f}%;background:{col}"></i></div>'

CSS = """<style>
.fp{--c1:#262a31;--c2:#2a2e36;--ac:#4a7bd0}
.fp .top{position:sticky;top:0;z-index:5;background:#1d2026;padding:6px 0;display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.fp .mn{display:flex;align-items:center;gap:4px;font-weight:600;font-size:17px}
.fp .mn a{text-decoration:none;color:#eee;background:#2a2e36;border-radius:8px;padding:4px 11px}
.fp .jump{display:flex;gap:5px;overflow-x:auto;font-size:13px;margin-left:auto}
.fp .jump a{color:#aaa;text-decoration:none;background:#262a31;border-radius:12px;padding:3px 9px;white-space:nowrap}
.fp .kp{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;margin:8px 0}
.fp .k{background:#262a31;border-radius:12px;padding:11px}
.fp .k b{display:block;font-size:22px;margin:2px 0}
.fp .k small,.fp .mut{color:#aaa;font-size:12px}
.fp .fb{height:8px;background:#333;border-radius:5px;overflow:hidden;margin:4px 0}
.fp .fb i{display:block;height:100%;border-radius:5px}
.fp .seg{display:inline-flex;background:#2a2e36;border-radius:9px;padding:2px}
.fp .seg input{display:none}.fp .seg label{padding:7px 14px;border-radius:7px;cursor:pointer;color:#aaa}
.fp .seg input:checked+label{background:#4a7bd0;color:white}
.fp #nm .big,.fp #nm .big::placeholder{font-size:22px!important;width:140px;font-weight:600}
.fp .pie{width:120px;height:120px;border-radius:50%;flex:none;position:relative}
.fp .pie:after{content:"";position:absolute;inset:26px;border-radius:50%;background:#262a31}
.fp .pl{display:flex;gap:14px;align-items:center;flex-wrap:wrap;margin:6px 0 10px}
.fp .lg{display:flex;flex-direction:column;gap:3px;font-size:13px}.fp .lg i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px}
.fp .tag{font-size:11px;border:1px solid #444;border-radius:8px;padding:0 5px;margin-left:4px;color:#aaa}
.fp .chips{display:flex;gap:5px;flex-wrap:wrap;margin:6px 0}
.fp .chips button{background:#2a2e36;color:#eee;border:1px solid #444;border-radius:14px;padding:5px 10px;margin:0;font-size:13px}
.fp .chips button.on{background:#4a7bd0;border-color:#4a7bd0}
.fp .day{color:#aaa;font-size:12px;margin:10px 0 2px;display:flex;justify-content:space-between;border-bottom:1px solid #333;padding-bottom:2px}
.fp details.mv{border-radius:8px}.fp details.mv[open]{background:#2a2e36;padding:4px}
.fp details.mv summary{list-style:none;display:flex;align-items:center;gap:9px;padding:7px 4px;cursor:pointer}
.fp details.mv summary::-webkit-details-marker{display:none}
.fp .ic{width:30px;height:30px;border-radius:50%;background:#2a2e36;display:flex;align-items:center;justify-content:center;flex:none}
.fp .grow{flex:1;min-width:0}.fp .grow div{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fp .row{display:flex;align-items:center;gap:8px;padding:7px 0;border-bottom:1px solid #333;flex-wrap:wrap}
.fp .row form{margin:0;display:inline}
.fp .hist{display:flex;gap:6px;align-items:flex-end;height:130px;margin-top:8px}
.fp .hist a{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:100%;text-decoration:none;color:#aaa;font-size:11px;border-radius:6px}
.fp .hist a.on{background:#2a2e36}
.fp .hist .bb{display:flex;gap:2px;align-items:flex-end;height:100px}
.fp .hist .bb i{width:11px;border-radius:3px 3px 0 0;display:block}
.fp .bsm{padding:5px 9px;font-size:13px}.fp .ghost{background:#2a2e36;border:1px solid #444}
.fp .warn{color:#e0b050}
.fp input[type=checkbox]{width:auto}
</style>"""

def render(d, pre, home, ym, extras=None):
    """pre = prefixo dos POST (/finance ou /finance/m); home = página (/finance/ ou /finance/m/home)."""
    extras = extras or {}
    ym = ym_ok(ym); now = today(); is_cur = ym == cur_ym()
    y, m = map(int, ym.split("-")); dim = calendar.monthrange(y, m)[1]
    q = lambda k: f"{home}?m={k}"
    hid = f'<input type="hidden" name="ym" value="{ym}">'
    movs = d.get("movements", []); recs = d.get("recurring", []); debts = d.get("debts", []); budgets = d.get("budgets", {})
    g, r, cats = month_tot(d, ym); pg, pr, pcats = month_tot(d, shift(ym, -1))

    # previsão
    unpaid = [x for x in recs if ym not in x.get("paid", [])]
    due_left = sum(float(x["amount"]) for x in unpaid if x.get("type") != "ganho")
    inc_left = sum(float(x["amount"]) for x in unpaid if x.get("type") == "ganho")
    names = acc_names(d); bals = acc_bal(d)
    elapsed = now.day if is_cur else dim
    per_day = g / max(elapsed, 1)
    if is_cur:
        proj = g + per_day * (dim - now.day)
        prev_txt = f'Ao ritmo atual: ~{eur(proj)} até ao fim do mês'
    else:
        prev_txt = f'Média de {eur(per_day)} por dia'
    bal = r - g + ((inc_left - due_left) if (is_cur or ym > cur_ym()) else 0)
    def delta(a, b, good_up):
        if abs(a - b) < .005 or not b: return '<small>sem comparação</small>' if not b else '<small>igual ao mês anterior</small>'
        up = a > b; c = "green" if up == good_up else "red"
        return f'<small class="{c}">{"▲" if up else "▼"} {abs(a - b) / b * 100:.0f}% vs mês anterior</small>'
    rate = (r - g) / r * 100 if r else None
    kp = (f'<div class="k"><small>Gastos</small><b class="red">{eur(g)}</b>{delta(g, pg, False)}</div>'
          f'<div class="k"><small>Receitas</small><b class="green">{eur(r)}</b>{delta(r, pr, True)}</div>'
          f'<div class="k"><small>Saldo do mês</small><b class="{"green" if r - g >= 0 else "red"}">{"+" if r - g >= 0 else ""}{eur(r - g)}</b>'
          f'<small>{"Taxa de poupança: %.0f%%" % rate if rate is not None else "Sem receitas registadas"}</small></div>'
          f'<div class="k"><small>Saldo após despesas fixas</small><b class="{"green" if bal >= 0 else "red"}">{"+" if bal >= 0 else ""}{eur(bal)}</b>'
          f'<small>{prev_txt}{" · faltam %s de despesas fixas" % eur(due_left) if due_left and (is_cur or ym > cur_ym()) else ""}'
          f'{" · faltam receber %s" % eur(inc_left) if inc_left and (is_cur or ym > cur_ym()) else ""}'
          f'{"<br><span>Podes gastar ~%s por dia até ao fim do mês</span>" % eur(bal / (dim - now.day + 1)) if is_cur and bal > 0 else ""}</small></div>'
          + (f'<div class="k"><small>Total nas contas</small><b class="{"green" if sum(bals.values()) >= 0 else "red"}">{eur(sum(bals.values()))}</b>'
             f'<small>{len(names)} <span>{"conta" if len(names) == 1 else "contas"}</span></small></div>' if names else ''))

    # registo rápido
    recent = {}
    for x in movs[-150:]: recent[x["category"]] = recent.get(x["category"], 0) + 1
    top = [c for c, _ in sorted(recent.items(), key=lambda kv: -kv[1]) if c in CATS][:8] or ["comida", "restaurantes", "transportes", "casa", "lazer", "salario"]
    chips = "".join(f'<button type="button" data-c="{c}" data-in="{1 if c in INCOME else 0}" data-out="{0 if c == "salario" else 1}">{ICON.get(c, "")} {lab(c)}</button>' for c in top)
    opts = "".join(f'<option value="{c}">{ICON.get(c, "")} {LABEL.get(c, c)}</option>' for c in CATS)
    dflt = now.isoformat() if is_cur else f"{ym}-01"
    def asel(cur=None, name="acc"):
        if len(names) < 2: return ""
        return f'<select name="{name}" title="Conta">' + "".join(f'<option value="{esc(n)}"{" selected" if n == cur else ""}>🏦 {esc(n)}</option>' for n in names) + '</select>'
    quick = f"""<div class="box" id="novo"><h2>Novo movimento</h2><form id="nm" method="post" action="{pre}/add">{hid}
<div class="seg"><input type="radio" name="type" value="gasto" id="tg" checked><label for="tg">− Gasto</label><input type="radio" name="type" value="ganho" id="tr"><label for="tr">+ Receita</label></div>
<input class="big" name="amount" inputmode="decimal" placeholder="0,00 €" required autocomplete="off" pattern="[0-9]+([.,][0-9]{{1,2}})?">
<div class="chips" id="qc">{chips}</div>
<select name="category">{opts}</select><input type="date" name="date" value="{dflt}" required>{asel()}
<input name="note" placeholder="Nota (opcional)" maxlength="120" style="min-width:160px"><button>Guardar</button></form></div>"""

    # orçamentos / categorias
    allc = sorted(set(cats) | set(budgets), key=lambda c: -max(cats.get(c, 0), 0.0001 * budgets.get(c, 0)))
    brows = []
    for c in allc:
        s = cats.get(c, 0); b = budgets.get(c)
        if b:
            p = s / b * 100; col = "#70d080" if p < 80 else ("#e0b050" if p <= 100 else "#f07070")
            extra = (f'<span class="red">ultrapassado em {eur(s - b)}</span>' if s > b else
                     f'<span class="mut">restam {eur(b - s)}</span>')
            txt = f'{eur(s)} de {eur(b)} · {extra}'
        else:
            p = s / g * 100 if g else 0; col = COLOR.get(c, "#4a7bd0"); txt = f'{eur(s)} · {p:.0f}% dos gastos'
        pd_ = pcats.get(c, 0)
        trend = "" if not pd_ else (f' <small class="{"red" if s > pd_ else "green"}">{"▲" if s > pd_ else "▼"} {eur(abs(s - pd_))}</small>')
        brows.append(f'<div style="margin:8px 0"><div style="display:flex;justify-content:space-between;gap:8px"><span>{ICON.get(c, "")} {lab(c)}</span><span>{txt}{trend}</span></div>{_bar(p, col)}</div>')
    pie = ""
    if g > 0:
        acc_, stops, leg = 0.0, [], []
        top6 = sorted(cats.items(), key=lambda kv: -kv[1]); rest = sum(v for _, v in top6[6:]); top6 = top6[:6] + ([("outros*", rest)] if rest else [])
        for c, v in top6:
            col_ = COLOR.get(c.rstrip("*"), "#808080"); a0 = acc_; acc_ += v / g * 100
            stops.append(f"{col_} {a0:.2f}% {acc_:.2f}%")
            leg.append(f'<span><i style="background:{col_}"></i>{lab(c) if not c.endswith("*") else "<span>Restantes</span>"} · {v / g * 100:.0f}%</span>')
        pie = f'<div class="pl"><div class="pie" style="background:conic-gradient({",".join(stops)})"></div><div class="lg">{"".join(leg)}</div></div>'
    bopts = "".join(f'<option value="{c}">{LABEL.get(c, c)}{" · " + eur(budgets[c]) if c in budgets else ""}</option>' for c in CATS if c != "salario")
    tb = sum(budgets.values())
    budget_box = f"""<div class="box" id="orc"><h2>Gastos por categoria</h2>
{f'<p class="mut">Orçamento total: {eur(g)} de {eur(tb)}</p>{_bar(g / tb * 100, "#70d080" if g <= tb else "#f07070")}' if tb else ''}
{pie}{"".join(brows) or '<p class="mut">Ainda sem gastos neste mês.</p>'}
<details><summary class="mut">Definir orçamento mensal por categoria</summary><form method="post" action="{pre}/budget/set">{hid}<select name="category">{bopts}</select>
<input name="amount" inputmode="decimal" placeholder="Limite € (0 = remover)" size="14"><button>Guardar</button></form>
<div class="mut">A barra fica amarela aos 80% e vermelha quando passas o limite.</div></details></div>"""

    # movimentos do mês
    items = sorted(((i, x) for i, x in enumerate(movs) if x["date"].startswith(ym)), key=lambda t: (t[1]["date"], t[0]), reverse=True)
    groups, cur_day = [], None
    for i, x in items:
        if x["date"] != cur_day:
            cur_day = x["date"]; dd = datetime.date.fromisoformat(cur_day)
            net = sum((float(z["amount"]) if z["type"] == "ganho" else -float(z["amount"])) for _, z in items if z["date"] == cur_day)
            groups.append(f'<div class="day"><span><span>{DIA[dd.weekday()]}</span>, {dd.day} <span>{MES3[dd.month - 1]}</span></span><span>{"+" if net >= 0 else "−"}{eur(abs(net))}</span></div>')
        v = float(x["amount"]); ga = x["type"] == "gasto"; nt = esc(x.get("note", ""))
        eo = "".join(f'<option value="{c}"{" selected" if c == x["category"] else ""}>{LABEL.get(c, c)}</option>' for c in CATS)
        hs = f'<input type="hidden" name="i" value="{i}"><input type="hidden" name="sig" value="{esc(sig(x))}">{hid}'
        groups.append(f"""<details class="mv" data-t="{x['type']}" data-s="{esc((LABEL.get(x['category'], x['category']) + ' ' + x.get('note', '')).lower())}"><summary>
<span class="ic">{ICON.get(x['category'], '•')}</span><span class="grow"><div>{nt or lab(x['category'])}</div><div class="mut">{lab(x['category']) if nt else ''}{f'<span class="tag">{esc(acc_of(d, x, names))}</span>' if len(names) > 1 else ''}</div></span>
<b class="{'red' if ga else 'green'}">{'−' if ga else '+'}{eur(v)}</b></summary>
<form method="post" action="{pre}/mov/edit">{hs}<select name="type"><option value="gasto"{' selected' if ga else ''}>gasto</option><option value="ganho"{'' if ga else ' selected'}>ganho</option></select>
<input name="amount" inputmode="decimal" value="{v:.2f}" size="8" required><select name="category">{eo}</select><input type="date" name="date" value="{x['date']}" required>
<input name="note" value="{nt}" maxlength="120" placeholder="Nota">{asel(acc_of(d, x, names))}<button class="bsm">Guardar</button></form>
<form method="post" action="{pre}/mov/dup" style="display:inline">{hs}<button class="bsm ghost">Repetir hoje</button></form>
<form method="post" action="{pre}/mov/del" style="display:inline" onsubmit="return confirm('Apagar este movimento?')">{hs}<button class="bsm ghost">Apagar</button></form></details>""")
    mov_box = f"""<div class="box" id="mov"><h2>Movimentos · {ym_name(ym)} <small class="mut">({len(items)})</small></h2>
<div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center"><input id="mf" placeholder="Procurar…" style="flex:1;min-width:120px">
<div class="seg" id="mt"><input type="radio" name="mt" id="m0" value="" checked><label for="m0">Todos</label><input type="radio" name="mt" id="m1" value="gasto"><label for="m1">Gastos</label><input type="radio" name="mt" id="m2" value="ganho"><label for="m2">Receitas</label></div></div>
{"".join(groups) or '<p class="mut">Sem movimentos neste mês.</p>'}
<p class="mut" style="margin-top:10px">Toca num movimento para editar, repetir ou apagar. Exportar CSV: <a href="{pre}/export.csv?m={ym}">este mês</a> · <a href="{pre}/export.csv">tudo</a></p></div>"""

    # despesas fixas
    rrows = []
    for i, x in enumerate(recs):
        paid = ym in x.get("paid", []); late = is_cur and not paid and int(x["day"]) < now.day; inc = x.get("type") == "ganho"
        st = (('<span class="green">✓ recebido</span>' if inc else '<span class="green">✓ pago</span>') if paid else (f'<span class="mut">recebe dia {x["day"]}</span>' if inc else None) or (f'<span class="red">em atraso</span>' if late else f'<span class="mut">vence dia {x["day"]}</span>'))
        act = (f'<form method="post" action="{pre}/recurring/unpay">{hid}<input type="hidden" name="i" value="{i}"><button class="bsm ghost" title="Desmarcar (o movimento fica)">↺</button></form>' if paid else
               f'<form method="post" action="{pre}/recurring/pay">{hid}<input type="hidden" name="i" value="{i}"><button class="bsm">{"Marcar recebido" if inc else "Marcar pago"}</button></form>')
        rrows.append(f'<div class="row"><span class="ic">{ICON.get(x.get("category"), "🔁")}</span><span class="grow"><div>{esc(x["name"])}</div>{st}</span>'
                     f'<b class="{"green" if inc else ""}">{"+" if inc else ""}{eur(float(x["amount"]))}</b>{act}<form method="post" action="{pre}/recurring/del" onsubmit="return confirm(\'Apagar esta despesa fixa?\')">{hid}<input type="hidden" name="i" value="{i}"><button class="bsm ghost">✕</button></form></div>')
    rtot = sum(float(x["amount"]) for x in recs if x.get("type") != "ganho"); itot = sum(float(x["amount"]) for x in recs if x.get("type") == "ganho")
    ropts = "".join(f'<option value="{c}">{LABEL.get(c, c)}</option>' for c in CATS)
    rec_box = f"""<div class="box" id="fix"><h2>Despesas fixas <small class="mut">{eur(rtot)}<span>/mês</span></small>{f' <small class="green">+{eur(itot)}<span>/mês</span></small>' if itot else ''}</h2>
{"".join(rrows) or '<p class="mut">Ainda sem despesas fixas (renda, luz, telemóvel…).</p>'}
<details><summary class="mut">Adicionar despesa ou receita fixa</summary><form method="post" action="{pre}/recurring/add">{hid}<select name="type"><option value="gasto">− Despesa</option><option value="ganho">+ Receita (ex.: salário)</option></select><input name="name" placeholder="Nome (ex.: renda, salário)" required>
<input name="amount" inputmode="decimal" placeholder="Valor €" required size="8"><input type="number" name="day" min="1" max="31" placeholder="dia do mês" required><select name="category">{ropts}</select><button>Adicionar</button></form></details>
<div class="mut">"Marcar pago" regista o gasto neste mês e "Marcar recebido" regista a receita. Das despesas recebes avisos no Odysseus 3 dias antes, 1 dia antes e no próprio dia.</div></div>"""

    # dívidas
    dtot = sum(float(x["amount"]) for x in debts)
    drows = []
    for i, x in enumerate(debts):
        a = float(x["amount"]); o = float(x.get("original") or a); p = (o - a) / o * 100 if o > 0 else 0
        due = f'vence dia {x["due_day"]}' if x.get("due_day") else "sem dia de vencimento"
        drows.append(f"""<details class="mv"><summary><span class="ic">💳</span><span class="grow"><div>{esc(x['name'])}</div>
<div class="mut">{due}{f' · pago {eur(o - a)} de {eur(o)}' if o > a else ''}</div>{_bar(p, '#70d080') if o > a else ''}</span><b class="red">{eur(a)}</b></summary>
<form method="post" action="{pre}/debt/pay">{hid}<input type="hidden" name="i" value="{i}"><input name="paid" inputmode="decimal" size="8" placeholder="€ pago" required>
<label class="mut"><input type="checkbox" name="log" value="1" checked> registar como gasto</label><button class="bsm">Pagar</button></form>
<form method="post" action="{pre}/debt/due">{hid}<input type="hidden" name="i" value="{i}"><input name="day" size="3" inputmode="numeric" placeholder="dia" value="{x.get('due_day') or ''}"><button class="bsm ghost">Guardar dia</button></form>
<form method="post" action="{pre}/debt/del" style="display:inline" onsubmit="return confirm('Marcar como liquidada e remover?')">{hid}<input type="hidden" name="i" value="{i}"><button class="bsm">Liquidada</button></form>
<form method="post" action="{pre}/debt/del" style="display:inline" onsubmit="return confirm('Apagar esta dívida?')">{hid}<input type="hidden" name="i" value="{i}"><button class="bsm ghost">Apagar</button></form></details>""")
    nd = extras.get("next_due", "")
    pal = ["#4a7bd0", "#f07070", "#70d080", "#e0b050", "#a070e0", "#50c0c0", "#e07090", "#909090"]
    stack = "".join(f'<i title="{esc(x["name"])}" style="width:{float(x["amount"]) / dtot * 100:.2f}%;background:{pal[k % 8]};display:inline-block;height:100%"></i>' for k, x in enumerate(debts)) if dtot else ""
    debt_box = f"""<div class="box" id="div"><h2><span>Dívidas</span> <span class="red">{eur(dtot)}</span></h2>{nd}
{f'<div class="fb" style="height:12px;display:flex">{stack}</div>' if stack else ''}
{"".join(drows) or '<p class="mut">Sem dívidas. 🎉</p>'}
<details><summary class="mut">Adicionar dívida</summary><form method="post" action="{pre}/debt/add">{hid}<input name="name" placeholder="Nome" required><input name="amount" inputmode="decimal" placeholder="Valor €" required size="8">
<input name="day" inputmode="numeric" placeholder="dia" size="3"><button>Adicionar</button></form></details>
<div class="mut">Toca numa dívida para pagar uma parte, mudar o dia ou eliminá-la. Com o dia de vencimento recebes avisos 3 dias, 1 dia e no próprio dia.</div></div>"""

    # contas / carteiras
    arows = []
    for n in names:
        b = bals[n]; e = esc(n); h = f'{hid}<input type="hidden" name="acc" value="{e}">'
        arows.append(f"""<details class="mv"><summary><span class="ic">🏦</span><span class="grow"><div>{e}</div></span><b class="{'green' if b >= 0 else 'red'}">{eur(b)}</b></summary>
<form method="post" action="{pre}/acc/set">{h}<input name="balance" inputmode="decimal" size="9" placeholder="saldo real €" required><button class="bsm">Acertar saldo</button></form>
<form method="post" action="{pre}/acc/del" style="display:inline" onsubmit="return confirm('Apagar esta conta? Os movimentos ficam e passam para a primeira conta.')">{h}<button class="bsm ghost">Apagar conta</button></form></details>""")
    tr = ""
    if len(names) > 1:
        o = "".join(f'<option value="{esc(n)}">{esc(n)}</option>' for n in names)
        o2 = "".join(f'<option value="{esc(n)}"{" selected" if k == 1 else ""}>{esc(n)}</option>' for k, n in enumerate(names))
        tr = (f'<details><summary class="mut">Transferir entre contas</summary><form method="post" action="{pre}/acc/transfer">{hid}<select name="from">{o}</select> → '
              f'<select name="to">{o2}</select><input name="amount" inputmode="decimal" size="8" placeholder="Valor €" required><button>Transferir</button></form>'
              '<div class="mut">Uma transferência não conta como gasto nem como receita.</div></details>')
    acc_box = f"""<div class="box" id="contas"><h2><span>Contas e saldos</span>{f' <small class="mut">{eur(sum(bals.values()))}</small>' if names else ''}</h2>
{"".join(arows) or '<p class="mut">Sem contas. Junta o banco, o dinheiro e os cartões para veres o saldo de cada um.</p>'}{tr}
<details{'' if names else ' open'}><summary class="mut">Adicionar conta</summary><form method="post" action="{pre}/acc/add">{hid}<input name="name" placeholder="Nome (ex.: Banco, Dinheiro, Revolut)" required maxlength="40">
<input name="balance" inputmode="decimal" size="9" placeholder="saldo atual €"><button>Adicionar</button></form></details>
<div class="mut">O saldo de cada conta acompanha os movimentos. Os movimentos sem conta contam na primeira. Se o saldo não bater certo com o banco, usa "Acertar saldo".</div></div>"""

    # importar extrato
    li = d.get("last_import") or {}
    li_txt = ""
    if li:
        li_txt = ('<p class="red">Não encontrei movimentos nesse ficheiro. Confirma que é o CSV exportado pelo banco.</p>' if li.get("bad") else
                  f'<p class="mut">Última importação: {li.get("n", 0)} movimentos novos · {li.get("dup", 0)} repetidos ignorados.</p>')
        if li.get("n"):
            li_txt += f'<form method="post" action="{pre}/import/undo" onsubmit="return confirm(\'Anular a última importação?\')">{hid}<button class="bsm ghost">Anular última importação</button></form>'
    imp_box = f"""<div class="box" id="imp"><h2>Importar extrato do banco</h2>{li_txt}
<form method="post" action="{pre}/import" id="impf">{hid}<input type="file" accept=".csv,.txt,text/csv" id="impfile"><textarea name="csv" hidden></textarea>{asel()}<button id="impb" disabled>Importar</button></form>
<div class="mut">Ficheiro CSV exportado do homebanking (CGD, Millennium, Santander, Novo Banco, BPI, ActivoBank, Revolut…). As categorias são adivinhadas pela descrição e podes corrigi-las depois. Os movimentos repetidos não entram duas vezes.</div></div>"""

    # metas
    goals = d.get("goals", []); grows = []
    for i, x in enumerate(goals):
        t = float(x.get("target") or 0); sv = float(x.get("saved", 0)); p = sv / t * 100 if t > 0 else 0; dl = x.get("deadline") or ""
        need = ""
        try:
            dd = datetime.date.fromisoformat(dl); ml = (dd.year - now.year) * 12 + dd.month - now.month
            if sv < t: need = (f' · <span>{eur((t - sv) / ml)}/mês até {dd.day} <span>{MES3[dd.month - 1]}</span> {dd.year}</span>' if ml > 0 else ' · <span class="red">prazo a terminar</span>')
        except ValueError: pass
        h = f'{hid}<input type="hidden" name="i" value="{i}">'
        grows.append(f"""<details class="mv"><summary><span class="ic">🎯</span><span class="grow"><div>{esc(x['name'])}</div>
<div class="mut">{eur(sv)} guardados de {eur(t)} · {p:.0f}%{need}</div>{_bar(p, '#70d080')}</span></summary>
<form method="post" action="{pre}/goal/move">{h}<select name="dir"><option value="in">+ Pôr</option><option value="out">− Tirar</option></select><input name="amount" inputmode="decimal" size="8" placeholder="Valor €" required>{asel() if len(names) > 1 else (f'<input type="hidden" name="acc" value="{esc(names[0])}">' if names else '')}<button class="bsm">Guardar</button></form>
<form method="post" action="{pre}/goal/del" style="display:inline" onsubmit="return confirm('Apagar esta meta?')">{h}<button class="bsm ghost">Apagar meta</button></form></details>""")
    goal_box = f"""<div class="box" id="metas"><h2>Metas e poupança</h2>{"".join(grows) or '<p class="mut">Ainda sem metas.</p>'}
<details><summary class="mut">Adicionar meta</summary><form method="post" action="{pre}/goal/add">{hid}<input name="name" placeholder="Meta (ex.: férias)" required maxlength="60"><input name="target" inputmode="decimal" size="8" placeholder="Valor €" required><input type="date" name="deadline" title="Prazo (opcional)"><button>Adicionar</button></form></details>
<div class="mut">Com contas, o dinheiro que pões numa meta sai do saldo da conta (e volta se o tirares), sem contar como gasto.</div></div>"""

    # histórico 6 meses (centrado no mês visto)
    months = [shift(ym, k) for k in range(-5, 1)]
    vals = [month_tot(d, k)[:2] for k in months]; topv = max([1.0] + [max(a, b) for a, b in vals])
    hist = "".join(f'<a href="{q(k)}" class="{"on" if k == ym else ""}"><span class="bb"><i style="height:{a / topv * 100:.0f}px;background:#f07070"></i>'
                   f'<i style="height:{b / topv * 100:.0f}px;background:#70d080"></i></span><span>{MES3[int(k[5:]) - 1]}</span></a>' for k, (a, b) in zip(months, vals))
    avg_g = sum(a for a, _ in vals[:-1]) / 5
    hist_box = f"""<div class="box" id="hist"><h2>Últimos 6 meses</h2><div class="hist">{hist}</div>
<p class="mut"><span class="red">■</span> <span>gastos</span> &nbsp; <span class="green">■</span> <span>receitas</span> · média de gastos nos 5 meses anteriores: {eur(avg_g)}</p></div>"""

    nav = (f'<div class="top"><div class="mn"><a href="{q(shift(ym, -1))}" aria-label="Mês anterior">‹</a><span style="padding:0 6px"><span>{MES[m - 1].capitalize()}</span> {y}</span>'
           f'<a href="{q(shift(ym, 1))}" aria-label="Mês seguinte">›</a>{"" if is_cur else f" <a href=\"{home}\" style=\"font-size:13px\">hoje</a>"}</div>'
           '<div class="jump"><a href="#novo">+ Novo</a><a href="#mov">Movimentos</a><a href="#orc">Categorias</a><a href="#fix">Fixas</a><a href="#div">Dívidas</a><a href="#contas">Saldos</a><a href="#metas">Metas</a><a href="#imp">Importar</a></div></div>')
    js = """<script>(()=>{const F=document.getElementById('nm');if(!F)return;const C=F.elements.category,Q=document.getElementById('qc');
const sync=()=>{Q.querySelectorAll('button').forEach(b=>b.classList.toggle('on',b.dataset.c===C.value))};
const typ=()=>{const inc=F.elements.type.value==='ganho';Q.querySelectorAll('button').forEach(b=>b.style.display=(inc?b.dataset.in:b.dataset.out)==='1'?'':'none');
if(inc&&!['salario','trabalho','presentes','outros'].includes(C.value))C.value='salario';if(!inc&&C.value==='salario')C.value='comida';sync()};
Q.addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;C.value=b.dataset.c;sync();F.elements.amount.focus()});
C.addEventListener('change',sync);F.querySelectorAll('input[name=type]').forEach(r=>r.addEventListener('change',typ));
C.value=Q.querySelector('button')?Q.querySelector('button').dataset.c:C.value;typ();
const mf=document.getElementById('mf'),mt=document.getElementById('mt');const flt=()=>{const s=(mf.value||'').toLowerCase(),t=(mt.querySelector('input:checked')||{}).value||'';
document.querySelectorAll('#mov details.mv').forEach(x=>{x.style.display=(!s||x.dataset.s.includes(s))&&(!t||x.dataset.t===t)?'':'none'})};
if(mf){mf.addEventListener('input',flt);mt.addEventListener('change',flt)}
const fi=document.getElementById('impfile'),fb=document.getElementById('impb');if(fi)fi.addEventListener('change',()=>{const f=fi.files[0];fb.disabled=true;if(!f)return;
if(f.size>2900000){alert('Ficheiro demasiado grande (máx. 2,9 MB).');return}const rd=new FileReader();rd.onload=()=>{let t=rd.result;
if(t.includes('\ufffd')){const r2=new FileReader();r2.onload=()=>{document.querySelector('#impf textarea').value=r2.result;fb.disabled=false};r2.readAsText(f,'windows-1252');return}
document.querySelector('#impf textarea').value=t;fb.disabled=false};rd.readAsText(f,'utf-8')})})();</script>"""
    return (CSS + '<div class="fp">' + nav + f'<div class="kp">{kp}</div>' + quick + budget_box + mov_box + rec_box + debt_box
            + acc_box + goal_box + hist_box + imp_box + extras.get("receipt", "") + "</div>" + js)
