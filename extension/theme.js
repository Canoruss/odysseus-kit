import { t } from './i18n.js';

// Odysseus presets: background, text, surface, border, highlight.
const palettes = {
  pingo: ['#eaf4fc', '#193950', '#f8fcff', '#abc8dc', '#245f89'],
  dark: ['#282c34', '#9cdef2', '#111111', '#355a66', '#e06c75'],
  light: ['#f3f5f7', '#26313a', '#ffffff', '#cbd3da', '#b34d5c'],
  midnight: ['#0d1117', '#c9d1d9', '#161b22', '#30363d', '#f85149'],
  cyberpunk: ['#10121a', '#9bdde0', '#171a26', '#514b78', '#d45aa8'],
  retrowave: ['#1a1a2e', '#e94560', '#16213e', '#533483', '#e94560'],
  forest: ['#1b2a1b', '#a8d5a2', '#142414', '#3d6b3d', '#7cb871'],
  ocean: ['#0b1a2c', '#64d2ff', '#091422', '#1e5074', '#4facfe'],
  ume: ['#271d2b', '#f1d8e9', '#1d1721', '#66475f', '#d98bb7'],
  terminal: ['#0b1110', '#b8e6c1', '#080d0c', '#28553a', '#6bd38b'],
  organs: ['#0a0406', '#efe1c8', '#15080a', '#3a1519', '#c83240'],
  gpt: ['#212121', '#ececec', '#171717', '#424242', '#949494'],
  claude: ['#1f1e1b', '#f5f1e8', '#2b2926', '#514b43', '#d97757'],
  ryoku: ['#000000', '#cdc4ba', '#0a0a0a', '#3b3732', '#ce5e32'],
  cute: ['#fff4f7', '#63394d', '#fffafd', '#edc7d5', '#d65f88'],
  eclipse: ['#17191c', '#e8e4dc', '#0f1113', '#3c4248', '#46c2b3'],
  porcelain: ['#edf0f2', '#252a30', '#ffffff', '#c7cdd2', '#3478c9'],
  arcade: ['#15131d', '#f4e85c', '#0b1720', '#305f68', '#ff4f91'],
  blueprint: ['#10263b', '#e8f1f5', '#091a29', '#48758d', '#e6b84a'],
  monolith: ['#202020', '#d8d8d2', '#121212', '#50504b', '#b6e05c'],
  vento: ['#0d1013', '#edf1f4', '#191e23', '#48515a', '#b4cedc'],
  vidro: ['#dce5ed', '#17212b', '#f5f8fb', '#b9c7d4', '#1d3b59'],
  yoyo: ['#211f23', '#dfdbd7', '#141415', '#3e5146', '#e09d6c'],
};

const picker = document.getElementById('theme');
const names = { ocean: 'Starfield', gpt: 'GPT' };
const root = document.documentElement;
const light = new Set(['pingo','light','cute','porcelain','vidro']);

function apply(value) {
  const key = typeof value === 'string' && Object.hasOwn(palettes, value) ? value : 'ryoku';
  const [bg, ink, face, line, highlight] = palettes[key];
  root.dataset.theme = key;
  root.style.colorScheme = light.has(key) ? 'light' : 'dark';
  for (const [name, color] of Object.entries({bg, ink, face, line, highlight})) {
    if (key === 'ryoku') root.style.removeProperty('--' + name);
    else root.style.setProperty('--' + name, color);
  }
  if (picker) picker.value = key;
}

if (picker) {
  for (const key of Object.keys(palettes).sort()) {
    picker.add(new Option(names[key] || key[0].toUpperCase() + key.slice(1), key));
  }
  picker.addEventListener('change', async () => {
    const status = document.getElementById('themeStatus');
    picker.disabled = true;
    try {
      await chrome.storage.local.set({panelTheme: picker.value});
      status.textContent = t('themeSaved');
    } catch {
      picker.value = root.dataset.theme;
      status.textContent = t('themeError');
    } finally {
      picker.disabled = false;
    }
  });
}
apply('ryoku');
let changed = false;
chrome.storage.onChanged.addListener((changes, area) => {
  if (area === 'local' && changes.panelTheme) {
    changed = true;
    apply(changes.panelTheme.newValue);
  }
});
chrome.storage.local.get('panelTheme').then(({panelTheme}) => {
  if (!changed) apply(panelTheme);
}).catch(() => console.warn('Theme unavailable'));
