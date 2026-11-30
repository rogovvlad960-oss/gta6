"""Initialize review state using the real Telegram credential inside Actions."""
import base64,json,os
from .control import Store,CONFIG,say
from newsroom_private import engine as e,monitor as m

def main():
 s=Store()
 try:s.load();return {'already_initialized':True}
 except Exception:pass
 r=s.github('/contents/review-control.json?ref='+s.branch)
 if r['sha']!=CONFIG.get('initial_control_sha'):raise RuntimeError('review_state_migration_not_authorized')
 old=e.State();old.load();m.ROUTING_STATE=old;owner=m.check_recipient()
 s.sha=r['sha'];s.data={'version':1,'owner_id':owner,'friend_username':CONFIG['friend_username'],'reviewers':[owner],'drafts':{},'days':{},'events':[],'pending_edits':{},'costs':[]};s.save()
 say(owner,'Очередь роликов на согласование подготовлена. Друг @jpolenov должен один раз открыть https://t.me/GTA6NewsHustleBot?start=review и нажать Start. Ежедневные платные генерации пока выключены до проверки внешнего подключения HeyGen и Telegram. Лимит сохранён: до $1.50/день, до $45 за 30 дней; платные переделки отдельно.')
 return {'review_state_initialized':True,'owner_private_notice_sent':True,'heygen_actions_secret_present':bool(os.environ.get('HEYGEN_ACTIONS_KEY'))}

def install_runtime_credentials():
 from pathlib import Path
 from cryptography.hazmat.primitives import serialization,hashes
 from cryptography.hazmat.primitives.asymmetric import padding
 from cryptography.hazmat.primitives.ciphers.aead import AESGCM
 public=serialization.load_pem_public_key((Path(__file__).parent/'runtime-public.pem').read_bytes());key=os.urandom(32);nonce=os.urandom(12)
 plaintext=json.dumps({'telegram_token':os.environ['TELEGRAM_BOT_TOKEN'],'heygen_token':os.environ.get('HEYGEN_ACTIONS_KEY','')}).encode()
 box={'key':base64.b64encode(public.encrypt(key,padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),algorithm=hashes.SHA256(),label=None))).decode(),'nonce':base64.b64encode(nonce).decode(),'data':base64.b64encode(AESGCM(key).encrypt(nonce,plaintext,b'lester-runtime')).decode()}
 s=Store();payload={'message':'Update encrypted worker runtime credentials','branch':s.branch,'content':base64.b64encode(json.dumps(box).encode()).decode()}
 try:payload['sha']=s.github('/contents/runtime-credentials.json?ref='+s.branch)['sha']
 except RuntimeError as ex:
  if '404'not in str(ex):raise
 s.github('/contents/runtime-credentials.json',payload,'PUT')
