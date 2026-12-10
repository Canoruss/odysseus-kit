"""Organizar e-mail: sugere arquivar newsletters/promocoes/redes sociais. Nunca apaga; so arquiva o que o utilizador aprova."""
import sys as _s, os as _o
_s.path.insert(0, _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), ".."))
from kitconfig import *
from kitconfig import secret_file
import json, os, re, time, html, urllib.parse, urllib.request
import bills

HERE = HUB
E = html.escape
T = bills.T
MAXMAILS = 600
ARCH_CATS = {"newsletter", "promo", "social"}
HARD = re.compile(r"fatura|factura|invoice|vencimento|pagamento|payment|recibo|receipt|devolu|suspens|password|palavra-passe|c[oó]digo|verification|seguran[cç]a|security", re.I)


def _p(u): return os.path.join(HERE, "tidy-%s.json" % re.sub(r"[^a-z0-9_-]", "", str(u).lower()))


def load(u):
    try:
        with open(_p(u), encoding='utf-8') as f: d = json.load(f)
    except (OSError, ValueError): d = {}
    d.setdefault("keep", []); d.setdefault("groups", []); d.setdefault("msg", ""); d.setdefault("last", 0); d.setdefault("done", 0)
    return d


def save(u, d):
    p = _p(u); tmp = p + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f: json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def _classify(senders, cache):
    """Classifica por lotes de 40; repete com espera se o Groq limitar (429). Guarda em cache por remetente.
    Devolve {i: cat} e True se algum lote falhou (resultado parcial)."""
    out = {}; partial = False
    todo = []
    for s in senders:
        a = s["addr"]
        if a in cache: out[s["i"]] = cache[a]
        else: todo.append(s)
    for k in range(0, len(todo), 40):
        batch = todo[k:k + 40]; r = None
        for wait in (0, 4, 12, 25):
            time.sleep(wait)
            r = _classify1([{"i": s["i"], "from": s["from"], "subjects": s["subjects"]} for s in batch])
            if r is not None: break
        if r is None: partial = True; continue
        for s in batch:
            if s["i"] in r: out[s["i"]] = r[s["i"]]; cache[s["addr"]] = r[s["i"]]
    while len(cache) > 3000: cache.pop(next(iter(cache)))     # so guarda os 3000 remetentes mais recentes
    return out, partial


def _classify1(senders):
    """senders: lista de {i, from, subjects}. So remetente e assuntos vao ao Groq, nunca o corpo."""
    prompt = ("Classifica cada remetente de e-mail numa categoria: newsletter, promo (publicidade/ofertas), social (notificacoes de redes sociais), "
              "notification (avisos de servicos), receipt, bill, personal, other. Em duvida, usa other. "
              'Responde so JSON: {"r":[{"i":0,"cat":"..."}]}.\n' + json.dumps(senders, ensure_ascii=False))
    try: return {x["i"]: x["cat"] for x in bills._groq(prompt).get("r", [])}
    except Exception: return None


def scan(u, cookie):
    d = load(u); src = bills.Src(cookie=cookie)
    accs = src.accounts() or [{"id": ""}]
    by = {}; n = 0
    for a in accs:
        aid = a.get("id", "")
        since = time.strftime("%Y-%m-%d", time.localtime(time.time() - 60 * 86400))
        r = src.listing(aid, since, limit=MAXMAILS, inbox=True)
        for m in (r.get("emails") or [])[:MAXMAILS]:
            if m.get("folder") not in (None, "", "INBOX") and not str(m.get("folder", "")).upper().startswith("INBOX"): continue
            n += 1
            addr = bills._addr(m.get("from_address") or m.get("from") or "")
            if not addr or addr in d["keep"]: continue
            tags = m.get("tags")
            if isinstance(tags, str): tags = re.findall(r"[a-z_]+", tags)
            if m.get("is_flagged") or {"urgent", "bills", "receipt", "personal"} & set(tags or []): continue
            subj = m.get("subject") or ""
            if HARD.search(subj): continue
            g = by.setdefault((aid, addr), {"acc": aid, "addr": addr, "name": (m.get("from_name") or addr).strip(), "subjects": [], "mails": []})
            g["subjects"].append(subj[:80]); g["mails"].append({"uid": str(m.get("uid")), "folder": "INBOX", "subject": subj[:80]})
    items = list(by.values())
    if not items:
        d["groups"] = []; d["msg"] = "ok:%d:0" % n; d["last"] = time.time(); save(u, d); return
    cache = d.setdefault("cls", {})
    cat, partial = _classify([{"i": i, "addr": g["addr"], "from": g["name"] + " <" + g["addr"] + ">", "subjects": g["subjects"][:2]} for i, g in enumerate(items[:150])], cache)
    if not cat:
        d["msg"] = "err:groq"; save(u, d); return
    out = []
    for i, g in enumerate(items[:150]):
        c = cat.get(i, "other")
        if c in ARCH_CATS and len(g["mails"]) >= 1:
            out.append({"id": "%s|%s" % (g["acc"], g["addr"]), "acc": g["acc"], "addr": g["addr"], "name": g["name"], "cat": c,
                        "mails": g["mails"][:200], "total": len(g["mails"])})
    out.sort(key=lambda x: -x["total"])
    d["groups"] = out; d["msg"] = ("part:%d:%d" if partial else "ok:%d:%d") % (n, sum(x["total"] for x in out)); d["last"] = time.time(); save(u, d)


def _archive(cookie, acc, mail):
    q = {"folder": mail["folder"]}
    if acc: q["account_id"] = acc
    rq = urllib.request.Request(bills.ODY + "/api/email/archive/%s?%s" % (urllib.parse.quote(mail["uid"]), urllib.parse.urlencode(q)),
                                method="POST", headers={"Cookie": cookie})
    try:
        with urllib.request.urlopen(rq, timeout=60) as r: return bool(json.loads(r.read().decode() or "{}").get("success"))
    except Exception: return False


def post(u, path, f, cookie):
    d = load(u); one = lambda k: (f.get(k) or [""])[0] if isinstance(f.get(k), list) else (f.get(k) or "")
    if path == "/tidy/scan": scan(u, cookie); return
    if path == "/tidy/apply":
        ids = f.get("g") if isinstance(f.get("g"), list) else ([f.get("g")] if f.get("g") else [])
        ok = bad = 0; left = []
        for g in d["groups"]:
            if g["id"] not in ids: left.append(g); continue
            failed = []
            for m in g["mails"]:
                if _archive(cookie, g["acc"], m): ok += 1
                else: bad += 1; failed.append(m)
            if failed:   # o que falhou continua na lista para voltar a tentar
                g = dict(g, mails=failed, total=len(failed)); left.append(g)
        d["groups"] = left; d["done"] += ok; d["msg"] = "arch:%d:%d" % (ok, bad); save(u, d); return
    if path == "/tidy/keep":
        gid = one("id"); g = next((x for x in d["groups"] if x["id"] == gid), None)
        if g:
            if g["addr"] not in d["keep"]: d["keep"].append(g["addr"])
            d["groups"] = [x for x in d["groups"] if x["id"] != gid]
        save(u, d); return
    if path == "/tidy/dismiss":   # «Agora não»: tira da lista, mas volta a aparecer numa análise futura
        gid = one("id"); d["groups"] = [x for x in d["groups"] if x["id"] != gid]; save(u, d); return
    if path == "/tidy/unkeep":
        d["keep"] = [a for a in d["keep"] if a != one("addr")]; save(u, d); return


def render(u, lang, cookie):
    d = load(u); L = lambda pt, en: E(T(lang, pt, en)); m = d["msg"]
    if m.startswith("ok:"):
        _, n, c = m.split(":"); st = L("Última análise: %s e-mails vistos, %s a sugerir." % (n, c), "Last scan: %s emails seen, %s suggested." % (n, c))
    elif m.startswith("part:"):
        _, n, c = m.split(":"); st = L("Análise parcial: %s e-mails vistos, %s a sugerir. O Groq limitou os pedidos; carrega outra vez em «Analisar» daqui a 1-2 minutos para completar (o que já foi classificado fica guardado)." % (n, c), "Partial scan: %s emails seen, %s suggested. Groq rate-limited; press Analyse again in 1-2 minutes to finish (what was already classified is kept)." % (n, c))
    elif m.startswith("arch:"):
        _, ok, bad = m.split(":")
        st = (L("Arquivados: %s." % ok, "Archived: %s." % ok) + (" " + L("Falharam: %s (continuam na lista, podes tentar outra vez)." % bad, "Failed: %s (still in the list, you can try again)." % bad) if bad != "0" else ""))
    elif m == "err:groq": st = L("A análise falhou (Groq). Tenta outra vez.", "The scan failed (Groq). Try again.")
    else: st = L("Ainda não analisei a caixa.", "No scan yet.")
    when = (" · " + time.strftime("%d/%m %H:%M", time.localtime(d["last"]))) if d["last"] else ""
    cn = {"newsletter": L("newsletter", "newsletter"), "promo": L("publicidade", "promotions"), "social": L("redes sociais", "social")}
    n_mails = sum(g["total"] for g in d["groups"])
    cats = {}
    for g in d["groups"]: cats[g["cat"]] = cats.get(g["cat"], 0) + 1
    rows = ""
    for g in d["groups"]:
        subs = "".join("<li>%s</li>" % E(x["subject"]) for x in g["mails"][:3])
        gid = E(g["id"])
        rows += (f'<div class="tc" data-cat="{E(g["cat"])}" data-q="{E((g["name"] + " " + g["addr"]).lower())}"><label class="tc-h"><input type="checkbox" name="g" value="{gid}" form="ap" checked class="tc-chk">'
                 f'<span class="tc-n"><b>{E(g["name"])}</b><small>&lt;{E(g["addr"])}&gt;</small></span>'
                 f'<span class="tc-cnt">{g["total"]}</span></label>'
                 f'<div class="tc-m"><span class="tag">{cn.get(g["cat"], "")}</span></div>'
                 f'<ul class="mut">{subs}</ul>'
                 f'<div class="tc-a"><form method="post" action="/finance/tidy/dismiss"><input type="hidden" name="id" value="{gid}"><button class="g">{L("Agora não", "Not now")}</button></form>'
                 f'<form method="post" action="/finance/tidy/keep"><input type="hidden" name="id" value="{gid}"><button class="g">{L("Manter sempre", "Always keep")}</button></form></div></div>')
    keep = "".join(f'<form method="post" action="/finance/tidy/unkeep" class="t"><input type="hidden" name="addr" value="{E(a)}"><span>{E(a)}</span><button class="g">{L("Remover", "Remove")}</button></form>' for a in d["keep"])
    css = ("<style>.tidy{font-family:system-ui,sans-serif}.tidy .mut{color:#9aa;font-size:13px}"
           ".tk{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:10px 0}"
           ".tk div{background:#262a31;border-radius:10px;padding:10px;text-align:center}.tk b{display:block;font-size:20px}.tk span{color:#9aa;font-size:12px}"
           ".tc{background:#262a31;border-radius:10px;padding:10px 12px;margin:8px 0}"
           ".tc-h{display:flex;gap:10px;align-items:center;cursor:pointer;min-height:44px}.tc-chk{width:22px;height:22px;accent-color:#4a7bd0;flex:none}"
           ".tc-n{flex:1;min-width:0;display:flex;flex-direction:column;word-break:break-all}.tc-n small{color:#9aa}"
           ".tc-cnt{background:#1d2026;border-radius:20px;padding:2px 10px;font-size:13px}"
           ".tc-m{margin:4px 0}.tag{display:inline-block;font-size:11px;padding:2px 8px;border-radius:20px;background:#1d2026;color:#9aa;margin-right:4px}"
           ".tc ul{margin:4px 0 6px 18px;padding:0;font-size:13px}.tc-a{display:flex;gap:6px;flex-wrap:wrap}.tc-a form{margin:0}"
           ".tidy button{padding:10px 14px;border-radius:8px;border:0;background:#4a7bd0;color:#eee;cursor:pointer;margin:3px 0;min-height:40px}"
           ".tidy button.g{background:#444}.tidy button.big{width:100%;font-size:16px;padding:14px}"
           ".tidy .sel{display:flex;gap:8px;margin:8px 0}.tidy .t{display:flex;justify-content:space-between;align-items:center;gap:8px;background:#262a31;border-radius:8px;padding:6px 10px;margin:4px 0}"
           ".tidy .t span{overflow-wrap:anywhere}.tchips{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0}"
           ".tidy .tchip{background:#0c0e12;color:#9aa;border:1px solid #444;border-radius:20px;padding:6px 12px;font-size:13px;min-height:36px;cursor:pointer;margin:0}"
           ".tidy .tchip.on{background:#4a7bd0;color:#eee;border-color:#4a7bd0}.tq{width:100%;box-sizing:border-box;padding:10px;border-radius:8px;border:1px solid #444;background:#2a2e36;color:#eee;font-size:15px;margin:4px 0}"
           ".tidy button:disabled{opacity:.45;cursor:default}"
           "@media(max-width:420px){.tk{grid-template-columns:1fr 1fr}}</style>")
    js = ("<script>var TC='all';"
          "function tidyCount(){var n=0;document.querySelectorAll('.tc').forEach(function(x){if(x.style.display!=='none'&&x.querySelector('input.tc-chk').checked)n++});"
          "var a=document.getElementById('apn');if(a)a.textContent=n;var b=document.getElementById('ab');if(b)b.disabled=(n===0)}"
          "function tidyFilt(){var q=((document.getElementById('tq')||{}).value||'').toLowerCase();document.querySelectorAll('.tc').forEach(function(x){"
          "var ok=(TC==='all'||x.dataset.cat===TC)&&(!q||x.dataset.q.indexOf(q)>-1);x.style.display=ok?'':'none';if(!ok)x.querySelector('input.tc-chk').checked=false});tidyCount()}"
          "function tidyCat(c){TC=c;document.querySelectorAll('.tchip').forEach(function(x){x.classList.toggle('on',x.dataset.c===c)});tidyFilt()}"
          "function tidySel(v){document.querySelectorAll('.tc').forEach(function(x){if(x.style.display!=='none')x.querySelector('input.tc-chk').checked=v});tidyCount()}"
          "document.addEventListener('change',function(e){if(e.target.classList&&e.target.classList.contains('tc-chk'))tidyCount()});tidyCount();</script>")
    sel_bar = (f'<div class="sel"><button type="button" class="g" onclick="tidySel(true)">{L("Selecionar tudo", "Select all")}</button>'
               f'<button type="button" class="g" onclick="tidySel(false)">{L("Limpar", "Clear")}</button></div>') if d["groups"] else ""
    apply_ = (f'<form id="ap" method="post" action="/finance/tidy/apply"><button id="ab" class="big">📥 {L("Arquivar", "Archive")} (<span id="apn">{len(d["groups"])}</span> {L("remetentes", "senders")})</button></form>' if d["groups"] else "")
    chips_t = ""
    if len(cats) > 1:
        chips_t = ('<div class="tchips"><button type="button" class="tchip on" data-c="all" onclick="tidyCat(\'all\')">' + L("Todas", "All") + '</button>' +
                   "".join('<button type="button" class="tchip" data-c="%s" onclick="tidyCat(\'%s\')">%s (%d)</button>' % (E(c), E(c), cn.get(c, E(c)), n) for c, n in cats.items()) + '</div>')
    search_t = (f'<input id="tq" type="search" placeholder="{L("Pesquisar remetente…", "Search sender…")}" oninput="tidyFilt()" class="tq">') if d["groups"] else ""
    kpis = (f'<div class="tk"><div><b>{len(d["groups"])}</b><span>{L("remetentes", "senders")}</span></div>'
            f'<div><b>{n_mails}</b><span>{L("e-mails a arquivar", "emails to archive")}</span></div>'
            f'<div><b>{len(d["keep"])}</b><span>{L("sempre mantidos", "always kept")}</span></div>'
            f'<div><b>{d["done"]}</b><span>{L("já arquivados", "archived so far")}</span></div></div>')
    return (css + f'<div class="tidy"><h1>{L("Organizar e-mail", "Tidy up email")}</h1>'
            f'<p class="mut">{L("Analiso só o remetente e o assunto dos últimos 60 dias da Caixa de entrada (não o corpo) e sugiro arquivar newsletters, publicidade e redes sociais. Nunca apago nada: os e-mails arquivados ficam na pasta Arquivo. Faturas, recibos e e-mails marcados como urgentes ficam sempre de fora.", "I only look at the sender and subject of the last 60 days in the Inbox (not the body) and suggest archiving newsletters, promotions and social notifications. I never delete anything: archived emails stay in the Archive folder. Invoices, receipts and urgent emails are always left out.")}</p>'
            f'<form method="post" action="/finance/tidy/scan"><button class="big">🔎 {L("Analisar a caixa agora", "Scan inbox now")}</button></form>'
            f'<p class="mut">{st}{when}</p>{kpis}'
            f'<h2>{L("Sugestões", "Suggestions")} ({len(d["groups"])})</h2>{chips_t}{search_t}{sel_bar}{rows or "<p class=mut>" + L("Sem sugestões. Analisa a caixa para ver o que podes arquivar.", "No suggestions. Scan the inbox to see what you can archive.") + "</p>"}{apply_}'
            f'<h2>{L("Remetentes a manter sempre", "Senders to always keep")}</h2>{keep or "<p class=mut>" + L("Nenhum. Usa «Manter sempre» numa sugestão para nunca mais a veres.", "None. Use “Always keep” on a suggestion to never see it again.") + "</p>"}'
            f'<p><a href="/finance/emails" style="color:#8ab4f8">← Emails</a></p></div>{js}')
