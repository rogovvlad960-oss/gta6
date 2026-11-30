const encoder=new TextEncoder(),repo='rogovvlad960-oss/gta6';
const b64=bytes=>btoa(String.fromCharCode(...new Uint8Array(bytes)));
const un64=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
async function key(env){return crypto.subtle.importKey('raw',await crypto.subtle.digest('SHA-256',encoder.encode('Lester review v1\0'+env.TELEGRAM_BOT_TOKEN)),'AES-GCM',false,['encrypt','decrypt']);}
async function seal(env,data){const nonce=crypto.getRandomValues(new Uint8Array(12));return {nonce:b64(nonce),data:b64(await crypto.subtle.encrypt({name:'AES-GCM',iv:nonce,additionalData:encoder.encode('lester-review')},await key(env),encoder.encode(JSON.stringify(data))))};}
async function open(env,data){return JSON.parse(new TextDecoder().decode(await crypto.subtle.decrypt({name:'AES-GCM',iv:un64(data.nonce),additionalData:encoder.encode('lester-review')},await key(env),un64(data.data))));}
async function gh(env,path,body){
 const payload=body?{kind:'dispatch',operation:body.inputs.operation,event:body.inputs.event||''}:{kind:path.includes('runtime-credentials')?'read_runtime':'read_control',raw:path.endsWith('&raw=1')};
 if(!env.CLOCK)throw Error('dispatch_binding_missing');
 return env.CLOCK.fetch(new Request('https://clock.internal/review-dispatch',{method:'POST',headers:{'Content-Type':'application/json','X-Lester-Dispatch':env.REVIEW_DISPATCH_SECRET},body:JSON.stringify(payload)}));
}
async function tg(env,method,body){return fetch('https://api.telegram.org/bot'+env.TELEGRAM_BOT_TOKEN+'/'+method,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});}
async function dispatch(env,operation,event){const r=await gh(env,'actions/workflows/lester-daily.yml/dispatches',{ref:'main',inputs:{operation,event:event?b64(encoder.encode(JSON.stringify(await seal(env,event)))):''}});if(r.status!==204)throw Error('review_dispatch_failed');}
let runtimeCache=null,runtimeAt=0;
async function runtimeEnv(env){
 if(!runtimeCache||Date.now()-runtimeAt>60000){
  const r=await gh(env,'contents/runtime-credentials.json?ref=newsroom-state');if(!r.ok)throw Error('runtime_credentials_pending');const file=await r.json(),box=JSON.parse(new TextDecoder().decode(un64(file.content.replace(/\s/g,''))));
  const privateKey=await crypto.subtle.importKey('pkcs8',un64(env.RUNTIME_PRIVATE_KEY),{name:'RSA-OAEP',hash:'SHA-256'},false,['decrypt']);const raw=await crypto.subtle.decrypt('RSA-OAEP',privateKey,un64(box.key));const aes=await crypto.subtle.importKey('raw',raw,'AES-GCM',false,['decrypt']);runtimeCache=JSON.parse(new TextDecoder().decode(await crypto.subtle.decrypt({name:'AES-GCM',iv:un64(box.nonce),additionalData:encoder.encode('lester-runtime')},aes,un64(box.data))));runtimeAt=Date.now();
 }
 return {...env,TELEGRAM_BOT_TOKEN:runtimeCache.telegram_token,HEYGEN_API_KEY:runtimeCache.heygen_token||env.HEYGEN_API_KEY};
}
let cached=null,cachedAt=0;
async function reviewers(env){if(cached&&Date.now()-cachedAt<30000)return cached;const r=await gh(env,'contents/review-control.json?ref=newsroom-state');if(!r.ok)throw Error('review_state_unavailable');const d=await r.json();const box=d.encoding==='none'?await(await gh(env,'contents/review-control.json?ref=newsroom-state&raw=1')).json():JSON.parse(new TextDecoder().decode(un64(d.content.replace(/\s/g,''))));cached=await open(env,box);cachedAt=Date.now();return cached;}
const hex=b=>Array.from(new Uint8Array(b),v=>v.toString(16).padStart(2,'0')).join('');
async function signature(env,text){const k=await crypto.subtle.importKey('raw',encoder.encode(env.TELEGRAM_BOT_TOKEN),{name:'HMAC',hash:'SHA-256'},false,['sign']);return hex(await crypto.subtle.sign('HMAC',k,encoder.encode(text)));}
async function provider(request,env){
 const u=new URL(request.url),path=u.pathname.slice('/provider'.length),stamp=request.headers.get('X-Lester-Time')||'',idem=request.headers.get('Idempotency-Key')||'';
 if(!/^\/v3\/(?:users\/me|runtime\/assets-key|voices\/speech|videos(?:\/[a-f0-9]+)?|lipsyncs(?:\/[a-f0-9]+)?|assets\/(?:direct-uploads|[a-f0-9]+\/complete))$/.test(path))return new Response('path_rejected',{status:403});
 if(Math.abs(Date.now()/1000-Number(stamp))>120)return new Response('expired',{status:403});
 const raw=request.method==='GET'?'':await request.text();if(raw.length>50000)return new Response('too_large',{status:413});
 const digest=hex(await crypto.subtle.digest('SHA-256',encoder.encode(raw))),expected=await signature(env,request.method+'\n'+path+'\n'+stamp+'\n'+digest+'\n'+idem);
 if(request.headers.get('X-Lester-Signature')!==expected)return new Response('unauthorized',{status:403});
 if(path==='/v3/runtime/assets-key')return Response.json({data:{key:env.ASSET_ENCRYPTION_KEY}});
 if(!env.HEYGEN_API_KEY)return Response.json({error:'heygen_secret_missing'},{status:503});
 const r=await fetch('https://api.heygen.com'+path,{method:request.method,headers:{'User-Agent':'curl/8.5.0','X-Api-Key':env.HEYGEN_API_KEY,'Content-Type':'application/json',...(idem?{'Idempotency-Key':idem}:{})},body:request.method==='GET'?undefined:raw});const data=await r.text();
 if(path==='/v3/users/me'&&r.ok){const d=JSON.parse(data);return Response.json({data:{wallet:d.data.wallet}});}
 return new Response(data,{status:r.status,headers:{'Content-Type':'application/json'}});
}
export default {
 async fetch(request,env,ctx){
  try{
   const url=new URL(request.url);
   env=await runtimeEnv(env);
   if(url.pathname==='/admin/status'){
    if(request.headers.get('X-Lester-Admin')!==env.REVIEW_ADMIN_SECRET||!env.REVIEW_ADMIN_SECRET)return new Response('forbidden',{status:403});
    let state=null,balance=null,bot=null;
    try{state=await reviewers(env);}catch{}
    try{const r=await fetch('https://api.heygen.com/v3/users/me',{headers:{'User-Agent':'curl/8.5.0','X-Api-Key':env.HEYGEN_API_KEY}});if(r.ok)balance=(await r.json()).data.wallet.remaining_balance;}catch{}
    try{const r=await tg(env,'getMe',{});const d=await r.json();if(d.ok)bot=d.result.username;}catch{}
    return Response.json({configured:balance!==null&&bot==='GTA6NewsHustleBot'&&!!state,balance,bot,control_readable:!!state,friend_joined:!!state?.friend_id,drafts:state?Object.values(state.drafts).map(d=>({id:d.id,version:d.version,status:d.status,feedback:d.feedback||[]})):[]});
   }
   if(url.pathname.startsWith('/provider/'))return await provider(request,env);
   if(request.method==='GET')return Response.json({service:'Lester private video approvals',daily_hour_moscow:12,approval_required:true,setup_required:!/^[0-9]+:/.test(env.TELEGRAM_BOT_TOKEN||'')||!env.HEYGEN_API_KEY||/codex|placeholder|proxy/i.test(env.HEYGEN_API_KEY||'')});
   if(url.pathname!=='/telegram'||request.headers.get('X-Telegram-Bot-Api-Secret-Token')!==env.WEBHOOK_SECRET)return new Response('forbidden',{status:403});
   const update=await request.json(),cb=update.callback_query,m=update.message,actor=(cb||m)?.from,chat=(cb?.message||m)?.chat;
   if(!actor||chat?.type!=='private')return new Response('ok');
   const state=await reviewers(env),known=state.reviewers.includes(actor.id),join=!state.friend_id&&actor.username?.toLowerCase()===state.friend_username.toLowerCase()&&m?.text?.startsWith('/start');
   if(!known&&!join){if(cb)ctx.waitUntil(tg(env,'answerCallbackQuery',{callback_query_id:cb.id,text:'Доступ не предоставлен'}));return new Response('ok');}
   if(cb)ctx.waitUntil(tg(env,'answerCallbackQuery',{callback_query_id:cb.id,text:'Принято. Проверяю актуальную версию…'}));
   ctx.waitUntil(dispatch(env,'event',update).catch(()=>tg(env,'sendMessage',{chat_id:actor.id,text:'Не удалось передать действие обработчику. Попробуй ещё раз через минуту.'})));
   return new Response('ok');
  }catch{return new Response('review_service_error',{status:503});}
 },
 async scheduled(controller,env,ctx){ctx.waitUntil(dispatch(env,'daily').catch(()=>console.error('daily_dispatch_failed')));}
};

export {seal,open,signature};
