import {setTimeout as delay} from 'node:timers/promises';
for(let n=0;n<40;n++){
 await delay(500);
 const pages=await fetch('http://127.0.0.1:19436/json/list').then(r=>r.json()).catch(()=>[]);
 if(n%5===0) console.log(pages.map(p=>[p.type,p.url.split('?')[0].slice(0,80)]));
 const page=pages.find(p=>p.webSocketDebuggerUrl && /tauri|index.html/.test(p.url)) || pages.find(p=>p.webSocketDebuggerUrl);
 if(!page) continue;
 const ws=new WebSocket(page.webSocketDebuggerUrl);
 const ok=await new Promise((resolve,reject)=>{
  const timer=setTimeout(()=>reject(Error('WebView timeout')),5000);
  ws.onopen=()=>ws.send(JSON.stringify({id:1,method:'Runtime.evaluate',params:{expression:`(()=>{
   const card=document.querySelector('button.card');
   if(document.querySelector('#addr')?.offsetWidth && document.querySelector('#vb')?.offsetWidth) return true; if (!card?.offsetWidth) return [document.readyState,document.title,document.body.innerText.slice(0,80)].join('|');
   card.click();
   return !!document.querySelector('#addr')?.offsetWidth && !!document.querySelector('#vb')?.offsetWidth;
  })()`}}));
  ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id===1){clearTimeout(timer);console.log(JSON.stringify(m).slice(0,350));resolve(m.result?.result?.value===true)}};
 });
 ws.close();
 if(ok){console.log('WebView2 home -> connection form OK');process.exit(0)}
}
throw Error('Connection form not displayed');
