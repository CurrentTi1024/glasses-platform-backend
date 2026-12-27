"""Strict transport and business validation shared by Admin and Native."""
from ipaddress import ip_address
import re
import unicodedata
from urllib.parse import urlsplit,urlunsplit,quote,parse_qsl
from fastapi import Request

APP_ID = re.compile(r"[a-z][a-z0-9-]{0,63}\Z")
CAP = re.compile(r"[a-z][a-z0-9.-]{0,63}\Z")
VERSION = re.compile(r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\Z")
MAX_REV = 2**53 - 1

class Fault(Exception):
    def __init__(self,status:int,code:int,message:str):
        self.status,self.code,self.message=status,code,message

def invalid(): return Fault(400,31000,"Invalid request parameters.")
def conflict(): return Fault(409,31005,"Application changed. Reload and try again.")
def missing(): return Fault(404,31003,"Application not found.")
def duplicate(): return Fault(409,31004,"Application ID already exists.")
def invalid_icon(): return Fault(400,31010,"Invalid application icon.")
def no_icon(): return Fault(200,31011,"Upload an application icon first.")
def unavailable_icon(): return Fault(503,31012,"Icon storage unavailable.")

def has_control(value):return any(unicodedata.category(c)=="Cc" for c in value)

def sensitive(part):
    for key,_ in parse_qsl(part,keep_blank_values=True):
        key="".join(c.lower() for c in key if c.isalnum())
        if any(x in key for x in ("token","secret","password","credential","apikey","ticket")) or key in (
            "code","authcode","authorization","auth","session","signature","jwt"):
            return True
    return False

def safe_url(value):
    if not isinstance(value,str) or not 1 <= len(value) <= 2048 or not value.startswith("https://") or any(c.isspace() or ord(c)<32 or ord(c)==127 for c in value) or "\\" in value:
        return None
    if re.search(r"%(?![0-9a-fA-F]{2})",value): return None
    try:
        url=urlsplit(value)
        if not url.hostname or url.username is not None or url.password is not None: return None
        host=url.hostname.encode("idna").decode("ascii").lower()
        port=url.port
        if ":" in host: host="["+str(ip_address(host))+"]"
        elif not re.fullmatch(r"[a-z0-9.-]+",host) or host.startswith(".") or ".." in host: return None
        if url.query and sensitive(url.query):return None
        if sensitive(url.fragment) or ("?" in url.fragment and sensitive(url.fragment.split("?",1)[1])): return None
        netloc=host+(":"+str(port) if port is not None and port!=443 else "")
        canonical=urlunsplit(("https",netloc,quote(url.path or "/",safe="/%:@!$&'()*+,;=-._~"),
                              quote(url.query,safe="/?%:@!$&'()*+,;=-._~"),quote(url.fragment,safe="/?%:@!$&'()*+,;=-._~")))
        if len(canonical)>2048:return None
        return canonical
    except (ValueError,UnicodeError):return None

def approved(value,origin):
    a,b=safe_url(value),safe_url(origin)
    if a is None or b is None:return False
    lhs,rhs=urlsplit(a),urlsplit(b)
    return rhs.path=="/" and not rhs.query and not rhs.fragment and lhs.netloc==rhs.netloc

def version(value):
    if not isinstance(value,str) or not VERSION.fullmatch(value):return None
    return tuple(map(int,value.split(".")))

def supported(row,fixture):
    return all(cap in [x["Value"] for x in fixture["CapabilityOptions"]] for cap in row["required_capabilities"])

def eligible(row,fixture):
    return (row["status"]=="PUBLISHED" and row["granted"] and row["icon_object_key"] is not None
            and approved(row["entry_url"],fixture["ApprovedOrigin"]) and supported(row,fixture))

def visible(row,fixture):
    return eligible(row,fixture) and all(c in fixture["AllowedCapabilities"] for c in row["required_capabilities"])

def validate_app(row,fixture):
    if not approved(row["entry_url"],fixture["ApprovedOrigin"]):raise Fault(200,31006,"URL origin is not approved.")
    if not supported(row,fixture):raise Fault(200,31009,"Unsupported capability.")

def publishable(row,fixture):
    validate_app(row,fixture)
    if not row["has_approved_audience"]:raise Fault(200,31007,"No approved audience.")
    if not row["icon_object_key"]:raise no_icon()

def manageable(app_id,fixture):
    scope=fixture["AdminManageAppIds"]
    return "*" in scope or app_id in scope

def demand_scope(app_id,fixture):
    if not manageable(app_id,fixture):raise Fault(403,31002,"Permission denied.")

def strict_object(body,allowed,required=()):
    if not isinstance(body,dict) or not set(body)<=set(allowed) or not set(required)<=set(body):raise invalid()
    return body

def app_id(body):
    found=body.get("appId")
    if not isinstance(found,str) or not APP_ID.fullmatch(found):raise invalid()
    return found

def integer(body,key,max_value=MAX_REV,default=None):
    value=body.get(key,default)
    # JSON 1.0 was accepted by the previous contract's mathematically integral parser.
    if type(value) not in (int,float) or value<1 or value>max_value or value!=int(value):raise invalid()
    return int(value)

def record(body,update=False):
    fields=("appId","appName","entryUrl","minBridgeVersion","requiredCapabilities")+(("expectedRevision",) if update else ())
    strict_object(body,fields,fields)
    name=body["appName"]
    if not isinstance(name,str) or len(name)>100 or not name.strip() or has_control(name):raise invalid()
    try:name.encode("utf-8")
    except UnicodeError:raise invalid()
    entry=safe_url(body["entryUrl"])
    bridge=body["minBridgeVersion"];caps=body["requiredCapabilities"]
    if entry is None or not version(bridge) or not isinstance(caps,list) or len(caps)>32 or any(not isinstance(c,str) or not CAP.fullmatch(c) for c in caps) or len(set(caps))!=len(caps):
        raise invalid()
    return dict(app_id=app_id(body),app_name=name.strip(),entry_url=entry,min_bridge_version=bridge,required_capabilities=sorted(caps))

def state(body,optional=False):
    value=body.get("status")
    if optional and "status" not in body:return None
    if value not in ("DRAFT","PUBLISHED"):raise invalid()
    return value

async def read_json(request:Request,limit=65_536,optional=False):
    import json
    content_type=request.headers.get("content-type","").split(";")
    media=content_type[0].strip().lower()
    charset=[part.split("=",1)[1].strip().strip('"').lower() for part in content_type[1:]
             if "=" in part and part.split("=",1)[0].strip().lower()=="charset"]
    raw=bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw)>limit:raise invalid()
    if optional and not raw:return {}
    if media!="application/json" or len(charset)>1 or (charset and charset[0]!="utf-8"):raise invalid()
    def unique(pairs):
        result={}
        for key,val in pairs:
            if key in result:raise invalid()
            result[key]=val
        return result
    try:
        result=json.loads(raw.decode("utf-8",errors="strict"),object_pairs_hook=unique,parse_constant=lambda _: (_ for _ in ()).throw(invalid()))
        # Reject invalid Unicode surrogates universally before storing or returning.
        def check(v):
            if isinstance(v,str):
                v.encode("utf-8")
                if "\x00" in v:raise invalid()
            elif isinstance(v,dict):
                for k,x in v.items():check(k);check(x)
            elif isinstance(v,list):
                for x in v:check(x)
        check(result)
        return result
    except (ValueError,UnicodeError,RecursionError):raise invalid() from None
