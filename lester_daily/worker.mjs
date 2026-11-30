const encoder=new TextEncoder(),repo='rogovvlad960-oss/gta6';
const b64=bytes=>btoa(String.fromCharCode(...new Uint8Array(bytes)));
const un64=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
async function key(env){return crypto.subtle.importKey('raw',await crypto.subtle.digest('SHA-256',encoder.encode('Lester review v1\0'+env.TELEGRAM_BOT_TOKEN)),'AES-GCM',false,['encrypt','decrypt']);}
async function seal(env,data){const nonce=crypto.getRandomValues(new Uint8Array(12));return {nonce:b64(nonce),data:b64(await crypto.subtle.encrypt({name:'AES-GCM',iv:nonce,additionalData:encoder.encode('lester-review')},await key(env),encoder.encode(JSON.stringify(data))))};}
async function open(env,data){return JSON.parse(new TextDecoder().decode(await crypto.subtle.decrypt({name:'AES-GCM',iv:un64(data.nonce),additionalData:encoder.encode('lester-review')},await key(env),un64(data.data))));}
async function gh(env,path,body){return fetch('https://api.github.com/repos/'+repo+'/'+path,{method:body?'POST':'GET',headers:{'Authorization':'Bearer '+env.GITHUB_DISPATCH_TOKEN,'Content-Type':'application/json','User-Agent':'LesterReview','Accept':'application/vnd.github+json'},body:body?JSON.stringify(body):undefined});}
async function tg(env,method,body){return fetch('https://api.telegram.org/bot'+env.TELEGRAM_BOT_TOKEN+'/'+method,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});}
async function dispatch(env,operation,event){const r=await gh(env,'actions/workflows/lester-daily.yml/dispatches',{ref:'main',inputs:{operation,event:event?b64(encoder.encode(JSON.stringify(await seal(env,event)))):''}});if(r.status!==204)throw Error('review_dispatch_failed');}
let cached=null,cachedAt=0;
async function reviewers(env){if(cached&&Date.now()-cachedAt<30000)return cached;const r=await gh(env,'contents/review-control.json?ref=newsroom-state');if(!r.ok)throw Error('review_state_unavailable');const d=await r.json();cached=await open(env,JSON.parse(new TextDecoder().decode(un64(d.content.replace(/\s/g,'')))));cachedAt=Date.now();return cached;}
const hex=b=>Array.from(new Uint8Array(b),v=>v.toString(16).padStart(2,'0')).join('');
async function signature(env,text){const k=await crypto.subtle.importKey('raw',encoder.encode(env.TELEGRAM_BOT_TOKEN),{name:'HMAC',hash:'SHA-256'},false,['sign']);return hex(await crypto.subtle.sign('HMAC',k,encoder.encode(text)));}
async function provider(request,env){
 const u=new URL(request.url),path=u.pathname.slice('/provider'.length),stamp=request.headers.get('X-Lester-Time')||'',idem=request.headers.get('Idempotency-Key')||'';
 if(!/^\/v3\/(?:users\/me|voices\/speech|videos(?:\/[a-f0-9]+)?|lipsyncs(?:\/[a-f0-9]+)?|assets\/(?:direct-uploads|[a-f0-9]+\/complete))$/.test(path))return new Response('path_rejected',{status:403});
 if(Math.abs(Date.now()/1000-Number(stamp))>120)return new Response('expired',{status:403});
 const raw=request.method==='GET'?'':await request.text();if(raw.length>50000)return new Response('too_large',{status:413});
 const digest=hex(await crypto.subtle.digest('SHA-256',encoder.encode(raw))),expected=await signature(env,request.method+'\n'+path+'\n'+stamp+'\n'+digest+'\n'+idem);
 if(request.headers.get('X-Lester-Signature')!==expected)return new Response('unauthorized',{status:403});
 const r=await fetch('https://api.heygen.com'+path,{method:request.method,headers:{'User-Agent':'curl/8.5.0','X-Api-Key':env.HEYGEN_API_KEY,'Content-Type':'application/json',...(idem?{'Idempotency-Key':idem}:{})},body:request.method==='GET'?undefined:raw});const data=await r.text();
 if(path==='/v3/users/me'&&r.ok){const d=JSON.parse(data);return Response.json({data:{wallet:d.data.wallet}});}
 return new Response(data,{status:r.status,headers:{'Content-Type':'application/json'}});
}
export default {
 async fetch(request,env,ctx){
  try{
   const url=new URL(request.url);
   if(url.pathname.startsWith('/provider/'))return await provider(request,env);
   if(request.method==='GET')return Response.json({service:'Lester private video approvals',daily_hour_moscow:12,approval_required:true});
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
