"""Glicose: analise (tempo no alvo, GMI, variabilidade, perfil AGP, padroes). Funcoes puras sobre as leituras."""
import datetime, html, json, math, time

LOW, VLOW, HIGH, VHIGH = 70, 54, 180, 250
E = html.escape


def _tz():
    try:
        import zoneinfo; return zoneinfo.ZoneInfo(__import__("kitconfig").get("timezone", "UTC") or "UTC")
    except Exception: return datetime.timezone.utc


def _hour(t):
    return datetime.datetime.fromtimestamp(t, _tz()).hour


def _pct(vals, p):
    if not vals:
        return None
    v = sorted(vals); k = (len(v) - 1) * p / 100.0; f = math.floor(k); c = math.ceil(k)
    return v[int(k)] if f == c else v[f] + (v[c] - v[f]) * (k - f)


def episodes(r):
    """Episodios de hipoglicemia (abaixo de 70): uma sequencia de leituras baixas conta como um episodio."""
    n = 0; inside = False; prev_t = None
    for x in sorted(r, key=lambda x: x["t"]):
        low = x["v"] < LOW
        if low and (not inside or prev_t is None or x["t"] - prev_t > 1800): n += 1
        inside = low; prev_t = x["t"]
    return n


def T(lang, pt, en):
    return en if lang == "en" else pt


def metrics(readings, days, now=None):
    now = now or time.time()
    r = [x for x in readings if x["t"] >= now - days * 86400]
    n = len(r)
    if n < 12:
        return None
    vs = [x["v"] for x in r]
    mean = sum(vs) / n
    sd = math.sqrt(sum((v - mean) ** 2 for v in vs) / n)
    c = lambda f: 100.0 * sum(1 for v in vs if f(v)) / n
    expected = days * 96  # uma leitura de 15 em 15 min
    return {"n": n, "days": days, "mean": mean, "sd": sd, "cv": 100 * sd / mean if mean else 0,
            "gmi": 3.31 + 0.02392 * mean, "coverage": min(100.0, 100.0 * n / expected),
            "vlow": c(lambda v: v < VLOW), "low": c(lambda v: VLOW <= v < LOW), "in": c(lambda v: LOW <= v <= HIGH),
            "high": c(lambda v: HIGH < v <= VHIGH), "vhigh": c(lambda v: v > VHIGH), "hypo_ep": episodes(r), "r": r}


def agp(r):
    """-> lista de 24 (hora, p10, p25, p50, p75, p90) ou None quando faltam dados."""
    by = {h: [] for h in range(24)}
    for x in r:
        by[_hour(x["t"])].append(x["v"])
    out = []
    for h in range(24):
        v = by[h]
        out.append((h, *(_pct(v, p) for p in (10, 25, 50, 75, 90))) if len(v) >= 3 else (h, None, None, None, None, None))
    return out if sum(1 for o in out if o[1] is not None) >= 12 else None


def agp_svg(prof, lang="pt"):
    if not prof:
        return '<p class="gmut">%s</p>' % T(lang, "Ainda há poucas leituras para o perfil diário (precisa de alguns dias).", "Not enough readings for the daily profile yet (a few days are needed).")
    W, H, L, B = 600, 230, 34, 22; lo, hi = 40, 300; pw, ph = W - L - 8, H - B - 8
    X = lambda h: L + (h + .5) / 24 * pw
    Y = lambda v: 8 + ph - (min(max(v, lo), hi) - lo) / (hi - lo) * ph
    pts = [o for o in prof if o[1] is not None]
    def band(i, j, col, op):
        up = " ".join("%.1f,%.1f" % (X(o[0]), Y(o[j])) for o in pts)
        dn = " ".join("%.1f,%.1f" % (X(o[0]), Y(o[i])) for o in reversed(pts))
        return '<polygon points="%s %s" fill="%s" opacity="%s"/>' % (up, dn, col, op)
    g = '<rect x="%d" y="%.1f" width="%d" height="%.1f" fill="#4aa86b" opacity=".10"/>' % (L, Y(HIGH), pw, Y(LOW) - Y(HIGH))
    for v in (VLOW, LOW, HIGH, VHIGH):
        g += '<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="#888" stroke-opacity=".35" stroke-dasharray="3 4"/><text x="%d" y="%.1f" font-size="10" fill="#999" text-anchor="end">%d</text>' % (L, L + pw, Y(v), Y(v), L - 4, Y(v) + 3, v)
    for h in range(0, 24, 3):
        g += '<text x="%.1f" y="%d" font-size="10" fill="#999" text-anchor="middle">%02d</text>' % (X(h), H - 6, h)
    med = " ".join("%.1f,%.1f" % (X(o[0]), Y(o[3])) for o in pts)
    return ('<svg viewBox="0 0 %d %d" width="100%%" role="img" aria-label="%s">%s%s%s<polyline fill="none" stroke="#4a7bd0" stroke-width="2.5" points="%s"/></svg>'
            % (W, H, T(lang, "Perfil diário de glicose", "Daily glucose profile"), g, band(1, 5, "#6aa0ff", ".18"), band(2, 4, "#6aa0ff", ".34"), med))


def patterns(r, lang="pt"):
    hrs = {h: [0, 0, 0] for h in range(24)}
    for x in r:
        a = hrs[_hour(x["t"])]; a[0] += 1; a[1] += x["v"] < LOW; a[2] += x["v"] > HIGH
    out = []
    for idx, label, thr in ((1, T(lang, "hipoglicemias (abaixo de %d)" % LOW, "low readings (below %d)" % LOW), 10),
                            (2, T(lang, "glicose alta (acima de %d)" % HIGH, "high readings (above %d)" % HIGH), 35)):
        cand = [h for h, a in hrs.items() if a[0] >= 6 and 100.0 * a[idx] / a[0] >= thr]
        if not cand:
            continue
        runs = [[cand[0]]]
        for h in cand[1:]:
            if h == runs[-1][-1] + 1:
                runs[-1].append(h)
            else:
                runs.append([h])
        best = max(runs, key=lambda run: sum(hrs[h][idx] for h in run) / max(1, sum(hrs[h][0] for h in run)))
        pc = 100.0 * sum(hrs[h][idx] for h in best) / sum(hrs[h][0] for h in best)
        if lang == "en":
            out.append("More %s between %02d:00 and %02d:00 (%.0f%% of readings in that window)." % (label, best[0], (best[-1] + 1) % 24, pc))
        else:
            out.append("Mais %s entre as %02d:00 e as %02d:00 (%.0f%% das leituras nessa janela)." % (label, best[0], (best[-1] + 1) % 24, pc))
    return out or [T(lang, "Sem padrões claros por hora do dia neste período.", "No clear patterns by time of day in this period.")]


CSS = """<style>
.gr{max-width:640px}.gr .tabs{display:flex;gap:6px;margin:6px 0}.gr .tabs button{background:#2a2e36;border:0;color:#ccc;border-radius:16px;padding:6px 14px;cursor:pointer}.gr .tabs button.on{background:#4a7bd0;color:#fff}
.gr .tir{display:flex;height:26px;border-radius:13px;overflow:hidden;margin:8px 0}.gr .tir i{display:block;height:100%}
.gr .lg{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:12px;color:#aaa}.gr .lg b{color:#eee}.gr .lg span:before{content:"";display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:5px;background:var(--c);vertical-align:-1px}
.gr .kp{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:8px;margin:10px 0}.gr .kp div{background:#23272e;border-radius:10px;padding:8px 10px}.gr .kp small{display:block;color:#9aa;font-size:11px}.gr .kp b{font-size:20px}
.gr .gmut{color:#9aa;font-size:12px}.gr ul{margin:6px 0 6px 18px;padding:0}.gr .ok{color:#70d080}.gr .no{color:#e0b050}
@media print{body *{visibility:hidden}.gr,.gr *{visibility:visible}.gr{position:absolute;left:0;top:0;width:100%;color:#000}body{background:#fff!important}.gr .kp div{background:#f2f2f2;color:#000}.gr .tabs,.gr .noprint{display:none}}
</style>"""
COLS = (("vlow", "#a02030", "Muito baixo (&lt;54)"), ("low", "#e0674f", "Baixo (54-69)"), ("in", "#4aa86b", "No alvo (70-180)"), ("high", "#e0b050", "Alto (181-250)"), ("vhigh", "#d97a1f", "Muito alto (&gt;250)"))


def summary_text(m, lang="pt"):
    if lang == "en":
        return ("Glucose, last %d days (%d readings, %.0f%% sensor time): average %.0f mg/dL, GMI %.1f%%, variability (CV) %.0f%%. "
                "In range 70-180: %.0f%%; below 70: %.0f%% (below 54: %.0f%%); above 180: %.0f%% (above 250: %.0f%%). Low episodes: %d."
                % (m["days"], m["n"], m["coverage"], m["mean"], m["gmi"], m["cv"], m["in"], m["low"] + m["vlow"], m["vlow"], m["high"] + m["vhigh"], m["vhigh"], m["hypo_ep"]))
    return ("Glicose, últimos %d dias (%d leituras, %.0f%% do tempo com sensor): média %.0f mg/dL, GMI %.1f%%, variabilidade (CV) %.0f%%. "
            "No alvo 70-180: %.0f%%; abaixo de 70: %.0f%% (abaixo de 54: %.0f%%); acima de 180: %.0f%% (acima de 250: %.0f%%). Episódios abaixo de 70: %d."
            % (m["days"], m["n"], m["coverage"], m["mean"], m["gmi"], m["cv"], m["in"], m["low"] + m["vlow"], m["vlow"], m["high"] + m["vhigh"], m["vhigh"], m["hypo_ep"]))


def _panel(m, lang="pt"):
    t = lambda pt, en: T(lang, pt, en)
    cols = (("vlow", "#a02030", t("Muito baixo (&lt;54)", "Very low (&lt;54)")), ("low", "#e0674f", t("Baixo (54-69)", "Low (54-69)")),
            ("in", "#4aa86b", t("No alvo (70-180)", "In range (70-180)")), ("high", "#e0b050", t("Alto (181-250)", "High (181-250)")),
            ("vhigh", "#d97a1f", t("Muito alto (&gt;250)", "Very high (&gt;250)")))
    bar = "".join('<i style="width:%.2f%%;background:%s" title="%.0f%%"></i>' % (m[k], c, m[k]) for k, c, _ in cols if m[k] > 0)
    leg = "".join('<span style="--c:%s">%s <b>%.0f%%</b></span>' % (c, tx, m[k]) for k, c, tx in cols)
    cls = lambda ok: "ok" if ok else "no"
    goals = ('<ul class="gmut"><li class="%s">%s: %.0f%% (%s)</li><li class="%s">%s: %.0f%% (%s)</li>'
             '<li class="%s">%s: %.0f%% (%s)</li><li class="%s">%s: %.0f%% (%s)</li></ul>'
             % (cls(m["in"] > 70), t("No alvo", "In range"), m["in"], t("meta internacional: mais de 70%", "international target: above 70%"),
                cls(m["low"] + m["vlow"] < 4), t("Abaixo de 70", "Below 70"), m["low"] + m["vlow"], t("meta: menos de 4%", "target: under 4%"),
                cls(m["vlow"] < 1), t("Abaixo de 54", "Below 54"), m["vlow"], t("meta: menos de 1%", "target: under 1%"),
                cls(m["cv"] <= 36), t("Variabilidade CV", "Variability CV"), m["cv"], t("meta: até 36%", "target: up to 36%")))
    kp = ('<div class="kp"><div><small>%s</small><b>%.0f</b> <small style="display:inline">mg/dL</small></div><div><small>%s</small><b>%.1f%%</b></div>'
          '<div><small>%s</small><b>%.0f%%</b></div><div><small>%s</small><b>%.0f%%</b></div>'
          '<div><small>%s</small><b>%d</b></div></div>'
          % (t("Média", "Average"), m["mean"], t("GMI (estimativa da HbA1c)", "GMI (estimated HbA1c)"), m["gmi"],
             t("Variabilidade (CV)", "Variability (CV)"), m["cv"], t("Sensor ativo", "Sensor active"), m["coverage"],
             t("Episódios abaixo de 70", "Episodes below 70"), m["hypo_ep"]))
    pat = "".join("<li>%s</li>" % E(p) for p in patterns(m["r"], lang))
    return (kp + '<b>%s</b><div class="tir">%s</div><div class="lg">%s</div>%s<b>%s</b>%s'
            '<div class="gmut">%s</div><b>%s</b><ul>%s</ul>'
            % (t("Tempo no alvo", "Time in range"), bar, leg, goals, t("Perfil diário (mediana e variação)", "Daily profile (median and spread)"), agp_svg(agp(m["r"]), lang),
               t("Linha: mediana. Faixa escura: 25-75%. Faixa clara: 10-90%. Verde: alvo 70-180.", "Line: median. Dark band: 25-75%. Light band: 10-90%. Green: target 70-180."),
               t("Padrões", "Patterns"), pat))


def card(readings, now=None, lang="pt"):
    t = lambda pt, en: T(lang, pt, en)
    ms = [(d, metrics(readings, d, now)) for d in (7, 14, 30)]
    ms = [(d, m) for d, m in ms if m]
    if not ms:
        return '<div class="box gr"><h2>%s</h2><p class="gmut">%s</p></div>' % (t("Análise", "Analysis"), t("Ainda há poucas leituras para analisar.", "Not enough readings to analyse yet."))
    first = 1 if len(ms) > 1 else 0
    tabs = "".join('<button type="button" class="%s" onclick="grT(%d)">%s</button>' % ("on" if i == first else "", i, t("%d dias" % d, "%d days" % d)) for i, (d, _) in enumerate(ms))
    panels = "".join('<div class="grp" style="display:%s">%s<div class="noprint" style="margin-top:10px"><button type="button" onclick="window.print()">%s</button> '
                     '<button type="button" onclick="grC(%s,this)">%s</button></div></div>' % ("" if i == first else "none", _panel(m, lang), t("Imprimir / guardar PDF", "Print / save PDF"),
                     E(json.dumps(summary_text(m, lang), ensure_ascii=False), quote=True), t("Copiar resumo", "Copy summary"))
                     for i, (_, m) in enumerate(ms))
    js = ("<script>function grT(i){document.querySelectorAll('.gr .grp').forEach((e,k)=>e.style.display=k==i?'':'none');"
          "document.querySelectorAll('.gr .tabs button').forEach((e,k)=>e.className=k==i?'on':'')}"
          "function grC(t,b){navigator.clipboard.writeText(t).then(()=>{b.textContent=%s})}</script>" % json.dumps(t("Copiado", "Copied")))
    return CSS + '<div class="box gr"><h2>%s</h2><div class="tabs">%s</div>%s%s<p class="gmut">%s</p></div>' % (
        t("Análise da glicose", "Glucose analysis"), tabs, panels, js,
        t("Estimativas a partir do sensor; não substituem a consulta. O GMI não é igual à análise de laboratório.",
          "Estimates from the sensor; they do not replace your appointment. GMI is not the same as a laboratory analysis."))


def daily(readings, days=7, now=None):
    """Um dicionario por dia civil (hora local), dos ultimos `days` dias, do mais antigo para o mais recente."""
    now = now or time.time(); tz = _tz()
    today = datetime.datetime.fromtimestamp(now, tz).date()
    out = []
    for i in range(days - 1, -1, -1):
        day = today - datetime.timedelta(days=i)
        start = datetime.datetime(day.year, day.month, day.day, tzinfo=tz).timestamp()
        end = datetime.datetime.combine(day + datetime.timedelta(days=1), datetime.time(), tzinfo=tz).timestamp()
        vs = [x["v"] for x in readings if start <= x["t"] < end]
        row = {"day": day, "n": len(vs), "mean": None, "lo": None, "hi": None, "in": None, "low": None}
        if vs:
            n = len(vs)
            row.update(mean=sum(vs) / n, lo=min(vs), hi=max(vs),
                       **{"in": 100.0 * sum(1 for v in vs if LOW <= v <= HIGH) / n, "low": 100.0 * sum(1 for v in vs if v < LOW) / n})
        out.append(row)
    return out
