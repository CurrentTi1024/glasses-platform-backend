"""Actual HTTP integration against Vite's proxy + backend isolated Development fixture."""
import json,os,urllib.request,urllib.error,yaml,uuid,io
from PIL import Image
import psycopg
from urllib.parse import urlsplit
from jsonschema import Draft202012Validator,FormatChecker
BASE=os.getenv("GLASSES_FRONTEND_BASE","http://127.0.0.1:5173")
NATIVE=os.getenv("GLASSES_BACKEND_BASE","http://127.0.0.1:5080")
from pathlib import Path
if os.getenv('GLASSES_ALLOW_DEVELOPMENT_SMOKE')!='true':
 raise SystemExit('Explicitly set GLASSES_ALLOW_DEVELOPMENT_SMOKE=true for an empty, isolated Development fixture only.')
for base in (BASE,NATIVE):
 u=urlsplit(base)
 if u.scheme!='http' or u.hostname not in ('localhost','127.0.0.1','::1') or u.username or u.password or u.query or u.fragment or u.path not in ('','/'):
  raise SystemExit('Smoke test is restricted to local Development URLs; never target corporate or production hosts.')
spec=yaml.safe_load((Path(__file__).resolve().parents[1]/'contracts/admin/openapi.yaml').read_text())
def post(base,path,payload,token=None,raw=None,content_type='application/json'):
 req=urllib.request.Request(base+path,data=raw if raw is not None else json.dumps(payload).encode(),headers={'Content-Type':content_type,**({'Authorization':'Bearer '+token} if token else {})},method='POST')
 try:
  with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=10) as r: status,raw=r.status,r.read()
 except urllib.error.HTTPError as e: status,raw=e.code,e.read()
 return status,json.loads(raw) if raw else None
def admin(path,body,status=200,code=0,**kwargs):
 http,r=post(BASE,path,body,**kwargs)
 assert http==status and r['code']==code, (path,http,r)
 op=spec['paths'][path]['post']; schema=op['responses'][str(http)]['content']['application/json']['schema']
 Draft202012Validator({**schema,'components':spec['components']},format_checker=FormatChecker()).validate(r)
 print('PASS',path,http,code)
 return r['data']
def native(path,body,token,ok=True):
 http,r=post(NATIVE,path,body,token)
 assert (http==200 and isinstance(r,dict) and r['code']==0)==ok,(path,http,r)
 return r.get('data') if isinstance(r,dict) else None
A='/api/admin-app/v1/'
ctx=admin('/api/admin/v1/context',{})
assert set(ctx['permissions'])=={'APP_READ','APP_WRITE'}
assert admin(A+'list',{})['total']==0
dsn=os.environ['GLASSES_TEST_PG_DSN']
pg_url=urlsplit(dsn)
assert pg_url.scheme in ('postgresql','postgres') and pg_url.hostname in ('127.0.0.1','localhost','::1'), 'Use a disposable local PG DB only.'
token=native('/api/auth/v1/exchange',{'authCode':'demo-code','codeVerifier':'demo-verifier','redirectUri':'https://app.example.com/callback'},None)['accessToken']
payload={'appId':'knowledge','appName':'Knowledge','entryUrl':'https://apps.example.com/knowledge','requiredCapabilities':['display'],'minBridgeVersion':'1.0.0'}
d=admin(A+'create',payload);assert d['status']=='DRAFT' and d['revision']==1
admin(A+'create',payload,status=409,code=31004)
assert not native('/api/app/v1/mine',{},token)['apps']
assert not native('/api/app/v1/catalog',{'appVersion':'1.0.0','bridgeVersion':'1.0.0'},token)['apps']
assert not d['hasIcon'] and not d['hasApprovedAudience']
# No ACL management endpoint in the current phase: fixture explicitly grants and joins via PG.
with psycopg.connect(dsn) as db:
 db.execute("INSERT INTO glasses.app_access_rules(app_id,principal_type,principal_id,created_by) VALUES ('knowledge','ALL','*','smoke')")
 db.execute("INSERT INTO glasses.user_apps(user_id,app_id) VALUES ('u-01','knowledge')")
buf=io.BytesIO(); Image.new('RGB',(32,32),(40,100,220)).save(buf,'PNG')
boundary='smoke'+uuid.uuid4().hex
raw=(f'--{boundary}\r\nContent-Disposition: form-data; name="appId"\r\n\r\nknowledge\r\n'
     f'--{boundary}\r\nContent-Disposition: form-data; name="expectedRevision"\r\n\r\n1\r\n'
     f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="icon.png"\r\nContent-Type: image/png\r\n\r\n').encode()+buf.getvalue()+f'\r\n--{boundary}--\r\n'.encode()
d=admin(A+'uploadIcon',{},raw=raw,content_type='multipart/form-data; boundary='+boundary)
assert d['hasIcon'] and d['revision']==2
d=admin(A+'setStatus',{'appId':'knowledge','status':'PUBLISHED','expectedRevision':2})
assert d['status']=='PUBLISHED' and d['revision']==3
assert any(a['appId']=='knowledge' for a in native('/api/app/v1/catalog',{'appVersion':'1.0.0','bridgeVersion':'1.0.0'},token)['apps'])
mine=native('/api/app/v1/mine',{},token)['apps'];assert any(a['appId']=='knowledge' for a in mine)
native('/api/app/v1/launch',{'appId':'knowledge','appVersion':'1.0.0','bridgeVersion':'1.0.0'},token)
update={k:d[k] for k in ['appId','appName','entryUrl','minBridgeVersion','requiredCapabilities']};update.update(appName='Knowledge v2',expectedRevision=3)
d=admin(A+'update',update);assert d['revision']==4
admin(A+'update',update,status=409,code=31005)
assert native('/api/app/v1/mine',{},token)['apps'][0]['appName']=='Knowledge v2'
d=admin(A+'setStatus',{'appId':'knowledge','status':'DRAFT','expectedRevision':4})
assert d['status']=='DRAFT' and d['revision']==5
native('/api/app/v1/launch',{'appId':'knowledge','appVersion':'1.0.0','bridgeVersion':'1.0.0'},token,False)
assert not native('/api/app/v1/mine',{},token)['apps']
assert not native('/api/app/v1/catalog',{'appVersion':'1.0.0','bridgeVersion':'1.0.0'},token)['apps']
assert admin(A+'detail',{'appId':'knowledge'})['revision']==5
print('PASS shared Vite-proxied Admin/Native lifecycle')
