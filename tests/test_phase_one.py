"""Live Kestrel HTTP contract tests, not a mocked API client."""
import contextlib
from concurrent.futures import ThreadPoolExecutor
import json
import os
import pathlib
import shutil
import socket
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request

import jsonschema
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
DLL = ROOT / "src/bin/Release/net10.0/Platform.dll"
SCHEMA = yaml.safe_load((ROOT / "contracts/openapi.yaml").read_text(encoding="utf-8"))
ADMIN_SCHEMA = yaml.safe_load((ROOT / "contracts/admin/openapi.yaml").read_text(encoding="utf-8"))
DOTNET = os.environ.get("DOTNET_BIN", "dotnet")
AUTH = "/api/auth/v1/exchange"
VERSION = "/api/version/v1/check"
BOOTSTRAP = "/api/config/v1/bootstrap"
MINE = "/api/app/v1/mine"
LAUNCH = "/api/app/v1/launch"
CATALOG = "/api/app/v1/catalog"
AUTH_REQUEST = SCHEMA["paths"][AUTH]["post"]["requestBody"]["content"]["application/json"]["example"]
ABSENT = object()


def wait_for(predicate, timeout=8):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(0.05)
    raise AssertionError("Timed out waiting for committed configuration/endpoint state")


def env_for(environment, enabled):
    env = {
        key: value for key, value in os.environ.items()
        if key not in ("ASPNETCORE_ENVIRONMENT", "DOTNET_ENVIRONMENT")
        and not key.lower().startswith("developmentfixture__")
    }
    return env | {
        "ASPNETCORE_ENVIRONMENT": environment,
        "DOTNET_ENVIRONMENT": environment,
        "DevelopmentFixture__Enabled": "true" if enabled else "false",
    }


class FixtureServer:
    def __init__(self, changes=None):
        self.temp = tempfile.TemporaryDirectory(prefix="tglasses-platform-test-")
        self.content = pathlib.Path(self.temp.name)
        for name in ("appsettings.json", "appsettings.Development.json"):
            shutil.copyfile(ROOT / "src" / name, self.content / name)
        self.config = self.content / "appsettings.Development.json"
        if changes:
            self.update(changes)

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as port:
            port.bind(("127.0.0.1", 0))
            self.port = port.getsockname()[1]
        self.log = (self.content / "server.log").open("w+")
        self.proc = subprocess.Popen(
            [DOTNET, str(DLL), "--urls", f"http://127.0.0.1:{self.port}", "--contentRoot", str(self.content)],
            stdout=self.log,
            stderr=subprocess.STDOUT,
            env=env_for("Development", True),
        )
        try:
            wait_for(self._ready)
        except BaseException:
            self.log.flush()
            self.log.seek(0)
            print(self.log.read())
            self.close()
            raise

    def _ready(self):
        if self.proc.poll() is not None:
            raise AssertionError("Fixture server terminated before opening its local port")
        try:
            with socket.create_connection(("127.0.0.1", self.port), timeout=0.1):
                return True
        except OSError:
            return False

    def update(self, changes):
        content = json.loads(self.config.read_text(encoding="utf-8"))
        content["DevelopmentFixture"].update(changes)
        pending = self.config.with_suffix(".new")
        pending.write_text(json.dumps(content), encoding="utf-8")
        pending.replace(self.config)

    def call(self, path, body=ABSENT, token=None, method="POST", raw=None, extra_headers=None):
        headers = dict(extra_headers or {})
        if token is not None:
            headers["Authorization"] = "Bearer " + token
        data = None
        if raw is not None or body is not ABSENT:
            headers["Content-Type"] = "application/json"
            data = raw if raw is not None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", data=data, headers=headers, method=method
        )
        try:
            response = urllib.request.urlopen(request, timeout=3)
        except urllib.error.HTTPError as error:
            response = error
        with contextlib.closing(response):
            status, content = response.status, response.read()
        parsed = json.loads(content) if content and (status == 200 or path in ADMIN_SCHEMA["paths"]) else None
        if status == 200 and path in SCHEMA["paths"]:
            schema = SCHEMA["paths"][path]["post"]["responses"]["200"]["content"]["application/json"]["schema"]
            jsonschema.Draft202012Validator(schema).validate(parsed)
        if path in ADMIN_SCHEMA["paths"]:
            schema = ADMIN_SCHEMA["paths"][path]["post"]["responses"].get(str(status), {}).get("content", {}).get("application/json", {}).get("schema")
            if schema is not None:
                jsonschema.Draft202012Validator({"components": ADMIN_SCHEMA["components"], **schema}, format_checker=jsonschema.FormatChecker()).validate(parsed)
        return status, parsed

    def exchange(self):
        status, doc = self.call(AUTH, AUTH_REQUEST)
        assert status == 200 and doc["code"] == 0, (status, doc)
        return doc["data"]

    def close(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        self.log.close()
        self.temp.cleanup()


class PhaseOne(unittest.TestCase):
    def start(self, changes=None):
        server = FixtureServer(changes)
        self.addCleanup(server.close)
        return server

    def assert_success(self, response):
        status, payload = response
        self.assertEqual(200, status)
        self.assertEqual({"code", "message", "data"}, set(payload))
        self.assertEqual(0, payload["code"], payload)
        return payload["data"]

    def assert_failure(self, response, code):
        status, payload = response
        self.assertEqual(200, status)
        self.assertEqual(code, payload["code"])
        self.assertIsNone(payload["data"])

    def test_normal_five_calls_return_contract_and_approved_entry(self):
        server = self.start()
        credentials = server.exchange()
        token = credentials["accessToken"]
        self.assertGreaterEqual(len(token), 32)
        self.assertNotEqual(token, credentials["refreshToken"])
        self.assertEqual(3600, credentials["expiresIn"])

        self.assertEqual(
            {"minAppVersion": "1.0.0", "latestAppVersion": "1.1.0", "forceUpdate": False},
            self.assert_success(server.call(VERSION, {"appVersion": "1.0.0"}, token)),
        )
        self.assertEqual(
            {"enabledAppIds": ["knowledge"], "allowedCapabilities": ["display"], "boundDeviceIds": ["dev-01"]},
            self.assert_success(server.call(BOOTSTRAP, {"appVersion": "1.0.0", "bridgeVersion": "1.0.0"}, token)),
        )
        mine = self.assert_success(server.call(MINE, {}, token))["apps"]
        self.assertEqual("knowledge", mine[0]["appId"])
        self.assertEqual("企業知識庫", mine[0]["appName"])

        request = {"appId": mine[0]["appId"], "appVersion": "1.0.0", "bridgeVersion": "1.0.0"}
        first = self.assert_success(server.call(LAUNCH, request, token))
        second = self.assert_success(server.call(LAUNCH, request | {"deviceId": "dev-01"}, token))
        self.assertEqual("https://apps.example.com/knowledge", first["entryUrl"])
        self.assertEqual(["display"], first["grantedCapabilities"])
        self.assertEqual(60, first["expiresIn"])
        self.assertNotIn(first["launchTicket"], first["entryUrl"])
        self.assertNotIn(token, first["entryUrl"])
        self.assertNotEqual(first["launchTicket"], second["launchTicket"])

    def test_catalog_rename_refresh_without_native_update(self):
        server = self.start({"AdminEnabled": True})
        token = server.exchange()["accessToken"]
        old = self.assert_success(server.call(MINE, {}, token))["apps"]
        self.assertEqual("企業知識庫", old[0]["appName"])
        # Registry is now persisted and shared. Rename via Admin rather than a
        # duplicate mutable config field, then verify same Native contract behavior.
        detail = self.assert_success(server.call("/api/admin-app/v1/detail", {"appId": "knowledge"}))
        update = {k: detail[k] for k in ("appId", "appName", "iconUrl", "entryUrl", "minBridgeVersion", "requiredCapabilities")}
        self.assert_success(server.call("/api/admin-app/v1/update", update | {"appName": "新版企業知識庫", "expectedRevision": detail["revision"]}))
        wait_for(lambda: self.assert_success(server.call(MINE, {}, token))["apps"][0]["appName"] == "新版企業知識庫")

    def test_stale_icon_cannot_launch_after_permission_revocation(self):
        server = self.start()
        token = server.exchange()["accessToken"]
        item = self.assert_success(server.call(MINE, {}, token))["apps"][0]
        request = {"appId": item["appId"], "appVersion": "1.0.0", "bridgeVersion": "1.0.0"}
        self.assert_success(server.call(LAUNCH, request, token))
        server.update({"AppGranted": False})
        wait_for(lambda: self.assert_success(server.call(MINE, {}, token))["apps"] == [])
        self.assertEqual(403, server.call(LAUNCH, request, token)[0])
        bootstrap = self.assert_success(server.call(BOOTSTRAP, {"appVersion": "1.0.0", "bridgeVersion": "1.0.0"}, token))
        self.assertEqual([], bootstrap["enabledAppIds"])

    def test_old_version_rejected_and_numeric_comparison_not_lexicographic(self):
        server = self.start({"MinAppVersion": "1.9.0", "LatestAppVersion": "1.10.0"})
        token = server.exchange()["accessToken"]
        self.assertTrue(self.assert_success(server.call(VERSION, {"appVersion": "1.8.9"}, token))["forceUpdate"])
        self.assertFalse(self.assert_success(server.call(VERSION, {"appVersion": "1.10.0"}, token))["forceUpdate"])
        self.assert_failure(
            server.call(LAUNCH, {"appId": "knowledge", "appVersion": "1.8.9", "bridgeVersion": "1.0.0"}, token), 30004
        )
        for invalid in ("bad", "1.0", "1.-1.0", "1.0.0\n", "01.0.0", "9999999999999.0.0"):
            with self.subTest(invalid=invalid):
                self.assert_failure(server.call(VERSION, {"appVersion": invalid}, token), 11002)

    def test_identity_expiry_wrong_credentials_replay_and_scope(self):
        server = self.start({"TokenExpiresIn": 1})
        for key in ("authCode", "codeVerifier", "redirectUri"):
            self.assert_failure(server.call(AUTH, AUTH_REQUEST | {key: "wrong"}), 10001)
        self.assertEqual(401, server.call(MINE, {})[0])
        self.assertEqual(401, server.call(MINE, {}, "wrong-token")[0])
        token = server.exchange()["accessToken"]
        self.assert_failure(server.call(AUTH, AUTH_REQUEST), 10001)
        self.assert_success(server.call(MINE, {}, token))
        wait_for(lambda: server.call(MINE, {}, token)[0] == 401)

    def test_app_boundaries_unknown_app_foreign_device_bridge_capabilities_and_origin(self):
        server = self.start()
        token = server.exchange()["accessToken"]
        request = {"appId": "knowledge", "appVersion": "1.0.0", "bridgeVersion": "1.0.0"}
        self.assertEqual(403, server.call(LAUNCH, request | {"appId": "unknown"}, token)[0])
        self.assertEqual(403, server.call(LAUNCH, request | {"deviceId": "foreign"}, token)[0])
        self.assert_failure(server.call(LAUNCH, request | {"bridgeVersion": "0.9.0"}, token), 30004)
        server.update({"AllowedCapabilities": ["microphone"]})
        wait_for(lambda: server.call(LAUNCH, request, token)[1]["code"] == 30004)
        server.update({"ApprovedOrigin": "https://apps.example.com.evil.example"})
        wait_for(lambda: server.call(LAUNCH, request, token)[0] == 403)

    def test_optional_body_no_devices_malformed_json_and_deferred_routes(self):
        server = self.start({"BoundDeviceIds": []})
        token = server.exchange()["accessToken"]
        self.assert_success(server.call(MINE, token=token))
        self.assertEqual(400, server.call(MINE, [], token)[0])
        self.assertEqual(400, server.call(MINE, None, token)[0])
        self.assertEqual(400, server.call(MINE, token=token, raw=b"{")[0])
        self.assertEqual(400, server.call(VERSION, {"appVersion": False}, token)[0])
        self.assertEqual(405, server.call(MINE, token=token, method="GET")[0])
        self.assertEqual(
            [], self.assert_success(server.call(BOOTSTRAP, {"appVersion": "1.0.0", "bridgeVersion": "1.0.0"}, token))["boundDeviceIds"]
        )
        self.assert_success(server.call(LAUNCH, {"appId": "knowledge", "appVersion": "1.0.0", "bridgeVersion": "1.0.0"}, token))
        implemented = {AUTH, VERSION, BOOTSTRAP, MINE, LAUNCH, CATALOG}
        for deferred in SCHEMA["paths"].keys() - implemented:
            with self.subTest(deferred=deferred):
                self.assertEqual(404, server.call(deferred, {}, token)[0])

    def test_concurrent_exchange_is_one_use(self):
        server = self.start()
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _: server.call(AUTH, AUTH_REQUEST), range(2)))
        self.assertEqual([200, 200], [status for status, _ in outcomes])
        self.assertEqual([0, 10001], sorted(doc["code"] for _, doc in outcomes))
        token = next(doc["data"]["accessToken"] for _, doc in outcomes if doc["code"] == 0)
        self.assert_success(server.call(MINE, {}, token))

    def test_unpublished_app_is_not_listed_and_cannot_be_launched(self):
        server = self.start({"AppEnabled": False})
        token = server.exchange()["accessToken"]
        self.assertEqual([], self.assert_success(server.call(MINE, {}, token))["apps"])
        self.assertEqual(
            [], self.assert_success(server.call(BOOTSTRAP, {"appVersion": "1.0.0", "bridgeVersion": "1.0.0"}, token))["enabledAppIds"]
        )
        self.assertEqual(403, server.call(LAUNCH, {"appId": "knowledge", "appVersion": "1.0.0", "bridgeVersion": "1.0.0"}, token)[0])
        self.assert_failure(server.call(BOOTSTRAP, {"appVersion": "1.0.0", "bridgeVersion": "invalid"}, token), 11001)

    def test_mock_cannot_start_with_production_or_without_explicit_opt_in(self):
        for env_name, enabled in (("Production", True), ("Development", False)):
            with self.subTest(environment=env_name, opt_in=enabled):
                with tempfile.TemporaryDirectory(prefix="tglasses-startup-test-") as cwd:
                    process = subprocess.run(
                        [DOTNET, str(DLL), "--contentRoot", cwd],
                        capture_output=True,
                        text=True,
                        env=env_for(env_name, enabled),
                        timeout=5,
                    )
                self.assertNotEqual(0, process.returncode)
                self.assertIn("opt-in Development fixture only", process.stderr)


if __name__ == "__main__":
    if not DLL.exists():
        raise SystemExit("Build the Release Platform first: dotnet build src/Platform.csproj -c Release")
    unittest.main(verbosity=2)
