"""Platform API entrypoint; only contract implementation, no invented production auth."""
from contextlib import asynccontextmanager
import logging
import re
from urllib.parse import urlsplit
from fastapi import FastAPI,Request,Response
from fastapi.responses import JSONResponse
from app.config import Settings,is_loopback
from app.storage.postgres import Registry
from app.storage.minio import IconStore
from app.modules.policy import Fault
from app.api import admin,native

logging.basicConfig(level=logging.INFO)
log=logging.getLogger("glasses")

@asynccontextmanager
async def lifespan(app):
    settings=Settings.load()
    registry=Registry(settings);icons=None
    try:
        await registry.ready()
        icons=IconStore(settings)
        await icons.ready()
        app.state.registry=registry;app.state.icons=icons;app.state.identity=native.Identity()
        yield
    finally:
        if icons:await icons.close()
        await registry.close()

app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None,redirect_slashes=False)
app.include_router(admin.router);app.include_router(native.router)

def is_admin(request):return request.url.path.startswith(("/api/admin/","/api/admin-app/"))
def allowed_local_host(request):
    values=request.headers.getlist("host")
    if len(values)!=1:return False
    value=values[0]
    if not re.fullmatch(r"(?:localhost|127[.]0[.]0[.]1|\[::1\])(?::[0-9]{1,5})?",value,re.IGNORECASE):return False
    try:
        parsed=urlsplit("//"+value)
        return (parsed.hostname in ("localhost","127.0.0.1","::1")
                and not parsed.username and not parsed.password
                and not parsed.path and not parsed.query and not parsed.fragment
                and (parsed.port is None or 1<=parsed.port<=65535))
    except ValueError:return False

def error(status,code,message):return JSONResponse({"code":code,"message":message,"data":None},status_code=status)

@app.middleware("http")
async def isolate(request:Request,call_next):
    # Never accept spoofed request-side identity or forwarded address as authorization.
    if not request.client or not is_loopback(request.client.host) or not allowed_local_host(request):
        return error(401,31001,"Authentication required.") if is_admin(request) else Response(status_code=403)
    try:
        response=await call_next(request)
    except Exception:
        log.exception("Unexpected API operation failure")
        response=error(500,31999,"Unexpected server error.") if is_admin(request) else Response(status_code=500)
    response.headers["Cache-Control"]="no-store"
    return response

@app.exception_handler(Fault)
async def handle_fault(request:Request,fault:Fault):
    return error(fault.status,fault.code,fault.message) if is_admin(request) else Response(status_code=fault.status)
