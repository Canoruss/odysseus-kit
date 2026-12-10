"""Aba Estado: uso dos modelos (todos) + estado do servidor e atividade recente (só admin). PT-PT / EN. Auto-refresh 30 s.
Topo: resumo (tudo operacional / atenção) com KPIs; admin ve tambem o estado dos servicos locais (ping HTTP, tempo de resposta)."""
import html, re, subprocess, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
import usage

import sys as _s, os as _o
_s.path.insert(0, _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), ".."))
from kitconfig import get

# servicos locais verificados pelo admin (nome, porta). Qualquer resposta HTTP conta como "no ar".
# Extra em config.json: "status_probes": [["Ponte Claude", 8787], ...]
PROBES = [("Odysseus", int(get("odysseus_port", 7860))), ("Finanças", int(get("hub_port", 8792)))]
try: PROBES += [(str(n), int(p)) for n, p in (get("status_probes", []) or [])]
except (TypeError, ValueError): pass

def _sh(c):
    try: return subprocess.run(c, shell=True, capture_output=True, text=True, timeout=8).stdout.strip()
    except Exception: return ""

def _probe(item):
    name, port = item
    t0 = time.time()
    try:
        urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d/" % port, headers={"User-Agent": "estado/1.0"}), timeout=2.5).read(64)
        return name, port, True, int((time.time() - t0) * 1000), ""
    except urllib.error.HTTPError as e:       # o servico respondeu (ex: 401/404): esta no ar
        return name, port, True, int((time.time() - t0) * 1000), str(e.code)
    except Exception as e:
        return name, port, False, 0, str(e)[:40]

def probes():
    with ThreadPoolExecutor(len(PROBES)) as ex:
        return list(ex.map(_probe, PROBES))

def _containers():
    rows = []
    for l in _sh("docker ps -a --format '{{.Names}}|{{.Status}}' | sort").splitlines():
        if "|" in l: rows.append(tuple(l.split("|", 1)))
    return rows

def _ok_container(status):
    s = status.lower()
    return s.startswith("up") and "unhealthy" not in s and "restarting" not in s

_LBL_EN = {"Sessão (5 h)": "Session (5 h)", "Semana · todos": "Week · all", "Pedidos/dia": "Requests/day", "Caracteres/mês": "Characters/month",
           "Consultas/mês": "Lookups/month", "limite atingido": "limit reached", "indisponível": "unavailable",
           "o plano grátis não tem API de uso": "the free plan has no usage API"}
_DIAS_EN = {"seg": "Mon", "ter": "Tue", "qua": "Wed", "qui": "Thu", "sex": "Fri", "sáb": "Sat", "dom": "Sun"}
def _loc(t, en):
    """Textos do usage.py (PT) para a página em inglês: rótulos, dias, 'às HH:MM', contagens."""
    if not en or not t: return t
    if t in _LBL_EN: return _LBL_EN[t]
    if t == "Finanças": return "Finance"
    m = re.fullmatch(r"Ponte (.+)", t)
    if m: return "Bridge " + m.group(1)
    m = re.fullmatch(r"Janela \((\d+) h\)", t)
    if m: return "Window (%s h)" % m.group(1)
    m = re.fullmatch(r"Semana · (.+)", t)
    if m: return "Week · " + m.group(1)
    m = re.fullmatch(r"(\d+) mil de (\d+) mil", t)
    if m: return "%sk of %sk" % (m.group(1), m.group(2))
    m = re.fullmatch(r"(\d+) de (\d+) livres", t)
    if m: return "%s of %s left" % (m.group(1), m.group(2))
    m = re.fullmatch(r"às (\d\d:\d\d)", t)
    if m: return "at " + m.group(1)
    m = re.fullmatch(r"(seg|ter|qua|qui|sex|sáb|dom) (\d\d:\d\d)", t)
    if m: return _DIAS_EN[m.group(1)] + " " + m.group(2)
    return t

def _pct(v):
    try: return int(float(str(v).strip().rstrip("%")))
    except ValueError: return 0

def render(lang="pt", admin=False):
    en = lang == "en"
    T = (lambda p, e: e if en else p)
    e = html.escape
    out = ["<meta http-equiv='refresh' content='30'><style>.bar{height:6px;background:#3a3f48;border-radius:3px;overflow:hidden}.bar i{display:block;height:100%;background:#6ea5cf}.bar i.hi{background:#d9a441}.bar i.cr{background:#d9534f}.r{display:flex;justify-content:space-between;font-size:13px;margin-top:6px}small{opacity:.65}pre{white-space:pre-wrap;font-size:12px;margin:4px 0}"
           ".st-top{display:flex;gap:8px;flex-wrap:wrap;margin:6px 0 4px}.st-kpi{flex:1;min-width:96px;background:#262a31;border-radius:10px;padding:10px 8px;text-align:center}.st-kpi b{display:block;font-size:19px}.st-kpi span{font-size:11.5px;opacity:.7}"
           ".st-ban{border-radius:10px;padding:10px 12px;font-size:14px;font-weight:600;margin:6px 0}.st-ok{background:#1f4a35;color:#bff0d0}.st-warn{background:#5a4a1e;color:#ffe2a0}.st-bad{background:#5a2424;color:#ffc4c4}"
           ".st-svc{display:flex;align-items:center;gap:8px;padding:7px 0;border-bottom:1px solid #333;font-size:13px}.st-svc:last-child{border-bottom:0}.st-dot{width:10px;height:10px;border-radius:50%;flex:none}"
           ".st-ms{margin-left:auto;opacity:.7;font-size:12px;white-space:nowrap}"
           "</style>"]
    try: d = usage.get()
    except Exception: d = {"items": [], "updated": "?"}
    items = d.get("items", [])
    def pressure(item):
        return max((int(row.get("pct", 0)) for row in item.get("rows", [])), default=0)
    limits_hot = sum(1 for it in items for r in it.get("rows", []) if _pct(r.get("pct", 0)) >= 90)
    limits_err = sum(1 for it in items if it.get("error"))
    issues = []
    svc = probes() if admin else []
    down = [s for s in svc if not s[2]]
    if down: issues.append(T("%d serviço(s) em baixo" % len(down), "%d service(s) down" % len(down)))
    ctrs = _containers() if admin else []
    bad_ctr = [c for c in ctrs if not _ok_container(c[1])]
    if bad_ctr: issues.append(T("%d contentor(es) com problemas" % len(bad_ctr), "%d container(s) with problems" % len(bad_ctr)))
    if limits_hot: issues.append(T("%d limite(s) de modelo quase no fim" % limits_hot, "%d model limit(s) almost used up" % limits_hot))
    if limits_err: issues.append(T("%d fonte(s) de uso sem dados" % limits_err, "%d usage source(s) without data" % limits_err))
    if issues:
        out.append(f"<div class='st-ban {'st-bad' if down or bad_ctr else 'st-warn'}'>⚠ {e(' · '.join(issues))}</div>")
    else:
        out.append("<div class='st-ban st-ok'>✓ " + T("Tudo operacional", "All systems operational") + "</div>")
    kpis = [(len(items), T("fontes de uso", "usage sources")), (limits_hot, T("limites ≥90%", "limits ≥90%"))]
    if admin:
        kpis += [(f"{sum(1 for s in svc if s[2])}/{len(svc)}", T("serviços no ar", "services up")),
                 (f"{sum(1 for c in ctrs if _ok_container(c[1]))}/{len(ctrs)}", T("contentores ok", "containers ok"))]
    out.append("<div class='st-top'>" + "".join(f"<div class='st-kpi'><b>{e(str(v))}</b><span>{e(l)}</span></div>" for v, l in kpis) + "</div>")
    out.append(f"<h2>{T('Uso dos modelos','Model usage')} <small>{T('atualizado','updated')} {e(str(d.get('updated','')))}</small></h2>")
    for it in sorted(items, key=lambda item:(bool(item.get("error")), pressure(item)), reverse=True):
        out.append(f"<div class='box'><b>{e(it['name'])}</b>")
        if it.get("error"): out.append("<p>"+T("Dados indisponíveis","Data unavailable")+"</p>")
        for r in sorted(it.get("rows", []),key=lambda row:int(row.get("pct",0)),reverse=True):
            p = max(0, min(100, int(r.get("pct", 0)))); c = "cr" if p >= 90 else "hi" if p >= 70 else ""
            out.append(f"<div class='r'><span>{e(_loc(r['label'], en))}</span><span>{p}% · <small>{e(_loc(str(r.get('reset','')), en))}</small></span></div><div class='bar'><i class='{c}' style='width:{p}%'></i></div>")
        if it.get("note"): out.append(f"<div><small>{e(_loc(it['note'], en))}</small></div>")
        out.append("</div>")
    if admin:
        CMD = {
            "disk": "df -h / | tail -1 | awk '{print $3\" / \"$2\" (\"$5\")\"}'",
            "mem": "free -m | awk '/Mem/{printf \"%.1fG / %.1fG (%d%%)\", $3/1024, $2/1024, $3*100/$2}'",
            "swap": "free -m | awk '/Swap/{if($2>0)printf \"%.1fG / %.1fG (%d%%)\", $3/1024, $2/1024, $3*100/$2; else print \"0\"}'",
            "cpu": "a=$(awk '/^cpu /{print $2+$3+$4+$7+$8, $2+$3+$4+$5+$6+$7+$8}' /proc/stat); sleep 0.5; b=$(awk '/^cpu /{print $2+$3+$4+$7+$8, $2+$3+$4+$5+$6+$7+$8}' /proc/stat); echo $a $b | awk '{d=$4-$2; if(d>0)printf \"%d%%\", ($3-$1)*100/d; else print \"0%\"}'",
            "nproc": "nproc",
            "load": "cut -d' ' -f1-3 /proc/loadavg",
            "uptime": "uptime -p 2>/dev/null | sed 's/^up //'",
            "checks": "tail -6 ~/health-check.log",
            "post": "tail -3 ~/post-deploy.log",
            "guard": "tail -4 ~/guard-services.log",
            "bk": "ls -lh --time-style=long-iso ~/backups/images/*.tar.gz 2>/dev/null | awk '{print $6\" \"$7\"  \"$5\"  \"$8}'",
            "last": "cat ~/backups/images/.last-save",
        }
        with ThreadPoolExecutor(len(CMD)) as ex:   # em paralelo: a página não espera pela soma dos comandos
            V = dict(zip(CMD, ex.map(_sh, CMD.values())))
        disk, mem, swap = V["disk"], V["mem"], V["swap"]
        cpu = V["cpu"] + f" · {V['nproc']} cores"
        load = V["load"]
        # servicos: cor + tempo de resposta (ping HTTP local)
        srows = "".join(
            f"<div class='st-svc'><span class='st-dot' style='background:{'#5fd08a' if ok else '#e05a5a'}'></span><span>{e(_loc(n, en))} <small>:{p}</small></span>"
            f"<span class='st-ms'>{(str(ms) + ' ms') if ok else T('sem resposta', 'no response')}{(' · ' + e(code)) if ok and code else ''}</span></div>"
            for n, p, ok, ms, code in svc)
        out.append(f"<h2>{T('Serviços','Services')}</h2><div class='box'>{srows or T('Sem serviços','No services')}</div>")
        out.append(f"<h2>{T('Servidor','Server')}</h2><div class='box'><b>{T('Disco','Disk')}:</b> {e(disk)}<br><b>RAM:</b> {e(mem)}<br><b>Swap:</b> {e(swap)}<br><b>CPU:</b> {e(cpu)}<br><b>{T('Carga','Load')}:</b> {e(load)}"
                   f"<br><b>{T('Ligado há','Up for')}:</b> {e(V['uptime'] or '?')}</div>")
        crow = "".join(
            f"<tr><td>{e(a)}</td><td style='color:{'#70d080' if _ok_container(b) else '#f07070'}'>{e(b)}</td></tr>" for a, b in ctrs)
        out.append(f"<div class='box'><b>{T('Contentores','Containers')}</b><table>{crow}</table></div>")
        out.append(f"<h2>{T('Atividade recente','Recent activity')}</h2><div class='box'><b>{T('Verificações','Checks')}</b><pre>{e(V['checks'])}</pre><b>{T('Pós-deploy','Post-deploy')}</b><pre>{e(V['post'])}</pre><b>{T('Guarda de serviços','Service guard')}</b><pre>{e(V['guard'])}</pre></div>")
        out.append(f"<div class='box'><b>{T('Backup da imagem','Image backup')}</b> ({e(V['last'])})<pre>{e(V['bk'])}</pre><small>{T('Restaurar','Restore')}: gunzip -c ficheiro.tar.gz | docker load</small></div>")
    return "".join(out)
