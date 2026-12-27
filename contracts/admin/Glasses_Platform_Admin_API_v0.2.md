# Glasses Platform 管理前後端 API v0.2

2026-12-27 · PostgreSQL + MinIO 圖示遷移契約。範圍：`glasses-platform-frontend` ↔ `glasses-platform-backend`。原六支管理路徑維持 v1，新增加 uploadIcon。配合 [OpenAPI 3.1](openapi.yaml)、[Mock JSON](mock.json) 與 [資料庫設計](../../docs/database/README.md)。

**v0.2 變更**：App 圖示由管理員上傳，iconUrl 為後端衍生唯讀，create/update 不接受 iconUrl。App 新增 hasIcon（PG 是否已有 key）供 UI 判斷；SSO context 增加部門 ID、名稱。原 Native v0.1 路徑與欄位沒有更動。正式公司 SSO 可信傳輸、群組來源、企業服務配置待確認。

## 1. 共用規範

- Base URL 按環境配置，前端預設同源相對路徑。所有管理 API HTTPS POST，`/api/{feature}/v1/{function}`，JSON UTF-8（uploadIcon 為 multipart/form-data）。
- 外層 `{code,message,data}`；HTTP 200 code=0 成功，非零 warning 且 data=null；HTTP 非200 error。業務錯誤由後端英文 message 提示；401 重新 SSO（不自創登入）、403 拒絕、409 重讀最新 revision、503 物件儲存暫不可用。
- 401/非 JSON gateway 回應不可當成功。公司正式部署由可信 gateway/SSO 驗證，Cookie 模式須防 CSRF，不信任瀏覽器自填 ID/部門或 roles。DEV fixture 明確 opt-in、loopback only、生產 fail closed。
- APP_READ 可讀；APP_WRITE 必須同時有 APP_READ，且按管理範圍逐次驗權。管理權限與終端應用 audience 不同。
- 查詢初始逾時10秒可配置；context/list/detail 連線失敗最多重試一次；寫入或 upload 不盲目重送，結果不明先讀 detail 核對。未知回應欄位忽略；未知 status 只讀；請求欄位嚴格驗證。

## 2. DTO 與欄位

| App 欄位 | 說明 |
|---|---|
| appId | 1–64 小寫 slug、不變且唯一 |
| appName | 1–100 字，trim 後非空 |
| entryUrl | ≤2048 核准 HTTPS URL，不含 userinfo 或 Ticket/Token 等敏感參數 |
| iconUrl | 後端衍生唯讀；DRAFT 無圖可回預設圖；正式 HTTPS，隔離 Dev loopback HTTP 可用；私有短效簽名 GET 讀取，不寫回或持久化 |
| hasIcon | boolean，已綁定實體物件 key；預設圖不算已上傳 |
| minBridgeVersion | 三段無前導零非負數，最多29字 |
| requiredCapabilities | 不重複字串陣列，最多32；從 context 的 capabilityOptions 選擇；空陣列允許手機獨立功能 |
| status | DRAFT / PUBLISHED；上架不等於所有人都有權限 |
| revision | 正整數，最大 2^53-1；實際 App row 變更加1 |
| hasApprovedAudience | boolean，根據當下 PG 及有效政策計算；唯讀，非個人授權 |
| updatedAt | UTC ISO 8601 結尾 Z |

Context data：userId、displayName、departmentId、departmentName、permissions、capabilityOptions[{value,label}]、defaultIconUrl。
部門與員工 ID 由受信任公司 SSO 驗證後提供；部門名稱純展示。實際 wire claim 名與 Gateway 規則不在此自創。

## 3. 七支接口

| POST 路徑 | Request | Response data |
|---|---|---|
| /api/admin/v1/context | {} | Context |
| /api/admin-app/v1/list | keyword? ≤100，status?，page? 1–1,000,000，pageSize? 1–100（預設20） | items: App[], total, page, pageSize |
| /api/admin-app/v1/detail | appId | App |
| /api/admin-app/v1/create | appId, appName, entryUrl, minBridgeVersion, requiredCapabilities | App（DRAFT, revision=1, hasIcon=false） |
| /api/admin-app/v1/update | appId, appName, entryUrl, minBridgeVersion, requiredCapabilities, expectedRevision | App |
| /api/admin-app/v1/uploadIcon | multipart：appId、expectedRevision、file | App（新圖示、hasIcon=true、最新 revision） |
| /api/admin-app/v1/setStatus | appId, status, expectedRevision | App |

### 01–03 讀取

已驗證身份才可取 context；無 APP_READ 回403。list 依管理範圍過濾，keyword trim 後不區分大小寫搜索 appId/appName，空字串無條件，固定 appId 昇冪，total 是整體符合查詢筆數；超出頁碼回空陣列。detail 編輯前重讀最新 revision，不存在 404。

### 04 create / 05 update

create 不接受 iconUrl/status/revision 等服務端欄位。重複 ID 回409，不 upsert。新建 DRAFT 無已上架圖；真實 PG 的 app_access_rules 外鍵要求先建 app 才能由核准管理流程設定 audience；沒有規則時預設拒絕。首期無授權 CRUD，隔離驗收須明確由測試資料庫操作設定 pilot grant，前端不得假裝有部門選項資料。

update 是完整可編輯表單，不接受 iconUrl/status/hasIcon/hasApprovedAudience。PUBLISHED 只可透過此接口改 appName；entryUrl、minBridgeVersion、requiredCapabilities 需先下架再改。能力為集合，去重正規化，比較不受排序影響。expectedRevision 不符409；相同有效內容 no-op 不增加 revision。修訂僅反映該 App row，本身不代表授權版本。

### 06 uploadIcon

採 multipart/form-data，欄位 appId、expectedRevision、file。瀏覽器使用 FormData（不要手動硬寫 boundary）。預設 2 MiB / 最大解碼像素 1024×1024，接受 PNG/JPEG/WebP，服務端驗證實際影像/解碼、拒絕多幀或壞圖，重新編碼安全 PNG；拒絕 SVG/HTML/由客戶端提供 arbitrary key 或 URL。DEVELOPMENT 實際上限以環境設定為準。
DRAFT/PUBLISHED 均可更換圖示。每次 Put 新永不重用物件 key，PG 短交易比較 revision 後切換、寫稽核，revision +1；失敗保留舊圖、結果不明重查、不直接刪除可能已提交物件。關於私有 bucket 與延遲回收見資料庫 storage.md。
新建頁可在一次 submit 內先 create 再 upload；若第二步失敗保留 DRAFT，提示使用者重試圖示；不可自動重送 create。多步修改（metadata + icon）按最新 revision 順序執行，部分成功須如實顯示。

### 07 setStatus

```mermaid
stateDiagram-v2
  [*] --> DRAFT: create
  DRAFT --> PUBLISHED: valid config + uploaded verified object + approved audience
  PUBLISHED --> DRAFT: unpublish
```
目標 PUBLISHED 時需有效上架條件（即使已是 PUBLISHED 也重驗），目標 DRAFT 不因既有 policy/物件失效而阻擋。
hasIcon=false 禁止上架（31011），hasApprovedAudience=false 禁止（31007）。物件儲存不可用 503（31012）。
expectedRevision 不符一律 409；與目前相同且條件通過視為 no-op。
終端 catalog/mine/launch 均依當前政策過濾或拒絕；撤權不刪除個人加入清單，不承諾遠端即時關閉離線頁面。

## 4. 例子

建立 DRAFT：
```json
{
  "appId":"knowledge",
  "appName":"企業知識庫",
  "entryUrl":"https://apps.example.com/knowledge",
  "minBridgeVersion":"1.0.0",
  "requiredCapabilities":["display"]
}
```

上傳圖示（僅隔離開發服務）：
```bash
curl -X POST http://127.0.0.1:5080/api/admin-app/v1/uploadIcon \
  -F appId=knowledge -F expectedRevision=1 -F 'file=@icon.png'
```

回傳 App 範例，URL 僅格式示意：
```json
{
  "code":0,
  "message":"success",
  "data":{
    "appId":"knowledge",
    "appName":"企業知識庫",
    "entryUrl":"https://apps.example.com/knowledge",
    "iconUrl":"https://assets.example.com/glasses/icon.png",
    "hasIcon":true,
    "minBridgeVersion":"1.0.0",
    "requiredCapabilities":["display"],
    "status":"DRAFT",
    "revision":2,
    "hasApprovedAudience":true,
    "updatedAt":"2026-12-27T07:00:02Z"
  }
}
```
完整七支成功、錯誤與資料流程見 mock.json。multipart 的 `@icon.png` 是說明，不是 JSON body；使用真正圖片 bytes。

## 5. 錯誤代碼

| HTTP | code | 說明 |
|---|---:|---|
| 200 | 0 | 成功 |
| 400 | 31000 | 格式/必填/欄位不合法 |
| 401 | 31001 | 未登入或 SSO 效期不符 |
| 403 | 31002 | 無管理權限或範圍 |
| 404 | 31003 | 不存在 |
| 409 | 31004 | appId 重複 |
| 409 | 31005 | revision 衝突 |
| 200 | 31006 | entryUrl origin 未核准 |
| 200 | 31007 | 無核准使用範圍 |
| 200 | 31008 | 上架期間修改受保護配置 |
| 200 | 31009 | 未支援能力 |
| 400 | 31010 | 非法圖檔 |
| 200 | 31011 | 上架前需要有效實體圖示 |
| 503 | 31012 | 物件儲存暫不可用 |
| 500 | 31999 | 非預期錯誤（不洩漏例外細節） |

非0均 data=null。Gateway 405/415/429 等其他 transport 錯誤按 HTTP 處理，不把非 JSON 當成功；後端 middleware 轉換已約定錯誤。

## 6. 驗收與分工

前端：v0.2 DTO/七路徑，申請圖示改 file picker/preview，顯示 hasIcon/hasApprovedAudience，dirty 或寫入中禁止 publish/unpublish；顯示403/409/503；新建草稿+圖示 upload 部分成功可回到草稿；載入來源由核准 CSP/私有授權；圖示 URL 過期可重查，不保存。
後端：真實 PG migration、交易 CAS 資料、授權與個人清單不混用、真實 MinIO 上傳/讀取、無圖上架拒絕、失敗不破壞舊圖、授權撤回、SQLite 完全退出正常執行路徑。Dev fixture 仍是隔離驗收；真實企業 SSO、K8s與正式資料配置另行驗收。
