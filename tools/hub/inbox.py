"""Caixa de ideias e problemas partilhada (administrador + membro): texto + fotos, organizado por IA em tarefas, com checklist."""
import sys as _s, os as _o
_s.path.insert(0, _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), ".."))
from kitconfig import *
from kitconfig import secret_file
import os, sys, json, time, uuid, base64, html, re, urllib.request
try:
    import i18n as _i18n
except Exception:
    _i18n = None

try: from kitconfig import HUB as HERE   # pasta de dados (config hub_dir)
except ImportError: HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.environ.get("INBOX_DATA", os.path.join(HERE, "inbox.json"))
IMGDIR = os.environ.get("INBOX_IMG", os.path.join(HERE, "inbox-img"))
OWNER = OWNER
NAMES = {OWNER: "administrador", MEMBER: "membro", TESTER: "Conta de teste"}
NAMES_EN = {OWNER: "admin", MEMBER: "member", TESTER: "Test account"}
PRIO = {"alta": 0, "média": 1, "media": 1, "baixa": 2}
CATS = {"bug": "🐞 Problema", "ideia": "💡 Ideia", "pergunta": "❓ Pergunta"}


def _load():
    try:
        return json.load(open(FILE))
    except (OSError, ValueError):
        return {"items": []}


def _save(d):
    tmp = FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.chmod(tmp, 0o600)
    os.replace(tmp, FILE)


def _gemini_key():
    for line in open(secret_file("gemini")):
        if line.startswith("GEMINI_API_KEY="):
            return line.strip().split("=", 1)[1]
    raise RuntimeError("sem chave Gemini")


def organize(text, images_b64, lg="pt"):
    """Devolve lista de tarefas [{title, category, priority, details}]."""
    prompt = ("Organizas feedback sobre uma app e um servidor pessoal (Odysseus, Finanças, Gym, Tradução, Canva, app Android). "
              "Recebes a mensagem de uma utilizadora em texto livre (pode ter várias ideias ou problemas) e, às vezes, fotos (capturas de ecrã). "
              "Divide em tarefas separadas, uma por assunto. Responde só com um JSON array de objetos "
              '{"title": "título curto e claro em português de Portugal (máx. 70 caracteres)", '
              '"category": "bug" ou "ideia" ou "pergunta", "priority": "alta" ou "média" ou "baixa", '
              '"details": "o que a pessoa disse, resumido e sem inventar; refere o que se vê nas fotos"}. '
              "Não inventes factos. Se só houver fotos, descreve o que mostram.\n\nMensagem:\n" + (text or "(sem texto)"))
    parts = [{"text": prompt}] + [{"inline_data": {"mime_type": "image/jpeg", "data": b}} for b in images_b64[:6]]
    key = _gemini_key()
    last = None
    try:  # Groq primeiro; se falhar, Gemini
        import groqv
        o = json.loads(groqv.vision_multi(prompt + "\nResponde com um objeto JSON {\"tarefas\": [ ... ]}.", images_b64[:6], json_out=True))
        if isinstance(o, dict): o = o.get("tarefas") or o.get("tasks") or [o]
        out = []
        for t in o[:12]:
            title = str(t.get("title") or "").strip()[:90]
            if title:
                out.append({"title": title, "category": t.get("category") if t.get("category") in CATS else "ideia",
                            "priority": t.get("priority") if t.get("priority") in PRIO else "média",
                            "details": str(t.get("details") or "")[:1500]})
        if out: return out
    except Exception as e:
        last = e
    for m in ("gemini-3.6-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite"):
        body = json.dumps({"contents": [{"parts": parts}], "generationConfig": {"responseMimeType": "application/json"}}).encode()
        rq = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent", body,
                                    {"Content-Type": "application/json", "x-goog-api-key": key})
        try:
            r = json.load(urllib.request.urlopen(rq, timeout=90))
            o = json.loads(r["candidates"][0]["content"]["parts"][0]["text"])
            if isinstance(o, dict):
                o = [o]
            out = []
            for t in o[:12]:
                title = str(t.get("title") or "").strip()[:90]
                if not title:
                    continue
                out.append({"title": title, "category": t.get("category") if t.get("category") in CATS else "ideia",
                            "priority": t.get("priority") if t.get("priority") in PRIO else "média",
                            "details": str(t.get("details") or "")[:1500]})
            if out:
                return out
        except Exception as e:
            last = e
    return [{"title": (text or "Mensagem com fotos").strip().split("\n")[0][:70], "category": "ideia", "priority": "média",
             "details": (text or "")[:1500] + (("\n(organização automática indisponível)" if lg != "en" else "\n(automatic organising unavailable)") if last else "")}]


PAGE_CSS = """<style>
:root{--bg:#0f1115;--card:#181b22;--line:#2a2f3a;--txt:#e8eaf0;--mut:#8b93a5;--ac:#3ddc97}
*{box-sizing:border-box}body{font-family:system-ui,sans-serif;background:var(--bg);color:var(--txt);margin:0;padding:14px;max-width:760px;margin:auto}
h1{font-size:22px;margin:4px 0 4px}h2{font-size:15px;color:var(--mut);margin:18px 0 8px;font-weight:600}
.sub{color:var(--mut);font-size:13px;margin-bottom:12px}
.box{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px;margin:10px 0}
textarea{width:100%;min-height:110px;background:#0c0e12;border:1px solid var(--line);color:var(--txt);border-radius:10px;padding:10px;font-size:16px;font-family:inherit}
button{background:var(--ac);color:#06210f;border:0;border-radius:10px;padding:11px 16px;font-size:16px;font-weight:600;cursor:pointer;min-height:44px}
button.alt{background:#0c0e12;border:1px solid var(--line);color:var(--txt);font-size:14px;padding:7px 11px;min-height:36px}
.kpi{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:10px 0}
.kpi div{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 6px;text-align:center}
.kpi b{display:block;font-size:20px}.kpi span{color:var(--mut);font-size:12px}
.chips{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0}.chip{background:#0c0e12;border:1px solid var(--line);color:var(--mut);border-radius:20px;padding:6px 12px;font-size:13px;cursor:pointer;min-height:34px}
.chip.on{border-color:var(--ac);color:var(--txt)}
.thumbs{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0}.thumbs img{height:70px;border-radius:8px;border:1px solid var(--line)}
.task{display:flex;gap:10px;align-items:flex-start;padding:12px;border-bottom:1px solid var(--line)}.task:last-child{border:0}
.task .b{flex:1;min-width:0}.task .t{font-weight:600;font-size:15px;word-break:break-word}.task .d{color:#b8c0cf;font-size:13.5px;margin-top:3px;white-space:pre-wrap;word-break:break-word}
.tag{display:inline-block;font-size:11px;padding:2px 8px;border-radius:20px;background:#0c0e12;border:1px solid var(--line);color:var(--mut);margin:2px 5px 2px 0}
.tag.prio{cursor:pointer}.alta{color:#ff8b8b;border-color:#5a2f2f}.media{color:#e0c060}.baixa{color:#8fb8ff}
.done .t{text-decoration:line-through;color:var(--mut)}
.acts{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px}
.chk{width:24px;height:24px;accent-color:var(--ac);margin-top:2px;flex:none}.msg{color:var(--ac);font-size:14px;margin-top:8px;min-height:20px}
.timg img{height:64px;border-radius:8px;margin:6px 6px 0 0;border:1px solid var(--line)}
.empty{color:var(--mut);padding:8px}
.srch{width:100%;box-sizing:border-box;background:#0c0e12;border:1px solid var(--line);color:var(--txt);border-radius:10px;padding:9px 10px;font-size:15px;margin:6px 0}
h2 .alt{margin-left:8px;font-size:12px;min-height:30px;padding:4px 10px;vertical-align:middle}
@media(max-width:420px){.kpi{grid-template-columns:1fr 1fr 1fr}.task{padding:10px}}
</style>"""

JS = r"""<script>
const BASE='/finance/inbox';let files=[];
const $=id=>document.getElementById(id);
const TX=__TX__;
const tr=s=>TX[s]||s;
let CAT='all';
function applyF(){const q=(($('iq')||{}).value||'').toLowerCase();document.querySelectorAll('.task[data-cat]').forEach(x=>{const ok=(CAT==='all'||x.dataset.cat===CAT)&&(!q||x.dataset.q.indexOf(q)>-1);x.style.display=ok?'':'none'})}
function copyP(){const t=[...document.querySelectorAll('#pend .task')].filter(x=>x.style.display!=='none').map(x=>'- '+x.querySelector('.t').textContent.trim()+' ('+x.dataset.l+')').join('\n');
  const ok=()=>{$('ms').textContent=tr('Copiado.')};
  const old=()=>{const a=document.createElement('textarea');a.value=t;document.body.appendChild(a);a.select();try{document.execCommand('copy')}catch(_){}a.remove();ok()};
  if(navigator.clipboard)navigator.clipboard.writeText(t).then(ok,old);else old()}
if($('ph'))$('ph').addEventListener('change',async e=>{
  for(const f of e.target.files){try{const bm=await createImageBitmap(f);const k=Math.min(1,1280/Math.max(bm.width,bm.height));
    const c=document.createElement('canvas');c.width=bm.width*k;c.height=bm.height*k;c.getContext('2d').drawImage(bm,0,0,c.width,c.height);
    const u=c.toDataURL('image/jpeg',0.8);files.push(u.split(',')[1]);const im=new Image();im.src=u;$('th').appendChild(im);}catch(_){}}
  e.target.value='';});
if($('send'))$('send').onclick=async()=>{
  const t=$('tx').value.trim();if(!t&&!files.length){$('ms').textContent=tr('Escreve algo ou junta uma foto.');return}
  $('send').disabled=true;$('ms').textContent=tr('A enviar e a organizar…');
  try{const r=await fetch(BASE+'/add',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:t,images:files})});
    const j=await r.json();if(!r.ok||j.error)throw new Error(j.error||('HTTP '+r.status));location.reload();}
  catch(e){$('ms').textContent=tr('Erro: ')+e.message;$('send').disabled=false}};
async function act(a,id,extra){const r=await fetch(BASE+'/'+a,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.assign({id},extra||{}))});
  if(!r.ok){const j=await r.json().catch(()=>({}));alert(j.error||('HTTP '+r.status));return}location.reload()}
function del(id){if(confirm(tr('Apagar?')))act('del',id)}
function edit(id,el){const cur=el.closest('.task').querySelector('.t').textContent;const t=prompt(tr('Novo título:'),cur);if(t&&t.trim())act('edit',id,{title:t.trim()})}
function prio(id,cur){const o=['alta','média','baixa'];act('prio',id,{priority:o[(o.indexOf(cur)+1)%3]})}
function filt(c){CAT=c;document.querySelectorAll('.chip').forEach(x=>x.classList.toggle('on',x.dataset.c===c));applyF()}
</script>"""

CAT_L = {"bug": ("🐞 Problema", "🐞 Problem"), "ideia": ("💡 Ideia", "💡 Idea"), "pergunta": ("❓ Pergunta", "❓ Question")}
PRIO_L = {"alta": ("alta", "high"), "média": ("média", "medium"), "media": ("média", "medium"), "baixa": ("baixa", "low")}


def _lang(cookie):
    try:
        return _i18n.from_cookie(cookie or "") if _i18n else "pt"
    except Exception:
        return "pt"


def _task_html(it, owner, lg):
    L = lambda pt, en: html.escape(pt if lg != "en" else en)
    imgs = "".join(f'<a href="/finance/inbox/img/{html.escape(n)}" target="_blank"><img src="/finance/inbox/img/{html.escape(n)}" alt="{L("Foto", "Photo")}"></a>' for n in it.get("images", []))
    who_tag = f'<span class="tag">{html.escape((NAMES_EN if lg == "en" else NAMES).get(it["author"], it["author"]))}</span>' if owner else ""
    pr = it.get("priority") if it.get("priority") in PRIO_L else "média"
    cat = it.get("category") if it.get("category") in CAT_L else "ideia"
    iid = html.escape(it["id"]); cur = html.escape(it["title"], quote=True)
    chk = (f'<input class="chk" type="checkbox" aria-label="{L("Feito", "Done")}" {"checked" if it["done"] else ""} onchange="act(\'toggle\',\'{iid}\')">' if owner
           else f'<span style="font-size:20px">{"✅" if it["done"] else "⬜"}</span>')
    acts = ""
    if owner:
        acts = (f'<button class="alt" onclick="edit(\'{iid}\',this)">✎ {L("Editar", "Edit")}</button>'
                f'<button class="alt" onclick="del(\'{iid}\')">{L("Apagar", "Delete")}</button>')
    convert = "" if it["done"] else f'<form method="post" action="/finance/focus/add" style="margin:0"><input type="hidden" name="t" value="{cur}"><button class="alt">{L("Transformar em tarefa de Foco", "Turn into a Focus task")}</button></form>'
    prio_tag = (f'<span class="tag prio {html.escape(pr)}" onclick="prio(\'{iid}\',\'{html.escape(pr)}\')">{L(*PRIO_L[pr])}</span>' if owner
                else f'<span class="tag {html.escape(pr)}">{L(*PRIO_L[pr])}</span>')
    when = time.strftime("%d/%m" if lg != "en" else "%b %d", time.localtime(_num(it.get("ts"))))
    cat_l = L(*CAT_L[cat]); pr_l = L(*PRIO_L[pr])
    qtxt = html.escape((it["title"] + " " + it.get("details", "") + " " + (NAMES_EN if lg == "en" else NAMES).get(it["author"], "")).lower(), quote=True)
    return (f'<div class="task {"done" if it["done"] else ""}" data-cat="{cat}" data-q="{qtxt}" data-l="{html.escape(cat_l + " · " + pr_l, quote=True)}">{chk}<div class="b"><div class="t">{html.escape(it["title"])}</div>'
            f'<div>{who_tag}<span class="tag">{L(*CAT_L[cat])}</span>{prio_tag}<span class="tag">{when}</span></div>'
            f'<div class="d">{html.escape(it.get("details", ""))}</div><div class="timg">{imgs}</div><div class="acts">{convert}{acts}</div></div></div>')


def _num(x):
    try: return float(x or 0)
    except (TypeError, ValueError): return 0.0


def render(user, lg="pt"):
    owner = user == OWNER
    L = lambda pt, en: html.escape(pt if lg != "en" else en)
    items = [i for i in _load()["items"] if owner or i["author"] == user]
    open_ = sorted([i for i in items if not i["done"]], key=lambda i: (PRIO.get(i.get("priority"), 1), -_num(i.get("ts"))))
    done = sorted([i for i in items if i["done"]], key=lambda i: -_num(i.get("done_ts")))
    sub = (L("Tudo o que o membro e tu enviam. Marca como feito quando estiver corrigido.", "Everything the member and you send. Tick it when it is fixed.") if owner
           else L("Escreve aqui ideias, problemas ou dúvidas sobre a app e o servidor, com fotos se ajudar. O administrador vê tudo organizado e o que ficar resolvido aparece na lista de feitos.",
                  "Write ideas, problems or questions about the app and the server here, with photos if they help. The admin sees everything organised and what gets solved shows up in the done list."))
    o_html = "".join(_task_html(i, owner, lg) for i in open_) or f'<div class="empty">{L("Nada pendente. 🎉", "Nothing pending. 🎉")}</div>'
    d_html = "".join(_task_html(i, owner, lg) for i in done) or f'<div class="empty">{L("Ainda nada concluído.", "Nothing done yet.")}</div>'
    n_alta = sum(1 for i in open_ if i.get("priority") == "alta")
    kpi = (f'<div class="kpi"><div><b>{len(open_)}</b><span>{L("Pendentes", "Pending")}</span></div>'
           f'<div><b>{n_alta}</b><span>{L("Prioridade alta", "High priority")}</span></div>'
           f'<div><b>{len(done)}</b><span>{L("Feitos", "Done")}</span></div></div>')
    chips = "".join(f'<button class="chip{" on" if c == "all" else ""}" data-c="{c}" onclick="filt(\'{c}\')">{L(*lbl)}</button>'
                    for c, lbl in (("all", ("Todos", "All")), ("bug", CAT_L["bug"]), ("ideia", CAT_L["ideia"]), ("pergunta", CAT_L["pergunta"])))
    search = (f'<input id="iq" type="search" class="srch" oninput="applyF()" aria-label="{L("Pesquisar", "Search")}" placeholder="{L("Pesquisar…", "Search…")}">')
    tx_map = {pt: (en if lg == "en" else pt) for pt, en in (("Escreve algo ou junta uma foto.", "Write something or add a photo."), ("A enviar e a organizar…", "Sending and organising…"),
              ("Erro: ", "Error: "), ("Apagar?", "Delete?"), ("Novo título:", "New title:"), ("Copiado.", "Copied."))}
    composer = ('<div class="box"><textarea id="tx" placeholder="' + L("Escreve tudo o que queres dizer: ideias, erros, o que não percebes… podes pôr vários assuntos na mesma mensagem.",
                "Write everything you want to say: ideas, bugs, what you do not understand… you can put several topics in one message.") + '"></textarea>'
                '<div class="thumbs" id="th"></div><input type="file" id="ph" accept="image/*" multiple style="display:none">'
                f'<div style="display:flex;gap:8px;margin-top:8px;flex-wrap:wrap"><button class="alt" onclick="document.getElementById(\'ph\').click()">📷 {L("Juntar fotos", "Add photos")}</button><button id="send">{L("Guardar ideia", "Save idea")}</button></div>'
                '<div class="msg" id="ms"></div></div>')
    return (f'<!doctype html><html lang="{"en" if lg == "en" else "pt-PT"}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{L("Caixa de ideias", "Ideas inbox")}</title>{PAGE_CSS}</head><body>'
            f'<h1>📥 {L("Caixa de ideias e problemas", "Ideas and problems inbox")}</h1><div class="sub">{sub}</div>'
            f'{composer}{kpi}'
            f'<h2>{L("Pendentes", "Pending")} ({len(open_)}) <button class="alt" onclick="copyP()">{L("Copiar lista", "Copy list")}</button></h2>{search}<div class="chips">{chips}</div><div class="box" id="pend" style="padding:4px">{o_html}</div>'
            f'<h2>{L("Feitos", "Done")} ✓ ({len(done)})</h2><div class="box" style="padding:4px">{d_html}</div>{JS.replace("__TX__", json.dumps(tx_map, ensure_ascii=False))}</body></html>')


def _json(h, code, obj):
    b = json.dumps(obj, ensure_ascii=False)
    if isinstance(obj, dict) and "error" in obj:   # mensagens de erro seguem o idioma escolhido
        import i18n
        b = i18n.translate(b, i18n.from_cookie(h.headers.get("Cookie", "")), "json")
    b = b.encode()
    h.send_response(code); h.send_header("Content-Type", "application/json; charset=utf-8")
    h.send_header("Content-Length", str(len(b))); h.send_header("Cache-Control", "no-store"); h.end_headers(); h.wfile.write(b)


def get(h, user):
    p = h.path.split("?")[0].rstrip("/")
    m = re.match(r"^/inbox/img/([a-f0-9]{16,40}\.jpg)$", p)
    if m:
        data = _load()
        if user != OWNER and not any(m.group(1) in i.get("images", []) and i["author"] == user for i in data["items"]):
            return h.send(403, "Sem acesso.")
        try:
            b = open(os.path.join(IMGDIR, m.group(1)), "rb").read()
        except OSError:
            return h.send(404, "não encontrado")
        h.send_response(200); h.send_header("Content-Type", "image/jpeg"); h.send_header("Content-Length", str(len(b)))
        h.send_header("Cache-Control", "private, max-age=3600"); h.end_headers(); h.wfile.write(b)
        return
    if p == "/inbox":
        return h.send(200, render(user, _lang(h.headers.get("Cookie", ""))))
    return h.send(404, "não encontrado")


def post(h, user):
    p = h.path.split("?")[0].rstrip("/")
    lg = _lang(h.headers.get("Cookie", ""))
    E_ = lambda pt, en: {"error": pt if lg != "en" else en}
    n = int(h.headers.get("Content-Length", 0) or 0)
    if n > 14_000_000:
        return _json(h, 413, E_("mensagem demasiado grande", "message too large"))
    try:
        j = json.loads(h.rfile.read(n).decode() or "{}")
    except ValueError:
        return _json(h, 400, E_("pedido inválido", "invalid request"))
    if not isinstance(j, dict): return _json(h, 400, E_("pedido inválido", "invalid request"))
    if p == "/inbox/add":
        text = str(j.get("text") or "")[:5000].strip()
        imgs = [b for b in (j.get("images") or [])[:6] if isinstance(b, str) and len(b) < 3_000_000]
        if not text and not imgs:
            return _json(h, 400, E_("mensagem vazia", "empty message"))
        names = []
        os.makedirs(IMGDIR, mode=0o700, exist_ok=True)
        for b in imgs:
            try:
                raw = base64.b64decode(b, validate=True)
            except Exception:
                continue
            if raw[:3] != b"\xff\xd8\xff":
                continue
            nm = uuid.uuid4().hex[:24] + ".jpg"
            with open(os.path.join(IMGDIR, nm), "wb") as f:
                f.write(raw)
            os.chmod(os.path.join(IMGDIR, nm), 0o600); names.append(nm)
        if imgs and not names and not text:
            return _json(h, 400, E_("as fotos não são JPEG válidos", "the photos are not valid JPEG files"))
        tasks = organize(text, imgs, lg)
        d = _load(); now = time.time()
        for t in tasks:
            d["items"].append({"id": uuid.uuid4().hex[:12], "ts": now, "author": user, "title": t["title"], "category": t["category"],
                               "priority": t["priority"], "details": t["details"], "images": names, "done": False, "done_ts": None})
        _save(d)
        return _json(h, 200, {"ok": True, "tasks": len(tasks)})
    if p in ("/inbox/toggle", "/inbox/del", "/inbox/prio", "/inbox/edit"):
        if user != OWNER:
            return _json(h, 403, E_("só o administrador", "only the admin"))
        d = _load(); iid = str(j.get("id") or "")[:20]
        it = next((x for x in d["items"] if x["id"] == iid), None)
        if not it:
            return _json(h, 404, E_("item não encontrado", "item not found"))
        if p.endswith("toggle"):
            it["done"] = not it["done"]; it["done_ts"] = time.time() if it["done"] else None
        elif p.endswith("prio"):
            if j.get("priority") in PRIO_L: it["priority"] = j["priority"]
        elif p.endswith("edit"):
            title = str(j.get("title") or "").strip()[:90]
            if not title: return _json(h, 400, E_("título vazio", "empty title"))
            it["title"] = title
        else:
            gone = list(it.get("images", []))
            d["items"] = [x for x in d["items"] if x["id"] != iid]
            for nm in gone:   # apaga as fotos que já não são usadas por nenhum item
                if not any(nm in x.get("images", []) for x in d["items"]):
                    try: os.remove(os.path.join(IMGDIR, nm))
                    except OSError: pass
        _save(d)
        return _json(h, 200, {"ok": True})
    return _json(h, 404, E_("não encontrado", "not found"))
