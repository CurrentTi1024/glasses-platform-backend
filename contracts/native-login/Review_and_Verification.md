# Native Login v0.2｜設計 Review 與驗證

2026-12-28 · 以「整理登入接口」最新決議及 Backend 既有 v0.1 Native/001 schema 為基礎。此次 commit 只更新文件和候選 OpenAPI；不修改應用程式、既有 fixture、Admin 合約或 migration。

| Review | 發現 | 修正 |
|---|---|---|
| APP/Platform 責任 | v0.1 04/05 重疊且 04 原含登入後資訊 | 5 接口；公開 Bootstrap 僅版本 Enum/全域維護，個人資料與權限分離，日後移除舊 05 前確認 APP 既有資料使用 |
| Identity | 公司 SSO 實際 sub/issuer/交換/續期未知；現有業務 user_id 是外部文字鍵 | 明確身份/內部 BIGINT 不混用，部門 ID 與名稱分開，禁止碰撞自動合併；四表為候選並寫清舊資料映射 |
| Token | 只改 refresh_token_hash 無法辨識已使用舊 token 所屬 Session | 候選 generation + MAC 完整性 + PG 原子旋轉、撤銷；不新增 refresh-token 表，待公司 IAM 確認自管 token 是否必要 |
| Config/Version | 既有版本策略和配置表與最新設計可能重疊 | app_versions 唯一 active，build 數值，system_configs key+JSONB，確認原配置分類與映射後切換、不雙寫 |
| 運行與風險 | 現行八表及 fixture 已被其他同事參考 | 保留 as-is machine contract，明確 v0.2 下一版，禁止錯稱已切出 production。未確認公司 SSO/MDM 不發正式憑證 |

## 已完成文件驗證（Dot Cloud）

- OpenAPI 3.1 formal validator PASS。
- Draft 2020-12 驗證 5 個 POST 的 45 個 request/response examples；六種錯誤請求/型別負向示例拒絕。
- 新舊 route 清單對照：合併兩支 Bootstrap/Version，新增 Logout，其他 11 HTTP/WSS 不變；舊 16 HTTP 契約檔未改。
- 更新文件相對連結檢查及 git diff --check PASS。欄位由 API camelCase 映射至 DB snake_case；userId 為十進位 BIGINT 字串。
- 本次為文件 Review，**沒有**執行新 PostgreSQL schema、真實 IAM、K8s 或 Native app 端到端安全測試，也沒有更改部署。後續實作依五接口和四表的 release gate，與公司 SSO 確認後再鎖定合約。
