# MinIO｜應用圖示物件儲存 v0.2

Bucket 由部署環境配置，一個私有 bucket；key 約定：
`glasses/apps/{app_id}/icons/{uuid32}.{ext}（32 位小寫 hex，不含連字號）`

PG `apps.icon_object_key` 只保留目前生效物件 key，DRAFT 可空。PUBLISHED 要有有效圖示；constraint 只保證 key 非空，業務上架須確認物件有效。
`iconUrl` 從後端衍生讀取網址（私有 bucket 的短效簽名 GET，正式 HTTPS；隔離 Dev 本機 loopback HTTP 可用），絕不把簽名網址或 bucket 憑證存入 PG。
沒上傳前回預設圖作顯示，不能拿預設圖當真實上架資產；過期或讀取失敗 UI 回本地預設圖並可重查。

## 管理接口 v0.2

- 現有 create/update 請求取消可自由填寫的 iconUrl；回傳 iconUrl 仍維持唯讀，另以 hasIcon 告知真實物件是否已綁定。
- POST /api/admin-app/v1/uploadIcon, multipart/form-data：appId、expectedRevision、file。服務端驗權，限制 2 MiB 預設（環境可調），PNG/JPEG/WebP，實際圖像解碼及像素上限驗證（建議 1024×1024），不能只信任副檔名或 MIME。
- 回傳最新 App DTO、revision；前端先建草稿，再送 uploadIcon，合併為一次 user 工作流程；上傳失敗後保留草稿並可重試，不假裝已上架。
- 網頁及 Native 讀圖不變；物件 URL 由後端提供，所有管理寫入仍 POST。原生 vendor/model 設備接口未實作，此次不破壞 Native v0.1。

```mermaid
sequenceDiagram
    participant W as 管理端
    participant A as Platform API
    participant M as 私有 MinIO
    participant P as PostgreSQL
    W->>A: uploadIcon(appId, expectedRevision, file)
    A->>A: SSO / 管理範圍、影像驗證
    A->>M: PUT 唯一新 key
    M-->>A: 成功
    A->>P: 交易 CAS 更新 pointer + audit
    alt commit 已確認
      P-->>A: 新 revision
      A-->>W: App + 派生 iconUrl
    else 已確定失敗
      A->>P: 核對新 key 未被引用
      A->>A: 記錄待安全窗後離線清理
      A-->>W: 衝突 / 錯誤，原圖保留
    else commit 結果不明
      A->>P: 查詢 pointer；無法確認則延後清理
      A-->>W: 不確定結果，重新讀取 detail
    end
```

不在 PG transaction 中執行 MinIO PUT/DELETE 網路操作。不重用舊 key、不保存圖示版本歷史。目前不在 request 中執行刪除，亦未實作自動 GC worker；由管理員離線清理已不被引用的物件：
超過上傳/transaction/簽名 URL 的安全窗（例如待驗證的 24h grace），再查 PG 引用，確定未被引用才刪除。若 commit 不明不重用該 key。
暫不建通用 files 表；若後續有附件或業務文件多物件用例再定 schema。正式 MinIO bucket 私有、最小權限、HTTPS、金鑰由公司秘鑰管理；開發 Compose 不接入公司資料。

兩個資料庫不能組成單一 ACID transaction。此設計以 pointer CAS、孤兒清理與失敗核對避免誤刪，並以實際 MinIO roundtrip + PostgreSQL transaction test 驗證，不承諾跨兩服務永久強一致。
