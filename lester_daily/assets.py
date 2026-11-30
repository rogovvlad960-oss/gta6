import base64,json
from pathlib import Path
from .control import unpack
ROOT=Path(__file__).parent
def ensure():
 data=unpack(json.loads((ROOT/'assets.enc.json').read_text()));target=ROOT/'assets';target.mkdir(exist_ok=True)
 for name,raw in data.items():
  if Path(name).name!=name:raise RuntimeError('invalid_asset_name')
  (target/name).write_bytes(base64.b64decode(raw))
