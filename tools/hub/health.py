"""Saude do relogio (Health Connect do Android) -> cartao no Gym. Dados por conta em health-<user>.json.
Objetivos editaveis por conta (anéis tipo Apple Health / Samsung Health), resumo semanal, tendências de passos, sono e BPM."""
import os, re, json, time, html, datetime
try: from kitconfig import HUB as HERE   # pasta de dados (config hub_dir)
except ImportError: HERE = os.path.dirname(os.path.abspath(__file__))
E = html.escape
GOALS = {"kcal": 400, "ex": 30, "steps": 5000, "sleep": 420}   # objetivos por defeito (kcal ativas, min de exercício, passos, sono em min)


def T(lang, pt, en): return en if lang == "en" else pt


def _p(u): return os.path.join(HERE, "health-%s.json" % re.sub(r"[^a-z0-9_-]", "", str(u).lower()))


def load(u):
    try: d = json.load(open(_p(u)))
    except (OSError, ValueError): d = {}
    d.setdefault("days", {}); d.setdefault("workouts", [])
    return d


def _save(u, d):
    p = _p(u); tmp = p + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f: json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def _num(v, lo, hi):
    try: x = float(v)
    except (TypeError, ValueError): return None
    return round(x, 1) if lo <= x <= hi else None


def goals(d):
    """Objetivos da conta (com valores por defeito para o que não estiver definido)."""
    g = d.get("goals") or {}
    return {k: (_num(g.get(k), 1, 100000) or dv) for k, dv in GOALS.items()}


def set_goals(u, f):
    """Guarda objetivos vindos de um formulário (kcal, ex, steps). Valores fora de intervalo voltam ao defeito."""
    d = load(u)
    sl = _num(str(f.get("sleep", "")).replace(",", "."), 4, 12)          # horas no formulário, minutos no ficheiro
    d["goals"] = {"kcal": _num(str(f.get("kcal", "")).replace(",", "."), 50, 3000) or GOALS["kcal"],
                  "ex": _num(str(f.get("ex", "")).replace(",", "."), 5, 300) or GOALS["ex"],
                  "steps": _num(str(f.get("steps", "")).replace(",", "."), 1000, 50000) or GOALS["steps"],
                  "sleep": int(round(sl * 60)) if sl else GOALS["sleep"]}
    _save(u, d)
    return {"ok": True}


def ingest(u, j):
    """j = {days:[{date,steps,kcal,hr_min,hr_avg,hr_max,hr_rest,sleep_min,spo2_avg,spo2_min}], workouts:[{start,end,type,kcal,hr_avg,hr_max}]}"""
    d = load(u); n = 0
    if j.get("diag"): d["diag"] = re.sub(r"[^\w ,:/.()-]", "", str(j["diag"]))[:200]; d["diag_at"] = int(time.time())
    if isinstance(j.get("sources"), list):
        d["sources"] = sorted({re.sub(r"[^a-zA-Z0-9._]", "", str(x))[:80] for x in j["sources"][:20]} - {""})
    for r in (j.get("days") or [])[:60]:
        try: dt = datetime.date.fromisoformat(str(r.get("date")))
        except ValueError: continue
        row = {k: _num(r.get(k), lo, hi) for k, lo, hi in (("steps", 0, 200000), ("kcal", 0, 20000), ("hr_min", 20, 250),
               ("hr_avg", 20, 250), ("hr_max", 20, 250), ("hr_rest", 20, 200), ("sleep_min", 0, 1440), ("spo2_avg", 50, 100), ("spo2_min", 50, 100))}
        d["days"][dt.isoformat()] = {k: v for k, v in row.items() if v is not None}; n += 1
    seen = {w.get("start") for w in d["workouts"]}
    for w in (j.get("workouts") or [])[:100]:
        s = str(w.get("start") or "")[:25]
        if not s or s in seen: continue
        d["workouts"].append({"start": s, "end": str(w.get("end") or "")[:25], "type": re.sub(r"[^\w .-]", "", str(w.get("type") or ""))[:40],
                              "kcal": _num(w.get("kcal"), 0, 20000), "hr_avg": _num(w.get("hr_avg"), 20, 250), "hr_max": _num(w.get("hr_max"), 20, 250)})
        seen.add(s); n += 1
    d["workouts"] = sorted(d["workouts"], key=lambda w: w["start"])[-200:]
    d["days"] = dict(sorted(d["days"].items())[-120:]); d["updated"] = int(time.time())
    _save(u, d)
    return {"ok": True, "n": n}


CSS = """<style>
.hw{--r:#e0262d;display:grid;gap:10px}.hw .c{background:#1c1c1e;border-radius:18px;padding:14px;color:#eee;min-width:0}
.hw h3{margin:0 0 8px;font-size:13px;font-weight:600;color:#bbb}.hw .g2{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.hw .big{font-size:26px;font-weight:700;letter-spacing:1px}.hw .bsm{font-size:11px;color:#999}
.hw .ring{display:flex;align-items:center;gap:14px;flex-wrap:wrap}.hw .leg{flex:1;min-width:150px}.hw .leg div{display:flex;justify-content:space-between;gap:14px;font-size:13px;margin:3px 0}
.hw .dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:6px}
.hw .bars{display:flex;align-items:flex-end;gap:6px;height:64px;margin-top:8px}.hw .bars i{flex:1;background:#eee;border-radius:3px;min-height:2px;display:block}
.hw .bars i.t{background:var(--r)}.hw .bars i.z{background:#333}.hw .bl{display:flex;gap:6px;font-size:10px;color:#888;margin-top:3px}.hw .bl span{flex:1;text-align:center}
.hw .row{display:flex;justify-content:space-between;padding:7px 10px;margin-top:5px;background:#262628;border-radius:10px;font-size:13px;gap:8px}
.hw .wk{display:flex;justify-content:space-between;gap:8px;padding:8px 0;border-top:1px solid #2c2c2e;font-size:13px}
.hw .kp{background:#262628;border-radius:12px;padding:10px}.hw .kp b{display:block;font-size:20px}
.hw .goal{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:6px;margin-top:8px}.hw .goal label{font-size:11px;color:#999}
.hw .goal input{width:100%;box-sizing:border-box;padding:8px;border-radius:8px;border:1px solid #333;background:#262628;color:#eee;font-size:15px}
.hw summary{cursor:pointer;font-size:13px;color:#bbb}.hw .btn{padding:12px 16px;border-radius:12px;border:0;background:#d71921;color:#fff;font-size:15px;min-height:44px;cursor:pointer}
</style>"""


def _ring(parts, size=96):
    """parts = [(fraction 0..1, color)] aneis concentricos."""
    import math
    out = ['<svg width="%d" height="%d" viewBox="0 0 100 100" role="img">' % (size, size)]
    for n, (fr, col) in enumerate(parts):
        r = 44 - n * 10; c = 2 * math.pi * r; fr = max(0.0, min(1.0, fr or 0))
        out.append('<circle cx="50" cy="50" r="%d" fill="none" stroke="#333" stroke-width="7"/>' % r)
        out.append('<circle cx="50" cy="50" r="%d" fill="none" stroke="%s" stroke-width="7" stroke-linecap="round" '
                   'stroke-dasharray="%.1f %.1f" transform="rotate(-90 50 50)"/>' % (r, col, c * fr, c))
    return "".join(out) + "</svg>"


def _bars(days, key, lang, fmt=None):
    """Barras dos últimos dias; fmt(valor) devolve o texto do tooltip."""
    vals = [v.get(key) for _, v in days]; mx = max([x for x in vals if x] or [1])
    fmt = fmt or (lambda x: "%g" % x)
    bs = "".join('<i%s style="height:%d%%" title="%s"></i>' % (' class="t"' if n == len(days) - 1 else (' class="z"' if not x else ""),
                 max(3, int(100 * (x or 0) / mx)), E(fmt(x)) if x else "–") for n, (x) in enumerate(vals))
    wd = (["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"], ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])[lang == "en"]
    ls = "".join("<span>%s</span>" % wd[datetime.date.fromisoformat(k).weekday()] for k, _ in days)
    return '<div class="bars">%s</div><div class="bl">%s</div>' % (bs, ls)


def _dur(w):
    """Duração de um treino em minutos (0 se as datas não forem válidas)."""
    try: return max(0, int((datetime.datetime.fromisoformat(w["end"][:19]) - datetime.datetime.fromisoformat(w["start"][:19])).total_seconds() // 60))
    except (ValueError, KeyError, TypeError): return 0


def _streak(d, g):
    """Dias seguidos (sem falhas no calendário) a atingir o objetivo de passos, a contar do último dia com dados."""
    n, exp = 0, None
    for k in sorted(d["days"], reverse=True):
        dt = datetime.date.fromisoformat(k)
        if exp and dt != exp: break
        if (d["days"][k].get("steps") or 0) < g["steps"]: break
        n += 1; exp = dt - datetime.timedelta(days=1)
    return n


def _week(d, last_d, g):
    """Resumo dos 7 dias que terminam em last_d."""
    end = datetime.date.fromisoformat(last_d)
    wk = [(end - datetime.timedelta(days=i)).isoformat() for i in range(7)]
    rows = [d["days"][k] for k in wk if k in d["days"]]
    steps = [r["steps"] for r in rows if r.get("steps") is not None]
    sleeps = [r["sleep_min"] for r in rows if r.get("sleep_min")]
    return {"steps_avg": (sum(steps) / len(steps)) if steps else None,
            "sleep_avg": (sum(sleeps) / len(sleeps)) if sleeps else None,
            "ex": sum(_dur(w) for w in d["workouts"] if w["start"][:10] in wk),
            "met": sum(1 for r in rows if (r.get("steps") or 0) >= g["steps"]), "n": len(rows)}


def _avg_steps(d, last_d, n=30):
    """Média de passos dos últimos n dias com dados, a contar de last_d."""
    end = datetime.date.fromisoformat(last_d); vals = []
    for k, v in d["days"].items():
        try: gap = (end - datetime.date.fromisoformat(k)).days
        except ValueError: continue
        if 0 <= gap < n and v.get("steps") is not None: vals.append(v["steps"])
    return (sum(vals) / len(vals)) if vals else None


def _avg_line(d, last_d, lang):
    a = _avg_steps(d, last_d)
    if a is None: return ""
    return '<div class="bsm" style="margin-top:6px">%s</div>' % T(lang, "Média de 30 dias: %d passos" % a, "30-day average: %d steps" % a)


def _hm(m): return "%dh%02d" % (m // 60, m % 60)


def _btn(lang):
    return ('<p><button class="btn" onclick="var n=window.OdysseusNative||(window.parent&&window.parent.OdysseusNative);'
            'if(n&&n.healthSync)n.healthSync();else alert(this.dataset.m)" data-m="%s">%s</button></p>') % (
        E(T(lang, "Abre a app Android do Odysseus (versão mais recente).", "Open the Odysseus Android app (latest version).")),
        T(lang, "Sincronizar relógio agora", "Sync watch now"))


APPS = [  # (package prefix, name, how to enable sync with Health Connect: pt, en)
    ("com.nothing", "Nothing X", "Definições › Health Connect › ligar", "Settings › Health Connect › turn on"),
    ("com.sec.android.app.shealth", "Samsung Health", "Definições › Health Connect › ligar partilha", "Settings › Health Connect › turn on sharing"),
    ("com.google.android.apps.fitness", "Google Fit", "Perfil › Definições › Health Connect", "Profile › Settings › Health Connect"),
    ("com.fitbit", "Fitbit", "Hoje › Perfil › Definições da app › Health Connect", "Today › Profile › App settings › Health Connect"),
    ("com.garmin", "Garmin Connect", "Mais › Definições › Apps ligadas › Health Connect", "More › Settings › Connected apps › Health Connect"),
    ("com.huami", "Zepp (Amazfit)", "Perfil › Adicionar contas › Health Connect", "Profile › Add accounts › Health Connect"),
    ("com.xiaomi", "Mi Fitness (Xiaomi)", "Perfil › Definições › Health Connect", "Profile › Settings › Health Connect"),
    ("com.ouraring", "Oura", "Definições › Health Connect", "Settings › Health Connect"),
    ("com.withings", "Withings", "Definições › Health Connect", "Settings › Health Connect"),
    ("fi.polar", "Polar Flow", "Definições › Health Connect", "Settings › Health Connect"),
    ("com.whoop", "WHOOP", "Definições › Health Connect", "Settings › Health Connect"),
]


def _src_name(pkg):
    for p, n, _a, _b in APPS:
        if pkg.startswith(p): return n
    return pkg


def _apps_html(lang):
    rows = "".join('<div class="row"><b>%s</b><span class="bsm">%s</span></div>' % (E(n), E(T(lang, a, b))) for _p, n, a, b in APPS)
    return ('<div class="c"><h3>%s</h3><div class="bsm">%s</div>%s<div class="bsm" style="margin-top:8px">%s</div></div>' % (
        T(lang, "Apps compatíveis", "Compatible apps"),
        T(lang, "Qualquer app de saúde que escreva no Health Connect funciona. Ativa a sincronização na app do teu relógio:",
          "Any health app that writes to Health Connect works. Turn on syncing in your watch's app:"),
        rows,
        T(lang, "Huawei Health não suporta o Health Connect. Apple Health só existe no iPhone.",
          "Huawei Health does not support Health Connect. Apple Health only exists on iPhone.")))


def _goals_form(d, g, lang, action):
    """Objetivos editáveis (POST para a rota de objetivos da conta)."""
    return ('<details class="c"><summary>%s</summary><form method="post" action="%s"><div class="goal">'
            '<label>%s<input name="kcal" type="number" inputmode="decimal" min="50" max="3000" step="10" value="%g"></label>'
            '<label>%s<input name="ex" type="number" inputmode="numeric" min="5" max="300" step="5" value="%g"></label>'
            '<label>%s<input name="steps" type="number" inputmode="numeric" min="1000" max="50000" step="500" value="%g"></label>'
            '<label>%s<input name="sleep" type="number" inputmode="decimal" min="4" max="12" step="0.5" value="%g"></label>'
            '</div><p><button class="btn">%s</button></p></form></details>') % (
        T(lang, "Objetivos diários", "Daily goals"), E(action),
        T(lang, "kcal ativas", "Active kcal"), g["kcal"], T(lang, "Exercício (min)", "Exercise (min)"), g["ex"],
        T(lang, "Passos", "Steps"), g["steps"], T(lang, "Sono (h)", "Sleep (h)"), g["sleep"] / 60,
        T(lang, "Guardar objetivos", "Save goals"))


def box(u, lang="pt", goals_action="/finance/health/goals"):
    d = load(u); g = goals(d)
    if not d["days"]:
        msg = T(lang, "Ainda sem dados. Na app Android, abre as Definições do Odysseus e ativa «Ligar Health Connect».",
                "No data yet. In the Android app, open Odysseus Settings and enable “Connect Health Connect”.")
        if d.get("diag"): msg += '<br><small>%s: %s</small>' % (T(lang, "Último estado da app", "Last app status"), E(d["diag"]))
        if d.get("sources"): msg += '<br><small>%s: %s</small>' % (T(lang, "Dados de", "Data from"), E(", ".join(_src_name(x) for x in d["sources"])))
        return ('<div class="box"><h2>⌚ %s</h2><p style="color:#aaa">%s</p>%s<div class="hw">%s%s</div></div>') % (
            T(lang, "Relógio", "Watch"), msg, _btn(lang), CSS, _apps_html(lang))
    days = sorted(d["days"].items())[-7:]
    last_d, last = days[-1]
    def f(v, s=""): return ("%g%s" % (v, s)) if v is not None else "–"
    steps, kcal = last.get("steps"), last.get("kcal")
    sl = last.get("sleep_min")
    sleep = _hm(sl) if sl else "–"
    today_wk = [w for w in d["workouts"] if w["start"][:10] == last_d]
    day_lbl = T(lang, "Hoje", "Today") if last_d == datetime.date.today().isoformat() else \
        "%s · %s" % (T(lang, "Último dado", "Latest data"), datetime.date.fromisoformat(last_d).strftime("%d/%m"))
    ex_min = sum(_dur(w) for w in today_wk)
    ring = _ring([((kcal or 0) / g["kcal"], "#e0262d"), (ex_min / g["ex"], "#fff"), ((steps or 0) / g["steps"], "#888")])
    leg = ('<div><span><i class="dot" style="background:#e0262d"></i>%s</span><b>%s/%g</b></div>'
           '<div><span><i class="dot" style="background:#fff"></i>%s</span><b>%s/%g</b></div>'
           '<div><span><i class="dot" style="background:#888"></i>%s</span><b>%s/%g</b></div>') % (
        T(lang, "Calorias (kcal)", "Calories (kcal)"), f(kcal), g["kcal"], T(lang, "Exercício (min)", "Exercise (min)"), ex_min, g["ex"],
        T(lang, "Passos", "Steps"), f(steps), g["steps"])
    wkS = _week(d, last_d, g); streak = _streak(d, g)
    kpi = ('<div class="g2">'
           '<div class="kp"><span class="bsm">%s</span><b>%s</b><span class="bsm">%s</span></div>'
           '<div class="kp"><span class="bsm">%s</span><b>%s</b><span class="bsm">%s</span></div>'
           '<div class="kp"><span class="bsm">%s</span><b>%s</b><span class="bsm">%s</span></div>'
           '<div class="kp"><span class="bsm">%s</span><b>%d/%d</b><span class="bsm">%s</span></div></div>') % (
        T(lang, "Passos por dia", "Steps per day"), ("%d" % wkS["steps_avg"]) if wkS["steps_avg"] is not None else "–", T(lang, "média 7 dias", "7-day average"),
        T(lang, "Sono médio", "Average sleep"), _hm(int(wkS["sleep_avg"])) if wkS["sleep_avg"] else "–", T(lang, "média 7 dias", "7-day average") + " · " + T(lang, "objetivo", "goal") + " " + _hm(g["sleep"]),
        T(lang, "Exercício", "Exercise"), "%d min" % wkS["ex"], T(lang, "esta semana", "this week"),
        T(lang, "Objetivo de passos", "Steps goal"), wkS["met"], 7, T(lang, "dias atingidos", "days hit") + (" · 🔥 %d %s" % (streak, T(lang, "seguidos", "in a row")) if streak else ""))
    sleep_days = [(k, v) for k, v in days if v.get("sleep_min")]
    sleep_block = (_bars(sleep_days, "sleep_min", lang, lambda x: _hm(int(x))) if sleep_days else
                   '<div class="bsm">%s</div>' % T(lang, "Sem dados de sono esta semana.", "No sleep data this week."))
    hr_block = _bars(days, "hr_avg", lang) if any(v.get("hr_avg") for _, v in days) else '<div class="bsm">%s</div>' % T(lang, "Sem dados de BPM.", "No heart-rate data.")
    wk = "".join('<div class="wk"><span>%s · %s</span><span>%s · %s</span></div>' % (
        E(w["start"][5:16].replace("T", " ")), E(w.get("type") or "–"),
        ("♥ %s" % f(w.get("hr_avg"))) if w.get("hr_avg") else "", ("%s kcal" % f(w.get("kcal"))) if w.get("kcal") else "") for w in reversed(d["workouts"][-5:]))
    upd = time.strftime("%d/%m %H:%M", time.localtime(d.get("updated", 0)))
    src = (" · %s: %s" % (T(lang, "Dados de", "Data from"), E(", ".join(_src_name(x) for x in d["sources"])))) if d.get("sources") else ""
    return ('<div class="box"><h2>⌚ %s</h2>%s<div class="hw">'
            '<div class="c"><h3>%s</h3><div class="ring">%s<div class="leg">%s</div></div></div>'
            '%s'
            '<div class="c"><h3>%s</h3>%s</div>'
            '<div class="g2"><div class="c"><h3>♥ %s</h3><div class="big">%s <span class="bsm">bpm</span></div>'
            '<div class="row"><span>%s</span><b>%s bpm</b></div><div class="row"><span>%s</span><b>%s bpm</b></div><div class="row"><span>%s</span><b>%s bpm</b></div></div>'
            '<div class="c"><h3>🫁 %s</h3><div class="big">%s <span class="bsm">%%</span></div><div class="bsm">%s %s%%</div></div></div>'
            '<div class="c"><h3>🌙 %s</h3>%s</div>'
            '<div class="c"><h3>♥ %s</h3>%s</div>'
            '%s%s%s'
            '</div><p class="bsm" style="margin-top:8px">%s %s%s</p>%s</div>') % (
        T(lang, "Relógio", "Watch"), CSS,
        day_lbl, ring, leg,
        ('<div class="c"><h3>%s</h3>%s</div>' % (T(lang, "Esta semana", "This week"), kpi)),
        T(lang, "Passos (7 dias)", "Steps (7 days)"), _bars(days, "steps", lang, lambda x: "%d" % x) + _avg_line(d, last_d, lang),
        T(lang, "Frequência cardíaca", "Heart rate"), f(last.get("hr_avg")),
        T(lang, "Repouso", "Resting"), f(last.get("hr_rest")), T(lang, "Máx.", "Max"), f(last.get("hr_max")), T(lang, "Mín.", "Min"), f(last.get("hr_min")),
        T(lang, "SpO2", "SpO2"), f(last.get("spo2_avg")), T(lang, "Mínimo", "Minimum"), f(last.get("spo2_min")),
        T(lang, "Sono (7 dias)", "Sleep (7 days)"), sleep_block,
        T(lang, "BPM médio (7 dias)", "Avg BPM (7 days)"), hr_block,
        ('<div class="c"><h3>%s</h3>%s</div>' % (T(lang, "Treinos recentes", "Recent workouts"), wk)) if wk else "",
        _goals_form(d, g, lang, goals_action),
        ('<details class="c"><summary>%s</summary>%s</details>' % (T(lang, "Apps compatíveis", "Compatible apps"), _apps_html(lang))),
        T(lang, "Atualizado", "Updated"), upd, src, _btn(lang))
