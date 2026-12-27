"""Original Native v0.1 contract: six scoped Development routes."""
import asyncio
import hmac
import secrets
import time
from fastapi import APIRouter,Request,Response
from fastapi.responses import JSONResponse
from app.config import fixture
from app.modules.policy import Fault,read_json,version,visible,eligible

router=APIRouter()
def ok(data):return {"code":0,"message":"success","data":data}
def fail(code,message):return {"code":code,"message":message,"data":None}

class Identity:
    def __init__(self):
        self.lock=asyncio.Lock();self.used=False;self.token=None;self.expires=0
    async def exchange(self,body,f):
        def same(a,b):return isinstance(a,str) and isinstance(b,str) and bool(b) and hmac.compare_digest(a.encode(),b.encode())
        if not all(same(body.get(k),f[v]) for k,v in (("authCode","AuthCode"),("codeVerifier","CodeVerifier"),("redirectUri","RedirectUri"))) or not 1<=f["TokenExpiresIn"]<=3600:return None
        async with self.lock:
            if self.used:return None
            self.used=True;self.token=secrets.token_hex(32);self.expires=time.monotonic()+f["TokenExpiresIn"]
            return dict(accessToken=self.token,refreshToken=secrets.token_hex(32),expiresIn=f["TokenExpiresIn"])
    async def valid(self,header):
        scheme,sep,token=header.partition(" ")
        return bool(sep and scheme.lower()=="bearer" and self.token and time.monotonic()<self.expires and hmac.compare_digest(token.encode(),self.token.encode()))

async def body(request,optional=False):
    try:
        value=await read_json(request,optional=optional)
        if not isinstance(value,dict):return None
        return value
    except Fault:return None

async def authenticated(request):return await request.app.state.identity.valid(request.headers.get("authorization",""))
def summary(row,icons,f):return dict(appId=row["app_id"],appName=row["app_name"],iconUrl=icons.url(row,f),minBridgeVersion=row["min_bridge_version"],requiredCapabilities=row["required_capabilities"])

@router.post("/api/auth/v1/exchange")
async def exchange(request:Request):
    b=await body(request)
    if b is None or any(k in b and b[k] is not None and not isinstance(b[k],str) for k in ("authCode","codeVerifier","redirectUri")):return Response(status_code=400)
    response=await request.app.state.identity.exchange(b,fixture())
    return ok(response) if response else fail(10001,"授權碼無效")

@router.post("/api/version/v1/check")
async def check_version(request:Request):
    if not await authenticated(request):return Response(status_code=401)
    b=await body(request)
    if b is None or not isinstance(b.get("appVersion"),str):return Response(status_code=400)
    v=version(b["appVersion"])
    if v is None:return fail(11002,"版本格式無效")
    policy=await request.app.state.registry.version_policy()
    if policy is None:return Response(status_code=503)
    return ok(dict(minAppVersion=policy["min_app_version"],latestAppVersion=policy["latest_app_version"],forceUpdate=v<version(policy["min_app_version"])))

@router.post("/api/config/v1/bootstrap")
async def bootstrap(request:Request):
    if not await authenticated(request):return Response(status_code=401)
    b=await body(request)
    if b is None:return Response(status_code=400)
    if version(b.get("appVersion")) is None or version(b.get("bridgeVersion")) is None:return fail(11001,"配置暫不可用")
    f=fixture();rows=await request.app.state.registry.list(f)
    return ok(dict(enabledAppIds=[r["app_id"] for r in rows if visible(r,f)],allowedCapabilities=f["AllowedCapabilities"],boundDeviceIds=f["BoundDeviceIds"]))

@router.post("/api/app/v1/mine")
async def mine(request:Request):
    if not await authenticated(request):return Response(status_code=401)
    if request.headers.get("content-type") and not request.headers["content-type"].split(";",1)[0].endswith("json"):return Response(status_code=415)
    if await body(request,optional=True) is None:return Response(status_code=400)
    f=fixture();rows=await request.app.state.registry.list(f);icons=request.app.state.icons
    return ok(dict(apps=[summary(r,icons,f) for r in rows if visible(r,f) and r["joined"]]))

@router.post("/api/app/v1/catalog")
async def catalog(request:Request):
    if not await authenticated(request):return Response(status_code=401)
    b=await body(request)
    if b is None:return Response(status_code=400)
    if version(b.get("appVersion")) is None or version(b.get("bridgeVersion")) is None:return fail(30001,"應用目錄暫不可用")
    f=fixture();rows=await request.app.state.registry.list(f);icons=request.app.state.icons
    return ok(dict(apps=[summary(r,icons,f) for r in rows if visible(r,f)]))

@router.post("/api/app/v1/launch")
async def launch(request:Request):
    if not await authenticated(request):return Response(status_code=401)
    b=await body(request)
    if b is None or any(k in b and b[k] is not None and not isinstance(b[k],str) for k in ("appId","appVersion","bridgeVersion","deviceId")):return Response(status_code=400)
    f=fixture();registry=request.app.state.registry
    row=await registry.find(b["appId"],f) if b.get("appId") else None
    if row is None or not eligible(row,f) or (b.get("deviceId") is not None and b["deviceId"] not in f["BoundDeviceIds"]):return Response(status_code=403)
    av,bv=version(b.get("appVersion")),version(b.get("bridgeVersion"));policy=await registry.version_policy()
    if not av or not bv or not policy or av<version(policy["min_app_version"]) or bv<version(row["min_bridge_version"]) or any(c not in f["AllowedCapabilities"] for c in row["required_capabilities"]):
        return fail(30004,"版本或能力不符")
    return ok(dict(entryUrl=row["entry_url"],grantedCapabilities=row["required_capabilities"],launchTicket=secrets.token_hex(32),expiresIn=60))
