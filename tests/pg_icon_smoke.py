"""Run ONLY against a disposable migrated PostgreSQL DB and private MinIO test bucket.
Real HTTP Admin/Native + CAS, durable restart, audit, icon URL response/read.
Requires psycopg[binary], boto3, Pillow; no production data or network.
"""
import io
import sys
import json
import os
from pathlib import Path
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor

import boto3
import psycopg
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
DSN = os.environ["GLASSES_TEST_PG_DSN"]
CONNECTION = os.environ["DATABASE_URL"]
ENDPOINT = os.environ["MINIO_ENDPOINT"]
BUCKET = os.environ["MINIO_BUCKET"]
assert os.environ.get("GLASSES_ALLOW_DEVELOPMENT_SMOKE") == "true"
assert "127.0.0.1" in DSN and "127.0.0.1" in CONNECTION and ENDPOINT.startswith("http://127.0.0.1:")

S3 = boto3.client("s3", endpoint_url=ENDPOINT, aws_access_key_id=os.environ["MINIO_ACCESS_KEY"],
                  aws_secret_access_key=os.environ["MINIO_SECRET_KEY"], region_name="us-east-1")
PREFIX = "/api/admin-app/v1/"
APPID = "smoke-" + uuid.uuid4().hex[:12]
APP = dict(appId=APPID, appName="測試應用", entryUrl="https://apps.example.com/test",
           minBridgeVersion="1.0.0", requiredCapabilities=["display"])
VER = dict(appVersion="1.0.0", bridgeVersion="1.0.0")
AUTH = dict(authCode="demo-code", codeVerifier="demo-verifier", redirectUri="https://app.example.com/callback")

def db(query, params=(), fetch=False):
    with psycopg.connect(DSN) as conn:
        with conn.cursor() as cur:
            cur.execute(query, params if params else None)
            return cur.fetchall() if fetch else None

def call(port, path, payload=None, token=None, data=None, content_type="application/json"):
    headers = {"Content-Type": content_type}
    if token: headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}",
        data=data if data is not None else json.dumps(payload or {}).encode(), headers=headers, method="POST")
    try: res = urllib.request.urlopen(req, timeout=15)
    except urllib.error.HTTPError as e: res=e
    with res:
        raw = res.read()
        return res.status, json.loads(raw) if raw else None

def ok(r):
    assert r[0] == 200 and r[1]["code"] == 0, r
    return r[1]["data"]

def err(r, status, code=None):
    assert r[0] == status and (code is None or r[1]["code"] == code), r

def start():
    with socket.socket() as s:
        s.bind(("127.0.0.1",0)); port=s.getsockname()[1]
    p=subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--host","127.0.0.1","--port",str(port),"--no-proxy-headers"],cwd=ROOT,env=os.environ|{
        "APP_ENV":"development","DEV_FIXTURE_ENABLED":"true","DEV_ADMIN_ENABLED":"true"},
        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    logs=[]
    threading.Thread(target=lambda: logs.extend(p.stdout),daemon=True).start()
    deadline=time.monotonic()+35
    while time.monotonic()<deadline:
        if p.poll() is not None: raise RuntimeError("".join(logs))
        try:
            with socket.create_connection(("127.0.0.1",port),.2): return p,port,logs
        except OSError: time.sleep(.1)
    p.terminate()
    raise RuntimeError("startup timeout: "+"".join(logs))

def stop(server):
    p=server[0]
    if p.poll() is None:
        p.terminate()
        try:p.wait(8)
        except subprocess.TimeoutExpired:p.kill();p.wait()

def upload(port,revision,data):
    marker="glasses"+uuid.uuid4().hex
    body=(f"--{marker}\r\nContent-Disposition: form-data; name=\"appId\"\r\n\r\n{APPID}\r\n"
          f"--{marker}\r\nContent-Disposition: form-data; name=\"expectedRevision\"\r\n\r\n{revision}\r\n"
          f"--{marker}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"icon.png\"\r\nContent-Type: image/png\r\n\r\n").encode()
    body += data + f"\r\n--{marker}--\r\n".encode()
    return call(port,PREFIX+"uploadIcon",data=body,content_type="multipart/form-data; boundary="+marker)

def make_image():
    buf=io.BytesIO(); img=Image.new("RGBA",(64,64),(255,255,255,255))
    ImageDraw.Draw(img).rectangle((8,8,56,56),fill=(42,110,238,255)); img.save(buf,"PNG");return buf.getvalue()

def detail(port):return ok(call(port,PREFIX+"detail",{"appId":APPID}))
def update(port,revision,name):return call(port,PREFIX+"update",APP|{"appName":name,"expectedRevision":revision})
def status(port,revision,value):return call(port,PREFIX+"setStatus",{"appId":APPID,"expectedRevision":revision,"status":value})

def main():
    S3.create_bucket(Bucket=BUCKET)
    db("INSERT INTO glasses.app_version_policies(platform,min_app_version,latest_app_version,updated_by) VALUES('IOS','1.0.0','1.1.0','test-admin') ON CONFLICT(platform) DO NOTHING")
    servers=[]
    try:
        a=start();servers.append(a);port=a[1]
        ctx=ok(call(port,"/api/admin/v1/context"));assert ctx["departmentId"]
        draft=ok(call(port,PREFIX+"create",APP))
        assert draft["revision"]==1 and not draft["hasIcon"] and not draft["hasApprovedAudience"]
        err(call(port,PREFIX+"create",APP),409,31004)
        err(call(port,PREFIX+"create",APP|{"iconUrl":"https://apps.example.com/test.png"}),400,31000)
        err(status(port,1,"PUBLISHED"),200,31007)
        db("INSERT INTO glasses.app_access_rules(app_id,principal_type,principal_id,created_by) VALUES(%s,'DEPARTMENT','test-dept','test-admin')",(APPID,))
        err(status(port,1,"PUBLISHED"),200,31011)
        err(upload(port,1,b"not an image"),400,31010)
        assert detail(port)["revision"] == 1
        icon=ok(upload(port,1,make_image()))
        assert icon["hasIcon"] and icon["revision"]==2
        with urllib.request.urlopen(icon["iconUrl"],timeout=10) as image:
            binary=image.read();assert binary.startswith(b"\x89PNG\r\n\x1a\n")
            assert Image.open(io.BytesIO(binary)).size==(64,64)
        key=db("SELECT icon_object_key FROM glasses.apps WHERE app_id=%s",(APPID,),True)[0][0]
        assert key.startswith(f"glasses/apps/{APPID}/icons/")
        assert S3.head_object(Bucket=BUCKET, Key=key)["ContentType"]=="image/png"
        err(upload(port,1,make_image()),409,31005)
        published=ok(status(port,2,"PUBLISHED"));assert published["revision"]==3
        token=ok(call(port,"/api/auth/v1/exchange",AUTH))["accessToken"]
        assert APPID in [r["appId"] for r in ok(call(port,"/api/app/v1/catalog",VER,token))["apps"]]
        assert APPID not in [r["appId"] for r in ok(call(port,"/api/app/v1/mine",{},token))["apps"]]
        db("INSERT INTO glasses.user_apps(user_id,app_id) VALUES('u-01',%s)",(APPID,))
        assert APPID in [r["appId"] for r in ok(call(port,"/api/app/v1/mine",{},token))["apps"]]
        assert ok(call(port,"/api/app/v1/launch",VER|{"appId":APPID},token))["entryUrl"]==APP["entryUrl"]
        b=start();servers.append(b)
        with ThreadPoolExecutor(2) as pool:
            outcomes=list(pool.map(lambda x:update(x[0],3,x[1]),[(port,"A"),(b[1],"B")]))
        assert sorted(r[0] for r in outcomes)==[200,409],outcomes
        row=detail(port);assert row["revision"]==4
        assert ok(update(port,4,row["appName"]))["revision"]==4
        replaced=ok(upload(port,4,make_image()));assert replaced["revision"]==5
        key2=db("SELECT icon_object_key FROM glasses.apps WHERE app_id=%s",(APPID,),True)[0][0]
        assert key2!=key
        assert S3.head_object(Bucket=BUCKET,Key=key)["ContentLength"]>0 # retained until grace sweep
        # Real PG revoke instantly invalidates catalog/mine/launch; do not change revision.
        db("DELETE FROM glasses.app_access_rules WHERE app_id=%s",(APPID,))
        assert not detail(port)["hasApprovedAudience"]
        assert APPID not in [r["appId"] for r in ok(call(port,"/api/app/v1/mine",{},token))["apps"]]
        err(call(port,"/api/app/v1/launch",VER|{"appId":APPID},token),403)
        row=ok(status(port,5,"DRAFT"));assert row["revision"]==6
        stop(a);stop(b)
        c=start();servers.append(c);assert detail(c[1])["revision"]==6
        audit=db("SELECT action,details->>'revision' FROM glasses.operation_logs WHERE target_id=%s ORDER BY id",(APPID,),True)
        assert [int(x[1]) for x in audit]==[1,2,3,4,5,6],audit
        print("PASS: real HTTP PG + S3 create/validate/upload/read/publish/native memberships/revoke, two process CAS, no-op, restart and transactional audit")
    finally:
        for server in servers:stop(server)

if __name__=="__main__":main()
