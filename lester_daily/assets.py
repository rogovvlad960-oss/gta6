import base64,json,os
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
ROOT=Path(__file__).parent
def ensure():
 target=ROOT/'assets';required=['headline.otf','body.ttf','sound16.mp3','avatar.jpg']
 if all((target/name).exists()for name in required):return
 from .provider import api
 key=os.environ.get('LESTER_ASSET_KEY')or api('/v3/runtime/assets-key')['data']['key'];box=json.loads((ROOT/'assets.enc.json').read_text());data=json.loads(AESGCM(base64.b64decode(key)).decrypt(base64.b64decode(box['nonce']),base64.b64decode(box['data']),b'lester-assets'));target.mkdir(exist_ok=True)
 for name,raw in data.items():
  if name not in required:raise RuntimeError('invalid_asset_name')
  (target/name).write_bytes(base64.b64decode(raw))
