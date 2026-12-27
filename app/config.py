"""Explicit environment-owned configuration; no production SSO fixture fallback."""
from dataclasses import dataclass
from pathlib import Path
import ipaddress
import json
import os
from urllib.parse import urlsplit

DEFAULT_FIXTURE = {
    "AdminUserId": "test-admin", "AdminDisplayName": "測試管理員",
    "AdminDepartmentId": "test-dept", "AdminDepartmentName": "測試部門",
    "NativeUserId": "u-01", "NativeDepartmentId": "test-dept",
    "AdminEnabled": False, "AdminAccess": "WRITE", "AdminManageAppIds": ["*"],
    "DefaultIconUrl": "https://apps.example.com/icons/default.svg",
    "CapabilityOptions": [{"Value": "display", "Label": "文字顯示"}, {"Value": "microphone", "Label": "麥克風"}],
    "AuthCode": "demo-code", "CodeVerifier": "demo-verifier",
    "RedirectUri": "https://app.example.com/callback", "TokenExpiresIn": 3600,
    "ApprovedOrigin": "https://apps.example.com", "AllowedCapabilities": ["display"],
    "BoundDeviceIds": ["dev-01"],
}

def enabled(name: str) -> bool:
    return os.environ.get(name, "").lower() == "true"

def is_loopback(host: str | None) -> bool:
    if host == "localhost":
        return True
    try:
        addr = ipaddress.ip_address(host or "")
        return addr.is_loopback or bool(getattr(addr, "ipv4_mapped", None) and addr.ipv4_mapped.is_loopback)
    except ValueError:
        return False

def fixture() -> dict:
    result = DEFAULT_FIXTURE.copy()
    path = os.environ.get("DEV_FIXTURE_CONFIG_PATH")
    if path:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict): raise RuntimeError("Invalid local development fixture.")
        result.update(data)
    if "DEV_ADMIN_ENABLED" in os.environ:
        result["AdminEnabled"] = enabled("DEV_ADMIN_ENABLED")
    return result

def int_env(name: str, default: int, lower: int, upper: int) -> int:
    value = int(os.environ.get(name, str(default)))
    if not lower <= value <= upper: raise RuntimeError(f"Invalid configuration: {name}")
    return value

def endpoint(value: str) -> str:
    parsed = urlsplit(value)
    if not parsed.hostname or parsed.username or parsed.password or parsed.path not in ("","/") or parsed.query or parsed.fragment:
        raise RuntimeError("Invalid MinIO endpoint.")
    if parsed.scheme != "https" and not (parsed.scheme == "http" and is_loopback(parsed.hostname)):
        raise RuntimeError("MinIO HTTPS required (Development loopback HTTP permitted).")
    return value.rstrip("/")

@dataclass(frozen=True)
class Settings:
    database_url: str
    pool_size: int
    max_overflow: int
    pool_timeout: int
    db_command_timeout: int
    minio_endpoint: str
    minio_public_endpoint: str
    minio_bucket: str
    minio_access_key: str
    minio_secret_key: str
    minio_region: str
    max_icon_bytes: int
    signed_url_seconds: int
    object_concurrency: int

    @classmethod
    def load(cls):
        if os.environ.get("APP_ENV") != "development" or not enabled("DEV_FIXTURE_ENABLED"):
            raise RuntimeError("Opt-in Development fixture only. Production identity is not implemented.")
        url = os.environ.get("DATABASE_URL","")
        if not url.startswith("postgresql+asyncpg://"):
            raise RuntimeError("DATABASE_URL must use PostgreSQL + asyncpg.")
        internal = endpoint(os.environ.get("MINIO_ENDPOINT",""))
        public = endpoint(os.environ.get("MINIO_PUBLIC_ENDPOINT",internal))
        bucket, access, secret = (os.environ.get(name,"") for name in ("MINIO_BUCKET","MINIO_ACCESS_KEY","MINIO_SECRET_KEY"))
        if not all((bucket,access,secret)): raise RuntimeError("Private MinIO bucket and credentials required.")
        return cls(url,int_env("PG_POOL_SIZE",8,1,100),int_env("PG_MAX_OVERFLOW",0,0,100),
                   int_env("PG_POOL_TIMEOUT",5,1,60),int_env("PG_COMMAND_TIMEOUT",10,1,120),
                   internal,public,bucket,access,secret,os.environ.get("MINIO_REGION","us-east-1"),
                   int_env("MINIO_MAX_ICON_BYTES",2*1024*1024,1024,10*1024*1024),
                   int_env("MINIO_SIGNED_URL_SECONDS",900,60,3600),int_env("MINIO_CONCURRENCY",4,1,16))
