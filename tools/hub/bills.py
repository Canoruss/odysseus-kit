"""Faturas detetadas no e-mail (Fase 1): procura nas contas ligadas ao Odysseus, extrai com Groq e deixa confirmar/ignorar.
Dados por conta (bills-<user>.json). Nao guarda o corpo dos e-mails: so o ID da mensagem e os campos extraidos."""
import sys as _s, os as _o
_s.path.insert(0, _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), ".."))
from kitconfig import *
from kitconfig import secret_file
import os, re, json, time, uuid, html, datetime, urllib.request, urllib.parse
import subprocess, sys, calendar
try: from kitconfig import HUB as HERE   # pasta de dados (config hub_dir)
except ImportError: HERE = os.path.dirname(os.path.abspath(__file__))
E = html.escape
ODY = "http://127.0.0.1:7860"
KW = re.compile(r"devolu[cç][aã]o|suspens[aã]o|falha no pagamento|pagamento (?:recusado|falhad)|payment (?:failed|declined)|fatura|factura|invoice|vencimento|pagamento|payment|refer[eê]ncia multibanco|d[eé]bito direto|d[eé]bito direct|a pagar|amount due|due date|recibo|bill\b|renda|condom[ií]nio|prestação|prestacao", re.I)
SENDERS = re.compile(r"edp|epal|[aá]guas|vodafone|meo|nos\.pt|nowo|galp|endesa|iberdrola|goldenergy|seguros?|condom|santander|openbank|revolut|klarna|oney|sequra|finan[cç]as|portaldasfinancas|at\.gov", re.I)
MAXREAD, MAXLIST, DAYS = 8, 60, 21


def T(lang, pt, en): return en if lang == "en" else pt


def debt_note(name, due, ref=""):
    """Nome da dívida nas Finanças: acompanha o vencimento e a referência. Igual ao que o server.py grava."""
    return (name + (" (" + due + ")" if due else "") + (" ref. " + ref if ref else ""))[:80]


def _money(lang, v):
    s = f"{float(v):,.2f}"
    return ("€" + s) if lang == "en" else s.replace(",", "X").replace(".", ",").replace("X", ".") + " €"


def _find(d, i):
    """Procura a fatura pelo id nas duas listas: com data (tracked) e sem data (nodate). Devolve (lista, item)."""
    for k in ("tracked", "nodate"):
        t = next((t for t in d.get(k, []) if t["id"] == i), None)
        if t: return k, t
    return None, None


def _add_tracked(d, t):
    """Com data vai para tracked (lembretes do cron); sem data fica em nodate, que o cron ignora."""
    (d["tracked"] if t["due"] else d["nodate"]).append(t)


def _next_day(day, today):
    for add in (0, 1):
        y, m = today.year + (today.month - 1 + add) // 12, (today.month - 1 + add) % 12 + 1
        dd = datetime.date(y, m, min(int(day), calendar.monthrange(y, m)[1]))
        if dd >= today: return dd


def ics(u, lang="pt"):
    """Calendário (.ics) com os vencimentos com data; um alarme no dia anterior."""
    d = load(u); stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    esc = lambda s: str(s).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", " ")
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//finance-tool//faturas//PT", "CALSCALE:GREGORIAN"]
    for t in sorted(d["tracked"], key=lambda t: t["due"]):
        try: day = datetime.date.fromisoformat(t["due"])
        except ValueError: continue
        summ = (("Pay " if lang == "en" else "Pagar ") + t["issuer"] + " · " + _money(lang, t["amount"]))
        out += ["BEGIN:VEVENT", "UID:bill-%s@finance-tool" % re.sub(r"[^a-z0-9]", "", t["id"]), "DTSTAMP:" + stamp,
                "DTSTART;VALUE=DATE:" + day.strftime("%Y%m%d"), "DTEND;VALUE=DATE:" + (day + datetime.timedelta(days=1)).strftime("%Y%m%d"),
                "SUMMARY:" + esc(summ)]
        if t.get("ref"): out.append("DESCRIPTION:" + esc("Ref. " + t["ref"]))
        out += ["BEGIN:VALARM", "TRIGGER:-P1D", "ACTION:DISPLAY", "DESCRIPTION:" + esc(summ), "END:VALARM", "END:VEVENT"]
    out.append("END:VCALENDAR")
    return "\r\n".join(out) + "\r\n"




def _p(u): return os.path.join(HERE, "bills-%s.json" % re.sub(r"[^a-z0-9_-]", "", str(u).lower()))


def load(u):
    try:
        with open(_p(u), encoding='utf-8') as f: d = json.load(f)
    except (OSError, ValueError): d = {}
    d.setdefault("seen", []); d.setdefault("pending", []); d.setdefault("off", []); d.setdefault("last", 0); d.setdefault("msg", ""); d.setdefault("tracked", []); d.setdefault("rules", {}); d.setdefault("learned", []); d.setdefault("muted", []); d.setdefault("ign", {}); d.setdefault("auto", False); d.setdefault("paid", []); d.setdefault("nodate", [])
    return d


def save(u, d):
    p = _p(u); tmp = p + ".tmp"
    d["seen"] = d["seen"][-1500:]
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f: json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def _ody(cookie, path):
    rq = urllib.request.Request(ODY + path, headers={"Cookie": cookie})
    try:
        with urllib.request.urlopen(rq, timeout=60) as r: return json.loads(r.read().decode() or "{}")
    except Exception as e: return {"error": str(e)[:100]}


class Src:
    """Acesso ao e-mail do utilizador: cookie (pagina), sessao (cron, outros utilizadores) ou API do agente (cron, administrador; sem anexos)."""
    def __init__(self, cookie=None, user=None):
        self.cookie, self.user = cookie, user
        self.codex = bool(user) and user == OWNER

    def raw(self, path):
        if self.cookie is not None:
            rq = urllib.request.Request(ODY + path, headers={"Cookie": self.cookie})
            with urllib.request.urlopen(rq, timeout=60) as r: return r.read()
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "jobs")); import users
        with users._session(self.user).open(users.B + path, timeout=90) as r: return r.read()

    def js(self, path):
        if self.codex:
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "jobs")); import lib, subprocess
            r = subprocess.run(["python3", "-I", lib.ODY, "GET", path], capture_output=True, text=True, timeout=120, env=lib.ENV)
            try: return json.loads(r.stdout)
            except ValueError: return {"error": (r.stdout or r.stderr)[:100]}
        try: return json.loads(self.raw(path).decode() or "{}")
        except Exception as e: return {"error": str(e)[:100]}

    def accounts(self):
        if self.codex: return [{"id": "", "name": OWNER}]
        return self.js("/api/email/accounts").get("accounts") or []

    def listing(self, aid, since, limit=None, inbox=False):
        lim = limit or MAXLIST
        cut = time.mktime(datetime.date.fromisoformat(since).timetuple())
        PG = 50
        if self.codex:
            fo = "INBOX" if inbox else "[Gmail]/Todo o correio"
            out = []; r = {}
            for off in range(0, max(lim, PG), PG):
                r = self.js("/api/codex/emails?folder=%s&limit=%d&offset=%d" % (urllib.parse.quote(fo), PG, off))
                if (r.get("error") or not r.get("emails")) and off == 0 and fo != "INBOX":
                    fo = "INBOX"; r = self.js("/api/codex/emails?folder=INBOX&limit=%d&offset=0" % PG)
                es = r.get("emails") or []
                out += es
                if len(es) < PG or min(m.get("date_epoch", 0) for m in es) < cut: break
            r["emails"] = [dict(m, folder=fo) for m in out if m.get("date_epoch", 0) >= cut][:lim]; return r
        out = []; r = {}
        for off in range(0, max(lim, PG), PG):
            r = self.js("/api/email/list?" + urllib.parse.urlencode({"account_id": aid, "limit": PG, "offset": off, "date_from": since, "refresh": 1 if off == 0 else 0}))
            es = r.get("emails") or []
            out += es
            if len(es) < PG: break
        r["emails"] = out[:lim]; return r

    def read(self, m, aid):
        q = {"folder": m.get("folder") or "INBOX", "mark_seen": "false"}
        if aid: q["account_id"] = aid
        base = "/api/codex/emails/%s?" if self.codex else "/api/email/read/%s?"
        return self.js(base % urllib.parse.quote(str(m.get("uid"))) + urllib.parse.urlencode(q))

    def pdf(self, m, aid):
        """Texto dos primeiros PDFs em anexo (so com cookie/sessao; a API do agente nao tem anexos)."""
        if self.codex or not m.get("has_attachments"): return ""
        uid = urllib.parse.quote(str(m.get("uid"))); q = {"folder": m.get("folder") or "INBOX"}
        if aid: q["account_id"] = aid
        qs = urllib.parse.urlencode(q); out = ""
        try:
            for at in (self.js("/api/email/attachments/%s?%s" % (uid, qs)).get("attachments") or [])[:6]:
                if not str(at.get("filename", "")).lower().endswith(".pdf") or (at.get("size") or 0) > 6_000_000: continue
                data = self.raw("/api/email/attachment/%s/%s?%s" % (uid, at.get("index"), qs))
                if data[:4] != b"%PDF": continue
                r = subprocess.run(["pdftotext", "-l", "3", "-layout", "-", "-"], input=data, capture_output=True, timeout=30)
                out += " " + re.sub(r"\s+", " ", r.stdout.decode("utf-8", "ignore"))
                if len(out) > 1500: break
        except Exception: pass
        return out.strip()[:2500]


def _groq(prompt):
    import groqv
    body = {"model": "qwen/qwen3.8-27b", "temperature": 0, "response_format": {"type": "json_object"}, "messages": [{"role": "user", "content": prompt}]}
    rq = urllib.request.Request("https://api.groq.com/openai/v1/chat/completions", json.dumps(body).encode(),
                                {"Content-Type": "application/json", "Authorization": "Bearer " + groqv._key(), "User-Agent": "finance-tool/1.0"})
    return json.loads(json.load(urllib.request.urlopen(rq, timeout=40))["choices"][0]["message"]["content"])


def _text(body):
    t = re.sub(r"(?is)<(style|script).*?</\1>", " ", body or "")
    t = re.sub(r"<[^>]+>", " ", t); t = html.unescape(t)
    return re.sub(r"\s+", " ", t).strip()[:3500]


def extract(frm, subj, body, pdf=""):
    p = ("Analisa este e-mail e diz se é uma FATURA/COBRANÇA a pagar (não conta publicidade, newsletters, avisos de segurança, recibos já pagos ou encomendas).\n"
         'Responde só com JSON: {"fatura": true|false, "emissor": "nome curto", "valor": número em euros ou null, "vencimento": "AAAA-MM-DD" ou null, '
         '"referencia": "referência de pagamento ou null", "recorrente": true|false, "descricao": "máx 60 caracteres", "aviso_falha": true|false}\n'
         "aviso_falha=true se for aviso de pagamento falhado/devolvido/recusado, cobrança em atraso ou ameaça de suspensão do serviço.\n"
         "Hoje é %s.\nDe: %s\nAssunto: %s\nTexto: %s%s" % (datetime.date.today().isoformat(), frm[:120], subj[:200], _text(body)[:1800 if pdf else 3500], ("\nPDF em anexo: " + pdf) if pdf else ""))
    return _groq(p)


def _num(v):
    if v is None: return None
    s = str(v).replace("€", "").replace(" ", "").strip()
    if "," in s and "." in s: s = s.replace(".", "").replace(",", ".")
    else: s = s.replace(",", ".")
    try:
        x = round(float(s), 2)
        return x if 0 < x < 1e6 else None
    except (TypeError, ValueError): return None


def _date(v):
    try: return datetime.date.fromisoformat(str(v)[:10]).isoformat()
    except ValueError: return ""


def _addr(frm):
    m = re.search(r"<([^>]+)>", frm or ""); return (m.group(1) if m else frm or "").strip().lower()[:80]


def scan(u, cookie=None, auto=False):
    """Procura e-mails recentes e acrescenta candidatos a 'pending'. Devolve o numero de faturas novas."""
    d = load(u); src = Src(cookie=cookie, user=u if auto else None)
    acc = src.accounts()
    if not acc:
        d["msg"] = "no-acc"; d["last"] = int(time.time()); save(u, d); return 0
    since = (datetime.date.today() - datetime.timedelta(days=DAYS)).isoformat()
    seen = set(d["seen"]); read = found = 0; err = ""; learned = set(d["learned"]); muted = set(d["muted"])
    for a in acc:
        aid = a.get("id")
        if (aid is None) or aid in d["off"]: continue
        r = src.listing(aid, since)
        if r.get("error") and not r.get("emails"): err = r["error"]; continue
        for m in r.get("emails") or []:
            mid = m.get("message_id") or "%s:%s" % (aid, m.get("uid"))
            if mid in seen: continue
            frm = "%s <%s>" % (m.get("from_name", ""), m.get("from_address", "")); subj = m.get("subject", ""); ad = _addr(frm)
            if ad in muted or not (KW.search(subj) or SENDERS.search(frm) or ad in learned):
                seen.add(mid); d["seen"].append(mid); continue
            if read >= MAXREAD: continue          # fica para a proxima procura
            read += 1; seen.add(mid); d["seen"].append(mid)
            b = src.read(m, aid)
            try: x = extract(frm, subj, b.get("body") or b.get("body_html") or "", src.pdf(m, aid))
            except Exception as e: err = "IA: " + str(e)[:80]; seen.discard(mid); d["seen"].remove(mid); continue
            v = _num(x.get("valor"))
            if x.get("aviso_falha") is True:
                d.setdefault("alerts", []).append({"id": uuid.uuid4().hex[:10], "mid": mid, "from": (m.get("from_name") or m.get("from_address") or "")[:60], "issuer": str(x.get("emissor") or "")[:50], "amount": v, "desc": str(x.get("descricao") or subj)[:80], "date": (m.get("date") or "")[:10]})
                d["alerts"] = d["alerts"][-30:]; found += 1; continue
            if x.get("fatura") is not True or v is None: continue
            d["pending"].append({"id": uuid.uuid4().hex[:10], "mid": mid, "acc": a.get("name") or a.get("imap_user") or "", "from": (m.get("from_name") or m.get("from_address") or "")[:60], "addr": ad,
                                 "issuer": str(x.get("emissor") or m.get("from_name") or "")[:50], "amount": v, "due": _date(x.get("vencimento")),
                                 "ref": str(x.get("referencia") or "")[:40] if x.get("referencia") else "", "rec": bool(x.get("recorrente")),
                                 "desc": str(x.get("descricao") or subj)[:80], "date": (m.get("date") or "")[:10]})
            found += 1
    d["pending"] = d["pending"][-100:]
    d["last"] = int(time.time()); d["msg"] = ("err:" + err) if err and not found else "ok:%d:%d" % (found, read)
    save(u, d); return found


def post(u, path, f, cookie, add_debt, del_debt=None, ren_debt=None):
    """add_debt(name, amount, due, ref) grava a divida nas Financas e devolve o nome gravado;
    del_debt(nome) remove-a ao marcar como paga; ren_debt(nome_antigo, nome_novo) renomeia-a quando muda a data (devolve o nome novo ou "")."""
    a = path.rstrip("/").split("/")[-1]; i = (f.get("id") or "")[:12]; d = load(u)
    if a == "scan": scan(u, cookie); return ""
    if a == "alertok":
        d["alerts"] = [x for x in d.get("alerts", []) if x["id"] != i]; save(u, d); return ""
    if a == "auto":
        d["auto"] = not d["auto"]; save(u, d); return ""
    if a == "unlearn":
        ad = (f.get("addr") or "")[:80]
        for k in ("learned", "muted"):
            if ad in d[k]: d[k].remove(ad)
        save(u, d); return ""
    if a == "toggle":
        aid = (f.get("acc") or "")[:80]
        if aid in d["off"]: d["off"].remove(aid)
        elif aid: d["off"].append(aid)
        save(u, d); return ""
    if a == "add":   # fatura introduzida à mão (sem e-mail); sem data fica em «Sem data»
        name = (f.get("issuer") or "").strip()[:50]; amt = _num(f.get("amount")); due = _date(f.get("due"))
        if not name or amt is None:
            d["flash"] = "bad_add"; save(u, d); return ""
        note = add_debt(name, amt, due, "")
        _add_tracked(d, {"id": uuid.uuid4().hex[:10], "issuer": name, "amount": amt, "due": due, "ref": "", "debt": note or "", "sent": [], "rec": bool(f.get("rec"))})
        if f.get("rec") and due: d["rules"][name.lower()[:60]] = {"issuer": name, "day": int(due[8:10]), "amount": amt, "warned": "", "last_due": due}
        d["flash"] = "saved"; save(u, d); return ""
    if a == "due":   # alterar vencimento (repõe os lembretes) e acompanha a dívida nas Finanças
        due = _date(f.get("due")); k, t = _find(d, i)
        if not t: d["flash"] = "gone"; save(u, d); return ""
        if not due: d["flash"] = "bad_date"; save(u, d); return ""
        t["due"] = due; t["sent"] = []; synced = False
        if ren_debt and t.get("debt"):
            t["debt"] = ren_debt(t["debt"], debt_note(t["issuer"], due, t.get("ref", ""))) or ""; synced = bool(t["debt"])
        if k == "nodate":
            d["nodate"].remove(t); d["tracked"].append(t)
        if t.get("rec"): d["rules"][t["issuer"].lower()[:60]] = {"issuer": t["issuer"], "day": int(due[8:10]), "amount": t["amount"], "warned": "", "last_due": due}
        d["flash"] = "due_synced" if synced else "saved"; save(u, d); return ""
    if a in ("paid", "drop", "forget"):
        if a == "forget":
            d["rules"].pop((f.get("rule") or "")[:60], None); save(u, d); return ""
        k, t = _find(d, i)
        if not t: d["flash"] = "gone"; save(u, d); return ""
        if del_debt and t.get("debt"): del_debt(t["debt"])   # pagar ou remover: a dívida nas Finanças sai também
        if a == "paid":
            d["paid"].append({"issuer": t["issuer"], "amount": t["amount"], "due": t["due"], "paid_on": datetime.date.today().isoformat()})
            d["paid"] = d["paid"][-500:]
        d[k].remove(t); d["flash"] = "saved"; save(u, d); return ""
    x = next((x for x in d["pending"] if x["id"] == i), None)
    if not x: d["flash"] = "gone"; save(u, d); return ""
    ad = x.get("addr") or ""
    if a == "ok":
        if (f.get("amount") or "").strip() and _num(f.get("amount")) is None:   # valor inválido: fica por confirmar
            d["flash"] = "bad_amount"; save(u, d); return ""
        if ad and ad not in d["learned"]: d["learned"].append(ad)
        d["ign"].pop(ad, None)
        if ad in d["muted"]: d["muted"].remove(ad)
        amt = _num(f.get("amount")) or x["amount"]; name = (f.get("issuer") or x["issuer"]).strip()[:50] or "Fatura"
        due = _date(f.get("due")) or x["due"]; rec = bool(f.get("rec"))
        note = add_debt(name, amt, due, x["ref"])
        _add_tracked(d, {"id": x["id"], "issuer": name, "amount": amt, "due": due, "ref": x["ref"], "debt": note or "", "sent": [], "rec": rec})
        if rec and due:
            d["rules"][name.lower()[:60]] = {"issuer": name, "day": int(due[8:10]), "amount": amt, "warned": "", "last_due": due}
    elif a != "ignore": return ""
    else:
        if ad and ad not in d["learned"]:
            d["ign"][ad] = d["ign"].get(ad, 0) + 1
            if d["ign"][ad] >= 2 and ad not in d["muted"]: d["muted"].append(ad)
    d["pending"].remove(x); save(u, d); return ""


def render(u, lang, cookie):
    d = load(u); L = lambda pt, en: E(T(lang, pt, en)); today = datetime.date.today(); iso = today.isoformat(); ym = today.strftime("%Y-%m")
    acc = _ody(cookie, "/api/email/accounts").get("accounts") or []
    fl = d.pop("flash", "")
    if fl: save(u, d)
    m = d["msg"]
    if m.startswith("ok:"):
        _, fo, rd = m.split(":"); st = L("Última procura: %s e-mails analisados, %s faturas novas." % (rd, fo), "Last scan: %s emails analysed, %s new invoices." % (rd, fo))
    elif m == "no-acc": st = L("Não há contas de e-mail ligadas. Liga uma no separador Emails.", "No email accounts linked. Add one in the Emails tab.")
    elif m.startswith("err:"): st = L("A procura falhou: ", "Scan failed: ") + E(m[4:])
    else: st = L("Ainda não procurei faturas.", "No scan yet.")
    when = (" · " + time.strftime("%d/%m %H:%M" if lang != "en" else "%b %d, %H:%M", time.localtime(d["last"]))) if d["last"] else ""
    flash_txt = {"saved": L("Guardado.", "Saved."), "due_synced": L("Data guardada. A dívida nas Finanças também ficou com a data nova.", "Date saved. The debt in Finance now has the new date too."),
                 "bad_amount": L("Valor inválido: a fatura continua por confirmar.", "Invalid amount: the invoice still needs confirming."),
                 "bad_date": L("Data inválida.", "Invalid date."), "bad_add": L("Preenche o emissor e um valor válido.", "Fill in the issuer and a valid amount."),
                 "gone": L("Essa fatura já não está na lista.", "That invoice is no longer in the list.")}.get(fl, "")
    flash_html = f'<p class="bl-flash">{flash_txt}</p>' if flash_txt else ""

    def money_(v): return _money(lang, v)
    def dec_(v): return ("%.2f" % v) if lang == "en" else ("%.2f" % v).replace(".", ",")

    def days_tag(due):
        try: n = (datetime.date.fromisoformat(due) - today).days
        except ValueError: return "", ""
        if n < 0: return "bl-late", L("vencida há %s dias" % -n, "overdue by %s days" % -n) if -n != 1 else L("vencida ontem", "overdue since yesterday")
        if n == 0: return "bl-soon", L("vence hoje", "due today")
        if n <= 3: return "bl-soon", L("em %s dias" % n, "in %s days" % n) if n != 1 else L("amanhã", "tomorrow")
        return "", L("em %s dias" % n, "in %s days" % n)

    rows = ""
    for x in d["pending"]:
        due = x["due"] or ""
        rows += (f'<form method="post" action="/finance/bills/ok" class="bl-card"><input type="hidden" name="id" value="{E(x["id"])}">'
                 f'<div class="bl-top"><b>{E(x["issuer"])}</b><span class="bl-amt">{money_(x["amount"])}</span></div>'
                 f'<div class="mut">{E(x["desc"])}</div>'
                 f'<div class="mut bl-meta">{L("Conta", "Account")}: {E(x["acc"])} · {L("De", "From")}: {E(x["from"])} · {E(x["date"])}'
                 f'{" · " + L("recorrente", "recurring") if x["rec"] else ""}{" · " + L("ref.", "ref.") + " " + E(x["ref"]) if x["ref"] else ""}</div>'
                 f'<div class="bl-grid"><label>{L("Emissor", "Issuer")}<input name="issuer" value="{E(x["issuer"])}" maxlength="50"></label>'
                 f'<label>{L("Valor (€)", "Amount (€)")}<input name="amount" value="{dec_(x["amount"])}" inputmode="decimal"></label>'
                 f'<label>{L("Vencimento", "Due date")}<input type="date" name="due" value="{E(due)}"></label></div>'
                 f'<label class="bl-chk"><input type="checkbox" name="rec" value="1"{" checked" if x["rec"] else ""}> {L("recorrente", "recurring")}</label>'
                 f'<div class="bl-btns"><button>✔ {L("Confirmar", "Confirm")}</button>'
                 f'<button class="g" formaction="/finance/bills/ignore">✕ {L("Ignorar", "Ignore")}</button></div></form>')

    def card(t, undated=False):
        cls, when_txt = days_tag(t["due"]) if not undated else ("bl-soon", L("sem data", "no date"))
        ref = (" · " + L("ref.", "ref.") + " " + E(t["ref"])) if t["ref"] else ""
        due_line = (f'{L("Vencimento", "Due")}: {E(t["due"])} · <span class="bl-when">{when_txt}</span>' if not undated
                    else f'<span class="bl-when">{L("Sem data de vencimento: define-a para entrar nos lembretes.", "No due date: set one so it gets reminders.")}</span>')
        return (f'<div class="bl-card {cls}{" bl-nd" if undated else ""}"><div class="bl-top"><span><b>{E(t["issuer"])}</b>{ref}</span><span class="bl-amt">{money_(t["amount"])}</span></div>'
                f'<div class="mut">{due_line}</div>'
                f'<div class="bl-btns"><form method="post" action="/finance/bills/paid"><input type="hidden" name="id" value="{E(t["id"])}"><button>✔ {L("Já paguei", "Paid")}</button></form>'
                f'<form method="post" action="/finance/bills/due" class="bl-inl"><input type="hidden" name="id" value="{E(t["id"])}"><input type="date" name="due" required value="{E(t["due"])}" aria-label="{L("Vencimento", "Due date")}"><button class="g">{L("Definir data", "Set date") if undated else L("Mudar data", "Change date")}</button></form>'
                f'<form method="post" action="/finance/bills/drop" onsubmit="return confirm(\'{L("Tirar da lista? A dívida nas Finanças também é apagada.", "Remove from the list? The debt in Finance is deleted too.")}\')"><input type="hidden" name="id" value="{E(t["id"])}"><button class="g">{L("Remover", "Remove")}</button></form></div></div>')

    trk = "".join(card(t) for t in sorted(d["tracked"], key=lambda t: t["due"]))
    nd = "".join(card(t, True) for t in d["nodate"])
    rls = "".join(f'<form method="post" action="/finance/bills/forget" class="bl-row"><input type="hidden" name="rule" value="{E(k)}"><span>{E(r["issuer"])} · {L("todos os meses, dia", "monthly, day")} {r["day"]} · ~{money_(r["amount"])}'
                  f' · {L("próxima", "next")} {_next_day(r["day"], today).isoformat()}</span>'
                  f'<button class="g">{L("Parar", "Stop")}</button></form>' for k, r in d["rules"].items())
    accs = "".join(f'<form method="post" action="/finance/bills/toggle" class="bl-row"><input type="hidden" name="acc" value="{E(a.get("id", ""))}">'
                   f'<span>{E(a.get("name") or a.get("imap_user") or "")}</span><button class="g">{L("ligado", "on") if a.get("id") not in d["off"] else L("desligado", "off")}</button></form>' for a in acc)
    auto = (f'<form method="post" action="/finance/bills/auto" class="bl-row"><span>{L("Procura automática diária (08:17) (avisa-me quando houver faturas novas)", "Automatic daily scan (08:17) (notify me about new invoices)")}</span>'
            f'<button class="g">{L("ligada", "on") if d["auto"] else L("desligada", "off")}</button></form>')
    lrn = "".join(f'<form method="post" action="/finance/bills/unlearn" class="bl-row"><input type="hidden" name="addr" value="{E(a)}"><span>{E(a)} · {L("sempre analisado", "always scanned")}</span><button class="g">✕</button></form>' for a in d["learned"]) + \
          "".join(f'<form method="post" action="/finance/bills/unlearn" class="bl-row"><input type="hidden" name="addr" value="{E(a)}"><span>{E(a)} · {L("ignorado", "muted")}</span><button class="g">{L("voltar a analisar", "scan again")}</button></form>' for a in d["muted"])
    al = "".join(f'<div class="bl-card bl-alert"><b>⚠️ {E(x.get("issuer") or x.get("from"))}</b> <span class="mut">{E(x.get("date"))}</span><div>{E(x.get("desc"))}{(" · " + money_(x["amount"])) if x.get("amount") else ""}</div>'
                 f'<form method="post" action="/finance/bills/alertok" class="bl-btns"><input type="hidden" name="id" value="{E(x["id"])}"><button class="g">{L("Já vi", "Seen")}</button></form></div>' for x in d.get("alerts", []))
    al = (f'<h2>⚠️ {L("Avisos de pagamento falhado", "Failed-payment alerts")}</h2>' + al) if al else ""

    # KPIs e previsão
    dated = d["tracked"]
    open_total = sum(t["amount"] for t in dated + d["nodate"])
    late = [t for t in dated if t["due"] < iso]
    soon30 = sum(t["amount"] for t in dated if 0 <= (datetime.date.fromisoformat(t["due"]) - today).days <= 30)
    nxt = min(dated, key=lambda t: t["due"], default=None)
    paid_m = sum(p["amount"] for p in d["paid"] if p.get("paid_on", "")[:7] == ym)
    kpi = (f'<div class="bl-kpis">'
           f'<div><b>{money_(open_total)}</b><span>{L("Em aberto", "Open")}</span></div>'
           f'<div class="{"bl-late" if late else ""}"><b>{len(late)}</b><span>{L("Vencidas", "Overdue")}</span></div>'
           f'<div><b>{money_(soon30)}</b><span>{L("Próximos 30 dias", "Next 30 days")}</span></div>'
           f'<div><b>{money_(paid_m)}</b><span>{L("Pago este mês", "Paid this month")}</span></div></div>')
    nxt_txt = (f'<p class="mut">{L("Próxima a pagar", "Next due")}: <b>{E(nxt["issuer"])}</b> · {E(nxt["due"])} · {money_(nxt["amount"])}</p>' if nxt else "")
    pend_n = len(d["pending"])
    nd_warn = (f'<p class="bl-flash bl-warn">{L("%d fatura%s sem data de vencimento: define a data para receberes o lembrete." % (len(d["nodate"]), "" if len(d["nodate"]) == 1 else "s"), "%d invoice%s without a due date: set the date so you get the reminder." % (len(d["nodate"]), "" if len(d["nodate"]) == 1 else "s"))}</p>') if d["nodate"] else ""

    # Histórico: últimos 6 meses e totais por fornecedor
    months = {}
    for p in d["paid"]:
        k = (p.get("paid_on") or "")[:7]
        if k: months[k] = months.get(k, 0) + p["amount"]
    mk = sorted(months)[-6:]; mx = max([months[k] for k in mk] or [1])
    bars = "".join(f'<div class="bl-bar"><span style="height:{max(4, int(100 * months[k] / mx))}%"></span><small>{k[5:]}</small><em>{months[k]:.0f}</em></div>' for k in mk)
    byi = {}
    for p in d["paid"]: byi[p["issuer"]] = byi.get(p["issuer"], 0) + p["amount"]
    iss = "".join(f'<div class="bl-row"><span>{E(k)}</span><b>{money_(v)}</b></div>' for k, v in sorted(byi.items(), key=lambda kv: -kv[1])[:8])
    hist = (f'<h2>{L("Histórico pago", "Paid history")}</h2>' + (f'<div class="bl-chart">{bars}</div>{iss}' if mk else f'<p class="mut">{L("Ainda nada pago registado. Ao marcar uma fatura como paga, aparece aqui.", "Nothing paid recorded yet. Marking an invoice as paid shows it here.")}</p>'))

    add_form = (f'<details class="bl-add"><summary>➕ {L("Adicionar fatura à mão", "Add invoice manually")}</summary>'
                f'<form method="post" action="/finance/bills/add" class="bl-grid"><label>{L("Emissor", "Issuer")}<input name="issuer" required maxlength="50"></label>'
                f'<label>{L("Valor (€)", "Amount (€)")}<input name="amount" inputmode="decimal" required placeholder="{"0,00" if lang != "en" else "0.00"}"></label>'
                f'<label>{L("Vencimento", "Due date")}<input type="date" name="due"></label>'
                f'<label class="bl-chk"><input type="checkbox" name="rec" value="1"> {L("recorrente", "recurring")}</label>'
                f'<div class="bl-btns"><button>{L("Guardar", "Save")}</button></div></form></details>')

    css = ("<style>.bl{font-family:system-ui,sans-serif;max-width:900px;margin:auto}.bl .mut{color:#9aa;font-size:13px}"
           ".bl-kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:10px 0}"
           ".bl-kpis div{background:#262a31;border-radius:10px;padding:10px 6px;text-align:center;min-width:0}.bl-kpis b{display:block;font-size:17px;word-break:break-all}"
           ".bl-kpis span{color:#9aa;font-size:11px}.bl-kpis .bl-late b{color:#f07070}"
           ".bl-flash{background:#262a31;border-radius:8px;padding:8px 12px;margin:8px 0;font-size:14px;color:#8fd6a0}.bl-flash.bl-warn{color:#e0b050;border-left:4px solid #e0b050}"
           ".bl-card{display:block;background:#262a31;border-radius:10px;padding:12px;margin:8px 0;border-left:4px solid transparent}"
           ".bl-card.bl-late{border-left-color:#f07070}.bl-card.bl-soon{border-left-color:#e0b050}.bl-when{font-weight:600}"
           ".bl-card.bl-nd{border-left-color:#e0b050;border:1px dashed #e0b050;border-left-width:4px}"
           ".bl-card.bl-late .bl-when{color:#f07070}.bl-card.bl-soon .bl-when{color:#e0b050}.bl-alert{border-left-color:#d9534f}"
           ".bl-top{display:flex;justify-content:space-between;gap:8px;align-items:baseline;flex-wrap:wrap}.bl-amt{font-weight:700;font-size:16px}"
           ".bl-meta{margin-top:4px}.bl-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:8px 0}"
           ".bl-grid label{display:flex;flex-direction:column;font-size:12px;color:#9aa;gap:2px;min-width:0}"
           ".bl-chk{font-size:14px;color:#ccc;display:flex;align-items:center;gap:6px;min-height:40px}"
           ".bl input{padding:10px;border-radius:8px;border:1px solid #444;background:#2a2e36;color:#eee;font-size:15px;width:100%;min-width:0;box-sizing:border-box}"
           ".bl-chk input{width:20px;height:20px;flex:none}"
           ".bl button{padding:10px 14px;border-radius:8px;border:0;background:#4a7bd0;color:#eee;cursor:pointer;min-height:40px;font-size:14px;margin:3px 0}"
           ".bl button.g{background:#444}.bl-btns{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-top:6px}.bl-btns form{margin:0}"
           ".bl-inl{display:flex;gap:6px;align-items:center;flex-wrap:wrap}.bl-inl input{width:auto;flex:1 1 150px}.bl-inl button{flex:none}"
           ".bl-row{display:flex;justify-content:space-between;align-items:center;gap:8px;background:#262a31;border-radius:8px;padding:8px 10px;margin:4px 0;flex-wrap:wrap}"
           ".bl-row span{word-break:break-all}.bl-row form{margin:0}"
           ".bl-big{width:100%;font-size:16px;padding:14px}.bl-tools{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0}.bl-tools a{color:#8ab4f8;font-size:14px;padding:10px 0;min-height:40px;display:inline-flex;align-items:center}"
           ".bl-chart{display:flex;align-items:flex-end;gap:8px;height:130px;background:#262a31;border-radius:10px;padding:10px;margin:8px 0}"
           ".bl-bar{flex:1;height:100%;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;min-width:0}"
           ".bl-bar span{width:100%;background:#4a7bd0;border-radius:4px 4px 0 0;display:block;margin-top:auto}"
           ".bl-bar small{color:#9aa;font-size:11px}.bl-bar em{font-style:normal;font-size:11px}"
           ".bl-add{background:#262a31;border-radius:10px;padding:10px 12px;margin:8px 0}.bl-add summary{cursor:pointer;font-size:15px;min-height:36px}"
           "@media(max-width:420px){.bl-kpis{grid-template-columns:1fr 1fr}.bl-grid{grid-template-columns:1fr}.bl-kpis b{font-size:15px}}</style>")
    tools = (f'<div class="bl-tools"><a href="/finance/bills/ics">📅 {L("Exportar vencimentos (.ics)", "Export due dates (.ics)")}</a></div>')
    return (css + f'<div class="bl"><h1>{L("Faturas detetadas no e-mail", "Invoices found in email")}</h1>{flash_html}{kpi}{nxt_txt}{al}'
            f'<p class="mut">{L("Procuro nos últimos %d dias nas contas ligadas. Nada entra nas Finanças sem confirmares. O texto dos e-mails relevantes (e dos PDFs em anexo) é analisado pelo Groq e não é guardado." % DAYS, "I scan the last %d days in your linked accounts. Nothing reaches Finance until you confirm. The text of relevant emails (and attached PDFs) is analysed by Groq and is not stored." % DAYS)}</p>'
            f'<form method="post" action="/finance/bills/scan"><button class="bl-big">🔎 {L("Procurar faturas agora", "Scan for invoices now")}</button></form>'
            f'<p class="mut">{st}{when}</p>'
            f'<h2>{L("Por confirmar", "To confirm")} ({pend_n})</h2>{rows or "<p class=mut>" + L("Nada por confirmar.", "Nothing to confirm.") + "</p>"}'
            f'{"<h2>" + L("Sem data", "No due date") + " (" + str(len(d["nodate"])) + ")</h2>" + nd_warn + nd if d["nodate"] else ""}'
            f'<h2>{L("A pagar (lembrete na véspera e no dia)", "To pay (reminder the day before and on the day)")}</h2>{trk or "<p class=mut>" + L("Nada a pagar.", "Nothing to pay.") + "</p>"}'
            f'{tools}{add_form}{hist}'
            f'<h2>{L("Faturas recorrentes", "Recurring invoices")}</h2>{rls or "<p class=mut>" + L("Nenhuma. Marca «recorrente» ao confirmar.", "None. Tick “recurring” when confirming.") + "</p>"}'
            f'<details><summary>{L("Configurar deteção","Configure detection")}</summary><h2>{L("Automático", "Automatic")}</h2>{auto}'
            f'<h2>{L("Remetentes aprendidos", "Learned senders")}</h2>{lrn or "<p class=mut>" + L("Aprendo ao confirmares uma fatura; ao ignorares 2 vezes o mesmo remetente deixo de o analisar.", "I learn when you confirm an invoice; after you ignore the same sender twice I stop scanning it.") + "</p>"}'
            f'<h2>{L("Contas a analisar", "Accounts to scan")}</h2>{accs or "<p class=mut>" + L("Nenhuma conta ligada.", "No accounts linked.") + "</p>"}'
            f'<p><a href="/finance/emails" style="color:#8ab4f8">← {L("Contas de e-mail", "Email accounts")}</a></p></details></div>')
