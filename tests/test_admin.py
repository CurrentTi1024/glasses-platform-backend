"""Real local HTTP contract + PostgreSQL/MinIO state/authorization tests."""
from concurrent.futures import ThreadPoolExecutor
import tempfile
import json
import io
import urllib.request
from PIL import Image
import shutil
import subprocess
from pathlib import Path
import unittest

from test_phase_one import FixtureServer, MINE, CATALOG, LAUNCH, BOOTSTRAP, wait_for, env_for, ROOT

CONTEXT = "/api/admin/v1/context"
PREFIX = "/api/admin-app/v1/"
CREATE, LIST, DETAIL, UPDATE, STATUS = [PREFIX + name for name in ("create", "list", "detail", "update", "setStatus")]
BASE_VERSION = {"appVersion": "1.0.0", "bridgeVersion": "1.0.0"}
APP = {"appId": "knowledge", "appName": "企業知識庫", "entryUrl": "https://apps.example.com/knowledge",
       "minBridgeVersion": "1.0.0", "requiredCapabilities": ["display"]}


class AdminTests(unittest.TestCase):
    def start(self, config=None, shared=None):
        server = FixtureServer({"AdminEnabled": True, "SeedKnowledge": False} | (config or {}),shared=shared)
        self.addCleanup(server.close)
        return server

    def success(self, answer):
        self.assertEqual(200, answer[0], answer)
        self.assertEqual(0, answer[1]["code"], answer)
        self.assertEqual("success", answer[1]["message"])
        return answer[1]["data"]

    def error(self, answer, status, code):
        self.assertEqual(status, answer[0], answer)
        self.assertEqual(code, answer[1]["code"], answer)
        self.assertIsNone(answer[1]["data"])
        self.assertTrue(answer[1]["message"])

    def assertSameRecord(self,a,b):
        self.assertEqual({k:v for k,v in a.items() if k!="iconUrl"},
                         {k:v for k,v in b.items() if k!="iconUrl"})

    def create(self, s, app=APP):
        return self.success(s.call(CREATE, app))

    def detail(self, s, app="knowledge"):
        return self.success(s.call(DETAIL, {"appId": app}))

    @staticmethod
    def edit(row, **changes):
        return {k: row[k] for k in ("appId", "appName", "entryUrl", "minBridgeVersion", "requiredCapabilities")} | {"expectedRevision": row["revision"]} | changes

    @staticmethod
    def status(row, value):
        return {"appId": row["appId"], "status": value, "expectedRevision": row["revision"]}

    def test_context_and_end_to_end_shared_native_registry(self):
        s = self.start()
        context = self.success(s.call(CONTEXT, {}))
        self.assertEqual(["APP_READ", "APP_WRITE"], context["permissions"])
        self.assertEqual(["display", "microphone"], [v["value"] for v in context["capabilityOptions"]])
        native = s.exchange()["accessToken"]
        self.assertEqual([], self.success(s.call(CATALOG, BASE_VERSION, native))["apps"])
        self.assertEqual([], self.success(s.call(MINE, {}, native))["apps"])
        row = self.create(s)
        self.assertEqual(("DRAFT", 1, False), (row["status"], row["revision"], row["hasApprovedAudience"]))
        self.assertEqual(context["defaultIconUrl"], row["iconUrl"])
        self.assertEqual([], self.success(s.call(MINE, {}, native))["apps"])
        self.assertSameRecord(row, self.detail(s))
        self.assertEqual([row], self.success(s.call(LIST, {}))["items"])
        s.grant()
        row = self.success(s.upload(row))
        row = self.success(s.call(STATUS, self.status(row, "PUBLISHED")))
        self.assertEqual(("PUBLISHED", 3), (row["status"], row["revision"]))
        self.assertEqual("knowledge", self.success(s.call(CATALOG, BASE_VERSION, native))["apps"][0]["appId"])
        self.assertEqual("knowledge", self.success(s.call(MINE, {}, native))["apps"][0]["appId"])
        self.assertEqual(["knowledge"], self.success(s.call(BOOTSTRAP, BASE_VERSION, native))["enabledAppIds"])
        launch = self.success(s.call(LAUNCH, BASE_VERSION | {"appId": "knowledge"}, native))
        self.assertEqual(row["entryUrl"], launch["entryUrl"])
        self.assertNotIn(launch["launchTicket"], launch["entryUrl"])
        renamed = self.success(s.call(UPDATE, self.edit(row, appName="Knowledge Hub")))
        self.assertEqual(4, renamed["revision"])
        self.assertEqual("Knowledge Hub", self.success(s.call(MINE, {}, native))["apps"][0]["appName"])
        row = self.success(s.call(STATUS, self.status(renamed, "DRAFT")))
        self.assertEqual(5, row["revision"])
        self.assertEqual([], self.success(s.call(CATALOG, BASE_VERSION, native))["apps"])
        self.assertEqual([], self.success(s.call(MINE, {}, native))["apps"])
        self.assertEqual(403, s.call(LAUNCH, BASE_VERSION | {"appId": "knowledge"}, native)[0])
        log_path = s.content / "server.log"
        wait_for(lambda: "revision=5" in log_path.read_text(encoding="utf-8"))
        log = log_path.read_text(encoding="utf-8")
        self.assertIn("actor=test-admin", log)
        self.assertIn("appId=knowledge", log)
        self.assertNotIn(native, log)

    def test_publication_does_not_join_unjoined_user(self):
        s = self.start()
        token = s.exchange()["accessToken"]
        row = self.create(s)
        s.grant(join=False)
        row = self.success(s.upload(row))
        self.success(s.call(STATUS, self.status(row, "PUBLISHED")))
        self.assertEqual(["knowledge"], [x["appId"] for x in self.success(s.call(CATALOG, BASE_VERSION, token))["apps"]])
        self.assertEqual([], self.success(s.call(MINE, {}, token))["apps"])

    def test_auth_read_write_scope_and_spoofed_identity(self):
        s = self.start({"AdminEnabled": False})
        native = s.exchange()["accessToken"]
        self.error(s.call(CONTEXT, {}, native, extra_headers={"X-User-Id":"admin","X-Role":"APP_WRITE"}), 401, 31001)
        s.update({"AdminEnabled": True, "AdminAccess": "NONE"})
        wait_for(lambda: s.call(CONTEXT, {})[0] == 403)
        self.error(s.call(CONTEXT, {}), 403, 31002)
        s.update({"AdminAccess": "READ"})
        wait_for(lambda: s.call(CONTEXT, {})[0] == 200)
        self.assertEqual(["APP_READ"], self.success(s.call(CONTEXT, {}))["permissions"])
        self.error(s.call(CREATE, APP), 403, 31002)
        s.update({"AdminAccess": "WRITE", "AdminManageAppIds": ["knowledge"]})
        wait_for(lambda: self.success(s.call(CONTEXT, {}))["permissions"] == ["APP_READ", "APP_WRITE"])
        self.create(s)
        self.error(s.call(CREATE, APP | {"appId": "other"}), 403, 31002)
        self.error(s.call(DETAIL, {"appId": "other"}), 403, 31002)
        self.error(s.call(CONTEXT, {}, extra_headers={"Origin": "https://untrusted.example.net"}), 401, 31001)
        self.error(s.call(CONTEXT, {}, extra_headers={"Host":"rebinding.example.org"}),401,31001)

    def test_strict_request_validation_and_error_schema(self):
        s = self.start()
        for path, body in [
            (CONTEXT, {"role":"admin"}),(LIST, {"page":0}),(LIST,{"pageSize":101}),
            (LIST, {"keyword": "x"*101}),(LIST,{"status":"UNKNOWN"}),(LIST,{"page":2.5}),
            (CREATE, APP | {"appName":"  "}),(CREATE, APP | {"appId":"UPPER"}),
            (CREATE, APP | {"requiredCapabilities":["display","display"]}),
            (CREATE, APP | {"requiredCapabilities":None}),(CREATE, APP | {"status":"PUBLISHED"}),
            (CREATE, APP | {"entryUrl":"http://apps.example.com/knowledge"}),
            (CREATE, APP | {"entryUrl":"https://user:pass@apps.example.com/knowledge"}),
            (CREATE, APP | {"entryUrl":"https://apps.example.com/knowledge?access_token=secret"}),
            (CREATE, APP | {"entryUrl":"https://apps.example.com/knowledge?token=abc?x=1"}),
            (CREATE, APP | {"entryUrl":"https://apps.example.com/knowledge#token=abc?x=1"}),
            (CREATE, APP | {"entryUrl":"https://apps.example.com/knowledge#/route?token=abc?x=1"}),
            (CREATE, APP | {"entryUrl":"https://apps.example.com/knowledge?%74oken=abc"}),
            (CREATE, APP | {"entryUrl":"https://apps.example.com/" + "字"*350}),
            (CREATE, APP | {"minBridgeVersion":"01.0.0"}),
            (CREATE, APP | {"minBridgeVersion":"1000000000.0.0"}),
            (STATUS, {"appId":"knowledge","status":"UNKNOWN","expectedRevision":1}),
            (STATUS, {"appId":"knowledge","status":"DRAFT","expectedRevision":9007199254740992}),
        ]:
            with self.subTest(path=path, body=body): self.error(s.call(path, body), 400, 31000)
        self.error(s.call(CONTEXT, raw=b"{"), 400, 31000)
        self.error(s.call(CREATE, APP|{"appName":"bad\u0000name"}),400,31000)
        self.error(s.call(CREATE, APP|{"appName":"bad\nname"}),400,31000)
        self.error(s.call(LIST,{"keyword":"bad\u0000name"}),400,31000)
        self.error(s.call(CONTEXT,raw='{}' .encode("utf-16")),400,31000)
        self.error(s.call(CONTEXT,raw=b'{"bad":"\xff"}'),400,31000)
        self.error(s.call(CONTEXT,raw=b'{}',extra_headers={"Content-Type":"application/json; charset=utf-16"}),400,31000)
        self.error(s.call(CONTEXT,raw=b'{}',extra_headers={"Content-Type":"text/json"}),400,31000)
        self.error(s.call(CONTEXT,raw=b'{' + b' '*65536),400,31000)

        self.error(s.call(CREATE, raw=b'{"appName":"\\uD800","appId":"knowledge","entryUrl":"https://apps.example.com/knowledge","minBridgeVersion":"1.0.0","requiredCapabilities":[]}'),400,31000)
        self.error(s.call(LIST, raw=b'{"page":1,"page":2}'), 400, 31000)
        self.error(s.call(CONTEXT), 400, 31000)
        self.error(s.call(DETAIL, {"appId":"missing"}), 404, 31003)

    def test_urls_capabilities_and_audience_no_mutation(self):
        s = self.start()
        self.error(s.call(CREATE, APP | {"entryUrl":"https://apps.example.com.evil.example/knowledge"}),200,31006)
        self.error(s.call(CREATE, APP | {"entryUrl":"https://apps.example.com:8443/knowledge"}),200,31006)
        self.error(s.call(CREATE, APP | {"requiredCapabilities":["unknown"]}),200,31009)
        row = self.create(s, APP | {"appId":"no-audience"})
        self.assertFalse(row["hasApprovedAudience"])
        self.error(s.call(STATUS, self.status(row,"PUBLISHED")),200,31007)
        self.assertEqual(row, self.detail(s, "no-audience"))
        self.assertEqual(1, self.success(s.call(LIST,{}))["total"])

    def test_noop_semantic_set_equality_state_and_conflicts(self):
        s = self.start()
        row = self.create(s, APP | {"requiredCapabilities":["microphone","display"]})
        self.assertEqual(["display","microphone"], row["requiredCapabilities"])
        self.error(s.call(CREATE, APP),409,31004)
        self.assertEqual(row, self.success(s.call(UPDATE, self.edit(row, requiredCapabilities=["microphone","display"]))))
        s.grant()
        row = self.success(s.upload(row))
        row = self.success(s.call(STATUS,self.status(row,"PUBLISHED")))
        self.assertSameRecord(row, self.success(s.call(STATUS,self.status(row,"PUBLISHED"))))
        self.assertSameRecord(row, self.success(s.call(UPDATE,self.edit(row,requiredCapabilities=["microphone","display"]))))
        self.error(s.call(UPDATE,self.edit(row,entryUrl="https://apps.example.com/other")),200,31008)
        self.error(s.call(UPDATE,self.edit(row,expectedRevision=1,requiredCapabilities=["unsupported"])),409,31005)
        self.assertSameRecord(row, self.detail(s))
        changed = self.success(s.call(UPDATE,self.edit(row,appName="  Renamed  ")))
        self.assertEqual("Renamed", changed["appName"])
        self.assertEqual(row["revision"]+1, changed["revision"])

    def test_concurrent_database_cas_and_durable_restart(self):
        s = self.start()
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _: s.call(CREATE,APP),range(2)))
        self.assertEqual([200,409], sorted(x[0] for x in outcomes))
        row = self.detail(s)
        # Separate independent Uvicorn processes share the PostgreSQL database,
        # proving CAS is database-backed rather than an in-process lock.
        other = self.start(shared=s)
        with ThreadPoolExecutor(max_workers=2) as pool:
            changed = list(pool.map(lambda item: item[0].call(UPDATE,self.edit(row,appName=item[1])),
                                    [(s,"First"),(other,"Second")]))
        self.assertEqual([200,409], sorted(x[0] for x in changed))
        result = self.detail(other)
        self.assertEqual(2,result["revision"])
        restarted = self.start(shared=s)
        self.assertEqual(result,self.detail(restarted))

    def test_dynamic_policy_and_unpublish_under_invalid_configuration(self):
        s = self.start()
        token = s.exchange()["accessToken"]
        row = self.create(s)
        s.grant()
        row = self.success(s.upload(row))
        row = self.success(s.call(STATUS,self.status(row,"PUBLISHED")))
        s.revoke()
        wait_for(lambda: not self.detail(s)["hasApprovedAudience"])
        self.assertEqual(row["revision"],self.detail(s)["revision"])
        self.assertEqual([],self.success(s.call(CATALOG,BASE_VERSION,token))["apps"])
        self.assertEqual([],self.success(s.call(MINE,{},token))["apps"])
        self.assertEqual(403,s.call(LAUNCH,BASE_VERSION|{"appId":"knowledge"},token)[0])
        self.error(s.call(STATUS,self.status(row,"PUBLISHED")),200,31007)
        s.grant()
        s.update({"CapabilityOptions":[{"Value":"microphone","Label":"麥克風"}]})
        wait_for(lambda: s.call(STATUS,self.status(row,"PUBLISHED"))[1]["code"]==31009)
        self.assertEqual(403,s.call(LAUNCH,BASE_VERSION|{"appId":"knowledge"},token)[0])
        s.update({"ApprovedOrigin":"https://other.example.org"})
        wait_for(lambda: s.call(STATUS,self.status(row,"PUBLISHED"))[1]["code"]==31006)
        draft=self.success(s.call(STATUS,self.status(row,"DRAFT")))
        self.assertEqual("DRAFT",draft["status"])
        self.assertEqual(row["revision"]+1,draft["revision"])
        self.assertSameRecord(draft,self.success(s.call(STATUS,self.status(draft,"DRAFT"))))

    def test_icon_validation_and_publish_without_icon(self):
        s=self.start()
        row=self.create(s)
        self.error(s.call(STATUS,self.status(row,"PUBLISHED")),200,31007)
        s.grant()
        self.error(s.call(STATUS,self.status(row,"PUBLISHED")),200,31011)
        self.error(s.upload(row,b"fake png"),400,31010)
        self.error(s.call(PREFIX+"uploadIcon",raw=b"invalid multipart delimiter",
            extra_headers={"Content-Type":"multipart/form-data; boundary=bad"}),400,31010)
        self.assertFalse(self.detail(s)["hasIcon"])
        self.assertEqual(1,self.detail(s)["revision"])
        self.error(s.call(CREATE,APP|{"iconUrl":"https://apps.example.com/icon.png"}),400,31000)
        row=self.success(s.upload(row))
        self.assertTrue(row["hasIcon"])
        self.assertEqual(2,row["revision"])
        with urllib.request.urlopen(row["iconUrl"],timeout=10) as image:
            self.assertEqual((32,32),Image.open(io.BytesIO(image.read())).size)
        self.error(s.upload(row|{"revision":1}),409,31005)
        for format in ("JPEG","WEBP"):
            data=io.BytesIO()
            Image.new("RGB",(48,48),(130,180,255)).save(data,format)
            row=self.success(s.upload(row,data.getvalue()))
            self.assertTrue(row["hasIcon"])
        data=io.BytesIO();Image.new("RGB",(1025,8)).save(data,"PNG")
        self.error(s.upload(row,data.getvalue()),400,31010)
        data=io.BytesIO()
        Image.new("RGB",(16,16),(0,0,0)).save(data,"WEBP",save_all=True,append_images=[Image.new("RGB",(16,16),(255,0,0))],duration=100,loop=0)
        self.error(s.upload(row,data.getvalue()),400,31010)
        self.error(s.upload(row,b"\x89PNG\r\n\x1a\n"),400,31010)


    def test_pagination_sort_search_status_and_management_scope(self):
        s = self.start()
        for app_id,name in [("zeta","Last"),("alpha","Alpha"),("beta","Alpha Tool")]:
            self.create(s,APP|{"appId":app_id,"appName":name})
        data=self.success(s.call(LIST,{"page":1,"pageSize":2}))
        self.assertEqual(["alpha","beta"],[x["appId"] for x in data["items"]])
        self.assertEqual(3,data["total"])
        self.assertEqual(3,self.success(s.call(LIST,{"page":1000000}))["total"])
        self.assertEqual([],self.success(s.call(LIST,{"page":1000000}))["items"])
        self.assertEqual(2,self.success(s.call(LIST,{"keyword":"  ALPHA "}))["total"])
        self.assertEqual(0,self.success(s.call(LIST,{"status":"PUBLISHED"}))["total"])
        s.update({"AdminManageAppIds":["beta"]})
        wait_for(lambda:self.success(s.call(LIST,{}))["total"]==1)
        self.assertEqual("beta",self.success(s.call(LIST,{}))["items"][0]["appId"])


if __name__=="__main__":
    unittest.main(verbosity=2)
