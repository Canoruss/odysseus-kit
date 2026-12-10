"""Paginas agrupadas: Saude (Treino, Glicose, Ciclo, Sonhos) e Escrita (Compor, Prompts).
Cada separador abre a pagina original num iframe (mesma origem), carregado so quando se escolhe.
Os interruptores de Appearance (localStorage 'ody-extra-tools-hidden') escondem separadores individuais."""
import sys as _s, os as _o
_s.path.insert(0, _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), ".."))
from kitconfig import *
from kitconfig import secret_file
import html, json

def T(lang, pt, en): return en if lang == "en" else pt

# id do botao antigo (usado nos interruptores), rotulo pt, rotulo en, url, so-para-o-dono
GROUPS = {
    "health": {"title": ("Saúde", "Health"), "tabs": [
        ("tool-gym-btn", "Treino", "Workout", "/finance/gym", False),
        ("tool-glucose-btn", "Glicose", "Glucose", "/finance/glucose", True),
        ("tool-period-btn", "Ciclo menstrual", "Menstrual cycle", "/finance/period", False),
        ("tool-dreams-btn", "Sonhos", "Dreams", "/finance/dreams", False)]},
    "write": {"title": ("Escrita", "Writing"), "tabs": [
        ("tool-compose-btn", "Compor texto", "Compose", "/finance/compose", False),
        ("tool-prompt-btn", "Instruções para IA", "Prompts", "/finance/prompt", False)]},
}

def render(group, u, lang, owner_only_ok):
    g = GROUPS.get(group)
    if not g: return None
    tabs = [t for t in g["tabs"] if owner_only_ok or not t[4]]
    data = [{"id": t[0], "label": T(lang, t[1], t[2]), "url": t[3]} for t in tabs]
    title = T(lang, *g["title"])
    skip_label = T(lang, "Saltar para o conteúdo", "Skip to content")
    skip_link = f'<a class="skip" href="#fr">{skip_label}</a>' if group == "health" else ""
    return f"""<!doctype html><html lang="{'en' if lang == 'en' else 'pt-PT'}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)}</title><style>
html,body{{height:100%;margin:0}}body{{font-family:system-ui,sans-serif;background:#1d2026;color:#eee;display:flex;flex-direction:column}}
#bar{{display:flex;gap:6px;padding:8px;overflow-x:auto;border-bottom:1px solid #333;background:#21252c;flex:0 0 auto}}
#bar button{{padding:8px 14px;border-radius:999px;border:1px solid #444;background:#2a2e36;color:#eee;cursor:pointer;white-space:nowrap;font:inherit}}
#bar button.on{{background:#4a7bd0;border-color:#4a7bd0}}
[hidden]{{display:none!important}}
header{{padding:8px 12px}}h1{{font-size:1.2rem;margin:0}} label{{padding:6px 12px;min-height:32px;display:flex;align-items:center;gap:6px}}
#bar{{flex-wrap:wrap}}#bar button{{min-height:44px}}#bar button:focus-visible,input:focus-visible{{outline:3px solid #ffdc83;outline-offset:2px}}#bar button.on{{background:#224983;border-color:#aecfff;font-weight:700}}
#fr{{min-height:0;flex:1 1 auto;width:100%;border:0;background:#1d2026}}
#none{{padding:20px;color:#d4d8df}}
.skip{{position:absolute;left:8px;top:-8rem}}.skip:focus{{top:8px;z-index:1;background:#fff;color:#172131;padding:12px}}
#fr:focus-visible{{outline:3px solid #ffdc83;outline-offset:-3px}}
</style></head><body>{skip_link}{('<header><h1>' + title + '</h1></header>') if group == 'health' else ''}<nav id="bar" aria-label="{html.escape(title)}"></nav>{('<label><input id="remember" type="checkbox" checked> ' + T(lang, "Lembrar o último separador neste dispositivo", "Remember the last tab on this device") + '</label>') if group == 'health' else ''}<iframe tabindex="0" id="fr" title="{html.escape(title)}"></iframe><div id="none" hidden>{T(lang, "Os separadores estão ocultos. Podes ativá-los nas definições de aparência.", "All tabs are hidden in Appearance.")}</div>
<script>
const TABS={json.dumps(data, ensure_ascii=False)},KEY='grp-{group}';
let hid={{}};try{{hid=JSON.parse(localStorage.getItem('ody-extra-tools-hidden')||'{{}}')}}catch(e){{}}
const vis=TABS.filter(t=>!(hid && hid[t.id])),bar=document.getElementById('bar'),fr=document.getElementById('fr');
const remember=document.getElementById('remember');
const slug = tab => tab.url.split('/').pop();
const skip = document.querySelector('.skip');
if (skip) skip.onclick = event => {{ event.preventDefault(); fr.focus(); }};
if(remember){{try{{remember.checked=localStorage.getItem(KEY+'-remember')!=='0'}}catch(e){{}}
remember.onchange=()=>{{try{{localStorage.setItem(KEY+'-remember',remember.checked?'1':'0');if(remember.checked && vis[active])localStorage.setItem(KEY,vis[active].id)}}catch(e){{}}}}}}
let active=-1;
// Keep the embedded form intact when its navigation button is pressed again.
function pick(i, updateLink=false){{const t=vis[i];if(!t || i===active)return;active=i;
if (remember && updateLink) history.pushState(null, '', '#' + slug(t));
fr.src=t.url;fr.title=t.label;document.title={json.dumps(title)}+' · '+t.label;try{{const h=parent.document.querySelector('.ody-frame-title');if(h)h.textContent=document.title}}catch(e){{}}[...bar.children].forEach((b,j)=>{{b.classList.toggle('on',j===i);b.setAttribute('aria-pressed',String(j===i))}});try{{if(!remember || remember.checked)localStorage.setItem(KEY,t.id)}}catch(e){{}}}}
if(!vis.length){{if(skip)skip.hidden=true;bar.hidden=true;if(remember)remember.parentElement.hidden=true;fr.hidden=true;document.getElementById('none').hidden=false}}
else{{const buttons=document.createDocumentFragment();vis.forEach((t,i)=>{{const b=document.createElement('button');b.type='button';b.textContent=t.label;b.onclick=()=>pick(i,true);buttons.appendChild(b)}});bar.appendChild(buttons);
let s=0;try{{const k=localStorage.getItem(KEY);const j=vis.findIndex(t=>t.id===k);if(j>=0 && (!remember || remember.checked))s=j}}catch(e){{}}
function openLocation() {{
    // Resolve links only against the sections visible to this account.
    const linked = remember ? vis.findIndex(tab => slug(tab) === location.hash.slice(1)) : -1;
    pick(linked >= 0 ? linked : s);
}}
if (remember) window.addEventListener('hashchange', openLocation);
openLocation();}}
</script></body></html>"""
