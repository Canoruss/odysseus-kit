"""Glicose: leituras (LibreLinkUp ou manuais), media de 2 dias, calculadora de dose (SUGESTAO) e hidratos por foto."""
import sys as _s, os as _o
_s.path.insert(0, _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), ".."))
from kitconfig import *
from kitconfig import secret_file
import json, os, time, hashlib, datetime, urllib.request, urllib.error, html, threading, base64

HERE = HUB
GFILE = os.environ.get("GLUCOSE_DATA", os.path.join(HERE, "glucose.json"))
CRED = secret_file("librelinkup")
LOCK = threading.Lock()

# --- regras de dose: NAO ha valores por omissao. Cada pessoa define os do seu medico no cartao
# "Esquema diabetico" da aba Glicose, ou em ~/.config/odysseus-kit/config.json -> "glucose":
#   {"fiasp_start":..,"fiasp_base":..,"fiasp_step":..,"carb_per_unit":..,"max_dose":..,
#    "basal_high_avg":..,"basal_low_avg":..,"basal_step":..,"basal_default":..,"hypo":..}
# Sem estes valores a calculadora fica desativada e so mostra leituras e historico.
import kitconfig as _kc
_G = _kc._conf.get("glucose", {}) if isinstance(_kc._conf.get("glucose", {}), dict) else {}

RULE_DEFS = [  # chave, rotulo, minimo, maximo
    ("fiasp_start", "Glicose a partir da qual há correção (mg/dL)", 100, 300),
    ("fiasp_base", "Correção inicial (U Fiasp)", 0, 20),
    ("fiasp_step", "+1 U por cada (mg/dL acima)", 10, 200),
    ("carb_per_unit", "Rácio insulina/hidratos: 1 U por (g)", 3, 50),
    ("max_dose", "Dose máxima Fiasp (U)", 1, 30),
    ("hypo", "Abaixo disto não sugere insulina (mg/dL)", 50, 100),
    ("basal_high", "Média 2 dias acima disto: sugerir subir Tresiba (mg/dL)", 150, 400),
    ("basal_low", "Média 2 dias abaixo disto: sugerir descer Tresiba (mg/dL)", 50, 120),
    ("basal_step", "Passo de ajuste do Tresiba (U)", 0.5, 10),
]
_CONF_KEY = {"basal_high": "basal_high_avg", "basal_low": "basal_low_avg"}
_CALC = ("fiasp_start", "fiasp_base", "fiasp_step", "carb_per_unit", "max_dose")
_BASAL = ("basal_high", "basal_low", "basal_step")

def _num_or_none(v):
    try: return None if v in (None, "") else float(v)
    except (TypeError, ValueError): return None

_DEFAULTS = {k: _num_or_none(_G.get(_CONF_KEY.get(k, k))) for k, *_ in RULE_DEFS}
if _DEFAULTS["hypo"] is None: _DEFAULTS["hypo"] = 70.0
HYPO = _DEFAULTS["hypo"]

def rules(d=None):
    """Valores do config.json, substituidos pelos guardados no cartao 'Esquema diabetico'. Podem ser None (sem valor)."""
    r = dict(_DEFAULTS)
    try:
        saved = (d if d is not None else load()).get("rules") or {}
        for k, lo, hi in [(a, c, e) for a, _, c, e in RULE_DEFS]:
            if k in saved and lo <= float(saved[k]) <= hi: r[k] = float(saved[k])
    except (TypeError, ValueError):
        pass
    return r

def calc_ready(R=None):
    R = R or rules(); return None not in (R[k] for k in _CALC)

def basal_ready(R=None):
    R = R or rules(); return None not in (R[k] for k in _BASAL)

def set_rules(vals):
    """Valida todos os campos; levanta ValueError se algum estiver fora dos limites."""
    new = {}
    for k, _, lo, hi in RULE_DEFS:
        v = float(str(vals[k]).replace(",", "."))
        if not lo <= v <= hi: raise ValueError(k)
        new[k] = v
    with LOCK:
        d = load(); d["rules"] = new; save(d)
    return new

def load():
    try:
        d = json.load(open(GFILE))
    except FileNotFoundError:
        d = {}
    except (OSError, ValueError):
        # ficheiro existe mas nao le: guarda uma copia antes de a proxima escrita o substituir
        d = {}
        try:
            if os.path.exists(GFILE) and not os.path.exists(GFILE + ".corrupt"):
                import shutil; shutil.copy(GFILE, GFILE + ".corrupt")
        except OSError:
            pass
    d.setdefault("readings", []); d.setdefault("basal", _G.get("basal_default", 0)); d.setdefault("log", [])
    return d

def save(d):
    d["readings"] = d["readings"][-6000:]
    tmp = GFILE + ".tmp"
    with open(tmp, "w") as f: json.dump(d, f)
    os.chmod(tmp, 0o600); os.replace(tmp, GFILE)

def half(x): return round(x * 2) / 2

def dose(glucose, carbs):
    """Devolve dict com a sugestao de Fiasp e o detalhe do calculo."""
    R = rules()
    out = {"warnings": []}
    if not calc_ready(R):
        out.update(total=0, corr=0, meal=0, capped=False)
        out["warnings"].append("Calculadora desativada: preenche os valores do teu médico no cartão «Esquema diabético» (ou em config.json, secção 'glucose').")
        return out
    carbs = max(0.0, float(carbs or 0))
    if glucose is not None and glucose < R["hypo"]:
        out.update(total=0, corr=0, meal=0, capped=False)
        out["warnings"].append(f"Glicose abaixo de {R['hypo']:g}: não tomes insulina. Trata a hipoglicemia e segue as indicações do teu médico.")
        return out
    corr = 0.0
    if glucose is not None and glucose >= R["fiasp_start"]:
        corr = half(R["fiasp_base"] + (glucose - R["fiasp_start"]) / R["fiasp_step"])
    meal = half(carbs / R["carb_per_unit"])
    total = corr + meal
    capped = total > R["max_dose"]
    if capped:
        out["warnings"].append(f"O cálculo dá {total:g} U, acima do limite de {R['max_dose']:g} U. Mostro o limite; não excedas sem falar com o médico.")
    out.update(corr=corr, meal=meal, total=min(total, R["max_dose"]), raw=total, capped=capped)
    return out

def stats(d, now=None):
    now = now or time.time()
    r = [x for x in d["readings"] if x["t"] >= now - 48 * 3600]
    last = d["readings"][-1] if d["readings"] else None
    avg = None; enough = False
    if r:
        avg = sum(x["v"] for x in r) / len(r)
        enough = (r[-1]["t"] - r[0]["t"]) >= 36 * 3600 and len(r) >= 24
    return {"last": last, "avg2d": avg, "enough": enough, "n": len(r)}

def basal_suggestion(d, st):
    b = d["basal"]; R = rules(d); hi = R["basal_high"]; lo = R["basal_low"]; step = R["basal_step"]
    if not basal_ready(R):
        return {"msg": "Sugestões de dose basal desativadas (preenche os valores do teu médico no cartão «Esquema diabético»).", "new": None}
    if not st["enough"]:
        return {"msg": "Ainda não há histórico suficiente (preciso de cerca de 2 dias de leituras) para sugerir alteração do Tresiba.", "new": None}
    if st["avg2d"] > hi:
        return {"msg": f"Média dos últimos 2 dias: {st['avg2d']:.0f} mg/dL (acima de {hi:g}). Sugestão: subir o Tresiba de {b:g} para {b + step:g} U à noite.", "new": b + step}
    if st["avg2d"] < lo and b - step > 0:
        return {"msg": f"Média dos últimos 2 dias: {st['avg2d']:.0f} mg/dL (abaixo de {lo:g}). Sugestão: descer o Tresiba de {b:g} para {b - step:g} U à noite.", "new": b - step}
    return {"msg": f"Média dos últimos 2 dias: {st['avg2d']:.0f} mg/dL. Sem sugestão de alteração do Tresiba ({b:g} U).", "new": None}

# --- LibreLinkUp (acesso nao oficial; pode deixar de funcionar) ---
HDR = {"product": "llu.android", "version": "4.16.0", "Content-Type": "application/json", "Accept": "application/json", "cache-control": "no-cache"}
_tok = {"token": None, "base": "https://api.libreview.io", "acct": None, "exp": 0}

def _req(url, body=None, token=None, acct=None):
    h = dict(HDR)
    if token: h["Authorization"] = "Bearer " + token
    if acct: h["Account-Id"] = acct
    rq = urllib.request.Request(url, json.dumps(body).encode() if body is not None else None, h)
    return json.load(urllib.request.urlopen(rq, timeout=25))

def have_cred(): return os.path.exists(CRED)

def _login():
    c = {}
    for line in open(CRED):
        if "=" in line: k, v = line.rstrip("\n").split("=", 1); c[k] = v
    base = _tok["base"]
    r = _req(base + "/llu/auth/login", {"email": c["LLU_EMAIL"], "password": c["LLU_PASSWORD"]})
    if r.get("data", {}).get("redirect"):
        base = f"https://api-{r['data']['region']}.libreview.io"
        r = _req(base + "/llu/auth/login", {"email": c["LLU_EMAIL"], "password": c["LLU_PASSWORD"]})
    dat = r["data"]
    _tok.update(token=dat["authTicket"]["token"], base=base, acct=hashlib.sha256(dat["user"]["id"].encode()).hexdigest(),
                exp=dat["authTicket"].get("expires", time.time() + 3000))

def fetch_llu():
    if not _tok["token"] or time.time() > _tok["exp"] - 60:
        _login()
    try:
        con = _req(_tok["base"] + "/llu/connections", token=_tok["token"], acct=_tok["acct"])
    except urllib.error.HTTPError as e:
        if e.code in (401, 403): _tok["token"] = None; _login(); con = _req(_tok["base"] + "/llu/connections", token=_tok["token"], acct=_tok["acct"])
        else: raise
    if not con.get("data"):
        raise RuntimeError("Nenhum sensor ligado à conta LibreLinkUp.")
    pid = con["data"][0]["patientId"]
    g = _req(f"{_tok['base']}/llu/connections/{pid}/graph", token=_tok["token"], acct=_tok["acct"])["data"]
    items = list(g.get("graphData", []))
    if g.get("connection", {}).get("glucoseMeasurement"): items.append(g["connection"]["glucoseMeasurement"])
    out = []
    for x in items:
        ts = x.get("FactoryTimestamp") or x.get("Timestamp")
        try: t = datetime.datetime.strptime(ts, "%m/%d/%Y %I:%M:%S %p").replace(tzinfo=datetime.timezone.utc).timestamp()
        except (ValueError, TypeError): continue
        out.append({"t": t, "v": float(x["ValueInMgPerDl"])})
    return out

def merge(new):
    with LOCK:
        d = load(); seen = {int(x["t"]) // 60 for x in d["readings"]}
        add = [x for x in new if int(x["t"]) // 60 not in seen]
        d["readings"] = sorted(d["readings"] + add, key=lambda x: x["t"]); save(d)
        return len(add)

STATUS = {"ok": None, "err": ""}
def poll_loop():
    while True:
        if have_cred():
            try:
                n = merge(fetch_llu()); STATUS.update(ok=time.time(), err="")
            except Exception as e:
                STATUS["err"] = str(e)[:150]
        time.sleep(120)

def start_poller():
    threading.Thread(target=poll_loop, daemon=True).start()

# --- hidratos por foto (Gemini) ---
def read_meal(b64):
    key = None
    try:
        for line in open(secret_file("gemini")):
            if line.startswith("GEMINI_API_KEY="): key = line.strip().split("=", 1)[1]
    except OSError:
        pass
    prompt = ('Estás a ajudar uma pessoa com diabetes a estimar hidratos de carbono de uma refeição na foto. Responde só com JSON: '
              '{"items":[{"name":"alimento em português de Portugal","grams":peso estimado em gramas,"carbs_g":hidratos estimados em gramas}], "notes":"incertezas, p.ex. molhos ou porções difíceis de ver"}. '
              'Sê realista, indica um valor por alimento visível e não inventes o que não se vê. Se não houver comida, devolve items vazio.')
    def _clean(o):
        if isinstance(o, list): o = {"items": o}
        items = [{"name": str(i.get("name", ""))[:60], "grams": round(float(i.get("grams") or 0)), "carbs_g": round(float(i.get("carbs_g") or 0), 1)} for i in o.get("items", [])][:20]
        return {"items": items, "notes": str(o.get("notes", ""))[:300]}
    last = None
    try:  # Groq primeiro (rapido e gratis); Gemini fica de reserva
        import groqv
        return _clean(json.loads(groqv.vision_json(prompt, b64, timeout=40)))
    except Exception as e:
        last = e; errs = ["Groq: %s" % e]
    else: errs = []
    if not key: raise RuntimeError("; ".join(errs) or str(last))
    for m in ("gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite"):
        body = json.dumps({"contents": [{"parts": [{"text": prompt}, {"inline_data": {"mime_type": "image/jpeg", "data": b64}}]}],
                           "generationConfig": {"responseMimeType": "application/json"}}).encode()
        rq = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent", body,
                                    {"Content-Type": "application/json", "x-goog-api-key": key})
        try:
            r = json.load(urllib.request.urlopen(rq, timeout=60))
            return _clean(json.loads(r["candidates"][0]["content"]["parts"][0]["text"]))
        except Exception as e:
            last = e; errs.append("Gemini %s: %s" % (m, e))
    raise RuntimeError("; ".join(errs))

def add_log(kind, units, glucose=None, carbs=None, items=None):
    with LOCK:
        d = load()
        d["log"].append({"t": time.time(), "kind": kind, "units": units, "glucose": glucose, "carbs": carbs,
                         "items": [{"name": str(i.get("name", ""))[:60], "carbs_g": i.get("carbs_g")} for i in (items or [])][:20]})
        d["log"] = d["log"][-2000:]; save(d)

def _tz():
    try:
        import zoneinfo; return zoneinfo.ZoneInfo(get("timezone", "UTC") or "UTC")
    except Exception: return datetime.timezone.utc

def parse_when(txt, days=30):
    """'YYYY-MM-DDTHH:MM' (hora local) -> timestamp. Recusa futuro e mais de `days` dias."""
    t = datetime.datetime.fromisoformat(str(txt)[:16]).replace(tzinfo=_tz()).timestamp()
    now = time.time()
    if t > now + 300 or t < now - days * 86400: raise ValueError("data fora do intervalo")
    return t

def reading_near(ts, window=20 * 60):
    """Leitura do sensor mais proxima de ts (ate 20 min), ou None."""
    best = None
    for x in load()["readings"]:
        dt = abs(x["t"] - ts)
        if dt <= window and (best is None or dt < best[0]): best = (dt, x)
    return best[1] if best else None

def add_manual(kind, units, ts, glucose=None, carbs=None, note=""):
    with LOCK:
        d = load()
        d["log"].append({"t": ts, "kind": kind, "units": units, "glucose": glucose, "carbs": carbs, "manual": True,
                         "items": [{"name": str(note)[:60], "carbs_g": None}] if note else []})
        d["log"] = sorted(d["log"], key=lambda e: e["t"])[-2000:]; save(d)

def edit_log(old_t, kind, units, ts, glucose, carbs, note):
    """Substitui um registo (mantem a lista de alimentos se a nota nao mudou)."""
    with LOCK:
        d = load(); e = next((x for x in d["log"] if abs(x["t"] - float(old_t)) <= 0.001), None)
        if not e: return False
        orig = ", ".join(i.get("name", "") for i in e.get("items", []))
        e["t"], e["kind"], e["units"], e["glucose"], e["carbs"] = ts, kind, units, glucose, carbs
        if str(note) != orig: e["items"] = [{"name": str(note)[:60], "carbs_g": None}] if note else []
        e["edited"] = True
        d["log"] = sorted(d["log"], key=lambda x: x["t"]); save(d); return True

def del_log(ts):
    with LOCK:
        d = load(); n = len(d["log"])
        d["log"] = [e for e in d["log"] if abs(e["t"] - float(ts)) > 0.001]; save(d)
        return n - len(d["log"])

def now_json():
    d = load(); l = d["readings"][-1] if d["readings"] else None
    return {"v": l["v"] if l else None, "age": int(time.time() - l["t"]) if l else None}

def history_html(d, limit=40, edit=False, lang="pt"):
    rows = ""
    for e in reversed(d["log"][-limit:]):
        t = fmt_when(e["t"], lang)
        food = ", ".join(html.escape(i["name"]) + (f" ({i['carbs_g']} g)" if i.get("carbs_g") is not None else "") for i in e.get("items", []))
        meal = e["kind"] in ("refeicao", "pos_treino")  # sem insulina
        what = ("Refeição pré-treino (sem insulina)" if e["kind"] == "refeicao" else "Glicose pós-treino (sem insulina)" if e["kind"] == "pos_treino" else ("Fiasp" if e["kind"] == "fiasp" else "Tresiba")) + (" <small style='color:#8ab'>(manual)</small>" if e.get("manual") else "") + (" <small style='color:#ca8'>(editado)</small>" if e.get("edited") else "")
        units = "" if meal else f" <b>{e['units']:g} U</b>"
        gl = f'{e["glucose"]:.0f}' if e.get("glucose") else "—"
        ch = f'{e["carbs"]:g} g' if e.get("carbs") else "—"
        tid = repr(e["t"])
        ed = html.escape(json.dumps({"t": e["t"], "kind": e["kind"], "units": e["units"], "glucose": e.get("glucose"), "carbs": e.get("carbs"),
            "note": ", ".join(i.get("name", "") for i in e.get("items", [])),
            "when": datetime.datetime.fromtimestamp(e["t"], _tz()).strftime("%Y-%m-%dT%H:%M")}), quote=True)
        # refeições pré-treino: editáveis (sem unidades de insulina)
        dele = ("<td style='white-space:nowrap'>" + ("<button type='button' data-e=\"" + ed + "\" style='background:#3a5a8a;color:#fff;border:0;border-radius:6px;padding:3px 8px;margin-right:4px' onclick=\"editLog(this)\">editar</button>") + "<button type='button' style='background:#6a3a3a;color:#fff;border:0;border-radius:6px;padding:3px 8px' onclick=\"delLog(" + tid + ")\">apagar</button></td>") if edit else ""
        kk = "meal" if meal else "ins"
        rows += f"<tr data-k=\"{kk}\"><td>{t}</td><td>{what}{units}</td><td>{gl}</td><td>{ch}</td><td>{food or '—'}</td>{dele}</tr>"
    if not rows: return '<p style="color:#aaa">Ainda sem registos.</p>'
    return f'<div style="overflow-x:auto"><table><tr><th>Quando</th><th>Insulina</th><th>Glicose</th><th>Hidratos</th><th>O que comeu</th>{"<th></th>" if edit else ""}</tr>{rows}</table></div>'

def export_csv(d, lang="pt"):
    """CSV do histórico: uma linha por leitura do sensor e por registo (insulina/refeições). hora local, sem UTF-8 BOM partido."""
    import csv, io
    en = lang == "en"; sep = "," if en else ";"
    dec = (lambda x: f"{x:.1f}") if en else (lambda x: f"{x:.1f}".replace(".", ","))
    out = io.StringIO(); w = csv.writer(out, delimiter=sep)
    w.writerow(["datetime", "mg_dl", "trend", "type", "units", "carbs_g", "events"] if en else
               ["data_hora", "mg_dl", "tendencia", "tipo", "unidades", "hidratos_g", "eventos"])
    def safe(s):  # evita formulas no Excel
        s = str(s)
        return "'" + s if s[:1] in "=+-@" else s
    names = {"fiasp": "Fiasp", "tresiba": "Tresiba", "refeicao": "Pre-workout meal" if en else "Refeição pré-treino",
             "pos_treino": "Post-workout glucose" if en else "Glicose pós-treino"}
    rows = [(x["t"], 0, x, None) for x in d["readings"]] + [(e["t"], 1, e, None) for e in d.get("log", [])]
    rows.sort(key=lambda r: (r[0], r[1]))
    prev = None
    for t, is_log, obj, _ in rows:
        when = datetime.datetime.fromtimestamp(t, _tz()).strftime("%Y-%m-%d %H:%M")
        if not is_log:
            tr = ""
            if prev is not None and 300 <= t - prev["t"] <= 1800:
                rate = (obj["v"] - prev["v"]) / ((t - prev["t"]) / 60)
                tr = "↑" if rate >= 1.5 else "↗" if rate >= 0.5 else "↓" if rate <= -1.5 else "↘" if rate <= -0.5 else "→"
            prev = {"t": t, "v": obj["v"]}
            w.writerow([when, f"{obj['v']:.0f}", tr, "sensor", "", "", ""])
        else:
            e = obj
            ev = ", ".join(safe(i.get("name", "")) for i in e.get("items", []))
            w.writerow([when, "" if e.get("glucose") is None else f"{e['glucose']:.0f}", "", names.get(e["kind"], e["kind"]),
                        "" if not e.get("units") else dec(float(e["units"])), "" if e.get("carbs") is None else dec(float(e["carbs"])), ev])
    return "﻿" + out.getvalue()

def render_history(page):
    d = load(); st = stats(d); last = st["last"]
    cur = (f'<div class="big">{last["v"]:.0f} <small>mg/dL</small></div><div style="color:#aaa">há {int((time.time()-last["t"])/60)} min</div>' if last else "")
    body = f'<h1>Glicose (só leitura)</h1><div class="box">{cur}{chart_svg(d)}</div><div class="box"><h2>Insulina e refeições</h2>{history_html(d, 60)}</div><style>.big{{font-size:36px;font-weight:700}} small{{font-size:14px;color:#aaa}}</style>'
    return page(body, "Glicose")

MANUAL_BOX = """<div class="box" id="mbox"><h2 id="mh">Registo manual</h2><div style="color:#aaa;margin-bottom:6px">Esqueceste-te de registar? Indica quando tomaste. A glicose dessa hora vem do sensor.</div>
<div><select id="mk" onchange="mkChange()"><option value="fiasp">Fiasp</option><option value="tresiba">Tresiba</option><option value="refeicao">Refeição pré-treino (sem insulina)</option><option value="pos_treino">Glicose pós-treino (sem insulina)</option></select> <span id="mux"><input id="mu" size="4" inputmode="decimal" placeholder="U"> U</span> &nbsp; <input type="datetime-local" id="mw"></div>
<div style="margin-top:6px">Glicose: <input id="mg2" size="4" inputmode="decimal" placeholder="mg/dL"> <span id="mgi" style="color:#aaa;font-size:13px"></span></div>
<div style="margin-top:6px"><span id="mcl">Hidratos (g, opcional)</span>: <input id="mc" size="4" inputmode="decimal"> &nbsp; <span>Nota:</span> <input id="mn" placeholder="ex: jantar" style="min-width:140px"></div>
<div style="margin-top:8px"><button type="button" id="msv" onclick="saveManual()">Guardar registo</button> <button type="button" id="mcx" onclick="cancelEdit()" style="display:none;background:#555">Cancelar</button> <span id="mm"></span></div></div>"""

# --- pagina ---
PAGE_JS = r"""
const $=id=>document.getElementById(id);
function fmt(x){return (Math.round(x*10)/10).toString().replace('.',',')}
async function calc(){
  const g=$('gv').value===''?null:parseFloat($('gv').value.replace(',','.'));
  let c=0; document.querySelectorAll('.cb').forEach(i=>{c+=parseFloat(i.value.replace(',','.'))||0});
  const extra=parseFloat($('cx').value.replace(',','.'))||0; c+=extra;
  $('ct').textContent=fmt(c);
  const r=await (await fetch('/finance/glucose/dose',{method:'POST',body:JSON.stringify({glucose:g,carbs:c}),credentials:'same-origin'})).json();
  let h='<div class="big">'+fmt(r.total)+' U Fiasp</div><div>'+'Correção:'+' '+fmt(r.corr)+' U · '+'Refeição:'+' '+fmt(r.meal)+' U ('+fmt(c)+' g)</div>';
  r.warnings.forEach(w=>{h+='<div class="red">'+w+'</div>'});
  h+='<div style="color:#aaa;margin-top:6px">Sugestão para confirmares com o teu esquema. Não substitui o teu juízo nem o médico.</div>';
  $('res').innerHTML=h; if(document.activeElement!==$('du'))$('du').value=r.total;
}
$('mg').addEventListener('change',e=>{const f=e.target.files[0];if(!f)return;const dt=new DataTransfer();dt.items.add(f);$('mf').files=dt.files;$('mf').dispatchEvent(new Event('change'));e.target.value=''});
$('mf').addEventListener('change',async e=>{const f=e.target.files[0];if(!f)return;const st=$('ms');st.textContent='A analisar a refeição…';
 try{const bm=await createImageBitmap(f);const k=Math.min(1,1400/Math.max(bm.width,bm.height));const c=document.createElement('canvas');c.width=bm.width*k;c.height=bm.height*k;c.getContext('2d').drawImage(bm,0,0,c.width,c.height);
 const b64=c.toDataURL('image/jpeg',0.85).split(',')[1];
 const o=await (await fetch('/finance/glucose/meal',{method:'POST',body:JSON.stringify({image:b64}),credentials:'same-origin'})).json();
 if(o.error){st.textContent=o.error;return}
 let h='<table><tr><th>Alimento</th><th>g</th><th>Hidratos (g)</th></tr>';
 o.items.forEach(i=>{h+='<tr><td>'+i.name.replace(/</g,'&lt;')+'</td><td>'+i.grams+'</td><td><input class="cb" value="'+i.carbs_g+'" size="4" inputmode="decimal" oninput="calc()"></td></tr>'});
 h+='</table>'+(o.notes?'<div style="color:#aaa">'+o.notes.replace(/</g,'&lt;')+'</div>':'');
 $('items').innerHTML=h; st.textContent='Estimativa: corrige os valores se for preciso e confirma.'; calc();
 }catch(x){st.textContent='Não foi possível analisar: '+x}});
let manual=false, lastR=null;
$('gv').addEventListener('input',()=>{manual=true;calc()});
async function live(){try{const r=await (await fetch('/finance/glucose/now',{credentials:'same-origin'})).json();
 if(r.v!=null){$('cur').textContent=Math.round(r.v);$('age').textContent='há '+Math.round(r.age/60)+' min';
  if(!manual&&r.age<1800&&String(r.v)!==lastR){lastR=String(r.v);$('gv').value=Math.round(r.v);calc();}}}catch(e){}}
setInterval(live,20000); live();
let lastItems=[];
function curItems(){const items=[];document.querySelectorAll('#items tr').forEach(tr=>{const td=tr.querySelectorAll('td');if(td.length==3)items.push({name:td[0].textContent,carbs_g:parseFloat(td[2].querySelector('input').value.replace(',','.'))||0})});return items}
async function logDose(){const u=parseFloat($('du').value.replace(',','.'));if(!(u>=0)){$('lm').textContent='Indica a dose.';return}
 const g=$('gv').value===''?null:parseFloat($('gv').value.replace(',','.'));let c=parseFloat($('ct').textContent.replace(',','.'))||0;
 const r=await (await fetch('/finance/glucose/log',{method:'POST',body:JSON.stringify({kind:'fiasp',units:u,glucose:g,carbs:c,items:curItems()}),credentials:'same-origin'})).json();
 $('lm').textContent=r.ok?'Registado.':'Erro.';if(r.ok)setTimeout(()=>location.reload(),600);}
async function logMeal(){const g=$('gv').value===''?null:parseFloat($('gv').value.replace(',','.'));let c=parseFloat($('ct').textContent.replace(',','.'))||0;
 if(!(c>0)){$('lmt').textContent='Indica os hidratos (foto ou campo "Hidratos extra").';return}
 const r=await (await fetch('/finance/glucose/log',{method:'POST',body:JSON.stringify({kind:'refeicao',units:0,glucose:g,carbs:c,items:curItems()}),credentials:'same-origin'})).json();
 $('lmt').textContent=r.ok?'Refeição pré-treino registada (sem insulina).':'Erro.';if(r.ok)setTimeout(()=>location.reload(),900);}
async function logPos(){const g=$('gv').value===''?null:parseFloat($('gv').value.replace(',','.'));if(g==null||isNaN(g)){$('lpt').textContent='Indica a glicose (ou espera pela leitura do sensor).';return}
 const r=await (await fetch('/finance/glucose/log',{method:'POST',body:JSON.stringify({kind:'pos_treino',units:0,glucose:g,carbs:null,items:[]}),credentials:'same-origin'})).json();
 $('lpt').textContent=r.ok?'Glicose pós-treino registada (sem insulina).':'Erro.';if(r.ok)setTimeout(()=>location.reload(),900);}
$('cx').addEventListener('input',calc); calc();
function pad(n){return String(n).padStart(2,'0')}
function nowLocal(){const d=new Date();return d.getFullYear()+'-'+pad(d.getMonth()+1)+'-'+pad(d.getDate())+'T'+pad(d.getHours())+':'+pad(d.getMinutes())}
if($('mw')){$('mw').value=nowLocal();$('mw').max=nowLocal();
 async function lookup(){const w=$('mw').value;if(!w)return;try{const r=await (await fetch('/finance/glucose/at?when='+encodeURIComponent(w),{credentials:'same-origin'})).json();
  if(r.v!=null){$('mg2').value=Math.round(r.v);$('mgi').textContent='leitura do sensor às '+r.hm+' ('+r.dmin+' min de diferença)'}else{$('mgi').textContent='sem leitura do sensor nessa hora: escreve o valor, se o souberes'}}catch(e){}}
 $('mw').addEventListener('change',lookup);lookup();
 let editT=null;
 window.mkChange=function(){const ref=$('mk').value==='refeicao';const noIns=ref||$('mk').value==='pos_treino';$('mux').style.display=noIns?'none':'';$('mcl').textContent=ref?'Hidratos (g)':'Hidratos (g, opcional)'};
 window.saveManual=async function(){const ref=$('mk').value==='refeicao';const noIns=ref||$('mk').value==='pos_treino';const u=noIns?0:parseFloat($('mu').value.replace(',','.'));if(!noIns&&!(u>0)){$('mm').textContent='Indica as unidades.';return}
  if($('mk').value==='pos_treino'&&$('mg2').value.trim()===''){$('mm').textContent='Indica a glicose pós-treino.';return}
  const g=$('mg2').value.trim()===''?null:parseFloat($('mg2').value.replace(',','.'));const c=$('mc').value.trim()===''?null:parseFloat($('mc').value.replace(',','.'));
  if(ref&&!(c>0)){$('mm').textContent='Indica os hidratos da refeição (g).';return}
  const body={kind:$('mk').value,units:u,when:$('mw').value,glucose:g,carbs:c,note:$('mn').value};if(editT!==null)body.t=editT;
  const r=await (await fetch(editT!==null?'/finance/glucose/log_edit':'/finance/glucose/log_manual',{method:'POST',credentials:'same-origin',body:JSON.stringify(body)})).json();
  $('mm').textContent=r.ok?'Guardado.':(r.error||'Erro.');if(r.ok)setTimeout(()=>location.reload(),600)};
 window.editLog=function(b){const e=JSON.parse(b.dataset.e);editT=e.t;$('mk').value=e.kind;mkChange();$('mu').value=String(e.units).replace('.',',');$('mw').removeAttribute('max');$('mw').value=e.when;
  $('mg2').value=e.glucose==null?'':Math.round(e.glucose);$('mc').value=e.carbs==null?'':String(e.carbs).replace('.',',');$('mn').value=e.note||'';
  $('mh').textContent='Editar registo';$('msv').textContent='Guardar alterações';$('mcx').style.display='';$('mgi').textContent='';$('mm').textContent='';$('mbox').scrollIntoView({behavior:'smooth'})};
 window.cancelEdit=function(){location.reload()}}
const hf=$('hf');if(hf)hf.addEventListener('change',()=>{const v=hf.value;document.querySelectorAll('#hist tr[data-k]').forEach(tr=>{tr.style.display=(v==='all'||tr.dataset.k===v)?'':'none'})});
async function delLog(t){if(!confirm('Apagar este registo?'))return;const r=await (await fetch('/finance/glucose/log_del',{method:'POST',credentials:'same-origin',body:JSON.stringify({t:t})})).json();if(r.ok)location.reload();else alert(r.error||'Erro')}
"""

def error_text(path, exc):
    """Mensagem legível para o erro de um POST /glucose/* (o server.py mostra-a em vez de 'Valor inválido.')."""
    if path == "/glucose/rules" and isinstance(exc, ValueError) and exc.args:
        lbl = next(((l, lo, hi) for k, l, lo, hi in RULE_DEFS if k == exc.args[0]), None)
        if lbl: return "Valor fora dos limites em «%s» (%g a %g)." % (lbl[0], lbl[1], lbl[2])
    if path == "/glucose/add": return "A leitura tem de estar entre 20 e 600 mg/dL."
    if path == "/glucose/basal": return "A dose do Tresiba tem de estar entre 0 e 150 U."
    return "Valor inválido."

MES_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

def fmt_day(day, lang="pt"):
    """Dia (date) em PT (10/12) ou EN (Dec 10)."""
    return f"{MES_EN[day.month - 1]} {day.day}" if lang == "en" else day.strftime("%d/%m")

def fmt_when(t, lang="pt"):
    """Data e hora local: 10/12 14:30 (PT) ou Dec 10 14:30 (EN)."""
    dt = datetime.datetime.fromtimestamp(t, _tz())
    return f"{MES_EN[dt.month - 1]} {dt.day} {dt:%H:%M}" if lang == "en" else dt.strftime("%d/%m %H:%M")

def _ts_hm(t):
    return datetime.datetime.fromtimestamp(t, _tz()).strftime("%H:%M")

def chart_svg(d):
    now = time.time(); t0 = now - 24 * 3600
    pts = [x for x in d["readings"] if x["t"] >= t0]
    ev = [e for e in d.get("log", []) if e.get("t", 0) >= t0]
    if len(pts) < 2 and not ev:
        return '<p style="color:#aaa">Sem leituras nas últimas 24 h.</p>'
    W, Hh, L, B = 600, 190, 40, 26; lo, hi = 40, 330
    pw, ph = W - L - 6, Hh - B - 14
    def X(t): return L + (t - t0) / (24 * 3600) * pw
    def Y(v): return 14 + ph - (min(max(v, lo), hi) - lo) / (hi - lo) * ph
    g = f'<rect x="{L}" y="{Y(180):.1f}" width="{pw}" height="{Y(70)-Y(180):.1f}" fill="#70d080" opacity=".12"/>'
    for v in (70, 180, 250):
        g += f'<line x1="{L}" x2="{L+pw}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="#888" stroke-opacity=".4" stroke-dasharray="3 4"/><text x="{L-5}" y="{Y(v)+4:.1f}" font-size="13" fill="#aaa" text-anchor="end">{v}</text>'
    for h in range(0, 25, 3):
        t = t0 + h * 3600
        hm = _ts_hm(t)
        g += f'<text x="{X(t):.1f}" y="{Hh-6}" font-size="13" fill="#aaa" text-anchor="middle">{hm[:2]}</text>'
    # a linha quebra-se quando há falhas do sensor (> 30 min) para não sugerir leituras que não existem
    segs, cur_seg = [], []
    for p in pts:
        if cur_seg and p["t"] - cur_seg[-1]["t"] > 1800:
            segs.append(cur_seg); cur_seg = []
        cur_seg.append(p)
    if cur_seg: segs.append(cur_seg)
    def _poly(s):
        pts_s = " ".join("%.1f,%.1f" % (X(p["t"]), Y(p["v"])) for p in s)
        return '<polyline fill="none" stroke="#6aa0ff" stroke-width="2.5" points="%s"/>' % pts_s
    line = "".join(_poly(s) for s in segs if len(s) >= 2)
    marks = ""
    for e in ev:
        x = X(e["t"]); hm = _ts_hm(e["t"])
        if e["kind"] in ("fiasp", "tresiba"):
            col = "#e0674f" if e["kind"] == "fiasp" else "#b080e0"
            lab = f'{"Fiasp" if e["kind"] == "fiasp" else "Tresiba"} {e["units"]:g} U às {hm}'
            if e.get("glucose"): lab += f' · {e["glucose"]:.0f} mg/dL'
            if e.get("carbs"): lab += f' · {e["carbs"]:g} g'
            marks += f'<circle cx="{x:.1f}" cy="{14 + ph + 4}" r="5" fill="{col}"><title>{html.escape(lab)}</title></circle>'
        elif e["kind"] in ("refeicao", "pos_treino"):
            col = "#e0b050" if e["kind"] == "refeicao" else "#50c0c0"
            lab = ("Refeição pré-treino" if e["kind"] == "refeicao" else "Glicose pós-treino") + f" às {hm}"
            marks += f'<rect x="{x-4:.1f}" y="{14 + ph - 2:.1f}" width="8" height="8" fill="{col}" transform="rotate(45 {x:.1f} {14 + ph + 2:.1f})"><title>{html.escape(lab)}</title></rect>'
    return (f'<svg viewBox="0 0 {W} {Hh}" width="100%" role="img" aria-label="Glicose nas últimas 24 horas" style="background:#1d2026;border-radius:8px">'
            f'{g}{line}{marks}</svg>'
            '<div class="gk-leg"><span style="--c:#6aa0ff">Glicose</span><span style="--c:#e0674f">Fiasp</span><span style="--c:#b080e0">Tresiba</span><span style="--c:#e0b050">Pré-treino</span><span style="--c:#50c0c0">Pós-treino</span></div>')

def trend(readings, now=None):
    """Seta da tendência a partir das duas ultimas leituras (ate 30 min). So informativa."""
    now = now or time.time()
    r = [x for x in readings if now - x["t"] <= 30 * 60]
    if len(r) < 2 or r[-1]["t"] - r[-2]["t"] < 300:
        return ""
    rate = (r[-1]["v"] - r[-2]["v"]) / ((r[-1]["t"] - r[-2]["t"]) / 60)
    if rate >= 1.5: return "↑"
    if rate >= 0.5: return "↗"
    if rate <= -1.5: return "↓"
    if rate <= -0.5: return "↘"
    return "→"

def day_totals(d, now=None):
    """Hoje (dia civil local): unidades de Fiasp e numero de refeicoes com insulina."""
    now = now or time.time(); tz = _tz()
    start = datetime.datetime.fromtimestamp(now, tz).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    fi = [e for e in d.get("log", []) if e.get("t", 0) >= start and e.get("kind") == "fiasp"]
    return {"fiasp_u": sum(float(e.get("units") or 0) for e in fi), "fiasp_n": len(fi)}

def kpi_strip(d, st):
    """Resumo no topo: atual + tendencia, tempo no alvo 24 h, media e GMI 14 dias, hidratos e Fiasp de hoje."""
    G = greport
    m1 = G.metrics(d["readings"], 1); m14 = G.metrics(d["readings"], 14)
    last = st["last"]
    cur = f'{last["v"]:.0f} {trend(d["readings"])}' if last else "—"
    cur_sub = ""
    if last:  # idade da leitura: uma leitura antiga não deve parecer atual
        mins = int((time.time() - last["t"]) / 60)
        cur_sub = f"há {mins} min" if mins < 120 else f"há {mins // 60} h"
    tir = f'{m1["in"]:.0f}%' if m1 else "—"
    avg = f'{m14["mean"]:.0f}' if m14 else "—"
    gmi = f'{m14["gmi"]:.1f}%' if m14 else "—"
    c = day_carbs(d); t = day_totals(d)
    def card(lab, val, sub=""):
        return f'<div class="gk-card"><small>{lab}</small><b>{val}</b>{f"<span>{sub}</span>" if sub else ""}</div>'
    return ('<div class="gk">' + card("Agora (mg/dL)", cur, cur_sub) + card("No alvo, 24 h", tir, "70-180") + card("Média, 14 dias", avg, "mg/dL")
            + card("GMI, 14 dias", gmi, "estimativa HbA1c") + card("Fiasp hoje", f'{t["fiasp_u"]:g} U', f'{t["fiasp_n"]} registo(s)')
            + card("Hidratos hoje", f'{c["total"]:g} g') + '</div>')

def week_html(d, now=None, lang="pt"):
    """Tabela dos ultimos 7 dias: media, minimo/maximo, no alvo, abaixo de 70, Fiasp e hidratos."""
    rows_d = greport.daily(d["readings"], 7, now)
    tz = _tz(); now = now or time.time()
    out = ""
    for r in reversed(rows_d):
        day = r["day"]
        start = datetime.datetime(day.year, day.month, day.day, tzinfo=tz).timestamp()
        end = start + 86400
        lg = [e for e in d.get("log", []) if start <= e.get("t", 0) < end]
        fu = sum(float(e.get("units") or 0) for e in lg if e.get("kind") == "fiasp")
        ch = sum(float(e.get("carbs") or 0) for e in lg if e.get("kind") in ("fiasp", "refeicao"))
        if r["n"]:
            mm = f'{r["mean"]:.0f}'; rng = f'{r["lo"]:.0f}–{r["hi"]:.0f}'; tg = f'{r["in"]:.0f}%'; lw = f'{r["low"]:.0f}%'
        else:
            mm = rng = tg = lw = "—"
        out += (f'<tr><td>{fmt_day(day, lang)}</td><td>{mm}</td><td>{rng}</td><td>{tg}</td><td>{lw}</td>'
                f'<td>{fu:g} U</td><td>{ch:g} g</td></tr>')
    return ('<div style="overflow-x:auto"><table class="gk-t"><tr><th>Dia</th><th>Média</th><th>Mín–máx</th><th>No alvo</th><th>&lt;70</th><th>Fiasp</th><th>Hidratos</th></tr>'
            + out + '</table></div><div class="gk-muted">Dias sem leituras aparecem com —. No alvo: 70 a 180 mg/dL.</div>')
import glucose_report as greport
import glucose_corr as gcorr
import health

def scheme_box(d):
    R = rules(d); E = html.escape
    rows = "".join(f'<tr><td style="padding:3px 6px 3px 0">{E(l)}</td><td><input name="{k}" value="{"" if R[k] is None else format(R[k], "g")}" size="5" inputmode="decimal" required></td></tr>' for k, l, lo, hi in RULE_DEFS)
    return (f'<div class="box"><h2>Esquema diabético</h2><div style="color:#aaa;font-size:13px">Tresiba atual: <b>{d["basal"]:g} U</b> (altera-se acima). Estes valores alimentam a calculadora de Fiasp e as sugestões do Tresiba. São sugestões; ajusta só com indicação do teu médico.</div>'
            f'<form method="post" action="/finance/glucose/rules"><table style="margin:8px 0">{rows}</table><button>Guardar esquema</button> '
            f'<button type="submit" name="reset" value="1" formnovalidate onclick="return confirm(\'Repor os valores originais?\')">Repor valores originais</button></form>'
            + (f'<div style="color:#aaa;font-size:13px;margin-top:6px">A calculadora está desativada até preencheres os valores do teu médico.</div></div>' if not calc_ready(R) else '')
            + (f'<div style="color:#aaa;font-size:13px;margin-top:6px">Com o esquema atual: abaixo de {R["fiasp_start"]:g} mg/dL só hidratos (1 U por {R["carb_per_unit"]:g} g); a partir de {R["fiasp_start"]:g}, {R["fiasp_base"]:g} U + 1 U por cada {R["fiasp_step"]:g} mg/dL acima (arredondado a 0,5), somado aos hidratos. Limite {R["max_dose"]:g} U.</div></div>' if calc_ready(R) else ''))

def day_carbs(d, now=None):
    """Hidratos de hoje (dia civil local): total e separados por refeição com Fiasp / pré-treino."""
    tz = _tz(); now = now or time.time()
    start = datetime.datetime.fromtimestamp(now, tz).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    tot = {"fiasp": 0.0, "refeicao": 0.0}
    for e in d.get("log", []):
        if e.get("t", 0) >= start and e.get("kind") in tot and e.get("carbs"):
            tot[e["kind"]] += float(e["carbs"])
    return {"total": tot["fiasp"] + tot["refeicao"], **tot}

def day_carbs_line(d):
    c = day_carbs(d)
    return (f'<div style="margin-bottom:6px">Hidratos hoje: <b>{c["total"]:g} g</b> '
            f'<small>(refeições com Fiasp {c["fiasp"]:g} g · pré-treino {c["refeicao"]:g} g)</small></div>')

def render(page, lang="pt", tab="log"):
    """tab: 'log' (registar), 'history' (/glucose/history) ou 'analysis'; define qual secção abre primeiro."""
    if tab not in ("log", "history", "analysis"): tab = "log"
    def _sec(name, key): return "" if tab == key else " hidden"
    def _pr(key): return "true" if tab == key else "false"
    d = load(); st = stats(d); bs = basal_suggestion(d, st)
    last = st["last"]
    if last:
        mins = int((time.time() - last["t"]) / 60)
        cur = f'<div class="big"><span id="cur">{last["v"]:.0f}</span> <small>mg/dL</small></div><div style="color:#aaa" id="age">há {mins} min</div>'
        pre = f'value="{last["v"]:.0f}"' if mins <= 20 else ""
    else:
        cur = '<div style="color:#aaa">Sem leituras ainda.</div>'; pre = ""
    if have_cred():
        src = ('<span class="green">LibreLinkUp ligado</span>' if STATUS["ok"] else '<span class="red">LibreLinkUp: ainda sem leitura</span>')
        if STATUS["err"]: src += f'<div class="red">{html.escape(STATUS["err"])}</div>'
    else:
        src = '<span class="red">LibreLinkUp não configurado: introduz a glicose à mão.</span>'
    lf = [e for e in d.get("log", []) if e.get("kind") == "fiasp"]
    last_u = f'{lf[-1]["units"]:g}' if lf else ""
    rep_btn = (f'<button type="button" onclick="document.getElementById(\'du\').value=\'{last_u}\'">Repetir última ({last_u} U)</button>' if lf else "")
    basal = f'''<div class="box"><h2>Tresiba</h2><div>Dose atual: <b>{d["basal"]:g} U</b> (à noite)</div><div>{html.escape(bs["msg"])}</div>'''
    if bs["new"]:
        basal += f'<form method="post" action="/finance/glucose/basal"><input type="hidden" name="v" value="{bs["new"]:g}"><button>Confirmar: passar a {bs["new"]:g} U</button></form>'
    basal += '<form method="post" action="/finance/glucose/basal" style="margin-top:6px"><input name="v" size="4" placeholder="U" inputmode="decimal" required><button>Definir dose manualmente</button></form></div>'
    body = f'''<h1>Glicose</h1><nav aria-label="Glicose"><button data-section="g-log" aria-pressed="{_pr('log')}">Registar</button><button data-section="g-history" aria-pressed="{_pr('history')}">Histórico</button><button data-section="g-analysis" aria-pressed="{_pr('analysis')}">Análise</button></nav>
{kpi_strip(d, st)}<script>document.addEventListener('click',event=>{{const id=event.target.dataset.section;if(!id)return;document.querySelectorAll('button[data-section]').forEach(b=>{{const active=b.dataset.section===id;document.getElementById(b.dataset.section).hidden=!active;b.setAttribute('aria-pressed',active)}})}})</script><style>button[aria-pressed=false]{{background:#414750}}</style><section id="g-log"{_sec('log','log')}><div class="box">{cur}<div>{src}</div>{chart_svg(d)}
<div style="color:#aaa">Média 48 h: {"%.0f mg/dL" % st["avg2d"] if st["avg2d"] else "—"} ({st["n"]} leituras)</div>
<form method="post" action="/finance/glucose/add" style="margin-top:6px"><input name="v" size="5" placeholder="mg/dL" inputmode="numeric" required><button>Guardar leitura manual</button></form></div>
<div class="box"><h2>Refeição e dose de Fiasp</h2>
<div>Glicose atual: <input id="gv" size="5" inputmode="numeric" {pre} placeholder="mg/dL"> mg/dL</div>
<div style="margin:8px 0">Foto da refeição: <label class="btn" style="display:inline-block;padding:6px 12px;border-radius:8px;background:#2f6fd0;color:#fff;cursor:pointer;margin:0 4px">📷 <span>Câmara</span><input type="file" id="mf" accept="image/*" capture="environment" style="display:none" onclick="try{{parent.postMessage('fin-keep','*')}}catch(e){{}}"></label><label class="btn" style="display:inline-block;padding:6px 12px;border-radius:8px;background:#444;color:#fff;cursor:pointer;margin:0 4px">🖼 <span>Galeria</span><input type="file" id="mg" accept="image/*" style="display:none" onclick="try{{parent.postMessage('fin-keep','*')}}catch(e){{}}"></label> <span id="ms"></span></div>
<div id="items"></div>
<div>Hidratos extra (g): <input id="cx" size="4" inputmode="decimal" placeholder="0"> · Total: <b><span id="ct">0</span> g</b></div>
<div id="res" class="box"></div>
<div>Dose tomada: <input id="du" size="4" inputmode="decimal"> U Fiasp <button type="button" onclick="logDose()">Registar dose tomada</button> {rep_btn} <span id="lm"></span></div>
<div style="margin-top:8px">{day_carbs_line(d)}Refeição antes do treino (sem insulina): <button type="button" onclick="logMeal()">Registar hidratos pré-treino</button> <span id="lmt"></span></div>
<div style="margin-top:8px">Depois do treino: <button type="button" onclick="logPos()">Registar glicose pós-treino</button> <span id="lpt"></span></div></div>
{MANUAL_BOX}{basal}{scheme_box(d)}</section>
<section id="g-analysis"{_sec('analysis','analysis')}>{greport.card(d['readings'], lang=lang)}
{gcorr.card(d, health.load(OWNER), lang)}
</section><section id="g-history"{_sec('history','history')}><div class="box"><h2>Últimos 7 dias</h2>{week_html(d, lang=lang)}</div><div class="box"><h2>Histórico (insulina e refeições)</h2>{day_carbs_line(d)}<p><a href="/finance/glucose/export.csv" download>Exportar CSV</a></p><div class="gk-filter"><label>Mostrar <select id="hf"><option value="all">Tudo</option><option value="ins">Só insulina</option><option value="meal">Só refeições</option></select></label></div><div id="hist">{history_html(d, 40, True, lang)}</div></div>
</section>

<style>.big{{font-size:36px;font-weight:700}} small{{font-size:14px;color:#aaa}}
.gk{{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px;margin:10px 0}}
.gk-card{{background:#262a31;border-radius:10px;padding:10px 12px;display:flex;flex-direction:column}}
.gk-card small{{color:#9aa;font-size:12px}} .gk-card b{{font-size:22px;margin-top:2px}} .gk-card span{{color:#9aa;font-size:12px}}
.gk-leg{{display:flex;flex-wrap:wrap;gap:4px 12px;font-size:12px;color:#aaa;margin:6px 0 2px}} .gk-leg span:before{{content:"";display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:5px;background:var(--c);vertical-align:-1px}}
.gk-t{{font-size:14px}} .gk-t td,.gk-t th{{padding:6px 5px;white-space:nowrap}} .gk-muted{{color:#9aa;font-size:12px;margin-top:6px}}
.gk-filter{{margin:6px 0}} .gk-filter select{{min-height:40px}}
button{{min-height:40px}}
@media (max-width:480px){{body{{padding:10px}} .gk-card b{{font-size:19px}} .gk-t{{font-size:13px}}}}
</style><script>{PAGE_JS}</script>'''
    return page(body, "Glicose")
