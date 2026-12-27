"""Admin v0.2 seven operations. Identity is server-owned Development fixture only."""
import logging
import re
from uuid import uuid4
from fastapi import APIRouter,Request
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartParser,MultiPartException
from python_multipart.exceptions import MultipartParseError
from app.config import fixture,is_loopback,enabled
from app.modules.policy import (
    APP_ID, CAP, MAX_REV, Fault, approved, record, read_json, strict_object, app_id, integer,
    state, demand_scope, validate_app, publishable, invalid, conflict, duplicate,
    missing,invalid_icon,has_control
)

router=APIRouter()
log=logging.getLogger("glasses.admin")

def dto(row,icons,f):
    stamp=row["updated_at"].isoformat().replace("+00:00","Z")
    return dict(appId=row["app_id"],appName=row["app_name"],iconUrl=icons.url(row,f),
                hasIcon=row["icon_object_key"] is not None,entryUrl=row["entry_url"],
                minBridgeVersion=row["min_bridge_version"],requiredCapabilities=row["required_capabilities"],
                status=row["status"],revision=row["revision"],hasApprovedAudience=row["has_approved_audience"],
                updatedAt=stamp)

def auth(request,write):
    f=fixture()
    origin=request.headers.get("origin")
    from urllib.parse import urlsplit
    if origin:
        try:
            parsed=urlsplit(origin)
            origin_ok=parsed.scheme in ("http","https") and is_loopback(parsed.hostname)
        except ValueError:origin_ok=False
    else:origin_ok=True
    if not enabled("DEV_FIXTURE_ENABLED") or not f["AdminEnabled"] or not origin_ok:
        raise Fault(401,31001,"Authentication required.")
    if f["AdminAccess"] not in ("READ","WRITE") or (write and f["AdminAccess"]!="WRITE"):
        raise Fault(403,31002,"Permission denied.")
    return f

def ok(data):return {"code":0,"message":"success","data":data}

@router.post("/api/admin/v1/context")
async def context(request:Request):
    f=auth(request,False)
    strict_object(await read_json(request),())
    caps=f["CapabilityOptions"]
    if not approved(f["DefaultIconUrl"],f["ApprovedOrigin"]) or any(
        not CAP.fullmatch(c["Value"]) or not c["Label"].strip() or len(c["Label"])>100 for c in caps
    ) or len({c["Value"] for c in caps})!=len(caps):raise RuntimeError("Invalid local policy.")
    return ok(dict(userId=f["AdminUserId"],displayName=f["AdminDisplayName"],
        departmentId=f["AdminDepartmentId"],departmentName=f["AdminDepartmentName"],
        permissions=["APP_READ","APP_WRITE"] if f["AdminAccess"]=="WRITE" else ["APP_READ"],
        capabilityOptions=[dict(value=c["Value"],label=c["Label"]) for c in caps],defaultIconUrl=f["DefaultIconUrl"]))

@router.post("/api/admin-app/v1/list")
async def list_apps(request:Request):
    f=auth(request,False); body=strict_object(await read_json(request),("keyword","status","page","pageSize"))
    keyword=body.get("keyword","")
    if not isinstance(keyword,str) or len(keyword)>100 or has_control(keyword):raise invalid()
    keyword=keyword.strip()
    status=state(body,optional=True);page=integer(body,"page",1_000_000,1);size=integer(body,"pageSize",100,20)
    registry,icons=request.app.state.registry,request.app.state.icons
    rows,total=await registry.admin_page(f,keyword,status,page,size)
    return ok(dict(items=[dto(x,icons,f) for x in rows],total=total,page=page,pageSize=size))

@router.post("/api/admin-app/v1/detail")
async def detail(request:Request):
    f=auth(request,False);body=strict_object(await read_json(request),("appId",),("appId",));id=app_id(body);demand_scope(id,f)
    row=await request.app.state.registry.find(id,f)
    if row is None:raise missing()
    return ok(dto(row,request.app.state.icons,f))

@router.post("/api/admin-app/v1/create")
async def create(request:Request):
    f=auth(request,True);row=record(await read_json(request));id=row["app_id"];demand_scope(id,f)
    registry,icons=request.app.state.registry,request.app.state.icons
    if await registry.find(id,f):raise duplicate()
    validate_app(row,f)
    row=await registry.create(row,f,uuid4().hex)
    log.info("Accepted development admin write actor=%s operation=create appId=%s revision=%s",f["AdminUserId"],id,row["revision"])
    return ok(dto(row,icons,f))

@router.post("/api/admin-app/v1/update")
async def update(request:Request):
    f=auth(request,True);body=await read_json(request);candidate=record(body,update=True)
    id=candidate["app_id"];rev=integer(body,"expectedRevision");demand_scope(id,f)
    registry,icons=request.app.state.registry,request.app.state.icons
    def change(old):
        protected=all(old[k]==candidate[k] for k in ("entry_url","min_bridge_version","required_capabilities"))
        if old["status"]=="PUBLISHED" and not protected:raise Fault(200,31008,"Unpublish the application before changing configuration.")
        validate_app(candidate,f)
        if protected and old["app_name"]==candidate["app_name"]:return None
        return old|candidate
    row=await registry.change(id,rev,f,uuid4().hex,"UPDATE_APP",change)
    log.info("Accepted development admin write actor=%s operation=update appId=%s revision=%s",f["AdminUserId"],id,row["revision"])
    return ok(dto(row,icons,f))

@router.post("/api/admin-app/v1/setStatus")
async def set_status(request:Request):
    f=auth(request,True);body=strict_object(await read_json(request),("appId","status","expectedRevision"),("appId","status","expectedRevision"))
    id=app_id(body);rev=integer(body,"expectedRevision");status=state(body);demand_scope(id,f)
    registry,icons=request.app.state.registry,request.app.state.icons
    if status=="PUBLISHED":
        row=await registry.find(id,f)
        if row is None:raise missing()
        if row["revision"]!=rev:raise conflict()
        publishable(row,f)
        await icons.verify(row["icon_object_key"])
    def change(old):
        if status=="PUBLISHED":publishable(old,f)
        return None if old["status"]==status else old|{"status":status}
    row=await registry.change(id,rev,f,uuid4().hex,"SET_APP_STATUS",change)
    log.info("Accepted development admin write actor=%s operation=setStatus appId=%s revision=%s",f["AdminUserId"],id,row["revision"])
    return ok(dto(row,icons,f))

@router.post("/api/admin-app/v1/uploadIcon")
async def upload_icon(request:Request):
    f=auth(request,True);registry,icons=request.app.state.registry,request.app.state.icons
    limit=icons.settings.max_icon_bytes+65_536
    if not request.headers.get("content-type","").lower().startswith("multipart/form-data;"):raise invalid_icon()
    try:
        if int(request.headers.get("content-length","0"))>limit:raise invalid_icon()
    except ValueError:raise invalid_icon() from None
    async def limited():
        seen=0
        async for chunk in request.stream():
            seen+=len(chunk)
            if seen>limit:raise MultiPartException("Upload too large")
            yield chunk
    try:
        parser=MultiPartParser(request.headers,limited(),max_files=1,max_fields=2,max_part_size=1024)
        form=await parser.parse()
    except (MultiPartException,MultipartParseError):raise invalid_icon() from None
    try:
        items=form.multi_items()
        if len(items)!=3 or set(k for k,_ in items)!={"appId","expectedRevision","file"}:raise invalid()
        id,rev,file=form.get("appId"),form.get("expectedRevision"),form.get("file")
        if not isinstance(id,str) or not APP_ID.fullmatch(id) or not isinstance(rev,str) or not re.fullmatch(r"[0-9]{1,16}",rev) or not isinstance(file,UploadFile):raise invalid()
        rev=int(rev)
        if not 1<=rev<=MAX_REV:raise invalid()
        demand_scope(id,f)
        row=await registry.find(id,f)
        if row is None:raise missing()
        if row["revision"]!=rev:raise conflict()
        raw=await file.read(icons.settings.max_icon_bytes+1)
        key=await icons.upload(id,raw)
        row=await registry.change(id,rev,f,uuid4().hex,"UPLOAD_APP_ICON",lambda old:old|{"icon_object_key":key})
        log.info("Accepted development admin write actor=%s operation=uploadIcon appId=%s revision=%s",f["AdminUserId"],id,row["revision"])
        return ok(dto(row,icons,f))
    finally:await form.close()
