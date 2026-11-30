"""Import one owner-requested, rendered MP4 into the private approval queue; never generates or publishes."""
import hashlib,json,os,re,uuid
from urllib.parse import urlparse
from newsroom_private import engine as e,monitor as m
from newsroom_private.bot_emoji import verify_returned
from delivery_tools.review_file import prepare_review_caption
from lester_daily.control import Store,buttons,say,disable_buttons

def main():
 q=json.loads(os.environ['REVIEW_MANIFEST']);u=urlparse(q['url'])
 if u.scheme!='https'or u.hostname!='resource2.heygen.ai'or not u.path.startswith('/video/'):raise RuntimeError('untrusted_asset')
 if not re.fullmatch('[a-f0-9]{64}',q['sha256'])or not re.fullmatch('[A-Za-z0-9._-]+\.mp4',q['filename']):raise RuntimeError('invalid_metadata')
 s=Store();s.load();key='manual'+q['sha256'][:14]
 if key in s.data['drafts']:
  print(json.dumps({'existing':True,'status':s.data['drafts'][key]['status'],'messages':s.data['drafts'][key].get('messages',[])}));return
 blob=e.request(q['url'],limit=49_000_000)
 if hashlib.sha256(blob).hexdigest()!=q['sha256']:raise RuntimeError('hash_mismatch')
 text,entities=prepare_review_caption(q['caption'],'html')
 d={'id':key,'version':1,'status':'review','format':'external_remotion','sha256':q['sha256'],'bytes':len(blob),'caption':text,'entities':entities,'spent_usd':q['spent_usd'],'asset_url':q['url'],'messages':[],'feedback':[],'created_at':e.stamp(),'source_ids':[]}
 # Persist a marker before the first send: uncertain delivery is never automatically repeated.
 s.data['drafts'][key]={**d,'status':'delivery_pending'};s.save();owner=s.data['owner_id'];b='review'+uuid.uuid4().hex;parts=[]
 for k,v in [('chat_id',str(owner)),('caption',text),('caption_entities',json.dumps(entities,ensure_ascii=False)),('reply_markup',json.dumps(buttons(d))),('disable_content_type_detection','true')]:parts.append((f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n').encode())
 parts.extend([(f'--{b}\r\nContent-Disposition: form-data; name="document"; filename="{q["filename"]}"\r\nContent-Type: application/octet-stream\r\n\r\n').encode(),blob,f'\r\n--{b}--\r\n'.encode()]);r=json.loads(e.request('https://api.telegram.org/bot'+os.environ['TELEGRAM_BOT_TOKEN']+'/sendDocument',b''.join(parts),{'Content-Type':'multipart/form-data; boundary='+b}))
 if not r.get('ok'):raise RuntimeError('telegram_rejected')
 a=r['result'];assert a['chat']['id']==owner and a['chat']['type']=='private'and a['document']['file_size']==len(blob)and 'video'not in a;verify_returned(a,entities)
 d['file_id']=a['document']['file_id'];d['messages']=[{'chat_id':owner,'message_id':a['message_id']}];s.data['drafts'][key]=d
 if q['spent_usd']>0:s.data['costs'].append({'day':q['day'],'at':e.stamp(),'usd':q['spent_usd'],'draft':key})
 previous=s.data['drafts'].get(q.get('supersedes',''))
 if previous and previous['id']!=key and previous['status']in('review','revision_requested'):
  previous['status']='superseded';previous['superseded_by']=key;s.save();disable_buttons(previous)
 s.save()
 reference=float(q.get('reference_generation_cost_usd',q['spent_usd']));count=int(q['balance_usd']/reference)if reference>0 else 0
 cost_line=(f"Правка монтажа: ${q['spent_usd']:.2f}\nИсходная генерация: ${reference:.2f}"if q['spent_usd']==0 else f"На этот ролик: ${q['spent_usd']:.2f}")
 report=cost_line+f"\nБаланс HeyGen: ${q['balance_usd']:.2f}\nПримерно {count} похожий ролик при цене ${reference:.2f}. Это оценка, стоимость зависит от длительности.\nПубликация только кнопкой «Выложить»."
 say(owner,report)
 for cid in s.data['reviewers']:
  if cid==owner:continue
  rr=m.telegram('sendDocument',{'chat_id':cid,'document':d['file_id'],'caption':text,'caption_entities':entities,'reply_markup':buttons(d)})
  if rr.get('ok'):d['messages'].append({'chat_id':cid,'message_id':rr['result']['message_id']});s.save();say(cid,report)
 print(json.dumps({'document_verified':True,'caption_verified':True,'private_only':True,'messages':d['messages'],'friend_joined':bool(s.data.get('friend_id'))}))
if __name__=='__main__':main()
