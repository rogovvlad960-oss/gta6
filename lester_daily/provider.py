import hashlib,hmac,json,os,time,urllib.request

def api(path,data=None,idem=None):
 method='POST'if data is not None else'GET';raw=json.dumps(data,ensure_ascii=False).encode()if data is not None else b'';base=os.environ.get('LESTER_PROVIDER_URL')
 if base:
  stamp=str(int(time.time()));signed='\n'.join([method,path,stamp,hashlib.sha256(raw).hexdigest(),idem or'']);signature=hmac.new(os.environ['TELEGRAM_BOT_TOKEN'].encode(),signed.encode(),hashlib.sha256).hexdigest();headers={'User-Agent':'curl/8.5.0','Content-Type':'application/json','X-Lester-Time':stamp,'X-Lester-Signature':signature,**({'Idempotency-Key':idem}if idem else{})};url=base+'/provider'+path
 else:headers={'User-Agent':'curl/8.5.0','X-Api-Key':os.environ['HEYGEN_API_KEY'],'Content-Type':'application/json',**({'Idempotency-Key':idem}if idem else{})};url='https://api.heygen.com'+path
 req=urllib.request.Request(url,headers=headers,data=raw if data is not None else None,method=method)
 try:
  with urllib.request.urlopen(req,timeout=150)as response:return json.load(response)
 except Exception:raise RuntimeError('provider_request_failed')from None

def balance():return float(api('/v3/users/me')['data']['wallet']['remaining_balance'])
def upload(path,content_type):
 raw=path.read_bytes();d=api('/v3/assets/direct-uploads',{'filename':path.name,'content_type':content_type,'size_bytes':len(raw),'checksum_sha256':hashlib.sha256(raw).hexdigest()})['data']
 with urllib.request.urlopen(urllib.request.Request(d['upload_url'],headers=d['upload_headers'],data=raw,method='PUT'),timeout=120)as r:
  if r.status not in(200,201):raise RuntimeError('asset_upload_failed')
 return api('/v3/assets/'+d['asset_id']+'/complete',{})['data']
