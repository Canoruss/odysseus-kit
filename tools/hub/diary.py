"""Diário: uma entrada por dia, cifrada (AES-GCM, chave scrypt da palavra-passe). Exportar/importar. Dados por conta.
Sem a palavra-passe os dados são ilegíveis (nem o servidor os consegue ler). Palavra-passe perdida = diário perdido."""
import sys as _s, os as _o
_s.path.insert(0, _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), ".."))
from kitconfig import *
from kitconfig import secret_file
import os, json, re, time, html, hashlib, hmac, secrets, base64, datetime, threading
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
HERE = HUB
E = html.escape
MOODS = ["😊", "😌", "😐", "😢", "😡", "😴", "🤩"]
TTL = 900
_SESS = {}; _FAILS = {}; _LK = threading.Lock()
DRE = re.compile(r"\d{4}-\d{2}-\d{2}$")


def T(lang, pt, en): return en if lang == "en" else pt


# mensagens curtas: o redirect após guardar/apagar leva ?m=<código> e o render mostra o texto
FLASH = {
    "saved": ("Guardado.", "Saved."),
    "cleared": ("Texto vazio: a entrada deste dia foi apagada.", "Empty text: this day's entry was deleted."),
    "deleted": ("Apagado.", "Deleted."),
    "nothing": ("Escreve algum texto antes de guardar.", "Write some text before saving."),
    "baddate": ("Data inválida.", "Invalid date."),
    "locked": ("Diário bloqueado.", "Diary is locked."),
}


def flash_code(msg):
    """Código curto de uma mensagem (usado pelo server.py no redirect)."""
    return next((c for c, (pt, en) in FLASH.items() if msg in (pt, en)), "")


def _p(u): return os.path.join(HERE, "diary-%s.json" % re.sub(r"[^a-z0-9_-]", "", str(u).lower()))


def load(u):
    try: d = json.load(open(_p(u)))
    except (OSError, ValueError): d = {}
    d.setdefault("entries", {})
    return d


def save(u, d):
    p = _p(u); tmp = p + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f: json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, p)


def _key(pw, salt): return hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1, dklen=32, maxmem=64 * 1024 * 1024)
def _enc(k, aad, obj):
    n = secrets.token_bytes(12)
    return base64.b64encode(n + AESGCM(k).encrypt(n, json.dumps(obj, ensure_ascii=False).encode(), aad.encode())).decode()
def _dec(k, aad, s):
    b = base64.b64decode(s)
    return json.loads(AESGCM(k).decrypt(b[:12], b[12:], aad.encode()))


def has_pw(d): return bool(d.get("salt") and d.get("check"))


def _cookie_tok(cookie):
    m = re.search(r"(?:^|;\s*)dysess=([0-9a-f]{64})", cookie or "")
    return m.group(1) if m else ""


def key_for(u, cookie):
    t = _cookie_tok(cookie)
    with _LK:
        for k in [k for k, v in _SESS.items() if v[2] < time.time()]: _SESS.pop(k, None)
        s = _SESS.get(t)
        if s and s[0] == u:
            _SESS[t] = (u, s[1], time.time() + TTL)   # renova ao usar
            return s[1]
    return None


def _ck(tok, clear=False):
    base = "Path=/finance; HttpOnly; Secure; SameSite=Strict"
    return {"Set-Cookie": "dysess=%s; Max-Age=%d; %s" % ("" if clear else tok, 0 if clear else TTL, base)}


def _login(u, k):
    t = secrets.token_hex(32)
    with _LK: _SESS[t] = (u, k, time.time() + TTL)
    return _ck(t)


def _try(u, d, pw):
    n, until = _FAILS.get(u, (0, 0))
    if until > time.time(): return None
    try:
        k = _key(pw, d["salt"]); _dec(k, "check", d["check"]); _FAILS.pop(u, None); return k
    except Exception:
        n += 1; _FAILS[u] = (n, time.time() + 60 if n >= 5 else 0); return None


def entries(u, k):
    d = load(u); out = {}
    for dt, s in d["entries"].items():
        try: out[dt] = _dec(k, dt, s)
        except Exception: pass
    return out


def post(u, path, f, cookie, lang):
    """devolve (msg, headers)"""
    a = path.rstrip("/").split("/")[-1]; d = load(u); L = lambda pt, en: T(lang, pt, en)
    if a == "setup":
        pw = f.get("pw", "")
        if has_pw(d): return L("Já existe palavra-passe.", "A password already exists."), {}
        if len(pw) < 8 or pw != f.get("pw2", ""): return L("A palavra-passe tem de ter 8+ caracteres e coincidir nas duas caixas.", "Password needs 8+ characters and both boxes must match."), {}
        d["salt"] = secrets.token_hex(16); k = _key(pw, d["salt"]); d["check"] = _enc(k, "check", "ok"); save(u, d)
        return "", _login(u, k)
    if a == "unlock":
        if not has_pw(d): return "", {}
        if _FAILS.get(u, (0, 0))[1] > time.time(): return L("Demasiadas tentativas. Espera um minuto.", "Too many attempts. Wait a minute."), {}
        k = _try(u, d, f.get("pw", ""))
        if k is None: return L("Palavra-passe errada.", "Wrong password."), {}
        return "", _login(u, k)
    if a == "lock":
        with _LK: _SESS.pop(_cookie_tok(cookie), None)
        return "", _ck("", True)
    k = key_for(u, cookie)
    if k is None: return L("Diário bloqueado.", "Diary is locked."), {}
    if a == "save":
        dt = f.get("date", "")
        if not DRE.match(dt): return T(lang, *FLASH["baddate"]), {}
        txt = (f.get("text") or "").strip()[:20000]
        if not txt:
            if dt not in d["entries"]: return T(lang, *FLASH["nothing"]), {}
            d["entries"].pop(dt, None); save(u, d)
            return T(lang, *FLASH["cleared"]), {}
        mood = f.get("mood", "") if f.get("mood", "") in MOODS else ""
        d["entries"][dt] = _enc(k, dt, {"text": txt, "mood": mood, "title": (f.get("title") or "").strip()[:100],
                                        "tags": tags_of(f.get("tags")), "ts": int(time.time())})
        save(u, d); return T(lang, *FLASH["saved"]), {}
    if a == "del":
        d["entries"].pop(f.get("date", ""), None); save(u, d); return T(lang, *FLASH["deleted"]), {}
    if a == "chpw":
        ok = _try(u, d, f.get("old", ""))
        if ok is None: return L("Palavra-passe atual errada.", "Current password is wrong."), {}
        nw = f.get("pw", "")
        if len(nw) < 8 or nw != f.get("pw2", ""): return L("A nova palavra-passe tem de ter 8+ caracteres e coincidir.", "New password needs 8+ characters and must match."), {}
        ents = entries(u, k); bad = len(d["entries"]) - len(ents)
        if bad: return L("Não mudei nada: {a} entradas não se conseguem decifrar.", "Nothing changed: {a} entries cannot be decrypted.").replace("{a}", str(bad)), {}
        salt = secrets.token_hex(16); nk = _key(nw, salt)
        nd = {"salt": salt, "check": _enc(nk, "check", "ok"), "entries": {dt: _enc(nk, dt, v) for dt, v in ents.items()}}
        save(u, nd)
        with _LK:
            for t in [t for t, v in _SESS.items() if v[0] == u]: _SESS.pop(t, None)
        return L("Palavra-passe alterada. Entra de novo.", "Password changed. Log in again."), _ck("", True)
    if a == "import":
        try: j = json.loads(f.get("data", ""))
        except ValueError: return L("Ficheiro inválido.", "Invalid file."), {}
        n = 0
        try:
            if "salt" in j and "entries" in j and isinstance(j["entries"], dict):   # backup cifrado
                bk = _key(f.get("bpw") or "", j["salt"]); _dec(bk, "check", j["check"])
                src = {dt: _dec(bk, dt, s) for dt, s in j["entries"].items() if DRE.match(dt)}
            elif isinstance(j.get("entries"), list):                                 # texto simples
                src = {x["date"]: x for x in j["entries"] if isinstance(x, dict) and DRE.match(str(x.get("date", "")))}
            else: return L("Ficheiro inválido.", "Invalid file."), {}
        except Exception: return L("Palavra-passe do backup errada ou ficheiro corrompido.", "Wrong backup password or corrupted file."), {}
        for dt, v in src.items():
            if not isinstance(v, dict) or not str(v.get("text", "")).strip(): continue
            old = None
            try: old = _dec(k, dt, d["entries"][dt]) if dt in d["entries"] else None
            except Exception: pass
            t = str(v["text"])[:20000]
            if old and old.get("text") and old["text"] != t: t = old["text"] + "\n\n— " + L("importado", "imported") + " —\n" + t
            elif old: continue
            d["entries"][dt] = _enc(k, dt, {"text": t, "mood": v.get("mood", "") if v.get("mood", "") in MOODS else old and old.get("mood", "") or "", "title": str(v.get("title", ""))[:100], "tags": tags_of(v.get("tags")), "ts": int(time.time())}); n += 1
        save(u, d); return L("Importadas %d entradas." % n, "Imported %d entries." % n), {}
    return "", {}


def export(u, cookie, fmt):
    """(ctype, filename, body) ou None se bloqueado. enc = cópia cifrada (precisa da palavra-passe); txt = texto simples"""
    d = load(u); k = key_for(u, cookie)
    if fmt == "enc":
        return "application/json", "diario-cifrado.json", json.dumps({"v": 1, "salt": d.get("salt"), "check": d.get("check"), "entries": d["entries"]})
    if k is None: return None
    ents = entries(u, k)
    if fmt == "json":
        return "application/json", "diario.json", json.dumps({"v": 1, "entries": [dict(date=dt, **v) for dt, v in sorted(ents.items())]}, ensure_ascii=False, indent=1)
    return "text/plain; charset=utf-8", "diario.txt", "\n\n".join("== %s %s %s ==\n%s" % (dt, v.get("mood", ""), v.get("title", ""), v.get("text", "")) for dt, v in sorted(ents.items(), reverse=True))


def _streak(dates):
    s = set(dates); day = datetime.date.today(); n = 0
    if day.isoformat() not in s: day -= datetime.timedelta(days=1)
    while day.isoformat() in s: n += 1; day -= datetime.timedelta(days=1)
    return n


def tags_of(s):
    """Etiquetas normalizadas: minúsculas, sem duplicados, máx. 8 de 24 caracteres."""
    out = []
    for t in re.split(r"[,;#|]+", str(s or "")):
        t = re.sub(r"\s+", " ", t).strip().lower()[:24]
        if t and t not in out: out.append(t)
    return out[:8]


def _longest(ents):
    """Maior sequência de dias seguidos com entrada."""
    days = []
    for x in ents:
        if DRE.match(x):
            try: days.append(datetime.date.fromisoformat(x[:10]))
            except ValueError: pass
    best = cur = 0; prev = None
    for day in sorted(set(days)):
        cur = cur + 1 if prev and (day - prev).days == 1 else 1
        best = max(best, cur); prev = day
    return best


PROMPTS = [
    ("Qual foi o melhor momento de hoje?", "What was the best moment of today?"),
    ("O que te preocupou hoje e como lidaste com isso?", "What worried you today and how did you handle it?"),
    ("Pelo que estás grato hoje? Escreve três coisas.", "What are you grateful for today? Write three things."),
    ("Que pequena coisa fizeste hoje por ti?", "What small thing did you do for yourself today?"),
    ("Quem te fez sorrir hoje?", "Who made you smile today?"),
    ("Se pudesses repetir um momento de hoje, qual seria?", "If you could relive one moment from today, which would it be?"),
    ("O que aprendeste sobre ti esta semana?", "What did you learn about yourself this week?"),
    ("Como está o teu corpo neste momento?", "How is your body feeling right now?"),
]

CSS = ("<style>.dy{max-width:640px;margin:auto}"
       ".dy .box{background:#262a31;padding:12px;border-radius:10px;margin:10px 0}"
       ".dy textarea{width:100%;min-height:200px;box-sizing:border-box;padding:10px;border-radius:8px;border:1px solid #444;background:#2a2e36;color:#eee;font:inherit;font-size:16px}"
       ".dy input[name=title],.dy input[name=tags],.dy #dyq{width:100%;box-sizing:border-box;font-size:16px}"
       ".dy .mo input{display:none}.dy .mo span{display:inline-block;min-width:44px;text-align:center;font-size:28px;padding:6px 8px;border-radius:10px;cursor:pointer;opacity:.5}"
       ".dy .mo input:checked+span{opacity:1;background:#3a4560}"
       ".dy .dy-kp{display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:8px;margin:8px 0}"
       ".dy .k{background:#262a31;border-radius:12px;padding:10px}.dy .k b{display:block;font-size:22px;margin:2px 0}"
       ".dy .dy-nav{display:flex;justify-content:space-between;gap:6px;margin:6px 0}.dy .dy-nav a{background:#2a2e36;color:#eee;text-decoration:none;border-radius:8px;padding:9px 12px;min-width:90px;text-align:center}"
       ".dy .dy-mb{display:flex;align-items:center;gap:8px;margin:3px 0}.dy .dy-mb span{width:32px;font-size:20px}.dy .dy-mb small{width:26px;text-align:right}"
       ".dy .dy-bar{flex:1;height:8px;background:#333;border-radius:5px;overflow:hidden}.dy .dy-bar i{display:block;height:100%;background:#4a7bd0;border-radius:5px}"
       ".dy .tgb{background:#33405a;color:#eee;border:0;border-radius:14px;padding:7px 12px;margin:2px;font-size:14px;cursor:pointer}"
       ".dy .tgb.on{background:#4a7bd0}"
       ".dy .en{border-bottom:1px solid #333;padding:10px 0}.dy .en-h{display:flex;align-items:center;gap:6px;flex-wrap:wrap}"
       ".dy .en pre{white-space:pre-wrap;word-break:break-word;font:inherit;margin:4px 0}.dy a{color:#8ab4ff}"
       ".dy small,.dy .mut{color:#aaa}.dy .wc{color:#888;font-size:12px;margin-left:auto}"
       ".dy .pr{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:4px 0}.dy .pr p{margin:0;flex:1;min-width:180px}"
       "</style>")


def render(u, lang, cookie, msg="", edit="", flash=""):
    L = lambda pt, en: E(T(lang, pt, en)); d = load(u)
    if flash in FLASH: msg = T(lang, *FLASH[flash])
    m = f'<div class="box">{E(msg)}</div>' if msg else ""
    h = f'<div class="dy">{CSS}<h1>📔 {L("Diário", "Diary")}</h1>{m}'
    if not has_pw(d):
        return h + (f'<form method="post" action="/finance/diary/setup" class="box"><p>{L("Cria uma palavra-passe para o teu diário. O conteúdo fica cifrado: sem ela ninguém o consegue ler, nem o administrador do servidor.", "Create a password for your diary. Content is encrypted: nobody can read it without it, not even the server admin.")} <b>{L("Se a perderes, não há como recuperar o diário.", "If you lose it, the diary cannot be recovered.")}</b></p>'
                    f'<input type="password" name="pw" minlength="8" placeholder="{L("Palavra-passe (mín. 8)", "Password (min. 8)")}" required autofocus><br>'
                    f'<input type="password" name="pw2" minlength="8" placeholder="{L("Repetir palavra-passe", "Repeat password")}" required><br><button>{L("Criar diário", "Create diary")}</button></form></div>')
    k = key_for(u, cookie)
    if k is None:
        return h + (f'<form method="post" action="/finance/diary/unlock" class="box"><p>🔒 {L("Diário protegido.", "Diary is locked.")}</p>'
                    f'<input type="password" name="pw" placeholder="{L("Palavra-passe", "Password")}" required autofocus><button>{L("Entrar", "Unlock")}</button></form>'
                    f'<p><small>{L("Podes exportar a cópia cifrada mesmo bloqueado:", "You can export the encrypted copy while locked:")} <a href="/finance/diary/export?fmt=enc">⬇ {L("cifrada", "encrypted")}</a></small></p></div>')
    ents = entries(u, k); td = datetime.date.today(); today = td.isoformat()
    dt = edit if DRE.match(edit or "") else today
    try: cd = datetime.date.fromisoformat(dt[:10])
    except ValueError: cd = td; dt = today
    cur = ents.get(dt, {})
    # --- resumo ---
    last30 = {x: v for x, v in ents.items() if x >= (td - datetime.timedelta(days=29)).isoformat()}
    words = sum(len(str(v.get("text", "")).split()) for v in ents.values())
    month = sum(1 for x in ents if x[:7] == today[:7])
    kp = (f'<div class="dy-kp"><div class="k"><small>🔥 {L("Dias seguidos", "Day streak")}</small><b>{_streak(ents)}</b></div>'
          f'<div class="k"><small>{L("Melhor sequência", "Best streak")}</small><b>{_longest(ents)}</b></div>'
          f'<div class="k"><small>{L("Entradas", "Entries")}</small><b>{len(ents)}</b></div>'
          f'<div class="k"><small>{L("Este mês", "This month")}</small><b>{month}</b></div>'
          f'<div class="k"><small>{L("Palavras", "Words")}</small><b>{words}</b></div></div>')
    mc = {x: sum(1 for v in last30.values() if v.get("mood") == x) for x in MOODS}
    mx = max(mc.values() or [0])
    mood_box = ""
    if mx:
        mood_box = (f'<div class="box"><small>{L("Humor nos últimos 30 dias", "Mood over the last 30 days")}</small>' +
                    "".join(f'<div class="dy-mb"><span>{x}</span><div class="dy-bar"><i style="width:{n * 100 // mx}%"></i></div><small>{n}</small></div>' for x, n in mc.items()) +
                    "</div>")
    # --- navegação entre dias e "neste dia" ---
    nav = (f'<div class="dy-nav"><a href="/finance/diary?d={(cd - datetime.timedelta(days=1)).isoformat()}">‹ {L("Dia anterior", "Previous day")}</a>'
           + (f'<a href="/finance/diary">{L("Hoje", "Today")}</a>' if dt != today else '<span></span>')
           + (f'<a href="/finance/diary?d={(cd + datetime.timedelta(days=1)).isoformat()}">{L("Dia seguinte", "Next day")} ›</a>' if dt < today else '<span></span>')
           + '</div>')
    otd = [(x, v) for x, v in sorted(ents.items(), reverse=True) if x[5:] == dt[5:] and x[:4] != dt[:4]]
    on_day = ""
    if otd:
        on_day = (f'<div class="box"><b>📅 {L("Neste dia em anos anteriores", "On this day in past years")}</b>' +
                  "".join(f'<div class="en"><a href="/finance/diary?d={x}"><b>{E(x)}</b></a> {E(v.get("mood", ""))} {E(v.get("title", ""))}'
                          f'<pre>{E(str(v.get("text", ""))[:160])}</pre></div>' for x, v in otd[:5]) + "</div>")
    # --- editor ---
    p_idx = (td.toordinal() + cd.toordinal()) % len(PROMPTS)
    ps = json.dumps([T(lang, pt, en) for pt, en in PROMPTS], ensure_ascii=False)
    tag_counts = {}
    for v in ents.values():
        for t in v.get("tags", []) or []: tag_counts[t] = tag_counts.get(t, 0) + 1
    top_tags = [t for t, _ in sorted(tag_counts.items(), key=lambda x: (-x[1], x[0]))[:12]]
    tag_chips = "".join(f'<button type="button" class="tgb tga" data-tag="{E(t)}">{E(t)}</button>' for t in top_tags)
    moods = "".join(f'<label class="mo"><input type="radio" name="mood" value="{x}"{" checked" if cur.get("mood") == x else ""}><span>{x}</span></label>' for x in MOODS)
    cf = json.dumps(T(lang, "Apagar a entrada deste dia? O texto vazio apaga-a.", "Delete this day's entry? Empty text deletes it."), ensure_ascii=False)
    delf = (f'<form method="post" action="/finance/diary/del" style="margin-top:6px" onsubmit="return confirm({E(json.dumps(T(lang, "Apagar a entrada deste dia?", "Delete this day's entry?")))})">'
            f'<input type="hidden" name="date" value="{E(dt)}"><button class="g">🗑 {L("Apagar entrada", "Delete entry")}</button></form>') if cur else ""
    editor = (f'<div class="pr"><p id="dypt"></p><button type="button" id="dypr" data-ps="{E(ps)}" data-i="{p_idx}" class="tgb">🔄 {L("Outro tema", "Another prompt")}</button>'
              f'<button type="button" id="dyuse" class="tgb">✍️ {L("Usar", "Use")}</button></div>'
              f'<form method="post" action="/finance/diary/save" class="box" id="dyed" data-had="{1 if cur else 0}"><input type="hidden" name="date" value="{E(dt)}">'
              f'<h2>{E(dt)}{" · " + L("hoje", "today") if dt == today else ""}</h2>'
              f'<input name="title" maxlength="100" placeholder="{L("Título (opcional)", "Title (optional)")}" value="{E(cur.get("title", ""))}">'
              f'<div>{moods}</div>'
              f'<textarea name="text" maxlength="20000" placeholder="{L("Como foi o teu dia?", "How was your day?")}">{E(cur.get("text", ""))}</textarea>'
              f'<small id="dyc">0 / 20000</small>'
              f'<input name="tags" maxlength="200" value="{E(", ".join(cur.get("tags", []) or []))}" placeholder="{L("Etiquetas: trabalho, família, exercício", "Tags: work, family, exercise")}">'
              f'<div>{tag_chips}</div>'
              f'<div><button>💾 {L("Guardar", "Save")}</button>'
              + (f' <a href="/finance/diary">{L("voltar a hoje", "back to today")}</a>' if dt != today else "") + '</div></form>' + delf)
    # --- lista com pesquisa e filtro por etiqueta ---
    all_tags = sorted(tag_counts.items(), key=lambda x: (-x[1], x[0]))
    filt = "".join(f'<button type="button" class="tgb tgf" data-f="{E(t)}">{E(t)} ×{n}</button>' for t, n in all_tags[:20])
    rows = ""
    for x, v in sorted(ents.items(), reverse=True)[:400]:
        txt = str(v.get("text", "")); tg = v.get("tags", []) or []
        s = (x + " " + str(v.get("title", "")) + " " + txt + " " + " ".join(tg)).lower()
        rows += (f'<div class="en" data-s="{E(s)}" data-tags="{E("|" + "|".join(tg) + "|" if tg else "")}">'
                 f'<div class="en-h"><b>{E(x)}</b> {E(v.get("mood", ""))} {E(v.get("title", ""))}'
                 f'<span class="wc">{len(txt.split())} {L("pal.", "words")}</span> <a href="/finance/diary?d={E(x)}" title="{L("Editar", "Edit")}">✏️</a></div>'
                 + (f'<div>{"".join(f"<span class=tgb>{E(t)}</span>" for t in tg)}</div>' if tg else "")
                 + f'<pre>{E(txt[:400])}{"…" if len(txt) > 400 else ""}</pre></div>')
    if not rows: rows = f'<p><small>{L("Ainda sem entradas. Escreve a primeira acima.", "No entries yet. Write the first one above.")}</small></p>'
    lst = (f'<h2>{L("Entradas", "Entries")}</h2>'
           f'<input id="dyq" type="search" placeholder="🔎 {L("Pesquisar texto, título ou etiqueta", "Search text, title or tag")}">'
           + (f'<div>{filt}</div>' if filt else "") + f'<div id="dylist">{rows}</div>'
           + f'<p id="dynone" style="display:none"><small>{L("Nenhuma entrada corresponde à pesquisa.", "No entries match your search.")}</small></p>')
    # --- exportar / importar / palavra-passe ---
    tools = (f'<details class="box"><summary>{L("Exportar / importar", "Export / import")}</summary><p>'
             f'<a href="/finance/diary/export?fmt=enc">⬇ {L("Backup cifrado (precisa da palavra-passe)", "Encrypted backup (needs the password)")}</a> · '
             f'<a href="/finance/diary/export?fmt=txt">⬇ {L("Texto (.txt)", "Text (.txt)")}</a> · '
             f'<a href="/finance/diary/export?fmt=json">⬇ JSON</a></p>'
             f'<form method="post" action="/finance/diary/import" id="dyimp"><input type="hidden" name="data" id="dydata">'
             f'<input type="file" accept=".json,application/json" id="dyfile" required><br>'
             f'<input type="password" name="bpw" placeholder="{L("Palavra-passe do backup cifrado (se diferente)", "Encrypted backup password (if different)")}"><br>'
             f'<button>⬆ {L("Importar", "Import")}</button> <small>{L("Junta ao que já existe, sem apagar nada.", "Merges with existing entries, deletes nothing.")}</small></form>'
             '<script>dyfile.onchange=function(){var r=new FileReader();r.onload=function(){dydata.value=r.result};r.readAsText(dyfile.files[0])}</script></details>'
             f'<details class="box"><summary>{L("Mudar palavra-passe", "Change password")}</summary><form method="post" action="/finance/diary/chpw">'
             f'<input type="password" name="old" placeholder="{L("Atual", "Current")}" required><br><input type="password" name="pw" minlength="8" placeholder="{L("Nova (mín. 8)", "New (min. 8)")}" required><br>'
             f'<input type="password" name="pw2" minlength="8" placeholder="{L("Repetir nova", "Repeat new")}" required><br><button>{L("Mudar", "Change")}</button></form></details>')
    js = ("<script>(function(){var dyed=document.getElementById('dyed');var ta=document.querySelector('#dyed textarea'),tg=document.querySelector('#dyed input[name=tags]'),cc=document.getElementById('dyc');"
          "function cnt(){if(ta&&cc)cc.textContent=ta.value.length+' / 20000'}if(ta){ta.addEventListener('input',cnt);cnt()}"
          "var pr=document.getElementById('dypr'),pt=document.getElementById('dypt'),ps=pr?JSON.parse(pr.getAttribute('data-ps')):[],pi=pr?+pr.getAttribute('data-i'):0;"
          "function sp(){if(pt&&ps.length)pt.textContent=ps[pi%ps.length]}sp();"
          "if(pr)pr.onclick=function(){pi++;sp()};"
          "var us=document.getElementById('dyuse');if(us)us.onclick=function(){if(ta){ta.value=(ta.value?ta.value.replace(/\\s+$/,'')+'\\n\\n':'')+ps[pi%ps.length]+'\\n';cnt();ta.focus()}};"
          "document.querySelectorAll('.tga').forEach(function(b){b.onclick=function(){if(!tg)return;var have=tg.value.split(',').map(function(x){return x.trim()}).filter(Boolean);"
          "var t=b.getAttribute('data-tag');if(have.indexOf(t)<0){have.push(t);tg.value=have.join(', ')}}});"
          "var q=document.getElementById('dyq'),sel='',rows=document.querySelectorAll('#dylist .en'),none=document.getElementById('dynone');"
          "function ap(){var s=q?q.value.trim().toLowerCase():'',n=0;rows.forEach(function(r){var ok=(!s||r.getAttribute('data-s').indexOf(s)>=0)&&(!sel||(r.getAttribute('data-tags')||'').indexOf('|'+sel+'|')>=0);if(ok)n++;r.style.display=ok?'':'none'});if(none)none.style.display=(rows.length&&!n)?'':'none'}"
          "if(dyed)dyed.addEventListener('submit',function(e){if(ta&&dyed.getAttribute('data-had')==='1'&&!ta.value.trim()&&!confirm(" + cf + "))e.preventDefault()});"
          "if(q)q.addEventListener('input',ap);"
          "document.querySelectorAll('.tgf').forEach(function(b){b.onclick=function(){var t=b.getAttribute('data-f');sel=sel===t?'':t;"
          "document.querySelectorAll('.tgf').forEach(function(x){x.classList.toggle('on',x.getAttribute('data-f')===sel)});ap()}})})();</script>")
    lock = (f'<p><small>{L("fecha sozinho após 15 min sem uso", "auto-locks after 15 min idle")}</small> '
            f'<form method="post" action="/finance/diary/lock" style="display:inline"><button>🔒 {L("Bloquear", "Lock")}</button></form></p>')
    return h + lock + nav + kp + mood_box + on_day + editor + lst + tools + js + "</div>"
