import base64,hashlib,json,os,secrets
from pathlib import Path
from datetime import datetime,timezone,timedelta
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from newsroom_private import engine as e,monitor as m
ROOT=Path(__file__).parent;CONFIG=json.loads((ROOT/'config.json').read_text())
def cipher():return AESGCM(hashlib.sha256(('Lester review v1\0'+os.environ['TELEGRAM_BOT_TOKEN']).encode()).digest())
def pack(data):
 n=os.urandom(12);return {'nonce':base64.b64encode(n).decode(),'data':base64.b64encode(cipher().encrypt(n,json.dumps(data,ensure_ascii=False).encode(),b'lester-review')).decode()}
def unpack(data):return json.loads(cipher().decrypt(base64.b64decode(data['nonce']),base64.b64decode(data['data']),b'lester-review'))
class Store(e.State):
 def load(self):
  r=self.github('/contents/review-control.json?ref='+self.branch);self.sha=r['sha'];box=self.github('/contents/review-control.json?ref='+self.branch,raw=True)if r.get('encoding')=='none'else json.loads(base64.b64decode(r['content']));self.data=unpack(box);return self.data
 def save(self):
  r=self.github('/contents/review-control.json',{'message':'Update encrypted review control','branch':self.branch,'sha':self.sha,'content':base64.b64encode(json.dumps(pack(self.data)).encode()).decode()},'PUT');self.sha=r['content']['sha']
 def bootstrap(self):
  old=e.State();old.load();m.ROUTING_STATE=old;owner=m.check_recipient()
  self.data={'version':1,'owner_id':owner,'friend_username':CONFIG['friend_username'],'reviewers':[owner],'drafts':{},'days':{},'events':[],'pending_edits':{},'costs':[]}
  r=self.github('/contents/review-control.json',{'message':'Initialize encrypted owner-approved video reviews','branch':self.branch,'content':base64.b64encode(json.dumps(pack(self.data)).encode()).decode()},'PUT');self.sha=r['content']['sha']

def say(cid,text,**extra):
 r=m.telegram('sendMessage',{'chat_id':cid,'text':text,**extra})
 if not r.get('ok'):raise RuntimeError('review_message_send_failed')
 return r['result']
def balance():
 from .provider import balance as current
 return current()
def money_text(s,spent=None):
 try:b=balance()
 except Exception:return (f'Изменение баланса HeyGen за время сборки: ${spent:.2f}\n'if spent is not None else'')+'Баланс сейчас недоступен: внешний HeyGen ещё не подключён или не отвечает. Число оставшихся генераций не выдумываю.'
 costs=[x['usd']for x in s.data['costs'][-5:]if x.get('usd',0)>0];average=sum(costs)/len(costs)if costs else CONFIG['estimated_similar_video_usd'];count=int(b/average)if average>0 else 0
 return (f'Изменение баланса HeyGen за время сборки: ${spent:.2f}\n'if spent is not None else'')+f'Баланс HeyGen: ${b:.2f}\nПримерно {count} похожих роликов при цене ${average:.2f} за ролик. Это оценка; цена зависит от длительности.\nЛимит: ${CONFIG["daily_cap_usd"]:.2f}/день, до $45 за 30 дней; платные переделки отдельно.'
def buttons(d):return {'inline_keyboard':[[{'text':'Выложить','callback_data':f'rv:p:{d["id"]}:{d["version"]}'},{'text':'Переделать','callback_data':f'rv:r:{d["id"]}:{d["version"]}'}]]}
def deliver(s,d,cid):
 r=m.telegram('sendDocument',{'chat_id':cid,'document':d['file_id'],'caption':d['caption'],'caption_entities':d['entities'],'reply_markup':buttons(d)})
 if not r.get('ok')or not r['result'].get('document'):raise RuntimeError('review_document_send_failed')
 d.setdefault('messages',[]).append({'chat_id':cid,'message_id':r['result']['message_id']});s.save()
 say(cid,money_text(s,d.get('spent_usd')))
def disable_buttons(d):
 for ref in d.get('messages',[]):
  try:m.telegram('editMessageReplyMarkup',{**ref,'reply_markup':{'inline_keyboard':[]}})
  except Exception:pass

def demo_menu(s,cid):
 if cid in s.data.setdefault('demo_menus',[]):return
 say(cid,'Тест пульта согласования: эти две кнопки ничего не публикуют и не тратят деньги. Боевые кнопки будут приходить под новым MP4. Для тестовых правок нажми «Переделать (тест)».',reply_markup={'inline_keyboard':[[{'text':'Выложить (тест)','callback_data':'rv:dp:demo:1'},{'text':'Переделать (тест)','callback_data':'rv:dr:demo:1'}]]})
 s.data['demo_menus'].append(cid);s.save()

def allowed(s,uid):return uid in s.data['reviewers']
def handle(update):
 s=Store();s.load();event=update['update_id']
 source=update.get('callback_query',{}).get('message',update.get('message',{}))
 if source.get('chat',{}).get('type')!='private':return {'ignored':'private_chat_required'}
 if event in s.data['events']:return {'duplicate_event':True}
 callback=update.get('callback_query');msg=update.get('message',{});actor=(callback or msg).get('from',{});uid=actor.get('id');text=msg.get('text','').strip();cid=msg.get('chat',{}).get('id',uid)
 if text.startswith('/start')and msg.get('chat',{}).get('type')=='private'and actor.get('username','').lower()==s.data['friend_username'].lower()and not s.data.get('friend_id'):
  s.data['friend_id']=uid;s.data['reviewers'].append(uid);s.save();say(s.data['owner_id'],'Друг @'+s.data['friend_username']+' подключён к согласованию роликов.')
 if not allowed(s,uid):return {'ignored':'unapproved_sender'}
 s.data['events']=(s.data['events']+[event])[-300:];s.save()
 if callback:
  parts=callback.get('data','').split(':')
  if len(parts)!=4 or parts[0]!='rv':return {'ignored':'unknown_button'}
  _,action,key,version=parts
  if action=='dp':say(uid,'Тест публикации пройден: никаких сообщений в канал не отправлено. Для настоящего ролика нужна его актуальная кнопка «Выложить».');return {'demo_publish_verified':True}
  if action=='dr':s.data['pending_edits'][str(uid)]='demo';s.save();say(uid,'Напиши тестовую правку ответом на это сообщение: она сохранится, но платная генерация не запустится.',reply_markup={'force_reply':True});return {'demo_awaiting_edits':True}
  d=s.data['drafts'].get(key)
  if not d or str(d['version'])!=version or d['status']!='review':say(uid,'Эта версия уже устарела или обработана. Используй кнопки под последней версией.');return {'stale':True}
  if action=='r':
   d['status']='revision_requested';s.data['pending_edits'][str(uid)]=key;s.save();disable_buttons(d);say(uid,'Напиши правки ответом на это сообщение. Платную перегенерацию голоса или аватара без отдельного согласия не запускаю.',reply_markup={'force_reply':True,'selective':True});return {'awaiting_edits':True}
  if action=='p':
   d['status']='publishing';s.save();m.check_destination()
   try:
    r=m.telegram('sendDocument',{'chat_id':CONFIG['channel'],'document':d['file_id'],'caption':d['caption'],'caption_entities':m.delivery_entities(d['entities'])})
    if not r.get('ok'):raise RuntimeError('channel_publish_rejected')
    posted=r['result'];d.update(status='published',channel_message_id=posted['message_id'],published_at=e.stamp());s.save();disable_buttons(d)
   except Exception:d['status']='publication_uncertain';s.save();raise
   for reviewer in s.data['reviewers']:say(reviewer,'Ролик опубликован: https://t.me/lesterdossier/'+str(d['channel_message_id']))
   return {'published':True,'message_id':d['channel_message_id']}
  return {'ignored':'unknown_action'}
 if text.startswith('/start'):
  say(cid,'Здесь будут ролики Лестера на согласование. «Выложить» публикует одну актуальную версию в @lesterdossier, «Переделать» принимает правки. /balance — баланс и оценка оставшихся роликов.')
  pending=[d for d in s.data['drafts'].values()if d['status']=='review']
  if pending:
   d=pending[-1]
   if not any(x['chat_id']==cid for x in d.get('messages',[])):deliver(s,d,cid)
  demo_menu(s,cid)
  return {'started':True}
 if text.startswith('/balance'):say(cid,money_text(s));return {'balance_sent':True}
 key=s.data['pending_edits'].get(str(uid))
 if not key and msg.get('reply_to_message'):
  reply_id=msg['reply_to_message']['message_id']
  key=next((d['id']for d in s.data['drafts'].values()if any(x['chat_id']==cid and x['message_id']==reply_id for x in d.get('messages',[]))and d['status']in('review','revision_requested')),None)
 if text and key=='demo':
  s.data.setdefault('demo_feedback',[]).append({'from':uid,'text':text[:5000],'at':e.stamp()});s.data['pending_edits'].pop(str(uid),None);s.save();say(cid,'Тестовая правка сохранена. Никаких списаний и публикаций.');return {'demo_feedback_received':True}
 if text and key:
  d=s.data['drafts'][key];d['status']='revision_requested';d.setdefault('feedback',[]).append({'at':e.stamp(),'from':uid,'text':text[:5000]});s.data['pending_edits'].pop(str(uid),None);d['revision_pending']=True;s.save();disable_buttons(d)
  for reviewer in s.data['reviewers']:say(reviewer,'Правки к ролику сохранены. Текст/цвет/расположение можно изменить на существующих материалах. Замена озвучки или анимации потребует отдельного подтверждения стоимости.')
  return {'revision_requested':True,'draft':key}
 say(cid,'Для правок нажми «Переделать» под нужным роликом или ответь текстом на сам файл. /balance — баланс.')
 return {'help':True}
