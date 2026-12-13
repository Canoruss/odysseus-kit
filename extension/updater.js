// Self-update: downloads the new files from the server and writes them into the user's extension folder.
import { validate, updateRequest, getCfg, isNewer } from './api.js';

const DB = 'ody-upd', ST = 'h';
function db() { return new Promise((res, rej) => { const r = indexedDB.open(DB, 1); r.onupgradeneeded = () => r.result.createObjectStore(ST); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); }); }
export async function saveHandle(h) { const d = await db(); return new Promise((res, rej) => { const q = d.transaction(ST, 'readwrite').objectStore(ST).put(h, 'dir'); q.onsuccess = res; q.onerror = () => rej(q.error); }); }
export async function getHandle() { const d = await db(); return new Promise((res) => { const q = d.transaction(ST).objectStore(ST).get('dir'); q.onsuccess = () => res(q.result || null); q.onerror = () => res(null); }); }
export async function isExtDir(h) {
  try { const f = await (await h.getFileHandle('manifest.json')).getFile(); const m = JSON.parse(await f.text()); const key = chrome.runtime.getManifest().key; return typeof key === 'string' && key.length > 0 && m.key === key; } catch { return false; }
}
// Returns {version, files} when the server has a newer version, else null.
export async function checkUpdate() {
  const c = await getCfg(); if (!c.url || !c.token) return null;
  const {base, needsOptIn} = validate(c);
  if (needsOptIn) return null;
  const m = await updateRequest(c);
  if (!/^\d{1,5}(?:\.\d{1,5}){0,3}$/.test(m?.version) || typeof m.version !== 'string'
      || !isNewer(m.version, chrome.runtime.getManifest().version)) return null;
  if (!Array.isArray(m.files) || m.files.length > 512 || !m.files.includes('manifest.json')
      || m.files.some(f => typeof f !== 'string') || new Set(m.files).size !== m.files.length) return null;
  return { base, version: m.version, files: m.files };
}
export async function canWrite(h) { return h && (await h.queryPermission({ mode: 'readwrite' })) === 'granted'; }
// Downloads everything first, then writes (manifest last) and reloads. Needs a user gesture if permission must be asked.
export async function applyUpdate(m, ask) {
  const h = await getHandle(); if (!h) throw new Error('no folder');
  if (!(await canWrite(h))) { if (!ask || (await h.requestPermission({ mode: 'readwrite' })) !== 'granted') throw new Error('permission'); }
  if (!(await isExtDir(h))) throw new Error('wrong folder');
  const c = await getCfg(), got = [];
  if (validate(c).base !== m.base) throw new Error('server changed');
  // Bound concurrency and keep all writes behind the validation barrier.
  async function download(f) {
    const blob = await updateRequest(c, f);
    if (!blob.size) throw new Error('empty update file');
    const next = f.endsWith('.json') ? JSON.parse(await blob.text()) : null;
    if (f === 'manifest.json') {
      if (next.version !== m.version || next.manifest_version !== 3 ||
          next.key !== chrome.runtime.getManifest().key) throw new Error('invalid manifest');
    }
    if (!f.endsWith('.json')) { const t = (await blob.slice(0, 40).text()).trimStart(); if (/^\{\s*"(ok|error)"/.test(t)) throw new Error(f + ' bad content'); }
    return [f, blob];
  }
  for (let i = 0; i < m.files.length; i += 4) {
    got.push(...await Promise.all(m.files.slice(i, i + 4).map(download)));
  }
  got.sort((a, b) => (a[0] === 'manifest.json') - (b[0] === 'manifest.json'));
  for (const [f, blob] of got) {
    const parts = f.split('/'); let d = h;
    for (const p of parts.slice(0, -1)) d = await d.getDirectoryHandle(p, { create: true });
    const w = await (await d.getFileHandle(parts.at(-1), { create: true })).createWritable(); await w.write(blob); await w.close();
  }
  await chrome.storage.local.set({ justUpdated: m.version });
  chrome.runtime.reload();
}
