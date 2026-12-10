"""Jogos grátis: ofertas ativas (GamerPower: Epic, Steam, GOG, itch, Prime...) + próximos grátis da Epic.
Cache 30 min (com nova tentativa em 5 min se a fonte falhar). Por conta: alertas, guardados e vistos (novo)."""
import os, json, time, html, re, urllib.request, urllib.parse, datetime
try: from kitconfig import HUB as HERE   # pasta de dados (config hub_dir)
except ImportError: HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "games-cache.json")
E = html.escape
TTL = 1800
TIMEOUT = 8   # segundos por fonte; a página não pode esperar 30 s se as fontes estiverem em baixo
FILTERS = [("", "Todos", "All"), ("epic", "Epic", "Epic"), ("steam", "Steam", "Steam"), ("gog", "GOG", "GOG"),
           ("itch", "itch.io", "itch.io"), ("prime", "Prime", "Prime"), ("android", "Android", "Android"),
           ("ending", "A terminar em breve", "Ending soon"), ("saved", "Guardados", "Saved")]
FILTER_KEYS = [f[0] for f in FILTERS]
# palavras-chave na plataforma (não no título: "Epic Mickey" não é uma loja)
KEYS = {"epic": ("epic",), "steam": ("steam",), "gog": ("gog",), "itch": ("itch",), "prime": ("prime", "amazon"), "android": ("android",)}
ALERTS = os.path.join(HERE, "games-alerts.json")
STORES = ("epic", "steam", "gog", "itch", "prime")
ITAD = "https://isthereanydeal.com/search/?q="


def _uk(u): return re.sub(r"[^a-z0-9_-]", "", str(u).lower())


def _jload(p, default):
    try: return json.load(open(p))
    except (OSError, ValueError): return default


def _jsave(p, data):
    tmp = p + ".tmp"; fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f: json.dump(data, f)
    os.replace(tmp, p)


def alerts_load(): return _jload(ALERTS, {})


def alerts_set(u, on, lang, stores=None):
    d = alerts_load(); u = _uk(u)
    old = d.get(u, {})
    st = [x for x in (stores if stores is not None else old.get("stores", list(STORES))) if x in STORES]
    d[u] = {"on": bool(on), "lang": "en" if lang == "en" else "pt", "stores": st or list(STORES)}
    _jsave(ALERTS, d)


def T(lang, pt, en): return en if lang == "en" else pt


def _get(url):
    r = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (KIT free-games)"})
    return json.load(urllib.request.urlopen(r, timeout=TIMEOUT))


def fetch():
    c = _jload(CACHE, {})
    if time.time() - c.get("ts", 0) < TTL and c.get("now") is not None: return c
    out = {"ts": time.time(), "now": c.get("now", []), "next": c.get("next", [])}
    ok = False
    try:
        out["now"] = [{k: g.get(k, "") for k in ("id", "title", "worth", "platforms", "end_date", "thumbnail", "open_giveaway_url", "type")}
                      for g in _get("https://www.gamerpower.com/api/giveaways?type=game&sort-by=popularity")]
        ok = True
    except Exception: pass
    try:
        el = _get("https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions?locale=en-US&country=PT&allowCountries=PT")["data"]["Catalog"]["searchStore"]["elements"]
        nx = []
        for e in el:
            for blk in ((e.get("promotions") or {}).get("upcomingPromotionalOffers") or []):
                for o in blk.get("promotionalOffers", []):
                    if o.get("discountSetting", {}).get("discountPercentage") == 0:
                        slug = e.get("productSlug") or e.get("urlSlug") or ""
                        nx.append({"title": e["title"], "start": o["startDate"][:10], "slug": slug.split("/")[0]})
        out["next"] = sorted(nx, key=lambda x: x["start"]); ok = True
    except Exception: pass
    if not ok: out["ts"] = time.time() - TTL + 300   # falhou: tenta outra vez daqui a 5 min, mantém o que havia
    try: _jsave(CACHE, out)
    except OSError: pass
    return out


def _ok(u): return u if re.match(r"https://", u or "") else "#"


def _end_key(g):
    try: return datetime.date.fromisoformat((g.get("end_date") or "")[:10]).isoformat()
    except ValueError: return "9999-12-31"


def saved_load(u): return _jload(os.path.join(HERE, "games-saved-%s.json" % _uk(u)), [])


def seen_load(u): return [str(x) for x in _jload(os.path.join(HERE, "games-seen-%s.json" % _uk(u)), [])]


def save_action(u, f):
    """Guardar/retirar um jogo da lista 'Guardados' (POST /games/save com id e title)."""
    p = os.path.join(HERE, "games-saved-%s.json" % _uk(u)); s = saved_load(u); gid = str(f.get("id") or "")[:40]
    if not gid: return
    if any(x["id"] == gid for x in s): s = [x for x in s if x["id"] != gid]
    elif len(s) < 200:
        s.append({"id": gid, "title": str(f.get("title") or "")[:120], "url": _ok(f.get("url") or "")})
    _jsave(p, s)


def back_url(f):
    """Volta ao filtro de onde veio o ♡ (campo oculto 'p')."""
    p = str((f or {}).get("p") or "")
    return "/finance/games?p=" + p if p and p in FILTER_KEYS else "/finance/games"


def _dl(g, today):
    try: return (datetime.date.fromisoformat((g.get("end_date") or "")[:10]) - today).days
    except ValueError: return None


def _endtext(end, lang, today):
    """Texto do fim da oferta e se é urgente (termina hoje/amanhã)."""
    endt = T(lang, "sem data de fim", "no end date") if end in ("", "N/A") else T(lang, "até ", "until ") + end[:10]
    try:
        dl = (datetime.date.fromisoformat(end[:10]) - today).days
        if dl == 0: return T(lang, "Termina hoje", "Ends today"), True
        if dl == 1: return T(lang, "Termina amanhã", "Ends tomorrow"), True
        if 0 < dl <= 6 - today.weekday(): endt = T(lang, "Termina esta semana · ", "Ends this week · ") + end[:10]
    except ValueError: pass
    return endt, False


def render(flt, lang, user=""):
    d = fetch(); uk = _uk(user); _a = alerts_load().get(uk, {}); on = _a.get("on", False); _sel = _a.get("stores", list(STORES))
    flt = flt if flt in FILTER_KEYS else ""
    saved = saved_load(user); saved_ids = {x["id"] for x in saved}
    seen_l = seen_load(user); first = not seen_l; uk = _uk(user)
    today = datetime.date.today(); week_end = today + datetime.timedelta(days=6 - today.weekday())
    cur = [str(g.get("id") or "") for g in d["now"]]; cur_set = {x for x in cur if x}
    merged = [x for x in seen_l if x not in cur_set] + [x for x in dict.fromkeys(cur) if x]   # ids da oferta atual ficam no fim (não se perdem no corte)
    if merged != seen_l:
        try: _jsave(os.path.join(HERE, "games-seen-%s.json" % uk), merged[-500:])
        except OSError: pass
    seen = set(seen_l)
    items = list(d["now"])
    if flt == "saved":   # guardados que já saíram da lista aparecem no fim, marcados
        items = [g for g in items if str(g.get("id") or "") in saved_ids]
        items += [{"id": s_["id"], "title": s_.get("title", ""), "open_giveaway_url": s_.get("url", ""), "gone": True}
                  for s_ in saved if s_["id"] not in cur_set]
    cards = []
    for g in sorted(items, key=_end_key):
        gid = str(g.get("id") or ""); gone = bool(g.get("gone"))
        if flt == "ending":
            dl = _dl(g, today)
            if dl is None or not 0 <= dl <= 3: continue
        elif flt and flt != "saved":
            hay = (g.get("platforms") or "").lower()
            if not any(k in hay for k in KEYS.get(flt, (flt,))): continue
        pl = g.get("platforms") or ""; worth = g.get("worth") or ""
        if gone: endt, urgent, pl, worth = T(lang, "Já não está grátis", "No longer free"), False, "", ""
        else: endt, urgent = _endtext(g.get("end_date") or "", lang, today)
        title = re.sub(r" ?\(.*?\) Giveaway| Giveaway", "", g.get("title") or "")
        url = _ok(g.get("open_giveaway_url"))
        isnew = bool(gid) and not gone and gid not in seen and not first
        star = "♥" if gid in saved_ids else "♡"
        thumb = _ok(g.get("thumbnail")) if g.get("thumbnail") else ""
        img = f'<img src="{E(thumb)}" alt="" loading="lazy">' if thumb else '<span class="gph"></span>'
        cards.append(
            f'<div class="gc"><a class="gm" href="{E(url)}" target="_blank" rel="noopener noreferrer">{img}<div>'
            f'<b translate="no">{E(title)}</b>'
            f'<small>{E(pl[:50])}</small>'
            f'<small class="{"hot" if urgent else ""}">{E(endt)}{" · " + E(worth) if worth and worth != "N/A" else ""}</small>'
            f'{"<em class=nw>" + E(T(lang, "Novo", "New")) + "</em>" if isnew else ""}</div></a>'
            f'<div class="gx"><form method="post" action="/finance/games/save"><input type="hidden" name="id" value="{E(gid)}">'
            f'<input type="hidden" name="title" value="{E(title)}"><input type="hidden" name="url" value="{E(url)}"><input type="hidden" name="p" value="{E(flt)}">'
            f'<button class="fav" title="{E(T(lang, "Guardar para depois", "Save for later"))}">{star}</button></form>'
            f'<a class="fav" target="_blank" rel="noopener noreferrer" href="{ITAD}{urllib.parse.quote(title)}" title="{E(T(lang, "Ver preço noutras lojas", "See prices elsewhere"))}" aria-label="{E(T(lang, "Ver preço noutras lojas", "See prices elsewhere"))}">$</a></div></div>')
    rows = "".join(cards)
    n_week = sum(1 for g in d["now"] if _end_key(g) != "9999-12-31" and today <= datetime.date.fromisoformat(_end_key(g)) <= week_end)
    kp = (f'<div class="gk"><div><b>{len(d["now"])}</b><small>{E(T(lang, "grátis agora", "free now"))}</small></div>'
          f'<div><b>{n_week}</b><small>{E(T(lang, "a terminar esta semana", "ending this week"))}</small></div>'
          f'<div><b>{len(saved)}</b><small>{E(T(lang, "guardados", "saved"))}</small></div></div>')
    chips = "".join(f'<a class="ch{" on" if k == flt else ""}" href="?p={k}">{E(T(lang, a, b))}</a>' for k, a, b in FILTERS)
    nxt = "".join(f'<li><b translate="no">{E(n["title"])}</b> — {E(T(lang, "a partir de ", "from "))}{E(n["start"])}</li>' for n in d["next"][:8])
    age = int((time.time() - d["ts"]) / 60)
    if flt == "saved": em = T(lang, "Ainda não guardaste nenhum jogo. Toca no ♡ para guardar.", "You have not saved any game yet. Tap ♡ to save.")
    elif flt == "ending": em = T(lang, "Nenhum jogo grátis termina nos próximos 3 dias.", "No free game ends in the next 3 days.")
    else: em = T(lang, "Nada aqui agora. Experimenta outra loja ou volta mais tarde.", "Nothing here right now. Try another store or come back later.")
    empty = "" if rows else f'<p class="emp">{E(em)}</p>'
    msg = T(lang, "Escolhe pelo menos uma loja.", "Pick at least one store.")
    guard = (f' onsubmit="if(event.submitter&&event.submitter.value===&#39;1&#39;&&!this.querySelector(&#39;input:checked&#39;)){{alert({E(json.dumps(msg))});return false}}"' if on else "")
    box = (f'<form method="post" action="/finance/games/alerts" class="gal"{guard}'
           + ("".join(f'<label><input type="checkbox" name="store" value="{k}"{" checked" if k in _sel else ""}> {E(dict((x[0], x[1]) for x in FILTERS).get(k, k))}</label>' for k in STORES) if on else "")
           + f'<button name="on" value="1">{"🔔 " + E(T(lang, "Guardar lojas", "Save stores")) if on else "🔕 " + E(T(lang, "Avisar-me de jogos grátis novos", "Alert me about new free games"))}</button>'
           + (f'<button name="on" value="0" class="g">{E(T(lang, "Desligar avisos", "Turn alerts off"))}</button>' if on else "") + "</form>")
    return f"""<style>.gms{{max-width:720px;margin:auto}}.gms h1{{font-size:1.5em}}
.gk{{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:8px 0}}.gk div{{background:#262a31;border-radius:12px;padding:10px 4px;text-align:center}}
.gk b{{display:block;font-size:1.5em}}.gk small{{color:#9aa3b2;font-size:.8em}}
.gc{{display:flex;gap:6px;align-items:center;background:#262a31;border-radius:10px;padding:8px;margin:8px 0;color:#eee}}
.gm{{display:flex;gap:10px;align-items:center;flex:1;min-width:0;color:#eee;text-decoration:none}}
.gm img{{width:112px;height:63px;object-fit:cover;border-radius:6px;background:#1d2026;flex:none}}.gm div{{display:flex;flex-direction:column;gap:2px;min-width:0}}
.gm small{{color:#9aa3b2}}.gm small.hot{{color:#ffb46b;font-weight:600}}.gm b{{word-break:break-word}}
.nw{{align-self:flex-start;background:#3c7a4b;color:#fff;font-style:normal;font-size:.75em;padding:1px 7px;border-radius:9px}}
.gx{{display:flex;flex-direction:column;gap:4px}}.gx form{{margin:0}}
.fav{{display:inline-flex;align-items:center;justify-content:center;min-width:44px;min-height:44px;border:0;border-radius:8px;background:#2a2e36;color:#e0607a !important;font-size:22px !important;font-family:system-ui,"Noto Sans Symbols2","Segoe UI Symbol",sans-serif !important;letter-spacing:0 !important;text-decoration:none;cursor:pointer;padding:0}}
.ch{{display:inline-block;padding:8px 12px;border-radius:16px;background:#2a2e36;color:#ccc;text-decoration:none;margin:2px}}.ch.on{{background:#4a7bd0;color:#fff}}
.gal{{margin:8px 0;display:flex;flex-wrap:wrap;gap:6px;align-items:center}}.gal label{{color:#ccc}}.gal button{{min-height:44px}}.gal .g{{background:#3a3f48}}
.emp{{color:#9aa3b2;text-align:center;padding:16px}}.gms ul{{padding-left:18px}}
.gph{{display:block;width:112px;height:63px;border-radius:6px;background:#1d2026;flex:none}}
.gc.gone{{opacity:.85}}
@media (max-width:420px){{.gm img,.gph{{width:84px;height:47px}}.gk b{{font-size:1.2em}}.gc{{padding:6px}}}}</style>
<div class="gms"><h1>🎮 {E(T(lang, "Jogos grátis", "Free games"))}</h1>{kp}{box}<div>{chips}</div>{"".join(cards)}{empty}
<h2>{E(T(lang, "Próximos grátis na Epic", "Coming next on Epic"))}</h2><ul>{nxt or "<li>—</li>"}</ul>
<small style="color:#7d8594">{E(T(lang, f"Atualizado há {age} min · fontes: GamerPower e Epic", f"Updated {age} min ago · sources: GamerPower and Epic"))}</small></div>"""
