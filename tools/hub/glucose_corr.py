"""Glicose: correlacoes (refeicoes, hora do dia, sono/passos) e sugestoes de dieta alinhadas com o objetivo do Gym.
Os numeros sao calculados aqui; o modelo so reformula o texto. Nao sugere doses de insulina."""
import sys as _s, os as _o
_s.path.insert(0, _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), ".."))
from kitconfig import *
from kitconfig import secret_file
import html, json, math, os, time, datetime, urllib.request

E = html.escape
HERE = HUB
BRIDGE_URL = "http://127.0.0.1:8787/v1/chat/completions"
MIN_DAYS = 14


def T(lang, pt, en):
    return en if lang == "en" else pt


def _key():
    try:
        for line in open(secret_file("bridge")):
            if line.startswith("BRIDGE_API_KEY="):
                return line.strip().split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return ""


def _near(r, t, tol=900):
    best = None
    for x in r:
        d = abs(x["t"] - t)
        if d <= tol and (best is None or d < best[0]):
            best = (d, x["v"])
    return best[1] if best else None


def meals(d, now=None, days=60):
    """Resposta a cada refeicao: glicose antes, pico ate 3 h, valor aos 120 min."""
    now = now or time.time()
    r = d["readings"]; out = []
    for e in d["log"]:
        if e.get("kind") not in ("fiasp", "refeicao") or not e.get("carbs") or e["t"] < now - days * 86400 or e["t"] > now - 3 * 3600:
            continue
        w = [x for x in r if e["t"] - 600 <= x["t"] <= e["t"] + 3 * 3600]
        base = e.get("glucose") if e.get("glucose") else _near(r, e["t"])
        if base is None or len(w) < 8:
            continue
        pk = max(x["v"] for x in w if x["t"] >= e["t"] - 300)
        g2 = _near(r, e["t"] + 7200)
        out.append({"t": e["t"], "carbs": float(e["carbs"]), "u": float(e.get("units") or 0), "base": float(base), "peak": pk, "g2": g2,
                    "kind": e["kind"], "items": [i.get("name", "") for i in e.get("items", [])][:4]})
    return out


def meal_summary(ms):
    ins = [m for m in ms if m["kind"] == "fiasp" and m["u"] > 0]
    if not ins:
        return None
    buckets = []
    for lab, lo, hi in (("<40 g", 0, 40), ("40-70 g", 40, 70), (">70 g", 70, 999)):
        b = [m for m in ins if lo <= m["carbs"] < hi]
        if b:
            buckets.append({"label": lab, "n": len(b), "rise": sum(m["peak"] - m["base"] for m in b) / len(b),
                            "hi": 100.0 * sum(1 for m in b if m["peak"] > 180) / len(b)})
    return {"n": len(ins), "ratio": sum(m["carbs"] for m in ins) / sum(m["u"] for m in ins), "buckets": buckets,
            "pk_hi": 100.0 * sum(1 for m in ins if m["peak"] > 180) / len(ins),
            "lo": sum(1 for m in ins if m["g2"] is not None and m["g2"] < 70)}


def blocks(r):
    out = []
    for lo, hi in ((0, 6), (6, 12), (12, 18), (18, 24)):
        v = [x["v"] for x in r if lo <= time.localtime(x["t"]).tm_hour < hi]
        if len(v) >= 20:
            out.append({"h": "%02d-%02d" % (lo, hi), "mean": sum(v) / len(v), "min": min(v), "max": max(v),
                        "low": 100.0 * sum(1 for x in v if x < 70) / len(v), "high": 100.0 * sum(1 for x in v if x > 180) / len(v)})
    return out


def _pearson(a, b):
    n = len(a)
    if n < 3:
        return None
    ma, mb = sum(a) / n, sum(b) / n
    sa = math.sqrt(sum((x - ma) ** 2 for x in a)); sb = math.sqrt(sum((x - mb) ** 2 for x in b))
    return None if not sa or not sb else sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb)


def daily(readings):
    by = {}
    for x in readings:
        by.setdefault(time.strftime("%Y-%m-%d", time.localtime(x["t"])), []).append(x["v"])
    return {k: sum(v) / len(v) for k, v in by.items() if len(v) >= 60}


def sleep_steps(readings, health):
    gm = daily(readings); days = (health or {}).get("days", {})
    rows = [(k, days[k].get("sleep_min"), days[k].get("steps"), gm[k]) for k in sorted(days) if k in gm]
    s = [(r[1], r[3]) for r in rows if r[1]]; p = [(r[2], r[3]) for r in rows if r[2]]
    return {"rows": rows, "n": len(rows),
            "sleep_r": _pearson([a for a, _ in s], [b for _, b in s]) if len(s) >= MIN_DAYS else None,
            "steps_r": _pearson([a for a, _ in p], [b for _, b in p]) if len(p) >= MIN_DAYS else None}


def facts(d, health, lang="pt"):
    """Resumo numerico enviado ao modelo (tudo calculado aqui)."""
    import glucose_report as gr
    now = time.time(); m = gr.metrics(d["readings"], 14, now)
    ms = meals(d, now); ss = sleep_steps(d["readings"], health)
    days = (health or {}).get("days", {}); sl = [v["sleep_min"] / 60 for v in days.values() if v.get("sleep_min")]
    out = {"glucose_14d": gr.summary_text(m) if m else None, "blocks": blocks(m["r"]) if m else [], "meals": meal_summary(ms),
            "sleep_avg_h": round(sum(sl) / len(sl), 1) if sl else None, "sleep_days": len(sl),
            "sleep_vs_glucose_r": ss["sleep_r"], "steps_vs_glucose_r": ss["steps_r"], "days_joined": ss["n"],
            "recent_meals": [{"carbs": x["carbs"], "rise": round(x["peak"] - x["base"]), "items": x["items"]} for x in ms[-8:]]}
    return {k: v for k, v in out.items() if v is not None}


def goals():
    try:
        return json.load(open(os.path.join(HERE, "data.json"))).get("gym_goals") or ""
    except (OSError, ValueError):
        return ""


def gen_diet(d, health, lang="pt"):
    """Pede ao modelo sugestoes de dieta com base nos numeros e no objetivo do Gym. -> lista de frases."""
    f = facts(d, health, lang); g = goals()
    if not g:
        raise RuntimeError(T(lang, "Define primeiro o objetivo no Gym.", "Set your goal in Gym first."))
    prompt = ("És nutricionista desportivo de apoio a uma pessoa com diabetes tipo 1 (Fiasp + Tresiba). "
              "OBJETIVO DEFINIDO NO GYM (tem prioridade, nunca o contraries): " + g + "\n"
              "DADOS CALCULADOS (usa só estes números, não inventes outros): " + json.dumps(f, ensure_ascii=False) + "\n\n"
              "Dá 3 a 5 sugestões curtas de alterações à dieta (composição, distribuição de hidratos e proteína, horário das refeições, "
              "jantar e sono quando houver dados) que ajudem a glicose e o sono SEM prejudicar o objetivo (ganho de massa muscular, peso alvo). "
              "Cada sugestão cita o número que a justifica; se faltarem dados (ex.: poucos dias de relógio), diz isso em vez de concluir. "
              "NÃO sugiras mudar doses de insulina nem rácios; isso é com a equipa de diabetes. Sem diagnósticos. Se um dado não existir no JSON, é porque ainda não há dados suficientes: não o menciones como null. "
              + T(lang, "Responde em português de Portugal.", "Answer in English.") +
              ' Responde só JSON: {"tips":["..."]}')
    body = json.dumps({"model": "claude-code-haiku", "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(BRIDGE_URL, data=body, headers={"Content-Type": "application/json", "Authorization": "Bearer " + _key()})
    t = json.load(urllib.request.urlopen(req, timeout=120))["choices"][0]["message"]["content"]
    tips = [str(x)[:400] for x in json.loads(t[t.index("{"): t.rindex("}") + 1])["tips"]][:5]
    if not tips:
        raise RuntimeError("vazio")
    return tips


def _tbl(head, rows):
    return ('<table class="gct"><tr>%s</tr>%s</table>' % ("".join("<th>%s</th>" % h for h in head),
            "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % c for c in r) for r in rows)))


CSS = ("<style>.gc{max-width:640px}.gc table.gct{width:100%;border-collapse:collapse;font-size:13px;margin:6px 0}.gc .gct th,.gc .gct td{padding:4px 6px;text-align:left;border-bottom:1px solid #333}"
       ".gc .gct th{color:#9aa;font-weight:600}.gc .gmut{color:#9aa;font-size:12px}.gc h3{margin:12px 0 4px;font-size:15px}.gc ul{margin:6px 0 6px 18px;padding:0}.gc li{margin:4px 0}</style>")


def card(d, health, lang="pt"):
    now = time.time(); ms = meals(d, now)
    c1 = ""
    sm = meal_summary(ms)
    if sm:
        rows = [(b["label"], b["n"], "+%.0f" % b["rise"], "%.0f%%" % b["hi"]) for b in sm["buckets"]]
        last = [(time.strftime("%d/%m %H:%M", time.localtime(m["t"])), "%.0f g" % m["carbs"], "%.1f U" % m["u"], "%.0f" % m["base"], "%.0f" % m["peak"],
                 "—" if m["g2"] is None else "%.0f" % m["g2"]) for m in ms[-8:][::-1]]
        c1 = ('<h3>%s</h3><div class="gmut">%s</div>%s%s' % (
            T(lang, "Resposta às refeições", "Meal response"),
            T(lang, "%d refeições com insulina; %.1f g de hidratos por unidade; %.0f%% passaram dos 180 mg/dL.",
              "%d meals with insulin; %.1f g carbs per unit; %.0f%% went above 180 mg/dL.") % (sm["n"], sm["ratio"], sm["pk_hi"]),
            _tbl([T(lang, "Hidratos", "Carbs"), "n", T(lang, "Subida média", "Avg rise"), T(lang, "Pico &gt;180", "Peak &gt;180")], rows),
            _tbl([T(lang, "Quando", "When"), T(lang, "Hidratos", "Carbs"), "Fiasp", T(lang, "Antes", "Before"), T(lang, "Pico", "Peak"), "+2 h"], last)))
    else:
        c1 = '<h3>%s</h3><p class="gmut">%s</p>' % (T(lang, "Resposta às refeições", "Meal response"), T(lang, "A juntar dados: faltam refeições registadas com insulina.", "Collecting data: no logged meals with insulin yet."))
    import glucose_report as gr
    m = gr.metrics(d["readings"], 30, now); bl = blocks(m["r"]) if m else []
    c2 = '<h3>%s</h3>' % T(lang, "Glicose por hora do dia", "Glucose by time of day")
    if bl:
        c2 += _tbl([T(lang, "Horas", "Hours"), T(lang, "Média", "Mean"), "Min", "Max", "&lt;70", "&gt;180"],
                   [(b["h"], "%.0f" % b["mean"], "%.0f" % b["min"], "%.0f" % b["max"], "%.0f%%" % b["low"], "%.0f%%" % b["high"]) for b in bl])
        c2 += '<ul>%s</ul>' % "".join("<li>%s</li>" % E(p) for p in gr.patterns(m["r"], lang))
    else:
        c2 += '<p class="gmut">%s</p>' % T(lang, "A juntar dados.", "Collecting data.")
    ss = sleep_steps(d["readings"], health)
    c3 = '<h3>%s</h3>' % T(lang, "Sono e passos contra glicose", "Sleep and steps vs glucose")
    if ss["n"] < MIN_DAYS:
        c3 += '<p class="gmut">%s</p>' % T(lang, "A juntar dados do relógio: %d de %d dias. As conclusões aparecem sozinhas quando chegar aos %d.",
                                           "Collecting watch data: %d of %d days. Conclusions appear on their own at %d.") % (ss["n"], MIN_DAYS, MIN_DAYS)
    else:
        def line(lbl, r):
            if r is None: return ""
            s = T(lang, "mais" if r > 0 else "menos", "more" if r > 0 else "less") if abs(r) >= .3 else T(lang, "sem relação clara", "no clear link")
            return "<li>%s: r = %.2f (%s)</li>" % (lbl, r, s)
        c3 += "<ul>%s%s</ul>" % (line(T(lang, "Sono (h) → glicose média do dia", "Sleep → day mean glucose"), ss["sleep_r"]), line(T(lang, "Passos → glicose média do dia", "Steps → day mean glucose"), ss["steps_r"]))
    tips = d.get("diet_tips") or {}
    tl = "".join("<li>%s</li>" % E(t) for t in tips.get("tips", []))
    c4 = ('<h3>%s</h3><div class="gmut">%s</div>%s<div class="noprint"><button type="button" id="gdb" onclick="gdGen()">%s</button> <span id="gdm" class="gmut"></span></div>'
          % (T(lang, "Dieta segundo os dados", "Diet from your data"),
             T(lang, "Objetivo do Gym: ", "Gym goal: ") + E(goals() or "—"),
             ("<ul>%s</ul><div class='gmut'>%s%s</div>" % (tl, T(lang, "Gerado em ", "Generated on ") + E(tips.get("date", "")),
                 "" if tips.get("lang", lang) == lang else " · " + T(lang, "gerado noutro idioma: gera de novo", "generated in another language: generate again")) if tl else ""),
             T(lang, "Gerar sugestões de dieta", "Generate diet suggestions")))
    js = ("<script>async function gdGen(){const b=document.getElementById('gdb'),m=document.getElementById('gdm');b.disabled=true;m.textContent=%s;"
          "try{const r=await (await fetch('/finance/glucose/diet',{method:'POST',credentials:'same-origin',body:'{}'})).json();"
          "if(r.error){m.textContent=r.error;b.disabled=false;return}location.reload()}catch(e){m.textContent='Não foi possível: '+e;b.disabled=false}}</script>"
          % json.dumps(T(lang, "A analisar…", "Analysing…")))
    return (CSS + '<div class="box gc"><h2>%s</h2>%s%s%s%s<p class="gmut">%s</p></div>%s'
            % (T(lang, "Correlações", "Correlations"), c1, c2, c3, c4,
               T(lang, "Padrões estatísticos dos teus dados, não conselho médico. Não alteram doses de insulina; fala com a equipa de diabetes antes de mudar a dieta de forma importante.",
                 "Statistical patterns in your data, not medical advice. They do not change insulin doses; talk to your diabetes team before major diet changes."), js))
