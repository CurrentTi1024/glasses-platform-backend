# Platform Admin v0.2｜契約與 Python 實作驗證

2026-12-27；現行文件僅保留 Admin v0.2。Native v0.1 契約原檔維持不變。

- 既有類別：6 JSON POST；新增獨立 multipart uploadIcon。回傳 iconUrl 由 MinIO object key 衍生，新增 hasIcon；create/update 不接受 iconUrl。
- PostgreSQL 8 表 canonical SQL 及 Alembic 001；上架需有效圖示、核准 audience、核准 origin/能力。個人加入與授權分開，revision CAS 與成功 audit 同交易。
- 安全回歸修正：嚴格 JSON/UTF-8、NUL/控制字元、multipart parser錯誤、loopback peer/Host gate，僅 opt-in dev fixture；正式 SSO fail closed。
- migration readiness 驗證 public.alembic_version = 001，拒絕 unversioned/wrong head；不自動進版或 stamp。
- 自動化契約驗證 PASS：OpenAPI 3.1, 7 operations, 48 error examples, 8 flow steps, 13 edge scenarios, 13 invalid requests rejected。
- 完整 HTTP、signed image、CAS、Vite 開發代理與獨立 reviewer 結果見 [現行驗證記錄](../../tests/storage-verification.md)。實測使用 PostgreSQL 真實 server + 明確標註的 MinIO test-only loopback source variant，不代表未修改官方 MinIO/正式公司 SSO/真機生產驗收。

舊契約歷史由 Git 留存，請勿以歷史例子開發新功能。
