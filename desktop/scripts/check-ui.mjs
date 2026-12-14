import {setTimeout as delay} from 'node:timers/promises';
for(let n=0;n<40;n++){
 await delay(500);
 const pages=await fetch('http://127.0.0.1:19436/json/list').then(r=>r.json()).catch(()=>[]);
 const page=pages.find(p=>p.type==='page' && p.url.includes('tauri.localhost'));
 if(!page) continue;
 const ws=new WebSocket(page.webSocketDebuggerUrl);
 const ok=await new Promise((resolve,reject)=>{
  const timer=setTimeout(()=>reject(Error('WebView timeout')),5000);
  ws.onopen=()=>ws.send(JSON.stringify({id:1,method:'Runtime.evaluate',params:{expression:`(()=>{
   const card=document.querySelector('button.card');
   if (!card?.offsetWidth) return false;
   card.click();
   return !!document.querySelector('#addr')?.offsetWidth && !!document.querySelector('#vb')?.offsetWidth;
  })()`}}));
  ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id===1){clearTimeout(timer);resolve(m.result?.result?.value)}};
 });
 ws.close();
 if(ok){console.log('WebView2 home -> connection form OK');process.exit(0)}
}
throw Error('Connection form not displayed');
