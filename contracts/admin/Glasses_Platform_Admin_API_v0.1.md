# Glasses Platform 管理前後端 API v0.1

**2026-12-27｜首期應用管理接口 v0.1**  
範圍：`glasses-platform-frontend` ↔ `glasses-platform-backend`。本文件配合同目錄 `openapi.yaml`（機器可讀契約）和 `mock.json`（合成請求、回應與錯誤範例）。目前六支管理接口已完成隔離 Development 實作與本機 HTTP 測試；公司正式 SSO 與生產部署尚未完成。

## 1. 分工與首期範圍

- 前端：React/TypeScript 管理頁；清單、搜尋/分頁、共用新增與編輯表單、上架/下架、錯誤提示。
- 後端：SSO 身分驗證、管理權限、應用註冊、資料保存、發佈及實際授權。管理端與 Native 共用 App Registry，不另外複製資料。
- 本期不設計知識庫/翻譯業務 API、Bridge、設備控制、韌體更新、用戶帳密、權限群組 CRUD 或複雜報表。設備資產、版本政策和角色管理於下個階段定義。

```mermaid
flowchart LR
  U[管理員] --> W[Platform Frontend]
  W -->|HTTPS POST / SSO| A[Platform Admin API]
  A --> R[App Registry / Access Rules]
  N[Native APP] -->|既有 v0.1| B[Native API]
  B --> R
  S[Company SSO] --> A
```

## 2. 共用規範

| 項目 | 約定 |
|---|---|
| Base URL | 環境部署配置；預設同源相對路徑，不把 hostname 寫死 |
| Method | 全部 HTTPS POST，JSON UTF-8，即使空請求也送 `{}` |
| 路徑 | `/api/{feature}/v1/{function}` |
| 命名 | camelCase；ID、版本為字串；修訂號為正整數；時間 UTC ISO 8601，結尾 Z |
| 驗證 | 公司 SSO 為唯一正式來源；具體 Gateway、Cookie 或 Token 傳輸待公司確認。不得自建正式登入、在前端寫入共用密鑰或信任客戶端傳入的角色。若使用 Cookie，服務端及 Gateway 必須確認 CSRF 防護；不得使用寬鬆跨域策略 |
| 權限 | `APP_READ` 可讀；`APP_WRITE` 可新增、編輯和上/下架且必須同時具有讀權限。伺服器逐次驗權；context 僅回已核准能力。首期管理權限只開給經批准的 pilot 管理員，與應用使用者 audience 完全不同；正式跨部門管理範圍待公司確認，list/detail/每次異動都須按管理範圍過濾或驗權 |
| 逾時與重試 | 初始 HTTP timeout 10 秒，可配置；context/list/detail 網路錯誤可重試一次；create/update/setStatus 不自動重送，結果不明先讀 detail 核對 |
| 相容 | 允許新增回應欄位，前端忽略未知欄位；v0.1 已知狀態為 DRAFT/PUBLISHED，未來收到未知狀態須關閉寫入及上架操作、提示更新，不得當已上架；請求多餘或非法欄位拒絕，破壞性更改另開版本 |

HTTP 200 先判斷 code：0 成功；非 0 為業務拒絕，data=null。統一回應攔截器：HTTP transport/非 200 顯示 error；HTTP 200 非 0 顯示 warning，使用後端 message。401 交由公司 SSO 重新登入，不呼叫 Native refresh；403 顯示無權限；409 提示資料衝突後讀回最新，不覆蓋。Gateway 若在 SSO 過期時返回 HTML/重新導向，前後端上線前需對齊 API 401 行為（包括信任的 Gateway 頭、外部不可偽造；後端不可直接信任瀏覽器自行附加的身分頭），不把非 JSON 當成功。

## 3. 資料契約：App

| 欄位 | 型別 / 約束 | 說明 |
|---|---|---|
| appId | string，1–64，小寫字母開頭，其餘小寫字母、數字、- | 穩定且唯一，由新增表單填寫，不可修改，不可 upsert |
| appName | string，1–100 | 顯示名；原始輸入 1–100 字，去除首尾空白後不可空，以正規化後名稱儲存 |
| iconUrl | HTTPS URL ≤ 2048 | 核准 HTTPS scheme/host/effective-port；必須有合法非空 host，無 userinfo/憑證/Token；不抓取任意 URL；新增可省略由後端補 defaultIconUrl；編輯完整回傳 |
| entryUrl | HTTPS URL ≤ 2048 | 核准的 scheme/host/effective-port；必須有合法非空 host，無 userinfo/憑證/Token；不得由後端直接抓取任意 URL |
| minBridgeVersion | string，例如 1.0.0 | 三段非負整數、各段最多九位、禁止前導零與 prerelease；應與 Native v0.1 相容 |
| requiredCapabilities | string[]，去重最多 32 個 | 必須由 context 提供的選項中選；context 的 value 不重複；手機獨立功能可空 [] |
| status | DRAFT / PUBLISHED | 未上架 / 已上架；不等同使用者授權；新增固定 DRAFT |
| revision | integer，1 到 2^53-1 | 伺服器生成；已儲存的可編輯資料或 status 實際變更 +1；前端修改帶 expectedRevision；政策及 audience 即時判斷不屬於此 revision，不能用 revision 快取授權 |
| hasApprovedAudience | boolean | 後端判斷當下是否存在已核准的可使用範圍；唯讀，不允許前端寫入 |
| updatedAt | UTC ISO 8601 | 系統更新時間，前端按時區顯示 |

URL 必須使用標準 URL parser 正規化來源比較，不以字串前綴判斷；禁止不合核准來源的重導向與 URL 內敏感參數。所有 URL 示例使用保留域名 apps.example.com，僅供資料格式展示，真機測試須實際核准且可達的 HTTPS URL。後端校驗合法來源；Native 仍須校驗重導向與實際 WebView 來源。管理端圖示載入須以核准 img-src CSP 或同源靜態圖/核准代理限制來源，避免載入被撤銷或非核准跳轉；載入失敗使用本地預設圖。

## 4. 六個 API

下表欄位以 OpenAPI 為精確型別/必填規則；每支接口完整 JSON 例子在 mock.json 的 operations，錯誤例子在 errors。

| 編號 | POST 路徑 | Request | Response data |
|---|---|---|---|
| 01 | /api/admin/v1/context | {} | userId, displayName, permissions, capabilityOptions[{value,label}], defaultIconUrl |
| 02 | /api/admin-app/v1/list | keyword?（≤100 字）、status?、page?=1（1–1,000,000）、pageSize?=20（1–100） | items: App[], total, page, pageSize |
| 03 | /api/admin-app/v1/detail | appId | App |
| 04 | /api/admin-app/v1/create | appId, appName, iconUrl?, entryUrl, minBridgeVersion, requiredCapabilities | App，DRAFT/revision=1 |
| 05 | /api/admin-app/v1/update | appId, appName, iconUrl, entryUrl, minBridgeVersion, requiredCapabilities, expectedRevision | 更新後 App |
| 06 | /api/admin-app/v1/setStatus | appId, status, expectedRevision | 最新 App |

### 01–03 讀取行為
context 由已驗證身分得出；未驗證 401，已驗證但無 APP_READ 403。list 先 trim keyword，空字串視為無搜尋條件；對 appId/appName 不分大小寫比對，status 精確過濾；固定 appId 升冪排序，total 為符合查詢的完整筆數（非當頁筆數）。超出頁碼回 []，無需錯誤。detail 編輯前重讀最新 revision；不存在 404。

### 04 新增
完整表單填齊，只允許 iconUrl 省略並使用預設圖。禁止送 status/revision/hasApprovedAudience，重複 appId 回 409，不覆蓋既有資料。新增成功只建立未上架應用。

### 05 編輯
完整表單替換而非 PATCH。appId 用於定位，status 不可透過此接口修改。先核對 expectedRevision 與目前資料；不符先拒絕 409。已上架只可修改 appName/iconUrl；完整表單中的 entryUrl、minBridgeVersion、requiredCapabilities 必須與當前值語意相同（能力 ID 區分大小寫，後端按 ID 升冪正規化；能力順序不影響集合）；若要修改，先下架再修改及上架。即使既有設定後來失去核准，也不能阻擋下架；不設計版本表。重讀可在名稱更新後看到最新結果。相同內容且 revision 符合視為 no-op，不新增修訂。

### 06 上架／下架

```mermaid
stateDiagram-v2
  [*] --> DRAFT: create
  DRAFT --> PUBLISHED: setStatus / approved audience + valid config
  PUBLISHED --> DRAFT: setStatus
```

只允許 DRAFT/PUBLISHED；expectedRevision 相符且業務驗證通過的同狀態請求為 no-op。目標 PUBLISHED（包含已上架再送上架）必須核驗當下設定、核准 origin、能力與 audience；目標 DRAFT 不因原有 origin、能力或 audience 已失效而拒絕下架；若目標 PUBLISHED 而沒有核准使用範圍，回 HTTP 200 code=31007；origin 或能力驗證不符分別回 31006 / 31009。測試環境預置 knowledge appId 的明確核准 pilot audience（app 尚不存在亦可由 fixture 設定），讓新增→上架測試可執行；正式部署的群組/範圍規則另行確認，未配置一律拒絕使用。即使應用仍是 PUBLISHED，撤權或有效 origin/能力政策失效後，新 catalog/mine 查詢不返回不合規應用，launch 拒絕；不宣稱能即時控制離線中的手機。正式 Web 業務接口也必須每次重新驗權。

Request:
```json
{"appId":"knowledge","status":"PUBLISHED","expectedRevision":1}
```

Response HTTP 200:
```json
{
  "code": 0,
  "message": "success",
  "data": {
    "appId": "knowledge",
    "appName": "企業知識庫",
    "iconUrl": "https://apps.example.com/icons/default.svg",
    "entryUrl": "https://apps.example.com/knowledge",
    "minBridgeVersion": "1.0.0",
    "requiredCapabilities": ["display"],
    "status": "PUBLISHED",
    "revision": 2,
    "hasApprovedAudience": true,
    "updatedAt": "2026-12-27T07:00:02Z"
  }
}
```

修改與狀態轉換在單交易內比較 revision 及更新；並發判斷必須由資料庫原子條件更新或同等交易保證，不依賴單機鎖。業務條件與授權判斷必須跟有效政策一致。若 HTTP 逾時不確定是否寫入，用 detail 重新核對：不要自動以最新 revision 重送舊的內容。

## 5. 錯誤規範

| HTTP | code | 情形 |
|---|---:|---|
| 200 | 0 | 成功 |
| 400 | 31000 | 格式、型別、必填、未知欄位、值範圍不合法 |
| 401 | 31001 | 未登入 / SSO 失效 |
| 403 | 31002 | 無管理權限 |
| 404 | 31003 | appId 不存在 |
| 409 | 31004 | appId 重複 |
| 409 | 31005 | revision 衝突 |
| 200 | 31006 | URL origin 沒有核准 |
| 200 | 31007 | 無核准使用範圍 |
| 200 | 31008 | 已上架時試圖修改受保護欄位 |
| 200 | 31009 | 不支援的能力 |
| 500 | 31999 | 非預期錯誤；不公開例外或堆疊 |

API middleware 統一轉換模型繫結、驗證、SSO、權限與衝突錯誤成 envelope。Gateway/WAF 可能回 405、415、429 或非 JSON 等傳輸錯誤；前端不得解析為業務成功，按 HTTP 錯誤處理。

例如 HTTP 409：
```json
{"code":31005,"message":"Application changed. Reload and try again.","data":null}
```

## 6. Frontend 開發與驗收

- 列表使用 App DTO，點編輯時讀 detail；共用表單；未上架/已上架顯示標籤；已上架受保護欄位禁用並提示先下架；無核准範圍時顯示提示，不開虛構權限設定頁。
- write API loading 時禁止重複送出；完成用最新 DTO 更新後重新載入必要列表。切換搜尋/分頁忽略舊回應。空資料、載入、失敗、403、409 各有明確狀態。
- mock.json 的 flow 可依次驗證：登入、create、list、detail、publish、update、unpublish。每支 API 的單獨 mock 與錯誤例子可獨立使用；negativeScenarios 與 policyScenarios 描述邊界情境的輸入、前提和期望，並非真正持久化服務。

| 驗收 | 期望 |
|---|---|
| 新增/列表/詳細 | 草稿保存一致；重複 ID 不覆蓋 |
| 上架 | 核准使用者可於 Native catalog 看見；mine 僅列出已加入且仍獲授權的應用；上架不會自動加入；已加入的測試使用者可在 mine 看見 |
| 修改名稱 | Native 重新查詢取得新名稱 |
| 下架或撤權 | catalog/mine 不顯示；舊入口呼叫 Native launch 必拒絕 |
| 並發修改 | 兩個視窗使用同一 revision，第一個成功，第二個 409，資料不覆蓋 |
| 非法 URL/能力/無 audience | 不修改有效資料，返回對應錯誤 |
| SSO 失效/越權 | 401/403；UI 隱藏寫入入口但後端仍逐次驗權 |
| 分頁及異常網路 | 固定排序、正確 total；逾時先查 detail；避免重複建立或修改 |

## 7. 實作與上線邊界

Backend 應以共用 App Registry 實現，而非新增第二份管理專用資料：Native catalog/mine/launch 查詢同一資料及即時授權。Native 既有 v0.1 不因本文件改路徑。原五支 Native fixture、既有 Native catalog、管理六支 API 已完成隔離 Development 的共享 SQLite 交易持久化及 HTTP 驗證（含跨程序 revision 衝突）。公司 DB 連線/選型、真實 SSO、真機及正式業務授權仍待確認；Dev fixture 只供 loopback 隔離聯調，Production 拒絕啟動。

本文件與 OpenAPI 是首輪共同契約。後端維護 canonical 檔，前端以固定版本與 Mock 開發；任何破壞性異動先確認後更新。公開倉庫僅提交通用資料、無公司名稱/帳號/內部網址/金鑰。
