import assert from 'node:assert/strict';
import {applyUpdate} from '../../extension/updater.js';
const manifest={key:'test',version:'0.13.7',manifest_version:3};
const files=['manifest.json','a.js','b.js','c.js','d.js','locale.json'];
const base='https://example.test';
let active=0, peak=0, bad=true, reload=false;
const written=[];
const dir={queryPermission:async()=>'granted',getFileHandle:async f=>({
 getFile:async()=>new Blob([JSON.stringify(manifest)]),
 createWritable:async()=>({write:async()=>written.push(f),close:async()=>{}})
})};
function result(value){const req={result:value};queueMicrotask(()=>req.onsuccess());return req}
globalThis.indexedDB={open:()=>result({transaction:()=>({objectStore:()=>({get:()=>result(dir)})})})};
globalThis.chrome={storage:{local:{get:async()=>({url:base,token:crypto.randomUUID()}),set:async()=>{}}},runtime:{getManifest:()=>manifest,reload:()=>reload=true}};
globalThis.fetch=async url=>{
 peak=Math.max(peak,++active);
 await new Promise(resolve=>setTimeout(resolve,20));
 active--;
 return String(url).endsWith('locale.json')&&bad?new Response('{'):Response.json(manifest)
};
const m={base,files,version:manifest.version};
await assert.rejects(applyUpdate(m,false),SyntaxError);
assert.deepEqual(written,[]);
assert.equal(reload,false);
bad=false;
await applyUpdate(m,false);
assert.equal(peak,4);
assert.deepEqual(written,[...files.slice(1),files[0]]);
assert.equal(reload,true);
console.log('PASS four concurrent downloads, invalid JSON prevented writes, manifest last');
