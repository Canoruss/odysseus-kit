"""Ferramentas extra (por pessoa): Noticias personalizadas, Compor (email/WhatsApp) e Voos.
Cada pessoa escolhe as suas fontes e temas; nao ha curadoria politica do servidor."""
import datetime, email.utils, html, json, os, re, threading, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
import study
import airlabs

try: from kitconfig import HUB as DIR   # pasta de dados (config hub_dir)
except ImportError: DIR = os.path.dirname(os.path.abspath(__file__))
E = html.escape
LOCK = threading.Lock()
PFX = "/finance"

# ---------- Noticias ----------
CATALOG = [  # so fontes cujo feed foi verificado a funcionar
    ("rtp", "RTP", "geral", "https://www.rtp.pt/noticias/rss"),
    ("cnnpt", "CNN Portugal", "geral", "https://cnnportugal.iol.pt/rss"),
    ("observador", "Observador", "geral", "https://observador.pt/feed/"),
    ("minuto", "Notícias ao Minuto", "geral", "https://www.noticiasaominuto.com/rss/ultima-hora"),
    ("sapo", "Sapo 24", "geral", "https://24.sapo.pt/rss"),
    ("visao", "Visão", "geral", "https://visao.pt/feed/"),
    ("eco", "ECO", "economia", "https://eco.sapo.pt/feed/"),
    ("cnbc", "CNBC (EN)", "economia", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
    ("euronews", "Euronews PT", "internacional", "https://pt.euronews.com/rss"),
    ("bbc", "BBC World (EN)", "internacional", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    ("guardian", "The Guardian (EN)", "internacional", "https://www.theguardian.com/world/rss"),
    ("aljazeera", "Al Jazeera (EN)", "internacional", "https://www.aljazeera.com/xml/rss/all.xml"),
    ("fox", "Fox News (EN)", "internacional", "https://moxie.foxnews.com/google-publisher/latest.xml"),
    ("record", "Record", "desporto", "https://www.record.pt/rss"),
    ("teksapo", "Tek Sapo", "tecnologia", "https://tek.sapo.pt/rss"),
    ("hn", "Hacker News (EN)", "tecnologia", "https://hnrss.org/frontpage"),
    ("techcrunch", "TechCrunch (EN)", "tecnologia", "https://techcrunch.com/feed/"),
    ('pcgamer', 'PC Gamer (EN)', 'jogos', 'https://www.pcgamer.com/rss/'),
    ('eurogamer', 'Eurogamer (EN)', 'jogos', 'https://www.eurogamer.net/feed'),
    ('ign', 'IGN (EN)', 'jogos', 'https://feeds.feedburner.com/ign/all'),
    ('rps', 'Rock Paper Shotgun (EN)', 'jogos', 'https://www.rockpapershotgun.com/feed'),
    ('toms', "Tom's Hardware (EN)", 'tecnologia', 'https://www.tomshardware.com/feeds/all'),
    ('ars', 'Ars Technica (EN)', 'tecnologia', 'https://feeds.arstechnica.com/arstechnica/index'),
    ('verge', 'The Verge (EN)', 'tecnologia', 'https://www.theverge.com/rss/index.xml'),
    ('pitchfork', 'Pitchfork (EN)', 'música', 'https://pitchfork.com/feed/feed-news/rss'),
    ('rollingstone', 'Rolling Stone (EN)', 'música', 'https://www.rollingstone.com/music/feed/'),
    ('nme', 'NME (EN)', 'música', 'https://www.nme.com/news/music/feed'),
    ('bbcfoot', 'BBC Sport Futebol (EN)', 'desporto', 'https://feeds.bbci.co.uk/sport/football/rss.xml'),
    ('espnfc', 'ESPN FC (EN)', 'desporto', 'https://www.espn.com/espn/rss/soccer/news'),
    ('maisfut', 'Maisfutebol', 'desporto', 'https://maisfutebol.iol.pt/rss'),
    ('nypost', 'New York Post (EN)', 'opinião', 'https://nypost.com/feed/'),
    ('dailywire', 'The Daily Wire (EN)', 'opinião', 'https://www.dailywire.com/feeds/rss.xml'),
    ('spiked', 'Spiked (EN)', 'opinião', 'https://www.spiked-online.com/feed/'),
    ('dailymail', 'Daily Mail (EN)', 'internacional', 'https://www.dailymail.co.uk/articles.rss'),
    ('washex', 'Washington Examiner (EN)', 'opinião', 'https://www.washingtonexaminer.com/feed'),
    ('gbnews', 'GB News (EN)', 'opinião', 'https://www.gbnews.com/feeds/politics.rss'),
]
CAT = {c[0]: c for c in CATALOG}
DEFAULT_SRC = ["rtp", "eco", "euronews", "bbc"]
CACHE = {}  # id -> (ts, items)
TTL = 15 * 60

def _slug(u): return re.sub(r"[^a-z0-9]", "", str(u).lower())
def _pf(u): return os.path.join(DIR, "news-%s.json" % _slug(u))
def prefs(u):
    try: p = json.load(open(_pf(u)))
    except (OSError, ValueError): p = {}
    p.setdefault("sources", DEFAULT_SRC); p.setdefault("topics", []); p.setdefault("muted", []); p.setdefault("critical_only", []); p.setdefault("later", []); p.setdefault("read", [])
    return p
def save_prefs(u, p):
    tmp = _pf(u) + ".tmp"; json.dump(p, open(tmp, "w"), ensure_ascii=False); os.chmod(tmp, 0o600); os.replace(tmp, _pf(u))

def _txt(s):
    s = re.sub(r"(?s)<!\[CDATA\[|\]\]>", "", s or "")
    for _ in range(2):  # remove tags, converte entidades e remove de novo (feeds com HTML escapado)
        s = html.unescape(re.sub(r"(?s)<[^>]+>", " ", s))
    s = re.sub(r"(?s)</?[a-zA-Z][^>]*>", " ", s)
    return re.sub(r"\s+", " ", s).strip()
def _tag(blk, name):
    m = re.search(r"(?is)<%s[^>]*>(.*?)</%s>" % (name, name), blk)
    if not m: return ""
    v = m.group(1).strip()
    c = re.match(r"(?s)<!\[CDATA\[(.*)\]\]>$", v)
    return c.group(1) if c else v

def _cd(t): return re.sub(r"^\s*<!\[CDATA\[\s*|\s*\]\]>\s*$", "", t or "")

def parse_feed(raw, src):
    out = []
    for blk in re.findall(r"(?is)<item[ >].*?</item>|<entry[ >].*?</entry>", raw)[:40]:
        title = _cd(_txt(_tag(blk, "title")))
        link = _tag(blk, "link").strip()
        if not link:
            m = re.search(r'(?i)<link[^>]+href="([^"]+)"', blk); link = m.group(1) if m else ""
        link = html.unescape(link)
        if not title or not re.match(r"https?://", link): continue
        desc = _tag(blk, "description") or _tag(blk, "summary") or _tag(blk, "content")
        ts = 0
        for k in ("pubDate", "published", "updated", "dc:date"):
            v = _tag(blk, k).strip()
            if v:
                try: ts = email.utils.parsedate_to_datetime(v).timestamp(); break
                except Exception:
                    try: ts = datetime.datetime.fromisoformat(v.replace("Z", "+00:00")).timestamp(); break
                    except Exception: pass
        img = ""
        m = re.search(r'(?i)<(?:media:thumbnail|media:content|enclosure)[^>]+url="([^"]+)"', blk) or re.search(r'(?i)<img[^>]+src="([^"]+)"', desc or "")
        if m and re.match(r"https?://", html.unescape(m.group(1))): img = html.unescape(m.group(1))
        out.append({"src": src, "title": title[:200], "link": link, "desc": _cd(_txt(desc))[:260], "ts": ts or time.time(), "img": img})
    return out

def _decode_feed(raw):
    try: return raw.decode("utf-8")
    except UnicodeDecodeError: return raw.decode("cp1252", "replace")

def fetch_src(sid):
    now = time.time(); c = CACHE.get(sid)
    if c and now - c[0] < TTL: return c[1]
    try:
        rq = urllib.request.Request(CAT[sid][3], headers={"User-Agent": "Mozilla/5.0 (NewsReader)"})
        raw = _decode_feed(urllib.request.urlopen(rq, timeout=12).read(4_000_000))
        items = [] if "<!ENTITY" in raw else parse_feed(raw, sid)
    except Exception:
        items = c[1] if c else []
    CACHE[sid] = (now, items); return items

def _norm(t): return re.sub(r"[^a-z0-9 ]", "", re.sub(r"\s+", " ", t.lower()))[:70]


_STANCE = {}
def _gkey():
    try: return [l.split("=", 1)[1].strip() for l in open(__import__("kitconfig").secret_file("groq")) if l.startswith("GROQ_API_KEY=")][0]
    except Exception: return ""
def stance_filter(items, terms):
    """Para itens que mencionam os termos, mantem so os CRITICOS desses temas (IA classifica; sem classificacao => esconde)."""
    if not terms: return items
    rx = re.compile(r"\b(" + "|".join(re.escape(t) for t in terms) + r")\b", re.I)
    hit = [it for it in items if rx.search(it["title"] + " " + it["desc"])]
    todo = [it for it in hit if it["title"] not in _STANCE]
    key = _gkey()
    for i in range(0, len(todo), 25):
        chunk = todo[i:i + 25]
        if not key: break
        lines = "\n".join("%d. %s | %s" % (n, it["title"], it["desc"][:200]) for n, it in enumerate(chunk))
        prompt = ("Para cada noticia, indica a posicao do artigo sobre " + ", ".join(terms) + ": 'critico' (critica/opoe-se a esse movimento ou ideias), "
                  "'favoravel' (apoia/defende), ou 'neutro' (so informa, sem posicao ou nao e sobre isso). Responde so JSON: {\"r\":[\"critico\",...]} na mesma ordem.\n" + lines)
        for attempt in range(3):
            try:
                body = json.dumps({"model": "qwen/qwen3.8-27b", "messages": [{"role": "user", "content": prompt}], "temperature": 0,
                                   "response_format": {"type": "json_object"}}).encode()
                rq = urllib.request.Request("https://api.groq.com/openai/v1/chat/completions", body,
                    {"Authorization": "Bearer " + key, "Content-Type": "application/json", "User-Agent": "odysseus-news/1.0"})
                r = json.loads(json.loads(urllib.request.urlopen(rq, timeout=25).read())["choices"][0]["message"]["content"])["r"]
                for it, v in zip(chunk, r): _STANCE[it["title"]] = str(v).lower()
                break
            except Exception: time.sleep(2)
    out = []
    for it in items:
        if it in hit and _STANCE.get(it["title"]) != "critico": continue
        out.append(it)
    return out

def build(u, only=None):
    p = prefs(u); ids = [s for s in p["sources"] if s in CAT and (not only or s == only)]
    with ThreadPoolExecutor(8) as ex: lists = list(ex.map(fetch_src, ids))
    now = time.time(); seen, items = set(), []
    topics = [t.lower() for t in p["topics"]]; muted = [m.lower() for m in p["muted"]]
    for it in sum(lists, []):
        blob = (it["title"] + " " + it["desc"]).lower()
        if any(m in blob for m in muted): continue
        k = _norm(it["title"])
        if k in seen: continue
        seen.add(k)
        hits = [t for t in topics if t in blob]
        age_h = max(0, (now - it["ts"]) / 3600)
        it = dict(it, hits=hits, score=3 * len(hits) + max(0, 3 - age_h / 8))
        items.append(it)
    items = stance_filter(items, p.get("critical_only", []))
    items.sort(key=lambda x: -x["score"])
    return p, items

def ago(ts):
    m = int((time.time() - ts) / 60)
    return "agora" if m < 2 else f"há {m} min" if m < 90 else f"há {m // 60} h" if m < 2880 else f"há {m // 1440} d"

CSS = study.CSS + """<style>
.nchips{display:flex;gap:6px;overflow-x:auto;padding:4px 0 10px;position:sticky;top:0;background:#1d2026;z-index:5;scrollbar-width:none}.nchips::-webkit-scrollbar{display:none}
.nchips a{flex:none;padding:6px 13px;border-radius:18px;background:#2a2e36;color:#ccc;text-decoration:none;font-size:13px}.nchips a.on{background:#4a7bd0;color:#fff}
.hero{position:relative;display:block;border-radius:16px;overflow:hidden;min-height:210px;background:#262a31 center/cover no-repeat;margin:6px 0 14px;text-decoration:none}
.hero:after{content:"";position:absolute;inset:0;background:linear-gradient(to top,rgba(10,12,16,.92),rgba(10,12,16,.15) 70%)}
.hero .in2{position:absolute;left:0;right:0;bottom:0;padding:16px;z-index:1}.hero b{display:block;color:#fff;font-size:20px;line-height:1.25;margin:6px 0 4px}.hero p{margin:0;color:#d6dbe6;font-size:13px}
.ng{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:12px}
.nc{display:flex;flex-direction:column;background:#262a31;border-radius:14px;overflow:hidden;text-decoration:none;transition:transform .12s,box-shadow .12s}.nc:hover{transform:translateY(-2px);box-shadow:0 6px 18px rgba(0,0,0,.35)}
.nc img{width:100%;height:150px;object-fit:cover;background:#1d2026}.nc .bd{padding:10px 12px 12px;display:flex;flex-direction:column;gap:5px;flex:1}
.nc .tt{color:#e8eefc;font-weight:600;font-size:15px;line-height:1.3;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.nc .ds{color:#aab2c0;font-size:13px;line-height:1.35;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.nc .mt{display:flex;gap:6px;align-items:center;flex-wrap:wrap;font-size:12px;color:#8e97a8;margin-top:auto}
.sb{display:inline-block;padding:2px 9px;border-radius:10px;color:#fff;font-size:11px;font-weight:600}.tg{background:#2f4a7a;color:#dce8ff}.chk{display:inline-block;margin:3px 10px 3px 0}
.dgc{background:linear-gradient(135deg,#2a3550,#262a31);border-radius:14px;padding:14px;margin:6px 0 14px}
.nca{display:flex;flex-direction:column;flex:1;color:inherit;text-decoration:none;min-width:0}
.nc.rd,.hero.rd{opacity:.5}.nc.rd:hover,.hero.rd:hover{opacity:.85}
.nb{margin:0 10px 10px;padding:9px 12px;border:0;border-radius:10px;background:#2a2e36;color:#ccd;font-size:13px;cursor:pointer;min-height:40px}
.nc .nb[data-on="1"]{background:#2f6b4f;color:#fff}
.lrow{display:flex;gap:10px;align-items:center;background:#262a31;border-radius:12px;padding:12px;margin:8px 0}
.dgc>button{background:#4a7bd0;color:#fff;border:0;border-radius:10px;padding:9px 14px;font-size:14px;min-height:40px;cursor:pointer}
.lrow .nb{margin:0}
@media (max-width:420px){.nchips a{padding:8px 14px}.nb{min-height:44px}}
</style>"""

CATN = {"geral": "Geral", "economia": "Economia", "internacional": "Internacional", "desporto": "Desporto", "tecnologia": "Tecnologia",
        "jogos": "Jogos", "música": "Música", "opinião": "Opinião"}

def _col(sid):
    return "hsl(%d,45%%,38%%)" % (sum(ord(c) for c in str(sid)) * 47 % 360)

def nav_n(on, later_n=0):
    tabs = (("feed", "Para ti", ""), ("later", ("Ler mais tarde (%d)" % later_n) if later_n else "Ler mais tarde", "?tab=later"), ("set", "Fontes e temas", "?tab=set"))
    return CSS + "<div class='nav'>" + "".join(f"<a class='{'on' if k == on else ''}' href='{PFX}/news{q}'>{n}</a>" for k, n, q in tabs) + "</div>"

NEWS_JS = """<script>
async function st(a,el){const c=el.closest('[data-l]');if(!c)return false;const b=new URLSearchParams({a:a,link:c.dataset.l,title:c.dataset.t||'',src:c.dataset.s||''});
 try{const r=await (await fetch('__PFX__/news/state',{method:'POST',credentials:'same-origin',body:b})).json();return !!r.ok}catch(e){return false}}
function rd(el){const c=el.closest('[data-l]');if(c&&!c.classList.contains('rd')){c.classList.add('rd');st('read',el)}}
async function markAll(b){const cs=[...document.querySelectorAll('[data-l]:not(.rd)')];b.disabled=true;
 for(const c of cs){if(await st('read',c))c.classList.add('rd')}b.disabled=false;b.textContent=cs.length?'Feito ✓':'Já estava tudo lido'}
async function lt(b){const row=b.closest('.lrow');const on=b.dataset.on==='1';const ok=await st(on?'unlater':'later',b);
 if(!ok){b.textContent='Erro. Tenta outra vez.';return}
 if(row){row.remove();return}
 b.dataset.on=on?'0':'1';b.textContent=on?'⏱ Mais tarde':'✓ Guardada'}
</script>""".replace("__PFX__", PFX)

def _later_page(p):
    L = p["later"]
    rows = "".join(
        f"<div class='lrow' data-l='{E(x.get('link', ''))}' data-t='{E(x.get('title', ''))}' data-s='{E(x.get('src', ''))}'>"
        f"<div style='flex:1;min-width:0'><a href='{E(x.get('link', ''))}' target='_blank' rel='noopener noreferrer' style='color:#e8eefc;font-weight:600;text-decoration:none;line-height:1.3;display:block'>{E(x.get('title', ''))}</a>"
        f"<div class='mut' style='font-size:12px;margin-top:3px'>{E(CAT[x['src']][1] if x.get('src') in CAT else x.get('src', ''))} · <span>guardada</span> {ago(x.get('saved', time.time()))}</div></div>"
        f"<button type='button' class='nb' data-on='1' onclick='lt(this)'>Remover</button></div>" for x in L)
    empty = "<p class='mut'>Ainda não guardaste nenhuma notícia. Carrega em ⏱ Mais tarde num cartão do feed e ela fica aqui.</p>"
    return (nav_n("later", len(L)) + "<h1>Ler mais tarde</h1><p class='mut'>Notícias que guardaste para depois. Ficam aqui até as removeres.</p>"
            + (rows if rows else empty) + NEWS_JS)

def news_page(u, query):
    tab = (query.get("tab") or [""])[0]
    p = prefs(u)
    if tab == "set":
        cats = {}
        for s in CATALOG: cats.setdefault(s[2], []).append(s)
        boxes = "".join(f"<details><summary><span>{E(CATN.get(c, c.capitalize()))}</span> ({sum(s[0] in p['sources'] for s in L)}/{len(L)})</summary>" + "".join(
            f"<label class='chk'><input type='checkbox' name='s' value='{s[0]}'{' checked' if s[0] in p['sources'] else ''}> {E(s[1])}</label>" for s in L) + "</details>" for c, L in cats.items())
        return (nav_n("set", len(p["later"])) + f"<h1>Fontes e temas</h1><p class='mut'>Escolhe as fontes que queres ler. O servidor não escolhe nem classifica as fontes por ideologia: cada pessoa monta o seu feed.</p>"
                f"<form method='post' action='{PFX}/news/save' class='card'>{boxes}<h3>Temas que te interessam</h3><p class='mut'>Uma palavra ou expressão por linha. As notícias que as contêm sobem no feed.</p>"
                f"<textarea name='topics' style='min-height:90px'>{E(chr(10).join(p['topics']))}</textarea><h3>Esconder notícias com…</h3><textarea name='muted' style='min-height:60px'>{E(chr(10).join(p['muted']))}</textarea><h3>Só mostrar se forem críticas a…</h3><p class='sub'>Notícias que mencionem estes temas só aparecem se o artigo for crítico (a IA classifica; se não conseguir, fica escondida).</p><textarea name='critical_only' style='min-height:60px'>{E(chr(10).join(p.get('critical_only', [])))}</textarea>"
                f"<p><button>Guardar</button></p></form>")
    if tab == "later":
        return _later_page(p)
    only = (query.get("s") or [""])[0]; hide_read = (query.get("nr") or [""])[0] == "1"
    p, items = build(u, only if only in CAT else None)
    readset = set(p["read"]); laterset = {x.get("link") for x in p["later"]}
    if hide_read: items = [i for i in items if i["link"] not in readset]
    qs = ("s=%s&" % only) if only else ""
    allc = f"<a class='{'' if only else 'on'}' href='{PFX}/news?{'nr=1' if hide_read else ''}'>Todas</a>"
    chips = "".join(f"<a class='{'on' if only == s else ''}' href='{PFX}/news?s={s}{'&nr=1' if hide_read else ''}'>{E(CAT[s][1])}</a>" for s in p["sources"] if s in CAT)
    chips += f"<a class='{'on' if hide_read else ''}' href='{PFX}/news?{qs}{'' if hide_read else 'nr=1'}'>Esconder lidas</a>"
    def meta(it):
        tg = "".join(f"<span class='sb tg'>{E(t)}</span>" for t in it["hits"][:2])
        return f"<span class='sb' style='background:{_col(it['src'])}'>{E(CAT[it['src']][1])}</span><span>{ago(it['ts'])}</span>{tg}"
    def attrs(it): return f"data-l='{E(it['link'])}' data-t='{E(it['title'])}' data-s='{E(it['src'])}'"
    def card(it):
        img = f"<img src='{E(it['img'])}' loading='lazy' referrerpolicy='no-referrer' onerror='this.remove()'>" if it["img"] else ""
        sv = it["link"] in laterset
        return (f"<div class='nc{' rd' if it['link'] in readset else ''}' {attrs(it)}>"
                f"<a class='nca' href='{E(it['link'])}' target='_blank' rel='noopener noreferrer' onclick='rd(this)'>{img}<div class='bd'><div class='tt'>{E(it['title'])}</div>"
                f"<div class='ds'>{E(it['desc'])}</div><div class='mt'>{meta(it)}</div></div></a>"
                f"<button type='button' class='nb' data-on='{1 if sv else 0}' onclick='lt(this)'>{'✓ Guardada' if sv else '⏱ Mais tarde'}</button></div>")
    def hero(it):
        bg = f"background-image:url('{E(it['img'])}')" if it["img"] else f"background:{_col(it['src'])}"
        return (f"<a class='hero{' rd' if it['link'] in readset else ''}' {attrs(it)} style=\"{bg}\" href='{E(it['link'])}' target='_blank' rel='noopener noreferrer' onclick='rd(this)'><div class='in2'><div class='mt' style='display:flex;gap:6px;align-items:center;font-size:12px;color:#cfd6e4'>{meta(it)}</div>"
                f"<b>{E(it['title'])}</b><p>{E(it['desc'][:160])}</p></div></a>")
    mine = [i for i in items if i["hits"]][:15]; rest = [i for i in items if not i["hits"]][:45]
    body = nav_n("feed", len(p["later"])) + "<h1>Notícias</h1>"
    if not p["sources"]: body += "<p>Escolhe fontes em <a href='?tab=set'>Fontes e temas</a>.</p>"
    body += f"<div class='nchips'>{allc}{chips}</div>"
    if items: body += "<p style='margin:0 0 8px'><button type='button' class='nb' style='margin:0' onclick='markAll(this)'>Marcar todas como lidas</button></p>"
    body += ("<div class='dgc'><button type='button' onclick='dg(this)'>✨ Resumo do dia</button> <span class='mut'>resumo neutro das principais notícias das tuas fontes</span>"
             "<div id='dg' class='pre' style='display:none;margin-top:10px'></div></div>")
    lead = (mine or rest or [None])[0]
    if lead:
        body += hero(lead)
        (mine if mine else rest).pop(0)
    if mine: body += "<h2>Sobre os teus temas</h2><div class='ng'>" + "".join(card(i) for i in mine) + "</div>"
    if rest: body += "<h2>Mais recentes</h2><div class='ng'>" + "".join(card(i) for i in rest) + "</div>"
    if not (lead or mine or rest):
        body += ("<p class='mut'>Estás em dia: não há notícias novas nas tuas fontes.</p>" if hide_read and p["sources"] else
                 "<p class='mut'>Sem notícias de momento (as fontes podem estar indisponíveis).</p>")
    body += (f"<script>async function dg(b){{b.disabled=true;const d=document.getElementById('dg');d.style.display='';d.textContent='A preparar…';"
             f"try{{const r=await (await fetch('{PFX}/news/digest',{{method:'POST',credentials:'same-origin',body:'{{}}'}})).json();d.textContent=r.text||r.error||'Erro.'}}catch(e){{d.textContent='Erro.'}}b.disabled=false}}</script>")
    return body + NEWS_JS

def news_state(u, f):
    """Ler mais tarde (later / unlater) e marcar como lida (read). Dados por conta, em news-<conta>.json."""
    a = (f.get("a") or [""])[0]; link = (f.get("link") or [""])[0].strip()[:500]
    if not re.match(r"^https?://", link): raise ValueError("Notícia inválida.")
    p = prefs(u)
    if a in ("later", "unlater"):
        title = (f.get("title") or [""])[0][:200]; src = (f.get("src") or [""])[0][:40]
        L = [x for x in p["later"] if x.get("link") != link]
        if a == "later": L.insert(0, {"link": link, "title": title, "src": src, "saved": int(time.time())})
        p["later"] = L[:100]
    elif a == "read":
        if link not in p["read"]: p["read"] = (p["read"] + [link])[-500:]
    else: raise ValueError("Ação inválida.")
    save_prefs(u, p)
    return {"ok": True, "later": len(p["later"])}

def news_save(u, f):
    p = prefs(u)
    p["sources"] = [s for s in f.get("s", []) if s in CAT]
    lines = lambda k: [x.strip()[:40] for x in re.split(r"[\n,]", f.get(k, [""])[0]) if x.strip()][:40]
    p["topics"], p["muted"] = lines("topics"), lines("muted"); p["critical_only"] = lines("critical_only")
    save_prefs(u, p)

def news_digest(u):
    p, items = build(u)
    top = [i for i in items if i["hits"]][:8] + [i for i in items if not i["hits"]][:14]
    if not top: return {"error": "Sem notícias de momento."}
    lst = "\n".join(f"- [{CAT[i['src']][1]}] {i['title']}. {i['desc'][:140]}" for i in top)
    txt = study.ai(study.PT + "Resume as notícias abaixo para o dia, em 6 a 8 tópicos curtos. Sê neutro e factual, atribui cada afirmação à fonte entre parênteses, "
                   "e quando fontes diferentes tratam o mesmo tema de formas diferentes, di-lo. Não acrescentes factos que não estejam na lista.", lst)
    return {"text": txt}

# ---------- Compor ----------
KINDS = {   # tipo: (o que escrever, regras, limite de caracteres)
    "email": ("um email", "", 4000),
    "whatsapp": ("uma mensagem de WhatsApp curta", "", 4000),
    "telegram": ("uma mensagem de Telegram curta", "", 4000),
    "twitter": ("um post para o X (Twitter)", "Máximo 270 caracteres no total, direto, no máximo 2 hashtags.", 280),
    "threads": ("um post para o Threads", "Máximo 450 caracteres, conversacional.", 500),
    "instagram": ("uma legenda para o Instagram", "Gancho na primeira linha, emojis com moderação e no fim no máximo 5 hashtags relevantes e populares.", 2200),
    "reddit": ("um post para o Reddit", "O subject é o título (claro, sem clickbait); o body é o texto, em Markdown simples.", 10000),
    "discord": ("uma mensagem para o Discord", "Casual, pode usar Markdown do Discord (**negrito**, listas), máximo 1900 caracteres.", 1900),
}


def compose_draft(j):
    kind = j.get("kind") if j.get("kind") in KINDS else "email"
    tone = {"formal": "formal", "amigavel": "amigável e próximo"}.get(j.get("tone"), "claro e cordial")
    lang = {"pt": "português de Portugal", "en": "inglês", "fr": "francês", "es": "espanhol", "de": "alemão"}.get(j.get("lang"), "português de Portugal")
    what = str(j.get("text") or "").strip()[:2000]
    if not what: raise ValueError("escreve o que queres dizer")
    sysm = (f"Escreve {KINDS[kind][0]} em {lang}, tom {tone}, a partir do pedido. {KINDS[kind][1]} Não inventes factos, datas ou valores: "
            "se faltar algo importante, usa [entre parênteses retos]. Sem assinatura com nome inventado. "
            f"Devolve JSON: {{\"subject\": \"{'assunto' if kind == 'email' else 'título do post' if kind == 'reddit' else ''} (vazio se não se aplica)\", \"body\": \"texto\"}}.")
    r = json.loads(study.ai(sysm, what, js=True))
    body = str(r.get("body", ""))[:KINDS[kind][2]]
    return {"subject": str(r.get("subject", ""))[:150] if kind in ("email", "reddit") else "", "body": body}

COMPOSE = r"""<h1>Compor texto</h1><button type='button' id='resume' hidden>Continuar último rascunho</button><p class='mut'>Diz o que queres e eu escrevo o rascunho. Depois escolhes onde o enviar: abre já preenchido na tua app ou webmail, e és tu que carregas em enviar.</p>
<div class='card'><select id='k'><option value='email'>Email</option><option value='whatsapp'>WhatsApp</option><option value='telegram'>Telegram</option><option value='twitter'>X (Twitter)</option><option value='threads'>Threads</option><option value='instagram'>Instagram</option><option value='reddit'>Reddit</option><option value='discord'>Discord</option></select>
<select id='tn'><option value=''>tom cordial</option><option value='formal'>formal</option><option value='amigavel'>amigável</option></select>
<select id='lg'><option value='pt'>português</option><option value='en'>inglês</option><option value='fr'>francês</option><option value='es'>espanhol</option><option value='de'>alemão</option></select>
<textarea id='tx' placeholder='ex: pedir ao hóspede do apartamento 3 que confirme a hora de chegada e lembrar o check-in a partir das 15h'></textarea>
<p><button id='gb' onclick='go(this)'>Escrever rascunho</button> <button type='button' id='dict' class='xs' hidden>🎙 <span>Ditar</span></button> <span id='st' class='mut'></span></p></div>
<div id='out' class='card' style='display:none;margin-top:10px'><div id='sj'><input id='su' class='in' style='width:100%;box-sizing:border-box' placeholder='Assunto'></div>
<textarea id='bd' style='min-height:200px;margin-top:6px'></textarea><div id='cc' class='mut' style='font-size:12px;text-align:right;margin-top:2px'></div>
<div id='acts' style='margin-top:8px;display:flex;gap:6px;flex-wrap:wrap'></div><div class='mut' id='note' style='margin-top:6px'></div></div>
<script>
const $=id=>document.getElementById(id);
const draftKey='compose-draft-__DRAFT_OWNER__', fields=['k','tn','lg','tx','su','bd'];
function storeDraft(){try{localStorage.setItem(draftKey,JSON.stringify(Object.fromEntries(fields.map(id=>[id,$(id).value]))))}catch(e){}}
fields.forEach(id=>$(id).addEventListener('input',storeDraft));
try{const saved=JSON.parse(localStorage.getItem(draftKey));if(saved&&(saved.tx||saved.bd)){$('resume').hidden=false;$('resume').onclick=()=>{fields.forEach(id=>$(id).value=saved[id]||'');if(saved.bd){$('out').style.display='';$('sj').style.display=['email','reddit'].includes(saved.k)?'':'none';acts()}$('resume').hidden=true;cnt()}}}catch(e){}
function enc(s){return encodeURIComponent(s)}
const LIM={email:4000,whatsapp:4000,telegram:4000,twitter:280,threads:500,instagram:2200,reddit:10000,discord:1900};
function cnt(){const n=$('bd').value.length,L=LIM[$('k').value]||0;$('cc').textContent=n+' / '+L;$('cc').style.color=n>L?'#f07070':''}
$('bd').addEventListener('input',cnt);$('k').addEventListener('change',cnt);
$('tx').addEventListener('keydown',e=>{if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();go($('gb'))}});
function acts(){const k=$('k').value,su=$('su').value,bd=$('bd').value,a=[];
 const L=(t,h,c)=>a.push('<a class=\"pill\" style=\"padding:8px 14px;text-decoration:none;color:#fff;background:'+(c||'#3a5a8a')+'\" target=\"_blank\" rel=\"noopener\" href=\"'+h+'\">'+t+'</a>');
 if(k==='email'){L('Gmail','https://mail.google.com/mail/?view=cm&fs=1&su='+enc(su)+'&body='+enc(bd));
  L('Outlook','https://outlook.live.com/mail/0/deeplink/compose?subject='+enc(su)+'&body='+enc(bd));
  L('Outlook 365','https://outlook.office.com/mail/deeplink/compose?subject='+enc(su)+'&body='+enc(bd));
  L('Yahoo','https://compose.mail.yahoo.com/?subject='+enc(su)+'&body='+enc(bd));
  L('App de email (Proton, etc.)','mailto:?subject='+enc(su)+'&body='+enc(bd),'#555')}
 else if(k==='whatsapp'){L('WhatsApp (escolher app e contacto)','https://wa.me/?text='+enc(bd),'#1f8f4e');L('Abrir direto na app','whatsapp://send?text='+enc(bd),'#2a6f45')}
 else if(k==='telegram')L('Telegram','https://t.me/share/url?url=%20&text='+enc(bd),'#2a8ac0');
 else if(k==='twitter')L('Publicar no X','https://twitter.com/intent/tweet?text='+enc(bd),'#111');
 else if(k==='threads')L('Publicar no Threads','https://www.threads.net/intent/post?text='+enc(bd),'#222');
 else if(k==='reddit'){L('Reddit (escolher comunidade)','https://www.reddit.com/submit?type=TEXT&title='+enc(su)+'&text='+enc(bd),'#d9531e')}
 else if(k==='instagram')L('Abrir Instagram (cola a legenda)','https://www.instagram.com/','#b03a8c');
 else if(k==='discord')L('Abrir Discord (cola a mensagem)','https://discord.com/channels/@me','#5865f2');
 $('acts').innerHTML=a.join('')+'<button type=\"button\" class=\"xs\" style=\"padding:8px 14px\" onclick=\"cp()\">Copiar</button>'+(navigator.share?'<button type=\"button\" class=\"xs\" style=\"padding:8px 14px\" onclick=\"sh()\">Partilhar…</button>':'');}
async function cp(){const t=(['email','reddit'].includes($('k').value)&&$('su').value?$('su').value+'\\n\\n':'')+$('bd').value;try{await navigator.clipboard.writeText(t);$('note').textContent='Copiado.'}catch(e){$('bd').select();document.execCommand('copy');$('note').textContent='Copiado.'}}
function sh(){navigator.share({title:$('su').value,text:$('bd').value}).catch(()=>{})}
async function go(b){const t=$('tx').value.trim();if(!t){$('st').textContent='Escreve o que queres dizer.';return}
 b.disabled=true;$('st').textContent='A escrever…';
 try{const r=await (await fetch('"""+PFX+"""/compose/draft',{method:'POST',credentials:'same-origin',body:JSON.stringify({kind:$('k').value,tone:$('tn').value,lang:$('lg').value,text:t})})).json();
  if(r.error){$('st').textContent=r.error}else{$('out').style.display='';$('sj').style.display=['email','reddit'].includes($('k').value)?'':'none';$('su').value=r.subject;$('bd').value=r.body;storeDraft();$('st').textContent='';acts();cnt();
   var NT={email:'Para o Proton, usa o botão da app de email (mailto) ou Copiar. O Proton não aceita rascunhos por link.',whatsapp:'No WhatsApp escolhes a conta (normal ou Business) e depois o contacto.',telegram:'Escolhes o chat no Telegram.',twitter:'Abre o X com o texto já preenchido; tu carregas em publicar.',threads:'Abre o Threads com o texto já preenchido.',reddit:'Escolhes a comunidade e o Reddit mostra o título e o texto preenchidos.',instagram:'O Instagram não aceita texto por link: carrega em Copiar, abre o Instagram e cola na legenda.',discord:'O Discord não aceita texto por link: carrega em Copiar, abre o servidor ou conversa e cola.'};
   $('note').textContent=NT[$('k').value]||''}}
 catch(e){$('st').textContent='Erro: tenta outra vez.'}b.disabled=false}
['su','bd','k'].forEach(i=>$(i).addEventListener('input',()=>{if($('out').style.display!=='none')acts()}));
cnt();
const SR=window.SpeechRecognition||window.webkitSpeechRecognition;
if(SR){const rec=new SR(),db=$('dict');let on=false;rec.lang='pt-PT';rec.continuous=true;rec.interimResults=false;db.hidden=false;
 const idle=()=>{db.innerHTML='🎙 <span>Ditar</span>'};
 rec.onresult=e=>{let t='';for(let i=e.resultIndex;i<e.results.length;i++){if(e.results[i].isFinal)t+=e.results[i][0].transcript}if(t){$('tx').value=($('tx').value+' '+t).trim();storeDraft()}};
 rec.onend=()=>{if(on){try{rec.start()}catch(e){}}else idle()};
 rec.onerror=()=>{on=false;idle()};
 db.onclick=()=>{if(on){on=false;rec.stop();idle();return}try{rec.start();on=true;db.innerHTML='⏹ <span>Parar</span>'}catch(e){idle()}};
}
</script>"""

# ---------- Voos ----------
def _ff(u): return os.path.join(DIR, "flights-%s.json" % _slug(u))
def flights(u):
    try: return json.load(open(_ff(u)))
    except (OSError, ValueError): return []
def save_flights(u, L):
    tmp = _ff(u) + ".tmp"; json.dump(L, open(tmp, "w"), ensure_ascii=False); os.chmod(tmp, 0o600); os.replace(tmp, _ff(u))
FN = re.compile(r"^[A-Z0-9]{2}\d{1,4}[A-Z]?$")

def flight_links(n, d=""):
    low = n.lower()
    return [("Flightradar24", f"https://www.flightradar24.com/data/flights/{low}"),
            ("FlightAware", f"https://www.flightaware.com/live/flight/{n}"),
            ("Google", "https://www.google.com/search?q=" + urllib.parse.quote(f"{n} flight status {d}".strip()))]

def _dep_dt(f, info):
    """Melhor estimativa da hora de partida (datetime) ou None."""
    for v in ((info or {}).get("dep_estimated"), (info or {}).get("dep_time")):
        if v:
            try: return datetime.datetime.fromisoformat(str(v)[:16].replace(" ", "T"))
            except ValueError: pass
    try: return datetime.datetime.fromisoformat(f["date"]) if f.get("date") else None
    except ValueError: return None

def _countdown(dt):
    if not dt: return ""
    m = int((dt - datetime.datetime.now()).total_seconds() / 60)
    if abs(m) < 1: return "agora"
    t = f"{abs(m) // 1440} d" if abs(m) >= 2880 else (f"{abs(m) // 60} h {abs(m) % 60:02d} min" if abs(m) >= 60 else f"{abs(m)} min")
    return ("parte em " + t) if m > 0 else ("partiu " + t + " atrás")

def _ics_link(f):
    """Link de calendário (.ics) para um voo com data: evento de dia inteiro. Sem rota nova (data: URL)."""
    try: d0 = datetime.date.fromisoformat(f.get("date") or "")
    except ValueError: return ""
    d1 = d0 + datetime.timedelta(days=1)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    esc = lambda t: str(t).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", " ")
    ev = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Financas//Voos//PT", "BEGIN:VEVENT", f"UID:{f['n']}-{d0:%Y%m%d}@financas",
          f"DTSTAMP:{stamp}", f"DTSTART;VALUE=DATE:{d0:%Y%m%d}", f"DTEND;VALUE=DATE:{d1:%Y%m%d}", "SUMMARY:" + esc("Voo " + f["n"]),
          "DESCRIPTION:" + esc(f.get("note") or ""), "END:VEVENT", "END:VCALENDAR"]
    ics = "\r\n".join(ev) + "\r\n"
    return (f" · <a href='data:text/calendar;charset=utf-8,{urllib.parse.quote(ics)}' download='voo-{E(f['n'])}-{d0:%Y%m%d}.ics' "
            "style='color:#9bc'>Adicionar ao calendário</a>")

def _badge(info):
    if not info: return ""
    st = (info.get("status") or "").lower(); late = int(info.get("dep_delayed") or 0) or int(info.get("arr_delayed") or 0)
    col, txt = (("#a33", "Cancelado") if st == "cancelled" else ("#2e7d4f", "Aterrou") if st == "landed" else ("#2a6f9a", "No ar") if st == "active" else ("#b9770e", "Atraso %d min" % late) if late else ("#3a7d44", "Dentro do horário"))
    return f"<span class='sb' style='background:{col};color:#fff;padding:3px 10px;border-radius:10px;font-size:12px;font-weight:600'>{txt}</span>"

def _guest_msg(f, info):
    n = f["n"]; parts = [f"Voo {n}"]
    if f.get("date"): parts.append("dia " + f["date"])
    if info:
        a = airlabs.describe(info)
        if a: parts.append(a)
    return " · ".join(parts)

def flight_page(u, msg=""):
    L = sorted(enumerate(flights(u)), key=lambda t: (t[1].get("date") or "9999", t[1].get("n", "")))
    today = datetime.date.today().isoformat(); groups = {"Hoje": "", "Próximos": "", "Passados": ""}
    nxt = None; n_today = 0; n_late = 0
    for i, f in L:
        d = f.get("date") or ""; g = "Hoje" if d == today else "Passados" if d and d < today else "Próximos"
        info = airlabs.cached_info(DIR, f["n"], f.get("date", ""))[0] if airlabs.configured() else None
        has_t = bool(info and (info.get("dep_time") or info.get("dep_estimated")))   # so ha contagem com hora real (nao a meia-noite da data)
        cd = _countdown(_dep_dt(f, info)) if (g != "Passados" and has_t) else ""
        if g == "Hoje": n_today += 1
        if info and int(info.get("dep_delayed") or 0) + int(info.get("arr_delayed") or 0) > 0 and g != "Passados": n_late += 1
        if g != "Passados" and nxt is None: nxt = (f, cd)
        lk = " · ".join(f"<a href='{E(h)}' target='_blank' rel='noopener noreferrer' style='color:#9bc'>{E(n)}</a>" for n, h in flight_links(f["n"], f.get("date", "")))
        gm = E(json.dumps(_guest_msg(f, info), ensure_ascii=False), quote=True)
        groups[g] += (f"<div class='card' style='margin:8px 0;{'opacity:.55;' if g == 'Passados' else ''}--c:{'#4a7bd0' if g != 'Hoje' else '#e0b050'}'>"
                 f"<div style='display:flex;gap:8px;align-items:center;flex-wrap:wrap'><b style='font-size:19px'>{E(f['n'])}</b> {_badge(info)}"
                 f"<span class='mut'>{E(f.get('date', ''))}</span><span style='color:#e0b050;font-size:13px'>{E(cd)}</span>"
                 f"<form method='post' action='{PFX}/flight/del' style='margin-left:auto' onsubmit=\"return confirm('Apagar este voo?')\"><input type='hidden' name='i' value='{i}'><button class='xs' style='background:#6a3a3a;color:#fff;border:0;border-radius:6px'>apagar</button></form></div>"
                 f"<div style='font-size:14px;margin:4px 0'>{E(f.get('note', ''))}</div><div class='mut'>{lk}{_ics_link(f)}</div>{_flight_status_html(u, f, i)}"
                 f"<div style='margin-top:6px'><button type='button' class='xs' onclick='navigator.clipboard.writeText({gm}).then(()=>{{this.textContent=\"Copiado\"}})'>Copiar mensagem para o hóspede</button></div></div>")
    kpi = lambda v, l: f"<div class='mt-kpi' style='flex:1;min-width:110px;background:#262a31;border-radius:10px;padding:10px;text-align:center'><b style='display:block;font-size:20px'>{v}</b><span class='mut' style='font-size:12px'>{l}</span></div>"
    nx = (f"{E(nxt[0]['n'])} · {E(nxt[1]) or E(nxt[0].get('date', '')) or 'sem data'}" if nxt else "—")
    summary = (f"<div style='display:flex;gap:8px;flex-wrap:wrap;margin:6px 0 10px'>{kpi(n_today, 'voos hoje')}{kpi(sum(1 for _, f in L if (f.get('date') or '9999') > today), 'próximos')}"
               f"{kpi(n_late, 'com atraso')}<div style='flex:2;min-width:150px;background:#262a31;border-radius:10px;padding:10px'><span class='mut' style='font-size:12px'>Próximo voo</span><div style='font-weight:600'>{nx}</div></div></div>") if L else ""
    secs = "".join(f"<h2>{k}</h2>{v}" for k, v in groups.items() if v) or (
        "<div class='card' style='text-align:center;padding:18px'><b>Ainda não guardaste voos.</b><p class='mut'>Escreve o número (ex: TP1234) e a data abaixo, ou usa Consultar voo para ver o estado antes de guardar.</p></div>")
    return (study.CSS + f"<h1>Voos</h1><p class='mut'>Guarda os voos (os teus ou dos hóspedes). Cada voo mostra a contagem decrescente, o estado e links para o Flightradar24 e o FlightAware{(' e, com a AirLabs, os atrasos e as portas (consultas este mês: ' + str(airlabs.usage(DIR)) + ' de ' + str(airlabs.MONTH_CAP) + ')') if airlabs.configured() else ''}.</p>{('<p>' + E(msg) + '</p>') if msg else ''}{summary}"
            f"<form method='post' action='{PFX}/flight/add' class='card'><label>Número de voo <input name='n' placeholder='TP1234' required></label> <button type='button' onclick=\"const n=this.form.elements.n;if(n.reportValidity())location.href='/finance/flight?q='+encodeURIComponent(n.value)\">Consultar voo</button><p><label>Data <input type='date' name='date'></label> <label>Nota <input name='note'></label></p><button>Guardar nos meus voos</button></form>"
            f"{secs}")

def _flight_status_html(u, f, i):
    if not airlabs.configured(): return ""
    info, t = airlabs.cached_info(DIR, f["n"], f.get("date", ""))
    line = (E(airlabs.describe(info)) + f" <span class='mut'>(atualizado {time.strftime('%H:%M', time.localtime(t))})</span>") if info else "<span class='mut'>Sem estado ainda.</span>"
    btn = "" if f.get("date", "9999") < datetime.date.today().isoformat() else (f"<form method='post' action='{PFX}/flight/status' style='display:inline;margin-left:8px'><input type='hidden' name='i' value='{i}'><button class='xs'>Atualizar estado</button></form>")
    return f"<div style='margin-top:6px;font-size:13px;color:#cfd6e4'>{line}{btn}</div>"

def flight_refresh(u, f):
    L = flights(u)
    try: fl = L[int(f.get("i", ["-1"])[0])]
    except (ValueError, IndexError): return "Voo não encontrado."
    r = airlabs.lookup(DIR, fl["n"], fl.get("date", ""))
    return r["error"] if not r["ok"] else ("Estado de %s (guardado há pouco, sem gastar consulta)." % fl["n"] if r["cached"] else "Estado de %s atualizado." % fl["n"])

def flight_add(u, f):
    n = re.sub(r"\s", "", f.get("n", [""])[0]).upper()
    if not FN.match(n): return "Número de voo inválido (ex: TP1234)."
    d = f.get("date", [""])[0]
    try: d = datetime.date.fromisoformat(d).isoformat() if d else ""
    except ValueError: return "Data inválida."
    L = flights(u)
    if any(x.get("n") == n and x.get("date", "") == d for x in L): return "Este voo já está guardado para essa data."
    L.append({"n": n, "date": d, "note": f.get("note", [""])[0].strip()[:100]}); save_flights(u, L[-60:]); return ""

def flight_del(u, f):
    L = flights(u)
    try: del L[int(f.get("i", ["-1"])[0])]
    except (ValueError, IndexError): return
    save_flights(u, L)

# ---------- Emails (ligar contas ao Odysseus da propria pessoa, sem passar palavras-passe pelo chat) ----------
ODY = "http://127.0.0.1:7860"
PRESETS = {  # dominio -> (imap, porta, smtp, porta, seguranca)
    "gmail.com": ("imap.gmail.com", 993, "smtp.gmail.com", 465, "ssl"),
    "googlemail.com": ("imap.gmail.com", 993, "smtp.gmail.com", 465, "ssl"),
    "outlook.com": ("outlook.office365.com", 993, "smtp.office365.com", 587, "starttls"),
    "hotmail.com": ("outlook.office365.com", 993, "smtp.office365.com", 587, "starttls"),
    "live.com": ("outlook.office365.com", 993, "smtp.office365.com", 587, "starttls"),
    "yahoo.com": ("imap.mail.yahoo.com", 993, "smtp.mail.yahoo.com", 465, "ssl"),
    "icloud.com": ("imap.mail.me.com", 993, "smtp.mail.me.com", 587, "starttls"),
}

def _ody(cookie, method, path, body=None):
    rq = urllib.request.Request(ODY + path, None if body is None else json.dumps(body).encode(), {"Cookie": cookie, "Content-Type": "application/json"}, method=method)
    try:
        with urllib.request.urlopen(rq, timeout=60) as r: return json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try: return json.loads(e.read().decode())
        except Exception: return {"ok": False, "error": "HTTP %s" % e.code}

def emails_page(cookie, suggest=()):
    acc = _ody(cookie, "GET", "/api/email/accounts").get("accounts", [])
    rows = "".join(f"<div class='card' style='margin:6px 0'><b>{E(a.get('name') or a.get('imap_user') or '')}</b> <span class='mut'>{E(a.get('imap_user') or '')}</span>"
                   f"<button class='xs' style='float:right;background:#6a3a3a;color:#fff;border:0;border-radius:6px' onclick=\"del('{E(a['id'])}')\">remover</button></div>" for a in acc)
    sug = "".join(f"<option value='{E(x)}'>" for x in suggest)
    return (study.CSS + f"""<h1>Contas de e-mail</h1><p class='mut'>Liga as tuas contas ao Odysseus para ler e escrever emails aqui. A palavra-passe vai direta para o teu perfil e não passa pelo chat.</p>
<h2>Contas ligadas</h2>{rows or "<p class='mut'>Nenhuma conta ligada.</p>"}
<h2>Ligar uma conta</h2><div class='card'>
<input id='em' class='in' list='sg' placeholder='email' style='width:100%;box-sizing:border-box' autocomplete='off' inputmode='email'><datalist id='sg'>{sug}</datalist><div id='ph' class='mut' style='font-size:13px;margin-top:4px;min-height:18px'></div>
<input id='pw' class='in' type='password' placeholder='palavra-passe de aplicação' style='width:100%;box-sizing:border-box;margin-top:6px' autocomplete='new-password'>
<details style='margin-top:6px'><summary class='mut'>Como obter a palavra-passe de aplicação (Gmail)</summary><div class='mut' style='line-height:1.6'>1. A conta tem de ter a <b>verificação em dois passos</b> ativa.<br>
2. Abre <a href='https://myaccount.google.com/apppasswords' target='_blank' rel='noopener' style='color:#9bc'>myaccount.google.com/apppasswords</a>, escreve um nome (ex: Odysseus) e cria.<br>3. Copia as 16 letras (sem espaços) e cola acima.</div></details>
<details style='margin-top:6px'><summary class='mut'>Outro fornecedor ou avançado</summary><input id='ih' class='in' placeholder='servidor IMAP (opcional)' style='width:100%;box-sizing:border-box;margin-top:4px'><input id='sh' class='in' placeholder='servidor SMTP (opcional)' style='width:100%;box-sizing:border-box;margin-top:4px'></details>
<p><button onclick='add(this)'>Testar e ligar</button> <span id='st'></span></p></div>
<script>
const $=i=>document.getElementById(i);
const TDET='Detetado: IMAP %1 · SMTP %2', TUNK="Fornecedor desconhecido: abre 'Outro fornecedor' e indica os servidores.";
const PR={json.dumps({k: [v[0], v[2]] for k, v in PRESETS.items()}, ensure_ascii=False)};
$('em').addEventListener('input',()=>{{const d=($('em').value.split('@')[1]||'').trim().toLowerCase();const h=$('ph');
 if(!d){{h.textContent='';return}}
 if(PR[d]){{h.textContent=TDET.replace('%1',PR[d][0]).replace('%2',PR[d][1])}}else{{h.textContent=TUNK}}}});
async function add(b){{const em=$('em').value.trim(),pw=$('pw').value.replace(/\\s/g,'');if(!em||!pw){{$('st').textContent='Preenche o email e a palavra-passe.';return}}
 b.disabled=true;$('st').textContent='A testar a ligação…';
 try{{const r=await (await fetch('{PFX}/emails/add',{{method:'POST',credentials:'same-origin',body:JSON.stringify({{email:em,password:pw,imap:$('ih').value.trim(),smtp:$('sh').value.trim()}})}})).json();
  $('st').textContent=r.ok?'Ligada!':(r.error||'Erro.');if(r.ok)setTimeout(()=>location.reload(),900)}}catch(e){{$('st').textContent='Erro de rede.'}}b.disabled=false}}
async function del(id){{if(!confirm('Remover esta conta do Odysseus?'))return;try{{const r=await (await fetch('{PFX}/emails/del',{{method:'POST',credentials:'same-origin',body:JSON.stringify({{id:id}})}})).json();if(r.ok===false)throw 0}}catch(e){{alert('Erro. Tenta outra vez.');return}}location.reload()}}
</script>""")

def emails_add(cookie, j):
    em = str(j.get("email") or "").strip().lower(); pw = str(j.get("password") or "")
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", em): return {"ok": False, "error": "Email inválido."}
    if len(pw) < 6: return {"ok": False, "error": "Palavra-passe inválida."}
    dom = em.split("@")[1]; p = PRESETS.get(dom)
    ih, sh = str(j.get("imap") or "").strip(), str(j.get("smtp") or "").strip()
    if ih or sh:
        if not (ih and sh) or not re.match(r"^[a-z0-9.-]+$", ih + sh): return {"ok": False, "error": "Indica o IMAP e o SMTP (ex: imap.exemplo.com)."}
        p = (ih, 993, sh, 465, "ssl")
    if not p: return {"ok": False, "error": "Fornecedor desconhecido: abre 'Outro fornecedor' e indica os servidores IMAP e SMTP."}
    cfg = {"imap_host": p[0], "imap_port": p[1], "imap_user": em, "imap_password": pw, "smtp_host": p[2], "smtp_port": p[3], "smtp_security": p[4], "smtp_user": em, "smtp_password": pw}
    t = _ody(cookie, "POST", "/api/email/accounts/test", cfg)
    if not (t.get("imap") or {}).get("ok"):
        err = str((t.get("imap") or {}).get("error") or t.get("error") or "")
        hint = ""
        if "AUTHENTICATIONFAILED" in err or "Invalid credentials" in err or "authentication" in err.lower():
            hint = " Confirma que usaste uma palavra-passe de APLICAÇÃO (não a normal) e que a verificação em dois passos está ativa." if dom in ("gmail.com", "googlemail.com") else " A palavra-passe foi recusada; contas da escola/Microsoft podem bloquear apps externas."
        return {"ok": False, "error": "Não consegui ligar ao IMAP: " + err[:120] + hint}
    smtp_ok = bool((t.get("smtp") or {}).get("ok"))
    r = _ody(cookie, "POST", "/api/email/accounts", dict(cfg, name=em, from_address=em, display_name="", imap_starttls=False))
    if not r.get("ok"): return {"ok": False, "error": "Não consegui guardar: " + str(r.get("error") or r)[:100]}
    return {"ok": True, "smtp": smtp_ok}

def emails_del(cookie, j):
    i = re.sub(r"[^a-z0-9]", "", str(j.get("id") or "").lower())
    return _ody(cookie, "DELETE", "/api/email/accounts/" + i) if i else {"ok": False}


# ---- preferencias das abas (Tools) por utilizador: ordem e abas escondidas (PC e app partilham) ----
import json as _j, os as _o, re as _re
def prefs_file(base): return _o.path.join(base, "tools-prefs.json")
def prefs_get(base, u):
    try: d = _j.load(open(prefs_file(base), encoding="utf-8"))
    except Exception: d = {}
    p = d.get(u) or {}
    return {"order": p.get("order") or [], "hidden": p.get("hidden") or {}}
def prefs_set(base, u, body):
    ok = _re.compile(r"^tool-[a-z0-9-]{1,40}$")
    order = [x for x in (body.get("order") or []) if isinstance(x, str) and ok.match(x)][:80]
    hidden = {k: 1 for k in (body.get("hidden") or {}) if isinstance(k, str) and ok.match(k)}
    try: d = _j.load(open(prefs_file(base), encoding="utf-8"))
    except Exception: d = {}
    d[u] = {"order": order, "hidden": hidden}
    t = prefs_file(base) + ".tmp"
    with open(t, "w", encoding="utf-8") as f: _j.dump(d, f)
    _o.chmod(t, 0o600); _o.replace(t, prefs_file(base))
    return {"ok": True, "order": order, "hidden": hidden}

# ---------- Prompts (gerador de prompts em ingles) ----------
PROMPT_KINDS = {
    "chat": "a prompt for a general AI assistant (ChatGPT, Claude, Gemini). Structure it with: role, context, task, constraints, output format. Use clear sections.",
    "image": "a prompt for an image generator (Stable Diffusion XL / Midjourney / Gemini). One dense descriptive paragraph: subject, setting, composition, lighting, style, camera/lens, colour palette, quality tags. Also give a negative prompt.",
    "code": "a prompt for an AI coding assistant (Claude Code, Copilot, Cursor). Include: goal, tech stack, files or inputs, requirements, edge cases, acceptance criteria, what NOT to change.",
    "video": "a prompt for an AI video generator (Veo, Sora, Runway). Describe: subject, action over time, camera movement, shot type, setting, lighting, mood, duration and style.",
    "system": "a system prompt for a custom AI agent or GPT. Include: identity, goals, tone, rules, what to refuse, tools usage, output format, and 2 short example exchanges.",
    "music": "a prompt for an AI music generator (Suno, Udio). Include: genre, mood, tempo/BPM, instruments, vocal style, song structure, and lyrics themes.",
}

def _bridge_key():
    from kitconfig import secret_file
    try:
        for l in open(secret_file("bridge")):
            for k in ("BRIDGE_API_KEY=", "API_KEY=", "BRIDGE_TOKEN="):
                if l.startswith(k): return l.split("=", 1)[1].strip().strip("'\"")
    except OSError:
        pass
    return ""

def _haiku(system, user, timeout=60):
    msg = (system + "\nDo not use any tools. Answer directly with the JSON only.\n\nUSER REQUEST:\n<<<\n" + user + "\n>>>")
    body = {"model": "claude-code-haiku", "messages": [{"role": "user", "content": msg}]}
    rq = urllib.request.Request("http://127.0.0.1:8787/v1/chat/completions", json.dumps(body).encode(),
                                {"Content-Type": "application/json", "Authorization": "Bearer " + _bridge_key()})
    out = json.load(urllib.request.urlopen(rq, timeout=timeout))["choices"][0]["message"]["content"]
    return out[out.find("{"): out.rfind("}") + 1]

def prompt_gen(j):
    what = str(j.get("text") or "").strip()[:3000]
    if not what: raise ValueError("escreve o que queres")
    kind = j.get("kind") if j.get("kind") in PROMPT_KINDS else "chat"
    language = "European Portuguese" if j.get("language") == "pt" else "English"
    detail = "concise (under 120 words)" if j.get("detail") == "short" else "detailed and thorough"
    sysm = ("You are an expert prompt engineer. The user describes, usually in Portuguese, what they want an AI to do. "
            f"Write {PROMPT_KINDS[kind]} The prompt must be in {language}, {detail}, ready to copy and paste, and must not invent personal facts; "
            "use [placeholders in brackets] for details the user did not give. "
            "Then judge what IMPORTANT information is missing for a good result (audience, goal, format, length, style, platform, key facts...). "
            "Only list things that really change the result; if nothing important is missing, return an empty list. "
            "Reply ONLY with JSON: {\"prompt\": \"the requested prompt\", \"negative\": \"negative prompt (only for image/video, else empty)\", "
            "\"missing\": [\"short question in European Portuguese about each important missing detail (max 5)\"], "
            "\"tips\": \"1 short tip in European Portuguese\"}.")
    engine = "Groq"
    try:
        r = json.loads(study.ai(sysm, what, js=True))
    except Exception:
        engine = "Claude Haiku (reserva)"
        r = json.loads(_haiku(sysm, what))
    miss = [str(x).strip()[:200] for x in (r.get("missing") or []) if str(x).strip()][:5]
    return {"prompt": str(r.get("prompt", "")).strip()[:6000], "negative": str(r.get("negative", "")).strip()[:1500] if kind in ("image", "video") else "",
            "missing": miss, "tips": str(r.get("tips", "")).strip()[:500], "engine": engine}

PROMPT = """<h1>Instruções para IA</h1><p class='mut'>Diz o que queres, em português, e eu escrevo uma instrução pronta a colar no ChatGPT, Claude, Gemini, gerador de imagens, vídeo ou música.</p>
<div class='card'><select id='k'><option value='chat'>Assistente (ChatGPT/Claude/Gemini)</option><option value='image'>Imagem</option><option value='code'>Código</option>
<option value='video'>Vídeo</option><option value='music'>Música</option><option value='system'>Agente / system prompt</option></select>
<label><span>Idioma</span> <select id='pl'><option value='en'>Inglês</option><option value='pt'>Português</option></select></label> <select id='dt'><option value=''>detalhado</option><option value='short'>curto</option></select>
<textarea id='tx' placeholder='ex: uma imagem de um gato astronauta em Lisboa ao pôr do sol, estilo aguarela'></textarea>
<div id='exs' class='mut' style='margin-top:6px;display:flex;gap:6px;flex-wrap:wrap;align-items:center'></div>
<p><button onclick='go(this)'>Gerar prompt</button> <span id='st' class='mut'></span></p></div>
<div id='out' class='card' style='display:none;margin-top:10px'><b>Prompt</b><textarea id='pr' style='min-height:200px;margin-top:6px'></textarea>
<p><button type='button' onclick='cp("pr",this)'>Copiar instrução</button> <button type='button' onclick='sh()'>Partilhar</button></p>
<div id='ngw' style='display:none'><b>Elementos a excluir</b><textarea id='ng' style='min-height:70px;margin-top:6px'></textarea><p><button type='button' onclick='cp("ng",this)'>Copiar exclusões</button></p></div>
<div id='ms' style='display:none;margin-top:8px;padding:8px 10px;border-left:3px solid #d9a441;background:rgba(217,164,65,.08)'><b>⚠ Falta informação importante</b><ul id='msl' style='margin:6px 0 4px 18px;padding:0'></ul><span class='mut'>Acrescenta estes detalhes ao pedido e gera outra vez, ou preenche os [campos] no prompt.</span></div>
<div class='mut' id='tp'></div></div>
<div id='hw' style='margin-top:14px'></div>
<script>
const $=id=>document.getElementById(id);const HK='kit-prompt-hist';
function hist(){try{return JSON.parse(localStorage.getItem(HK)||'[]')}catch(e){return[]}}
function drawH(){const h=hist();$('hw').innerHTML=h.length?'<h2 style="display:flex;justify-content:space-between;align-items:center"><span>Recentes</span> <button type="button" class="xs" onclick="localStorage.removeItem(HK);drawH()">Limpar</button></h2>':'';h.forEach((x,i)=>{const d=document.createElement('div');d.className='card';d.style.margin='6px 0';d.style.cursor='pointer';
d.textContent=x.q.slice(0,90);d.title='abrir';d.onclick=()=>{$('tx').value=x.q;$('k').value=x.k;show(x.r,x.k)};$('hw').appendChild(d)})}
function show(r,k){$('out').style.display='';$('pr').value=r.prompt||'';$('ng').value=r.negative||'';$('ngw').style.display=r.negative?'':'none';const m=r.missing||[];$('ms').style.display=m.length?'':'none';$('msl').innerHTML='';m.forEach(q=>{const li=document.createElement('li');li.textContent=q;$('msl').appendChild(li)});$('tp').textContent=(r.tips?('Dica:'+' '+r.tips+' '):'')+(r.engine?('· '+r.engine):'')}
async function go(b){const t=$('tx').value.trim();if(!t){$('st').textContent='Escreve o que queres.';return}b.disabled=true;$('st').textContent='A escrever…';
try{const r=await (await fetch('/finance/prompt/gen',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:t,kind:$('k').value,detail:$('dt').value,language:$('pl').value})})).json();
if(r.error){$('st').textContent=r.error}else{$('st').textContent='';show(r,$('k').value);const h=hist();h.unshift({q:t,k:$('k').value,r:r});localStorage.setItem(HK,JSON.stringify(h.slice(0,12)));drawH()}}
catch(e){$('st').textContent='Erro. Tenta outra vez.'}b.disabled=false}
async function cp(id,b){const v=$(id).value;try{await navigator.clipboard.writeText(v)}catch(e){$(id).select();document.execCommand('copy')}const o=b.textContent;b.textContent='Copiado ✓';setTimeout(()=>b.textContent=o,1500)}
function sh(){const v=$('pr').value;try{if(window.parent&&window.parent.OdysseusNative&&window.parent.OdysseusNative.shareText){window.parent.OdysseusNative.shareText('Prompt',v);return}}catch(e){}
if(navigator.share)navigator.share({text:v}).catch(()=>{});else cp('pr',document.querySelector('[onclick="sh()"]'))}
const EX={chat:['Um plano de estudo de 4 semanas para o exame de matemática, com revisões diárias.','Uma resposta a um cliente que pediu reembolso fora do prazo, com empatia e sem prometer nada.'],
image:['Um gato astronauta a olhar para Lisboa ao pôr do sol, estilo aguarela.'],
code:['Uma API em Python que devolve a previsão do tempo a partir de um código postal, com testes.'],
video:['Um drone a sobrevoar a Ribeira do Porto ao amanhecer, movimento lento e suave.'],
system:['Um assistente de receitas que só sugere pratos com os ingredientes que a pessoa tem em casa.'],
music:['Fado urbano com piano e guitarra portuguesa, melancólico, cerca de 80 BPM.']};
function exs(){const w=$('exs'),L=EX[$('k').value]||[];w.innerHTML=L.length?'<span>Exemplos:</span>':'';
 L.forEach(t=>{const b=document.createElement('button');b.type='button';b.className='xs';b.style.fontSize='12px';b.textContent=t;b.onclick=()=>{$('tx').value=t;$('tx').focus()};w.appendChild(b)})}
$('k').addEventListener('change',exs);exs();
drawH();
</script>"""
