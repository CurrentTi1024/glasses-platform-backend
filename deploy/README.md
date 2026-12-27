# PostgreSQL + MinIO 部署配置

本地開發使用 `compose.storage.yaml` 只啟動兩個依賴，port 綁 loopback。複製 `.env.storage.example` 為 `.env.storage`（git 忽略），自選唯一的本機憑證，再執行：

```sh
docker compose --env-file deploy/.env.storage -f deploy/compose.storage.yaml up -d
# 用具有 migration 權限的 DATABASE_URL 執行一次
alembic upgrade head
```

MinIO 由 operator 在 Console 或 `mc mb` 建立專屬私有 bucket；本服務不會建立 bucket、不改 bucket ACL，不接受使用者自訂 bucket name/key。生產 MinIO 請依公司設定 TLS、私有 endpoint 及最小權限。另需服務帳號可 HeadBucket（S3 ListBucket scoped 專用 bucket），讀取/寫入指定 icon prefix；不授 Delete 權限給一般 API process，孤兒清理由獨立執行者。

| 環境變數 | 說明 |
|---|---|
| `DATABASE_URL` | SQLAlchemy asyncpg URL；企業由 secret 管理；例如 postgresql+asyncpg://user:password@127.0.0.1:55432/glasses |
| `MINIO_ENDPOINT` | S3/MinIO 內部可達 URL；例 http://127.0.0.1:59000 |
| `MINIO_PUBLIC_ENDPOINT` | 瀏覽器可達、用於簽名 GET 的 URL；同 endpoint 可省略；不能擅自替換 signed URL host |
| `MINIO_BUCKET` | 已建立的私有 bucket |
| `MINIO_ACCESS_KEY`、`MINIO_SECRET_KEY` | 服務憑證（secret，不提交 Git） |
| `MINIO_REGION` | 預設 us-east-1，依部署區域配置 |
| `MINIO_MAX_ICON_BYTES` | 預設 2097152，允許 1024–10485760；上傳及重編碼後均檢查，像素 ≤ 1024 × 1024 |
| `MINIO_SIGNED_URL_SECONDS` | 預設 900，允許 60–3600 |
| `APP_ENV=development`、`DEV_FIXTURE_ENABLED=true` | 僅隔離本機 SSO 替代身分；若未明確設定則拒絕啟動 |
| `DEV_ADMIN_ENABLED=true` | 啟用本機合成管理員；不接受客戶端任意 role/header |
| `PG_POOL_SIZE`、`PG_MAX_OVERFLOW`、`PG_POOL_TIMEOUT`、`PG_COMMAND_TIMEOUT` | 預設 8、0、5 秒、10 秒，可調 |
| `MINIO_CONCURRENCY` | 預設 4，限制同步 S3/影像 CPU offload 同時執行數 |
| `GLASSES_TEST_PG_DSN` | 只供自動化測試的 disposable PostgreSQL 管理連線，須能建刪測試資料庫；示例 postgresql://user:password@127.0.0.1:55432/postgres |
| `GLASSES_ALLOW_DEVELOPMENT_SMOKE=true` | 明確許可執行隔離測試；僅 loopback |

多 Pod 借用 SQLAlchemy AsyncEngine pooling，每 API process 一個 engine（不得每個請求創建 pool）；總潛在連線 = pod × worker process × (PG_POOL_SIZE + PG_MAX_OVERFLOW)，按實際 PG max_connections 和工作量配置，並預留 migration/維護連線。Alembic migration 在部署前執行，runtime 檢查八表與 public.alembic_version 預期 001，不自動進版；runtime role 僅需 SELECT version table。001_init.sql 只是 canonical DDL 參考，首次只執行 Alembic，不重覆執行 raw SQL。曾手動建 baseline 的 DB 僅在 DBA 完整驗證 schema/constraints 確實等同該 revision 後，才手動使用 alembic stamp 001；不自動 stamp。SQL 使用明確 `glasses.` schema，runtime role 按需求授 SELECT/INSERT/UPDATE；並授 operation_logs identity sequence 的必要 USAGE，不能授 DDL 或刪除 audit logs。

公司環境改 secret/host 即可連已部署 PG、MinIO，正式應用連線應採 PostgreSQL SSL 驗證（已配置 CA/hostname；SQLAlchemy asyncpg URL 使用 ?ssl=verify-full，憑證信任與主機名稱須由部署環境核對），MinIO HTTPS。尚未完成可信 SSO 入口前一律 fail closed；禁止把 fixture 暴露到 LAN 或以反代繞過 loopback限制。原 Native 票據僅合成占位，非正式可兌換憑證。

MinIO icon 替換先 PUT 新 key、後短 PG transaction CAS；沒有跨兩套服務的原子交易。API 不立即刪除舊 key 或不確定提交結果的新 key，避免刪除成功生效的圖片。離線清理者在大於最長 upload/commit/簽名 TTL 的保守 grace（例如 24h，按生產驗證）後，再查 PG 當前全部指標及確認 DB 可用，僅刪除未引用物件；DB 查詢失敗則跳過。此期不自動部署 GC job。


## GitHub Actions 共用 storage fixture

公開 Quay MinIO image pull 曾回 401；CI 不再依賴該 image。Backend 與 Frontend
在 GitHub runner 使用 `actions/setup-go@v5`、Go **1.24.7**，執行同一入口：

```yaml
- uses: actions/setup-go@v5
  with:
    go-version: "1.24.7"
    cache: false
- run: bash deploy/ci-storage.sh start   # Frontend 已 checkout backend 時改為 backend/deploy/ci-storage.sh
# 在獨立步驟執行 API / browser 測試
- if: always()
  run: bash deploy/ci-storage.sh stop
```

腳本只在 GitHub Actions runner 啟動；先將隨機憑證 masked 並寫入
`GITHUB_ENV`，用唯一 `COMPOSE_PROJECT_NAME` 管理 PostgreSQL container，
Compose 只啟動 postgres。MinIO 官方 release tag
`RELEASE.2025-09-07T16-13-09Z` 對應 commit
`07c3a429bfed433e49018cb0f78a52145d4bedeb`，在 runner temp checkout，
校驗 commit 後以 Go 編譯**未修改 upstream 原始碼**，直接於 127.0.0.1:59000
啟動（不使用本地 source loopback patch）。正式 CI 仍需實際通過才算未修改官方版本驗收。

後續 steps 自動取得 `DATABASE_URL`（glasses database）、
`GLASSES_TEST_PG_DSN`（postgres 管理 database）、`MINIO_ENDPOINT`、
`MINIO_PUBLIC_ENDPOINT`、`MINIO_ACCESS_KEY`、`MINIO_SECRET_KEY`、
`POSTGRES_USER`、`POSTGRES_PASSWORD`、`COMPOSE_PROJECT_NAME`、
`GLASSES_ALLOW_DEVELOPMENT_SMOKE`。Frontend 自己設定合成測試桶名及明確
Development flags，執行 Alembic 並建立測試 bucket。使用同一 Compose 檔的 psql
指令會自動使用該 project，不能另外自行命名 project。始終以 `always()`
清理同一個測試 project、MinIO process 與 disposable runner temp。

本機 Compose 仍可設定 `MINIO_IMAGE`（核准可拉取的官方 MinIO mirror/tag）；
不因 CI 改變公司既有 PostgreSQL/MinIO 的連接方式。若官方 PostgreSQL image
亦無法拉取，CI 會明確失敗，不回退到 mock 或不同資料庫。
