# PostgreSQL / MinIO v0.2 Python 驗證

- Python 3.12 / FastAPI 0.168.5 / SQLAlchemy 2.1.10 / asyncpg 0.32.0 / Alembic 1.20.1，實際測試 dependency lock。
- PostgreSQL **17.12 真實 server**，Alembic upgrade head 建立八表及 migration history；再次 upgrade no-op，current 001 (head)。verify_001.sql 真實通過八表、PK/unique/NOT NULL/FK、狀態及 icon 規約、CAS、部門授權與設備綁定、數字版本順序、audit JSON、共用設定 constraints。
- Python Uvicorn 真 HTTP 完整回歸 20/20 PASS 三輪（48.798s、50.426s、最終 **57.638s**），每測項獨立 PostgreSQL DB 透過 Alembic 進版及獨立 MinIO bucket。含 7 Admin、新增 icon、原 6 Native、輸入與拒絕（NUL/控制字元、非法 UTF-8/UTF-16、非 UTF-8 charset、錯誤 media type、>65KiB）、部門授權及會員、雙程序 CAS、no-op、重啟、撤權、真 PNG signed URL read、JPEG/WebP 轉 PNG、動畫/高像素/截斷圖片拒絕。
- 獨立 reviewer 修正後 targeted 5/5 PASS（14.389s）與真 Vite proxy rerun PASS；最後加入 Alembic head gate 後 targeted **6/6 PASS（23.895s）**，含 missing/empty/wrong-head 三種 startup拒絕、惡意 Host、畸形 multipart、嚴格編碼、auth及 end-to-end。完整測試集現有 21 個方法；上述 20 個完整回歸結果是新增 migration gate 前，未把 targeted 結果冒充全量 21/21。
- Canonical Admin OpenAPI validator PASS：OpenAPI3.1、7 operations、48 error examples、8 flow steps、13 edge scenarios、13 invalid requests rejected。
- 額外 Python `tests/pg_icon_smoke.py` PASS：真 HTTP upload、短效簽名 URL 下載、MinIO HEAD、替換新 key 保留舊物件、跨兩獨立 Uvicorn process CAS、共用 Native、撤權、restart、同交易 audit。
- 實際 Vite 7.3.8 dev proxy → Uvicorn → PostgreSQL/MinIO 的 cross-stack HTTP smoke PASS；全部七個 Admin 路徑、十次 Admin 呼叫（含 duplicate/stale conflict）、Native auth/catalog/mine/launch、圖示、撤權及名稱更新；未執行瀏覽器 UI screenshot/真機驗收。
- AST syntax PASS，實際 router 13 路徑（Admin 7 與 v0.2 OpenAPI 完全相符，Native 6 為原 Native v0.1 subset）。原 Native OpenAPI 文件 byte unchanged。
- **MinIO 環境限制**：官方 tag RELEASE.2025-09-07T16-13-09Z (07c3a429bfed433e49018cb0f78a52145d4bedeb) source 真實編譯，但未修改 binary（包含明確 loopback-only 重新執行）因 cloud sandbox 禁止 host interface enumeration 於 netlinkrib operation not permitted 停止。本機測試使用該官方來源的 test-only variant，僅將 cmd/net.go 的 mustGetLocalIPs() 返回明確的 127.0.0.1、::1，不讀取受限 host interface；不修改 S3/object store 實作，不作未修改官方 binary 或 Production 驗收。官方 image 的 GitHub Actions pull 曾回 401。CI 現改由 Go 1.24.7 編譯 pinned、未修改的官方 MinIO source tag，再執行同一完整測試，需重新通過該環境；不把此配置更動冒充已通過。
- 公司正式 SSO、內網 Pg/MinIO/K8s、真機及業務票據兌換尚未驗收。Dev fixture 非 Production 認證。
