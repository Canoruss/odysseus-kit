"""Rotina de estudo/trabalho: metas, hábitos diários/semanais/mensais com sequências e mapa de 12 semanas, planeador anti-burnout e sincronização com o Canvas LMS. Dados por utilizador."""
import sys as _s, os as _o
_s.path.insert(0, _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), ".."))
from kitconfig import *
from kitconfig import secret_file
import datetime, html, json, os, re, threading, urllib.error, urllib.request, urllib.parse
try: from kitconfig import HUB as DIR   # pasta de dados (config hub_dir)
except ImportError: DIR = os.path.dirname(os.path.abspath(__file__))
LOCK = threading.Lock()
WD = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]
TYPES = ["estudar", "ler", "trabalho", "outro"]
REC = ("diario", "semanal", "mensal")          # tarefas recorrentes (hábitos): cada período tem o seu objetivo
DEFAULT = {"items": [], "avail": [120, 120, 120, 120, 120, 180, 0], "block": 50, "daycap": 240, "canvas": {}}

def _f(user): return os.path.join(DIR, "routine-%s.json" % re.sub(r"[^a-z0-9]", "", user))
def load(user):
    try: d = json.load(open(_f(user)))
    except Exception: d = {}
    for k, v in DEFAULT.items(): d.setdefault(k, json.loads(json.dumps(v)))
    return d
def save(user, d):
    tmp = _f(user) + ".tmp"
    with open(tmp, "w") as f: json.dump(d, f, ensure_ascii=False, indent=1)
    os.chmod(tmp, 0o600); os.replace(tmp, _f(user))

def _date(s):
    try: return datetime.date.fromisoformat(s)
    except Exception: return None

def _num(v, dflt=0.0):
    """Número aceite com vírgula ou ponto; vazio/inválido devolve o defeito."""
    try: return float(str(v if v is not None else "").strip().replace(",", "."))
    except ValueError: return dflt

def period_bounds(rep, day):
    """Início e fim do período (dia, semana de segunda a domingo, ou mês civil) que contém 'day'."""
    if rep == "diario": return day, day
    if rep == "semanal":
        s = day - datetime.timedelta(days=day.weekday()); return s, s + datetime.timedelta(days=6)
    s = day.replace(day=1); nxt = (s + datetime.timedelta(days=32)).replace(day=1)
    return s, nxt - datetime.timedelta(days=1)

def spent_in(it, start, end):
    """Minutos registados num intervalo. Tarefas normais: total acumulado. Recorrentes: soma do registo por dia."""
    if it.get("repeat") not in REC: return int(it.get("spent", 0) or 0)
    tot = 0
    for k, v in (it.get("log") or {}).items():
        dt = _date(k)
        if dt and start <= dt <= end: tot += int(v)
    return tot

def rem_now(it, today):
    """Minutos em falta agora (no período atual, para os recorrentes)."""
    if it.get("done") and it.get("repeat") not in REC: return 0
    if it.get("repeat") in REC:
        s, e = period_bounds(it["repeat"], today); return max(0, int(it["minutes"]) - spent_in(it, s, e))
    return max(0, int(it["minutes"]) - int(it.get("spent", 0) or 0))

def schedule(d, today=None, days=14):
    """Distribui o trabalho em blocos nos próximos dias, respeitando horas/dia, bloco máximo e pausas.
    Devolve (dias, avisos). Dias de 0 minutos (descanso) ficam vazios. Recorrentes: uma ocorrência por período no horizonte.
    Prazos já passados entram hoje, com aviso, em vez de desaparecerem do plano."""
    today = today or datetime.date.today()
    block = max(15, int(d["block"])); cap = max(30, int(d["daycap"]))
    horizon = [today + datetime.timedelta(days=i) for i in range(days)]
    end = horizon[-1]
    jobs = []; overdue = []
    for it in d["items"]:
        pri, typ = it.get("priority", 2), it.get("type", "")
        if it.get("repeat") in REC:
            seen, cur = set(), today
            while cur <= end:
                ps, pe = period_bounds(it["repeat"], cur)
                if ps not in seen:
                    seen.add(ps)
                    left = max(0, int(it["minutes"]) - spent_in(it, ps, pe))
                    if left > 0:
                        jobs.append({"title": it["title"], "type": typ, "left": left, "dl": min(pe, end), "start": max(ps, today), "pri": pri})
                cur = pe + datetime.timedelta(days=1)
        else:
            if it.get("done"): continue
            left = max(0, int(it["minutes"]) - int(it.get("spent", 0) or 0))
            if left <= 0: continue
            dl = _date(it.get("deadline") or "")
            if dl and dl < today:
                overdue.append((it["title"], dl, left)); dl = today
            jobs.append({"title": it["title"], "type": typ, "left": left, "dl": dl, "start": today, "pri": pri})
    plan = []; warns = []
    for t, dl, left in overdue:
        warns.append(f"«{t}»: o prazo {dl.strftime('%d/%m')} já passou. Faltam {hm(left)}, por isso entram hoje.")
    for day in horizon:
        avail = int(min(cap, int(d["avail"][day.weekday()])) * 0.85)  # 15% de folga para imprevistos
        blocks = []
        live = [j for j in jobs if j["left"] > 0 and j["start"] <= day]
        live.sort(key=lambda j: ((j["dl"] or datetime.date.max) - day, j["pri"]))
        while avail >= 15 and live:
            progressed = False
            for j in list(live):
                if avail < 15: break
                dl = j["dl"]
                if dl and dl < day: continue
                left_days = max(1, (dl - day).days + 1) if dl else 99
                share = j["left"] / left_days if dl else min(j["left"], block)
                want = min(j["left"], block, max(15, int(round(share / 5.0)) * 5), avail)
                if want < 15 and j["left"] >= 15: continue
                blocks.append({"title": j["title"], "type": j["type"], "min": int(want)})
                j["left"] -= want; avail -= want; progressed = True
                if j["left"] <= 0: live.remove(j)
            if not progressed: break
        plan.append({"date": day, "blocks": blocks})
    left_by = {}   # agrupa por tarefa (um hábito gera uma ocorrência por dia/semana: um aviso só)
    for j in jobs:
        if j["left"] > 0:
            tot, last = left_by.get(j["title"], (0, None))
            left_by[j["title"]] = (tot + j["left"], max(filter(None, [last, j["dl"]]), default=None))
    for t, (tot, last) in left_by.items():
        if last: warns.append(f"«{t}»: faltam {hm(tot)} que não cabem até {last.strftime('%d/%m')}. Aumenta as horas livres, adia o prazo ou reduz a tarefa.")
        else: warns.append(f"«{t}»: ainda faltam {hm(tot)} depois dos próximos {days} dias.")
    return plan, warns

def streak(it, today):
    """Sequência de períodos seguidos a cumprir o objetivo. O período atual só conta se já estiver cumprido (não quebra a série)."""
    if it.get("repeat") not in REC: return 0
    mins = int(it["minutes"]); rep = it["repeat"]
    n = 0
    s, e = period_bounds(rep, today)
    if spent_in(it, s, e) >= mins: n = 1
    cur = s
    for _ in range(400):
        s, e = period_bounds(rep, cur - datetime.timedelta(days=1))
        if spent_in(it, s, e) < mins: break
        n += 1; cur = s
    return n

def heat(d, today, weeks=12):
    """Mapa de calor: minutos registados por dia (todas as tarefas), 12 semanas, segunda a domingo."""
    per = {}
    for it in d["items"]:
        for k, v in (it.get("log") or {}).items(): per[k] = per.get(k, 0) + int(v)
    start = today - datetime.timedelta(days=today.weekday()) - datetime.timedelta(weeks=weeks - 1)
    out = []
    for r in range(7):
        for c in range(weeks):
            dt = start + datetime.timedelta(weeks=c, days=r)
            if dt > today: out.append("<i></i>"); continue
            v = per.get(dt.isoformat(), 0)
            lvl = 0 if v <= 0 else 1 if v < 30 else 2 if v < 60 else 3 if v < 120 else 4
            tip = "%s: %s" % (dt.strftime("%d/%m"), hm(v)) if v else "%s: sem registo" % dt.strftime("%d/%m")
            out.append('<i class="l%d" title="%s"></i>' % (lvl, tip))
    return '<div class="rt-hm">%s</div>' % "".join(out)

def _api(base, token, path):
    r = urllib.request.Request(base.rstrip("/") + path, headers={"Authorization": "Bearer " + token})
    with urllib.request.urlopen(r, timeout=30) as x:
        link = x.headers.get("Link", ""); return json.loads(x.read()), link

def canvas_sync(d):
    cv = d.get("canvas") or {}
    base, token = cv.get("url", ""), cv.get("token", "")
    if not base or not token: return "Indica o endereço do Canvas e o token."
    courses, _ = _api(base, token, "/api/v1/courses?enrollment_state=active&per_page=50")
    if not isinstance(courses, list): return "O Canvas devolveu uma resposta inesperada. Confirma o endereço."
    n = 0; known = {it.get("canvas_id") for it in d["items"] if it.get("canvas_id")}
    for c in courses:
        if not isinstance(c, dict) or "id" not in c: continue
        try: ass, _ = _api(base, token, f"/api/v1/courses/{c['id']}/assignments?bucket=upcoming&include[]=submission&per_page=50")
        except Exception: continue
        for a in ass:
            cid = f"{c['id']}-{a['id']}"
            if cid in known: continue
            sub = (a.get("submission") or {}).get("workflow_state")
            if sub in ("submitted", "graded"): continue
            due = (a.get("due_at") or "")[:10]
            d["items"].append({"title": f"{c.get('name','curso')[:40]}: {a.get('name','trabalho')[:70]}", "type": "estudar", "minutes": 120,
                               "spent": 0, "deadline": due, "repeat": "", "priority": 1, "canvas_id": cid, "url": a.get("html_url", "")})
            n += 1
    d["canvas"]["last_sync"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    return f"Sincronizado: {n} tarefas novas dos teus cursos."

def hm(m):
    m = int(m)
    return f"{m//60}h{m%60:02d}" if m >= 60 else f"{m} min"

CSS = """<style>
.rt-k{display:grid;grid-template-columns:repeat(2,1fr);gap:8px}.rt-kp{background:#262a31;border-radius:12px;padding:10px;border-left:4px solid #4a7bd0}
.rt-kp b{display:block;font-size:20px}.rt-kp span{font-size:12px;color:#9aa}
.rt-card{background:#262a31;border-radius:12px;padding:12px;margin:8px 0}.rt-done{opacity:.6}
.rt-b{display:inline-block;padding:2px 8px;border-radius:12px;background:#333;font-size:12px;margin:2px 3px 2px 0}
.rt-fire{background:#5a3a1a;color:#ffc070}.rt-bar{height:8px;background:#333;border-radius:6px;overflow:hidden;margin:8px 0 4px}
.rt-bar i{display:block;height:100%;background:#4aa86b}.rt-meta{font-size:13px;color:#aab}.urg{color:#f07070}.warn{color:#e0b050}
.rt-act{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}.rt-act form{margin:0}.rt-act button{min-height:40px;padding:8px 12px;margin:0}
.rt-hm{display:grid;grid-template-columns:repeat(12,1fr);gap:3px}.rt-hm i{display:block;aspect-ratio:1;border-radius:3px;background:#2a2e36}
.rt-hm i.l1{background:#2f5d3a}.rt-hm i.l2{background:#3f7d4d}.rt-hm i.l3{background:#4aa86b}.rt-hm i.l4{background:#6fd08f}
.rt-today li{margin:4px 0}.rt-new input,.rt-new select{min-height:40px;margin:3px 0}
.rt-cm{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:0}.rt-cm input{min-height:40px}.rt-cm button{min-height:40px;margin:0}
.rt-ed{margin-top:8px}.rt-ed summary{cursor:pointer;font-size:13px;color:#bbb}
</style>"""

def _item_html(i, it, today, E):
    rec = it.get("repeat") in REC
    mins = int(it["minutes"])
    if rec:
        s, e = period_bounds(it["repeat"], today)
        spent = spent_in(it, s, e); per = {"diario": "hoje", "semanal": "esta semana", "mensal": "este mês"}[it["repeat"]]
        done = spent >= mins; st = streak(it, today)
    else:
        spent = int(it.get("spent", 0) or 0); per = ""; done = bool(it.get("done")); st = 0
    pct = min(100, int(100 * spent / mins)) if mins else 0
    link = f" <a href='{E(it['url'])}' target='_blank' style='color:#aaa'>↗</a>" if it.get("url") else ""
    dl = _date(it.get("deadline") or "")
    dl_html = ""
    if dl and not rec:
        n = (dl - today).days
        cls = "urg" if n < 0 or n <= 2 else "warn" if n <= 7 else "mut"
        txt = "atrasado" if n < 0 else "hoje" if n == 0 else "amanhã" if n == 1 else f"em {n} dias"
        dl_html = f" · <span class='{cls}'>prazo {dl.strftime('%d/%m')} · {txt}</span>"
    badges = f"<span class='rt-b'>{E(it.get('type') or 'outro')}</span>"
    if rec: badges += f"<span class='rt-b'>{ {'diario': 'diário', 'semanal': 'semanal', 'mensal': 'mensal'}[it['repeat']] }</span>"
    if st and rec:
        # concordância: dia (m.), semana (f.), mês (m.)
        unit = {"diario": ("dia", "dias", "seguido", "seguidos"), "semanal": ("semana", "semanas", "seguida", "seguidas"),
                "mensal": ("mês", "meses", "seguido", "seguidos")}[it["repeat"]]
        badges += f"<span class='rt-b rt-fire'>🔥 {st} {unit[1] if st > 1 else unit[0]} {unit[3] if st > 1 else unit[2]}</span>"
    quick = ""
    if not done:
        quick = (f"<form method='post' action='/finance/routine/spent'><input type='hidden' name='i' value='{i}'>"
                 f"<button name='m' value='15' class='rt-q'>+15 min</button> <button name='m' value='30'>+30 min</button> <button name='m' value='60'>+1 h</button></form>"
                 f"<form method='post' action='/finance/routine/spent' class='rt-cm'><input type='hidden' name='i' value='{i}'>"
                 f"<input name='m' type='number' inputmode='numeric' min='5' max='480' step='5' value='45' aria-label='Minutos' style='width:84px'><button>Registar</button></form>")
    lbl = ("desfazer" if done else "feito") if rec else ("reabrir" if done else "feito")
    types = TYPES + ([it["type"]] if it.get("type") and it["type"] not in TYPES else [])
    topts = "".join(f"<option{' selected' if x == (it.get('type') or 'outro') else ''}>{E(x)}</option>" for x in types)
    edit = (f"<details class='rt-ed'><summary>editar</summary><form method='post' action='/finance/routine/edit' class='rt-new'><input type='hidden' name='i' value='{i}'>"
            f"<input name='title' value='{E(it['title'])}' maxlength='100' required aria-label='Nome' style='width:100%;box-sizing:border-box'>"
            f"<select name='type' aria-label='Tipo'>{topts}</select>"
            f"<input name='hours' type='number' inputmode='decimal' step='0.25' min='0.25' max='1000' value='{round(mins / 60, 2):g}' aria-label='Horas totais' style='width:110px'>"
            + ("" if rec else f"<input name='deadline' type='date' value='{E(it.get('deadline') or '')}' aria-label='Prazo'>")
            + "<button>Guardar</button></form></details>")
    return (f"<div class='rt-card{' rt-done' if done else ''}'><div><b>{E(it['title'])}</b>{link}</div><div>{badges}</div>"
            f"<div class='rt-bar'><i style='width:{pct}%'></i></div>"
            f"<div class='rt-meta'>Registado: {hm(spent)} de {hm(mins)}{(' <span>' + per + '</span>') if per else ''}{dl_html}</div>"
            f"<div class='rt-act'>{quick}"
            f"<form method='post' action='/finance/routine/done'><input type='hidden' name='i' value='{i}'><button>{lbl}</button></form>"
            f"<form method='post' action='/finance/routine/del' onsubmit=\"return confirm('Apagar esta tarefa?')\"><input type='hidden' name='i' value='{i}'><button style='background:#7a3a3a'>apagar</button></form></div>"
            f"{edit}</div>")

def render(user, msg=""):
    d = load(user)
    E = html.escape
    today = datetime.date.today()
    plan, warns = schedule(d)
    items = d["items"]
    done_today = sum(int((it.get("log") or {}).get(today.isoformat(), 0)) for it in items)
    plan_today = sum(b["min"] for b in plan[0]["blocks"]) if plan else 0
    rem = sum(rem_now(it, today) for it in items)
    open_n = sum(1 for it in items if rem_now(it, today) > 0)
    overdue = sum(1 for it in items if not it.get("done") and it.get("repeat") not in REC and (_date(it.get("deadline") or "") or today) < today and rem_now(it, today) > 0)
    best = max([streak(it, today) for it in items if it.get("repeat") in REC] or [0])
    kpi = (f"<div class='rt-k'><div class='rt-kp'><span>Feito hoje</span><b>{hm(done_today)}</b><span><span>planeado</span> {hm(plan_today)}</span></div>"
           f"<div class='rt-kp'><span>Por fazer</span><b>{hm(rem)}</b><span>{open_n} tarefas em aberto</span></div>"
           f"<div class='rt-kp'><span>Em atraso</span><b class='{'urg' if overdue else ''}'>{overdue}</b><span>prazos passados</span></div>"
           f"<div class='rt-kp'><span>Maior sequência</span><b>🔥 {best}</b><span>períodos seguidos</span></div></div>")
    today_list = "".join(f"<li>{E(b['title'])} <span class='rt-meta'>({hm(b['min'])}{', <span>' + E(b['type']) + '</span>' if b['type'] else ''})</span></li>" for b in plan[0]["blocks"]) if plan else ""
    today_card = (f"<div class='rt-card rt-today'><h2>Hoje</h2>" + (f"<ul>{today_list}</ul>" if today_list else "<p class='rt-meta'>Nada marcado para hoje. Descansa ou adiciona uma tarefa.</p>")
                  + "</div>")
    days = ""
    for day_index, p in enumerate(plan[1:], 1):
        tot = sum(b["min"] for b in p["blocks"])
        body = "".join(f"<li>{E(b['title'])} <span class='rt-meta'>({hm(b['min'])}{', <span>' + E(b['type']) + '</span>' if b['type'] else ''})</span></li>" for b in p["blocks"]) or "<li class='rt-meta'>descanso</li>"
        if day_index == 2: days += "<details><summary>Ver os restantes dias do plano</summary>"
        days += f"<div class='rt-card' style='margin:6px 0'><b><span>{WD[p['date'].weekday()]}</span> {p['date'].strftime('%d/%m')}</b> <span class='rt-meta'>· {hm(tot) if tot else '<span>livre</span>'}</span><ul>{body}</ul></div>"
    if len(plan) > 2: days += "</details>"
    wl = "".join(f"<li class='urg'>{E(w)}</li>" for w in warns)
    rows = "".join(_item_html(i, it, today, E) for i, it in enumerate(items)) or "<p class='rt-meta'>Ainda sem tarefas. Adiciona a primeira em baixo: uma meta, um trabalho ou um hábito diário.</p>"
    av = "".join(f"<label style='display:inline-block;margin:3px'><span>{WD[i][:3]}</span> <input name='a{i}' type='number' inputmode='numeric' min='0' max='1440' step='15' value='{d['avail'][i]}' style='width:70px'></label>" for i in range(7))
    cv = d["canvas"]
    return f"""{CSS}<h1>Rotina <span style="font-size:14px;color:#aaa">estudo e trabalho</span></h1>{('<p>'+E(msg)+'</p>') if msg else ''}
<div class="rt-k" style="grid-template-columns:1fr">{kpi}</div>
{('<div class="rt-card"><h2>Avisos do plano</h2><ul>'+wl+'</ul></div>') if wl else ''}
{today_card}
<h2>Tarefas e hábitos</h2>{rows}
<details><summary>+ Nova tarefa ou hábito</summary><div class="rt-card rt-new"><form method="post" action="/finance/routine/add">
<input name="title" placeholder="O que tens de fazer / estudar / ler" required style="min-width:220px;width:100%;box-sizing:border-box">
<select name="type"><option>estudar</option><option>ler</option><option>trabalho</option><option>outro</option></select>
<input name="hours" type="number" inputmode="decimal" step="0.25" min="0.25" placeholder="horas totais" required style="width:120px">
<input name="deadline" type="date" title="Prazo (opcional)">
<select name="repeat"><option value="">única</option><option value="diario">hábito diário</option><option value="semanal">todas as semanas</option><option value="mensal">todos os meses</option></select>
<button>Adicionar</button></form>
<div class="rt-meta">Nos hábitos, as horas são o objetivo de cada dia, semana ou mês. Cada período cumprido conta para a sequência.</div></div></details>
<h2>Últimas 12 semanas</h2><div class="rt-card">{heat(d, today)}<div class="rt-meta">Cada quadrado é um dia (segunda a domingo). Mais cor = mais minutos registados.</div></div>
<h2>Planeador (próximos dias)</h2>{days or "<p class='rt-meta'>Sem blocos planeados.</p>"}
<details><summary>Editar disponibilidade</summary><div class="rt-card"><h2>Tempo disponível (minutos por dia)</h2><form method="post" action="/finance/routine/settings">{av}<br>
<label>Bloco máx. <input name="block" type="number" inputmode="numeric" min="15" max="180" step="5" value="{d['block']}" style="width:70px"> min</label>
<label>Limite diário <input name="daycap" type="number" inputmode="numeric" min="30" max="600" step="15" value="{d['daycap']}" style="width:70px"> min</label>
<button>Guardar</button></form>
<div class="rt-meta">O plano guarda 15% de folga por dia, limita as horas diárias e deixa descansar nos dias a 0, para evitares burnout.</div></div></details>
<details><summary>Canvas LMS (trabalhos dos cursos)</summary><div class="rt-card">
<form method="post" action="/finance/routine/canvas"><input name="url" placeholder="https://escola.instructure.com" value="{E(cv.get('url', ''))}" style="min-width:220px;width:100%;box-sizing:border-box">
<input name="token" type="password" placeholder="{'token guardado (deixa vazio para manter)' if cv.get('token') else 'token de acesso'}" style="min-width:220px;width:100%;box-sizing:border-box"><button>Guardar</button></form>
<form method="post" action="/finance/routine/sync"><button>Sincronizar agora</button></form>
<div class="rt-meta">Última sincronização: {E(cv.get('last_sync') or 'nunca')}</div></div></details>
"""

def _int(v, dflt=0):
    try: return int(float(str(v if v is not None else "").strip().replace(",", ".")))
    except ValueError: return dflt

def post(user, path, f):
    """Ações da rotina. Devolve a mensagem para mostrar. Tudo sob LOCK (evita perder alterações em pedidos seguidos)."""
    with LOCK: return _post(user, path, f)

def _post(user, path, f):
    d = load(user); msg = ""; today = datetime.date.today(); k = today.isoformat()
    try:
        if path == "/routine/settings":
            d["avail"] = [max(0, min(1440, _int(f.get("a%d" % i), 0))) for i in range(7)]
            d["block"] = max(15, min(180, _int(f.get("block"), 50))); d["daycap"] = max(30, min(600, _int(f.get("daycap"), 240)))
            msg = "Disponibilidade guardada."
        elif path == "/routine/add":
            if not f.get("title", "").strip(): return "Falta o nome da tarefa."
            h = _num(f.get("hours"), -1)
            if not 0.25 <= h <= 1000: return "As horas têm de estar entre 0,25 e 1000."
            dl = f.get("deadline") or ""
            if dl and not _date(dl): return "Prazo inválido."
            rep = f.get("repeat") if f.get("repeat") in REC else ""
            d["items"].append({"title": f["title"].strip()[:100], "type": f.get("type", "estudar") if f.get("type") in TYPES else "outro", "minutes": int(round(h * 60)), "spent": 0,
                               "deadline": dl, "repeat": rep, "priority": 2})
            msg = "Adicionado."
        elif path == "/routine/edit":
            i = _int(f.get("i"), -1)
            if not 0 <= i < len(d["items"]): return "Tarefa não encontrada."
            it = d["items"][i]
            if not f.get("title", "").strip(): return "Falta o nome da tarefa."
            h = _num(f.get("hours"), -1)
            if not 0.25 <= h <= 1000: return "As horas têm de estar entre 0,25 e 1000."
            dl = f.get("deadline") or ""
            if dl and not _date(dl): return "Prazo inválido."
            it["title"] = f["title"].strip()[:100]; it["minutes"] = int(round(h * 60))
            it["type"] = f.get("type", "") if f.get("type") in TYPES else (it.get("type") or "outro")
            if it.get("repeat") not in REC: it["deadline"] = dl
            msg = "Tarefa atualizada."
        elif path in ("/routine/spent", "/routine/done", "/routine/del"):
            i = _int(f.get("i"), -1)
            if not 0 <= i < len(d["items"]): return "Tarefa não encontrada."
            it = d["items"][i]
            if path == "/routine/spent":
                m = max(5, min(480, _int(f.get("m"), 30)))
                it["spent"] = int(it.get("spent", 0) or 0) + m
                lg = it.setdefault("log", {}); lg[k] = int(lg.get(k, 0)) + m
                lg = {kk: vv for kk, vv in lg.items() if (_date(kk) or today) >= today - datetime.timedelta(days=400)}; it["log"] = lg
                msg = f"+{hm(m)} registados em «{it['title']}»."
            elif path == "/routine/done" and it.get("repeat") in REC:
                s, e = period_bounds(it["repeat"], today); lg = it.setdefault("log", {})
                if spent_in(it, s, e) >= int(it["minutes"]):      # desfazer: tira os minutos registados hoje
                    back = int(lg.pop(k, 0)); it["spent"] = max(0, int(it.get("spent", 0) or 0) - back); msg = "Desfeito."
                else:                                               # feito: completa o que falta neste período
                    add = max(0, int(it["minutes"]) - spent_in(it, s, e))
                    lg[k] = int(lg.get(k, 0)) + add; it["spent"] = int(it.get("spent", 0) or 0) + add; msg = "Feito. Boa sequência!"
            elif path == "/routine/done":
                it["done"] = not it.get("done"); msg = "Reaberto." if not it["done"] else "Concluído."
            else:
                del d["items"][i]; msg = "Tarefa apagada."
        elif path == "/routine/canvas":
            u = f.get("url", "").strip().rstrip("/")
            if u and not re.match(r"^https://[\w.-]+(:\d+)?$", u): return "O endereço deve ser tipo https://escola.instructure.com"
            d["canvas"]["url"] = u
            if f.get("token", "").strip(): d["canvas"]["token"] = f["token"].strip()
            msg = "Canvas guardado."
        elif path == "/routine/sync":
            msg = canvas_sync(d)
    except (KeyError, ValueError, IndexError, TypeError):
        return "Dados inválidos."
    except urllib.error.HTTPError as e:
        msg = ("O Canvas recusou o token (erro %d). Cria um novo nas definições do Canvas." % e.code) if e.code in (401, 403) else "O Canvas respondeu com erro %d." % e.code
    except Exception as e:
        msg = "Não consegui falar com o Canvas: " + str(e)[:100]
    save(user, d)
    return msg
