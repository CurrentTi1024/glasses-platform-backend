# Glasses Platform Backend

Python 3.12、FastAPI、SQLAlchemy 2 async/asyncpg、Alembic、PostgreSQL、MinIO（S3 API）。
Native v0.1 與 Admin v0.2 共用 PostgreSQL App Registry；公司 SSO 尚未整合，服務只允許明確 opt-in、loopback 的 Development 合成身分，Production 啟動拒絕。

## 契約與資料設計

- [Native v0.1](contracts/Glasses_Native_API_v0.1.md)：原 5 個呼叫及既有 catalog；其餘 Native/WSS 未實作。
- [Admin v0.2](contracts/admin/Glasses_Platform_Admin_API_v0.2.md)：6 個 JSON POST + 1 個 multipart uploadIcon。
- [資料設計與 ERD](docs/database/README.md)、[版本化 migration](migrations/versions/001_initial_schema.py)。
- [部署配置](deploy/README.md)。

## 本機啟動

Python 3.12 + Docker Compose（既有企業 PostgreSQL/MinIO 直接配置 host，不需要 Compose）。
建立專屬本機憑證、私有 bucket，執行明確 Alembic migration：

```sh
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.lock
docker compose --env-file deploy/.env.storage -f deploy/compose.storage.yaml up -d
# 在 shell 或秘密配置中設定 DATABASE_URL、MINIO_*（參考 deploy/README.md）
alembic upgrade head
APP_ENV=development DEV_FIXTURE_ENABLED=true DEV_ADMIN_ENABLED=true \
  python -m uvicorn app.main:app --host 127.0.0.1 --port 5080 --no-proxy-headers
```

runtime 不建立 schema/seed/bucket，Alembic 由 migration role 單獨進版，啟動要求 public.alembic_version=001。001_init.sql 是 canonical DDL 參考（Alembic 自動使用），新環境只執行 Alembic，不要另執行 raw SQL。舊手動 baseline 若需接管，須先由 operator 完整核對 schema/約束後明確 stamp，不自動補進版紀錄。預先建立 IOS 版本政策；app 建立後由授權的 pilot 管理者配置 audience，加入 app 的會員關聯另外存 user_apps；正式管理 CRUD 留待後續約定。未上傳真正圖示或沒有核准 audience 不能發布。圖示輸入 PNG/JPEG/WebP 解碼、去 metadata 後轉 PNG，PG 只存 UUID object key，讀取 URL 由私有 MinIO 短效簽名。

## 真實測試

```sh
pip install -r tests/requirements.txt -r tests/requirements.storage.txt -r contracts/admin/requirements.txt
python contracts/admin/validate_contract.py
GLASSES_ALLOW_DEVELOPMENT_SMOKE=true python -m unittest discover -s tests -p 'test_*.py' -v
```

只指向 disposable loopback PG + MinIO；測試自行建立/刪除獨立 PG database 和 bucket。另有 [pg_icon_smoke.py](tests/pg_icon_smoke.py) 驗證 signed URL 實際下載、兩程序 CAS、授權與重啟、操作稽核；執行前需新空白測試資料庫先 Alembic upgrade。實測與限制 [storage-verification.md](tests/storage-verification.md)。

正式 SSO 信任來源、CSRF、企業 MinIO 權限、K8s部署、備份、完整正式票據兌換，以及設備/設定等其餘 API 尚未實作。本階段不聲稱可直接對外上線。

## Native 登入／初始化 v0.2（12/28 Review）

候選 [五接口](contracts/native-login/Glasses_Native_Login_API_v0.2.md)、[OpenAPI](contracts/native-login/openapi.json) 與 [四表/ERD](docs/database/native-login.md)。現行 v0.1 fixture、001 migration 仍可運行；本輪只有文件設計，公司 SSO 與新版 runtime 尚待驗證。
