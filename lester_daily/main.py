import base64,json,os,re,sys
from .control import Store,unpack,say

def main():
 operation=os.environ.get('LESTER_OPERATION','daily')
 if operation=='bootstrap':
  from .bootstrap import main as initialize,install_runtime_credentials
  result=initialize();install_runtime_credentials();result['encrypted_runtime_credentials_installed']=True
  from .control import demo_menu
  store=Store();store.load()
  for reviewer in list(store.data['reviewers']):demo_menu(store,reviewer)
 elif operation=='event':
  from .control import handle
  update=unpack(json.loads(base64.b64decode(os.environ['LESTER_EVENT'])));result=handle(update)
  if result.get('revision_requested'):
   from .generate import revise
   result=revise(result['draft'])
 elif operation=='daily':
  from .generate import initial
  result=initial()
 else:raise RuntimeError('invalid_operation')
 print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':
 try:main()
 except Exception as exc:
  code=str(exc)if re.fullmatch('[a-z_0-9]+',str(exc))else type(exc).__name__
  print(json.dumps({'error':code}));raise SystemExit(1)
