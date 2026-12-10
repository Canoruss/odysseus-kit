"""Foco (ADHD/autismo): uma coisa agora com passos, temporizador com anel e contagem de sessões, energia do dia,
lista curta, despejo de ideias, barra do dia. Dados por conta (focus-<conta>.json)."""
import os, json, re, time, uuid, html
try: from kitconfig import HUB as HERE   # pasta de dados (config hub_dir)
except ImportError: HERE = os.path.dirname(os.path.abspath(__file__))
E = html.escape
MOODS = [("1", "Muito em baixo", "Very low"), ("2", "Em baixo", "Low"), ("3", "Assim-assim", "So-so"), ("4", "Bem", "Good"), ("5", "Ótimo", "Great")]
PRESETS = ("2", "10", "25", "45")   # minutos; 2 = arranque curto (começar é o mais difícil)
DAYS = {"pt": ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"], "en": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]}


def T(lang, pt, en): return en if lang == "en" else pt


def _today(): return time.strftime("%Y-%m-%d")


def _p(u): return os.path.join(HERE, "focus-%s.json" % re.sub(r"[^a-z0-9_-]", "", str(u).lower()))


def load(u):
    try: d = json.load(open(_p(u)))
    except (OSError, ValueError): d = {}
    d.setdefault("now", ""); d.setdefault("tasks", []); d.setdefault("dump", [])
    d.setdefault("steps", []); d.setdefault("sess", 0); d.setdefault("sess_day", ""); d.setdefault("mood", {})
    d.setdefault("sess_hist", {})   # {"AAAA-MM-DD": sessões concluídas} (últimos 60 dias)
    return d


def save(u, d):
    p = _p(u); tmp = p + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f: json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def _set_now(d, text):
    if text != d["now"]: d["now"] = text; d["steps"] = []   # passos pertencem à tarefa atual


def post(u, path, f, inbox_ok=False):
    d = load(u); a = path.rstrip("/").split("/")[-1]; i = (f.get("id") or "")[:12]; t = (f.get("t") or "").strip()[:200]
    today = _today()
    if a == "add" and t and len(d["tasks"]) < 100: d["tasks"].append({"id": uuid.uuid4().hex[:8], "t": t})
    elif a == "now":
        tk = next((x for x in d["tasks"] if x["id"] == i), None)
        if tk: _set_now(d, tk["t"])
        elif t: _set_now(d, t)
        else: return ""
    elif a == "done":
        if i == "now":
            if not d["now"]: return ""
            tk = next((x for x in d["tasks"] if x["t"] == d["now"]), None)
            if tk: d["tasks"].remove(tk)
            _set_now(d, "")
        else:
            tk = next((x for x in d["tasks"] if x["id"] == i), None)
            if not tk: return ""
            d["tasks"].remove(tk)
            if d["now"] == tk["t"]: _set_now(d, "")
        d["done_today"] = d.get("done_today", 0) + 1 if d.get("done_day") == today else 1
        d["done_day"] = today
    elif a == "del": d["tasks"] = [x for x in d["tasks"] if x["id"] != i]
    elif a == "dump" and t and len(d["dump"]) < 300: d["dump"].insert(0, {"id": uuid.uuid4().hex[:8], "t": t, "ts": int(time.time())})
    elif a == "dumpdel": d["dump"] = [x for x in d["dump"] if x["id"] != i]
    elif a == "dumptask":
        x = next((x for x in d["dump"] if x["id"] == i), None)
        if x and len(d["tasks"]) < 100:
            d["tasks"].append({"id": uuid.uuid4().hex[:8], "t": x["t"][:200]}); d["dump"].remove(x)
    elif a == "inboxnow" and inbox_ok:
        import inbox
        it = next((x for x in inbox._load()["items"] if x.get("id") == i and not x.get("done")), None)
        if it: _set_now(d, it["title"][:200])
    elif a == "dumpinbox" and inbox_ok:
        import inbox
        x = next((x for x in d["dump"] if x["id"] == i), None)
        if x:
            ib = inbox._load()
            ib["items"].append({"id": uuid.uuid4().hex[:12], "ts": time.time(), "author": u, "title": x["t"][:90], "category": "ideia",
                                "priority": "média", "details": x["t"], "images": [], "done": False})
            inbox._save(ib); d["dump"].remove(x)
    elif a == "session":
        d["sess"] = (d["sess"] if d.get("sess_day") == today else 0) + 1; d["sess_day"] = today
        h = dict(d.get("sess_hist") or {}); h[today] = h.get(today, 0) + 1
        d["sess_hist"] = dict(sorted(h.items())[-60:])
    elif a == "mood" and (f.get("v") or "") in ("1", "2", "3", "4", "5"):
        d["mood"] = {"day": today, "v": int(f["v"])}
    elif a == "step" and t and d["now"] and len(d["steps"]) < 20:
        d["steps"].append({"id": uuid.uuid4().hex[:8], "t": t, "done": False})
    elif a == "stepdone":
        s = next((x for x in d["steps"] if x["id"] == i), None)
        if not s: return ""
        s["done"] = not s["done"]
    elif a == "stepdel": d["steps"] = [x for x in d["steps"] if x["id"] != i]
    else: return ""
    save(u, d); return ""


CSS = """.fo{max-width:560px;margin:auto}
.fo h1{font-size:1.5em}
.fo .fk{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:8px 0}
.fo .fk div{background:#262a31;border-radius:12px;padding:10px 4px;text-align:center}
.fo .fk b{display:block;font-size:1.5em;font-variant-numeric:tabular-nums}
.fo .fk small{color:#9aa3b2;font-size:.8em}
.fo .now{font-size:1.5em;font-weight:600;text-align:center;padding:20px 12px;background:#262a31;border-radius:14px;margin:8px 0;word-break:break-word}
.fo .now.dim{font-size:1em;font-weight:400;color:#9aa3b2}
.fo .stp ol{list-style:none;padding:0;margin:6px 0}
.fo .stp li.next span{font-weight:700}
.fo .stp li.ok span{text-decoration:line-through;color:#7d8594}
.fo .tmb{text-align:center}
.fo .ring{width:190px;height:190px;border-radius:50%;margin:8px auto;display:flex;align-items:center;justify-content:center;background:conic-gradient(#4a7bd0 100%,#2a2e36 0)}
.fo .ring .tm{width:156px;height:156px;border-radius:50%;background:#1d2026;display:flex;align-items:center;justify-content:center;font-size:2.2em;font-variant-numeric:tabular-nums}
.fo .pr.on{background:#224983;font-weight:700}
.fo .snd{display:block;margin:8px 0;color:#9aa3b2}
.fo .moods{display:flex;flex-wrap:wrap;gap:6px;justify-content:center}
.fo .moods button{background:#2a2e36;flex:1 1 84px;min-height:44px}
.fo .moods button.on{background:#4a7bd0;color:#fff}
.fo ul{list-style:none;padding:0}
.fo li{display:flex;gap:6px;align-items:center;padding:6px 0;border-bottom:1px solid #333}
.fo li span{flex:1;word-break:break-word}
.fo li form{margin:0}
.fo button{min-height:44px;min-width:44px}
.fo .g{background:#3a3f48}
.fo .big{display:block;width:100%;padding:14px;font-size:1.1em}
.fo .row{display:flex;gap:6px;justify-content:center;flex-wrap:wrap;margin:6px 0}
.fo .bar{height:10px;background:#2a2e36;border-radius:6px;overflow:hidden}
.fo .bar i{display:block;height:100%;background:#4a7bd0;width:0}
.fo .add{display:flex;gap:6px}
.fo input[type=text]{flex:1;min-width:0;font-size:16px}
.fo small.d{color:#7d8594}
.fo h2 small{font-weight:400;font-size:.8em}
.fo .wk{display:flex;gap:6px;align-items:flex-end;height:112px;background:#262a31;border-radius:12px;padding:8px 6px;margin:6px 0}
.fo .cb{flex:1;min-width:0;height:100%;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;font-size:.75em}
.fo .cb i{display:block;width:100%;max-width:26px;background:#4a7bd0;border-radius:4px 4px 0 0}
.fo .cb b{font-variant-numeric:tabular-nums;margin-bottom:2px}
.fo .cb small{color:#9aa3b2;margin-top:2px}
.fo .sug{margin-top:8px}
.fo .sug .big{background:#224983}"""

JS = """(function(){
var K='focusEnd',KM='focusMins',M='focusMute',PT=__PT__;
var tm=document.getElementById('tm'),n=document.getElementById('tmn'),ring=document.getElementById('ring'),mute=document.getElementById('mute'),
sesn=document.getElementById('sesn'),st=document.getElementById('st'),sp=document.getElementById('sp'),iv=null;
var mins=+(localStorage.getItem(KM)||25);
mute.checked=localStorage.getItem(M)==='1';
mute.onchange=function(){localStorage.setItem(M,mute.checked?'1':'0')};
function fmt(s){s=Math.max(0,s);return String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0')}
function mark(){document.querySelectorAll('[data-m]').forEach(function(b){b.classList.toggle('on',+b.dataset.m===mins)})}
function beep(){if(mute.checked)return;try{var c=new AudioContext(),o=c.createOscillator(),g=c.createGain();o.connect(g);g.connect(c.destination);g.gain.value=.05;o.frequency.value=440;o.start();o.stop(c.currentTime+.4)}catch(x){}}
function stop(){localStorage.removeItem(K);clearInterval(iv);iv=null}
function count(){fetch('/finance/focus/session',{method:'POST',credentials:'same-origin'}).catch(function(){});if(sesn)sesn.textContent=(+sesn.textContent||0)+1}
function paint(left){ring.style.background='conic-gradient(#4a7bd0 '+(left*100)+'%,#2a2e36 0)'}
function tick(){
var e=+localStorage.getItem(K)||0,total=mins*60;
if(!e){tm.textContent=fmt(total);paint(1);return}
var s=Math.round((e-Date.now())/1000);
tm.textContent=fmt(s);paint(Math.max(0,Math.min(1,s/total)));
if(s<=0){stop();n.textContent=PT?'Tempo! Faz uma pausa curta.':'Time! Take a short break.';beep();count();tm.textContent=fmt(0)}
}
document.querySelectorAll('[data-m]').forEach(function(b){b.onclick=function(){mins=+b.dataset.m;localStorage.setItem(KM,mins);stop();mark();tick()}});
st.onclick=function(){if(localStorage.getItem(K))return;localStorage.setItem(K,Date.now()+mins*60000);localStorage.setItem(KM,mins);n.textContent='';clearInterval(iv);iv=setInterval(tick,1000);tick()};
sp.onclick=function(){stop();n.textContent='';tick()};
var e0=+localStorage.getItem(K)||0;
if(e0&&e0<=Date.now()){stop();n.textContent=PT?'O tempo acabou enquanto estavas fora.':'Time ran out while you were away.';count()}
if(localStorage.getItem(K)){iv=setInterval(tick,1000)}
if(sessionStorage.getItem('focusStartAfterPick')){sessionStorage.removeItem('focusStartAfterPick');st.click()}
mark();tick();
var h=new Date(),m=h.getHours()*60+h.getMinutes(),a=420,b=1380,p=Math.min(100,Math.max(0,(m-a)/(b-a)*100));
document.getElementById('dy').style.width=p+'%';
var l=b-m;document.getElementById('dyt').textContent=l>0?(PT?'Faltam ':'')+Math.floor(l/60)+'h'+String(l%60).padStart(2,'0')+(PT?' até às 23:00':' left until 23:00'):(PT?'O dia acabou. Descansa.':'The day is over. Rest.');
})();"""


def _week(d, lang):
    """Sessões concluídas nos últimos 7 dias, em barras CSS (dados de sess_hist)."""
    hist = d.get("sess_hist") or {}; now = time.time()
    days = [time.localtime(now - k * 86400) for k in range(6, -1, -1)]
    keys = [time.strftime("%Y-%m-%d", t) for t in days]; cnt = [int(hist.get(k, 0)) for k in keys]
    mx = max(cnt + [1]); names = DAYS["en" if lang == "en" else "pt"]
    bars = "".join(f'<div class="cb"><b>{c}</b><i style="height:{max(3, round(c / mx * 56))}px"></i><small>{names[t.tm_wday]}</small></div>'
                   for t, c in zip(days, cnt))
    tot = sum(cnt)
    head = f'<h2>{E(T(lang, "Sessões nos últimos 7 dias", "Sessions, last 7 days"))} <small>{tot}</small></h2>'
    empty = "" if tot else f'<small class="d">{E(T(lang, "Ainda sem sessões. Um arranque de 2 min também conta.", "No sessions yet. A 2-minute start counts too."))}</small>'
    return head + f'<div class="wk">{bars}</div>' + empty


def render(u, lang, inbox_ok=False):
    d = load(u); today = _today(); PT = "1" if lang != "en" else "0"
    L = lambda pt, en: E(T(lang, pt, en))
    done = d.get("done_today", 0) if d.get("done_day") == today else 0
    sess = d["sess"] if d.get("sess_day") == today else 0
    mv = d.get("mood") or {}
    mood = int(mv.get("v", 0)) if mv.get("day") == today else 0
    mlab = E(T(lang, *next(((p, e) for k, p, e in MOODS if int(k) == mood), ("—", "—"))))
    nxt = next((x["id"] for x in d["steps"] if not x.get("done")), None)
    sl = "".join(f'<li class="{"ok" if x["done"] else ("next" if x["id"] == nxt else "")}"><form method="post" action="/finance/focus/stepdone"><input type="hidden" name="id" value="{x["id"]}"><button title="{L("Marcar", "Mark")}">{"☑" if x["done"] else "☐"}</button></form><span>{E(x["t"])}</span>'
                 f'<form method="post" action="/finance/focus/stepdel"><input type="hidden" name="id" value="{x["id"]}"><button class="g" title="{L("Apagar", "Delete")}">✕</button></form></li>' for x in d["steps"])
    if d["now"]:
        step_add = (f'<form class="add" method="post" action="/finance/focus/step"><input type="text" name="t" maxlength="200" placeholder="{L("Passo pequeno...", "Small step...")}" required><button>+ {L("Passo", "Step")}</button></form>'
                    if len(d["steps"]) < 20 else f'<small class="d">{L("Máximo de 20 passos.", "20 steps maximum.")}</small>')
        nb = (f'<div class="now">{E(d["now"])}</div><div class="stp"><ol>{sl}</ol>{step_add}'
              f'{"" if d["steps"] else "<small class=d>" + L("Divide em passos pequenos, um de cada vez.", "Split it into small steps, one at a time.") + "</small>"}</div>'
              f'<form method="post" action="/finance/focus/done"><input type="hidden" name="id" value="now"><button class="big">✔ {L("Feito", "Done")}</button></form>')
    else:
        nb = f'<div class="now dim">{L("Nada escolhido. Escolhe uma coisa pequena da lista.", "Nothing chosen. Pick one small thing from the list.")}</div>'
        if d["tasks"]:
            t0 = d["tasks"][0]
            nb += (f'<small class="d">{L("Sugestão da lista:", "Suggested from your list:")}</small>'
                   f'<form method="post" action="/finance/focus/now" class="sug" onsubmit="sessionStorage.setItem(&quot;focusStartAfterPick&quot;,&quot;1&quot;)"><input type="hidden" name="id" value="{t0["id"]}">'
                   f'<button class="big">▶ {E(t0["t"])}</button></form>')
    kp = (f'<div class="fk"><div><b>{done}</b><small>{L("Feito hoje", "Done today")}</small></div>'
          f'<div><b id="sesn">{sess}</b><small>{L("Sessões de foco", "Focus sessions")}</small></div>'
          f'<div><b>{mlab}</b><small>{L("Energia hoje", "Energy today")}</small></div></div>')
    mb = "".join(f'<button name="v" value="{k}" class="{"on" if mood == int(k) else ""}">{L(p, e)}</button>' for k, p, e in MOODS)
    pr = "".join(f'<button class="g pr" data-m="{m}"{" title=\"" + L("Arranque de 2 minutos", "2-minute start") + "\"" if m == "2" else ""}>{m} min</button>' for m in PRESETS)
    tasks = "".join(f'<li><span>{E(x["t"])}</span><form method="post" action="/finance/focus/now" onsubmit="sessionStorage.setItem(&quot;focusStartAfterPick&quot;,&quot;1&quot;)"><input type="hidden" name="id" value="{x["id"]}"><button title="{L("Fazer agora", "Do now")}">▶</button></form>'
                    f'<form method="post" action="/finance/focus/del"><input type="hidden" name="id" value="{x["id"]}"><button class="g" title="{L("Apagar", "Delete")}">✕</button></form></li>' for x in d["tasks"])
    if len(d["tasks"]) < 100:
        task_add = f'<form class="add" method="post" action="/finance/focus/add"><input type="text" name="t" maxlength="200" placeholder="{L("Tarefa pequena...", "Small task...")}" required><button>{L("Adicionar tarefa", "Add task")}</button></form>'
    else:
        task_add = f'<small class="d">{L("Lista cheia (100). Conclui ou apaga algo antes de acrescentar.", "List full (100). Finish or delete something before adding.")}</small>'
    dump = "".join(f'<li><span>{E(x["t"])}</span><form method="post" action="/finance/focus/dumptask"><input type="hidden" name="id" value="{x["id"]}"><button title="{L("Passar para a lista", "Move to list")}">＋</button></form>'
                   + (f'<form method="post" action="/finance/focus/dumpinbox"><input type="hidden" name="id" value="{x["id"]}"><button class="g" title="{L("Enviar para a Caixa de ideias", "Send to Ideas box")}">📥</button></form>' if inbox_ok else "") +
                   f'<form method="post" action="/finance/focus/dumpdel"><input type="hidden" name="id" value="{x["id"]}"><button class="g" title="{L("Apagar", "Delete")}">✕</button></form></li>' for x in d["dump"][:30])
    more = len(d["dump"]) - 30
    dump_more = f'<small class="d">+{more} {L("mais", "more")}</small>' if more > 0 else ""
    ibx = ""
    if inbox_ok:
        import inbox
        pend = [x for x in inbox._load()["items"] if not x.get("done")][:8]
        ibx = (f'<h2>📥 {L("Da Caixa de ideias", "From the Ideas box")}</h2><ul>' + "".join(
            f'<li><span>{E(x["title"])}</span><form method="post" action="/finance/focus/inboxnow"><input type="hidden" name="id" value="{E(x["id"])}">'
            f'<button class="g" title="{L("Fazer agora", "Do now")}">▶</button></form></li>' for x in pend) + "</ul>") if pend else ""
    if len(d["dump"]) < 300:
        dump_add = f'<form class="add" method="post" action="/finance/focus/dump"><input type="text" name="t" maxlength="200" placeholder="..." required><button>{L("Guardar ideia", "Save idea")}</button></form>'
    else:
        dump_add = f'<small class="d">{L("Caixa cheia (300). Passa ideias para a lista ou apaga algumas.", "Box full (300). Move ideas to the list or delete some.")}</small>'
    js = JS.replace("__PT__", PT)
    return (f'<style>{CSS}</style><div class="fo"><h1>🎯 {L("Foco", "Focus")}</h1>{kp}'
            f'<h2>{L("Uma coisa agora", "One thing now")}</h2><div class="stp">{nb}</div>'
            f'<div class="box tmb"><div class="ring" id="ring"><div class="tm" id="tm" role="timer">25:00</div></div>'
            f'<div class="row">{pr}</div><div class="row"><button id="st">{L("Começar", "Start")}</button><button class="g" id="sp">{L("Parar", "Stop")}</button></div>'
            f'<label class="snd"><input type="checkbox" id="mute"> {L("Sem som (mais calmo)", "No sound (calmer)")}</label><small class="d" id="tmn" aria-live="polite"></small></div>'
            f'{_week(d, lang)}'
            f'<h2>{L("Energia de agora", "Energy right now")}</h2><form method="post" action="/finance/focus/mood" class="moods">{mb}</form>'
            f'<h2>{L("Lista curta", "Short list")} <small>{len(d["tasks"])}/100</small></h2>'
            f'{task_add}<ul>{tasks}</ul>'
            f'<h2>🧠 {L("Despejo de ideias", "Brain dump")}</h2><small class="d">{L("Escreve já o que te vem à cabeça e volta ao que estavas a fazer.", "Write down what pops up and get back to what you were doing.")}</small>'
            f'{dump_add}<ul>{dump}</ul>{dump_more}'
            f'{ibx}<h2>{L("O teu dia", "Your day")}</h2><div class="bar"><i id="dy"></i></div><small class="d" id="dyt"></small></div>'
            f'<script>{js}</script>')
