# tGlasses-Go｜Native APP 登入與初始化接口 v0.2

2026-12-28 · **Review 後候選契約（待公司 SSO 規格確認及 APP/Backend 聯調）**。本文件只修訂 Native 登入及初始化，不改管理端 Admin v0.2、其他業務接口或 WSS。

現有可運行的 Development fixture 仍使用 [Native v0.1](../Glasses_Native_API_v0.1.md)；本次是文件設計，不代表 v0.2 endpoint、PG migration 或公司 SSO 已實作。v0.2 切換時 04 與 05 合併，舊 05 移除；不長期維護兩套登入契約。其餘 11 個非登入 HTTP 操作原路徑不變；移除舊版本查詢並新增 Logout 後，總數仍為 16 個 HTTP + 1 WSS。公司 SSO 未確認前，正式實作不得依靠 fixture。

## 1. Scope 與 Review 決議

| 項目 | 決議 |
|---|---|
| Platform | 企業眼鏡 APP 共用後端；負責驗證、授權、用戶資料、版本政策及全域初始化；Native 不直接連 PG/MinIO |
| Bootstrap + Version Check | 合併一支，未登入可呼叫；只回全域、非個人配置 |
| Exchange、Refresh、Profile、Logout | 分開，整體 5 支 POST，不新增 login/status/validate |
| DTO | 延續現有 Native 契約 camelCase；PG snake_case。API 的 BIGINT ID 用十進位字串；版本與 build 判斷由 Backend |
| 版本判斷 | 使用可單調比較的整數 buildNumber，而非版本字符串；NONE / OPTIONAL / REQUIRED 避免兩個 Boolean 衝突 |
| 認證 | 公司 SSO 為身份權威；下列 Platform 自簽 token 為候選模式，非已確認的公司實際規格 |
| 核心表 | [登入四表](../../docs/database/native-login.md)：users、auth_sessions、app_versions、system_configs；auth_sessions 僅在 Platform 自管 Session 時使用 |

舊版已驗證的 04 bootstrap 會回傳個人能力、設備與應用資訊；新版 04 是公開初始化，**不可**回傳該等資料。個人應用由現有 catalog/mine/launch 權限接口取得，設備與能力資料走其業務接口；切換前 Mobile 與 Backend 必須確認原本 boundDeviceIds/allowedCapabilities 的實際用法與替代路徑，目前不新增推測性的第六支登入接口。Profile 不保存或返回未定義的業務角色；管理員權限仍由管理 API 的可信身份及授權規則決定。

## 2. API 一覽

| No. | Method / Path | Authentication | 調用時機 |
|---|---|---|---|
| 01 | POST /api/config/v1/bootstrap | 無 | 冷啟動、從背景回前景需要重檢版本/維護時 |
| 02 | POST /api/auth/v1/exchange | 一次性 SSO authorization code + PKCE | SSO 頁面認證後 |
| 03 | POST /api/auth/v1/refresh | Platform refreshToken | Access token 到期前，或受保護接口一次 401 |
| 04 | POST /api/user/v1/profile | Authorization: Bearer accessToken | 登入/續期後、開啟我的頁面 |
| 05 | POST /api/auth/v1/logout | Platform refreshToken | 登出；只撤銷當前 Session |

所有登入 API 都使用 HTTPS POST、application/json、UTF-8，回應 envelope 固定 code/message/data。HTTP 200 code=0 才讀 data，業務失敗 code 非 0 且 data=null；HTTP 400/401/403/429/503 為傳輸/安全/容量錯誤，仍回 JSON envelope。不可因業務 nonzero 或任意 HTTP 錯誤一直重送。僅 Profile 或 Bootstrap 查詢可在短暫網路故障下重試一次；Exchange、Refresh 不自動重送；Logout 幂等，使用者仍可主動重試。

保護 Native API 時以 token 的簽章、issuer、audience、exp、sid、sub、資料庫 Session/用戶有效狀態共同驗證。Admin Web 的 SSO/Gateway 模式不受此 Native token 模式影響。受保護 Native API、Exchange/Refresh 候選規格統一攜帶 `X-App-OS: IOS`、`X-App-Build: 100`，Backend 套用當前版本/維護政策，不只依賴 Bootstrap 前端阻擋；Logout 不受更新/維護限制。這是相容性檢查，不是可信 MDM attestation；正式設備合規仍由公司核准機制處理。現有其他 Native API 加 header 的部署需同批協調，不改其 body。

```mermaid
flowchart TD
 A[Native 啟動] --> B[Bootstrap 公開版本與維護]
 B --> C{可進入？}
 C -->|否| D[更新或維護提示]
 C -->|是| E{Keychain 有有效憑證？}
 E -->|無| F[系統瀏覽器公司 SSO + PKCE]
 F --> G[Exchange]
 E -->|Access 到期| H[單次 Refresh]
 E -->|Access 尚有效| I[Profile]
 H -->|成功| J[原子更新整組 Keychain 憑證]
 H -->|401 憑證失效| F
 G --> J
 J --> I
 I --> K[主頁／各業務 API]
 K --> L[Logout 撤銷當前 Session]
 L --> M[不論 HTTP 結果清除本機資料]
```

## 3. 各接口

### 3.1 Bootstrap

POST /api/config/v1/bootstrap

Request：
```json
{"osType":"IOS","appVersion":"1.0.0","buildNumber":100}
```

| 欄位 | 型別 | 需求 |
|---|---|---|
| osType | string enum IOS / ANDROID | 必填；首期只配置 IOS，未啟用 OS 不允許繼續 |
| appVersion | string 1–32 | 必填；顯示版本，不用作順序比較 |
| buildNumber | integer 1–9007199254740991 | 必填；MDM 發布的單調 build 編號，需確認 iOS 實際規則 |

Response：
```json
{"code":0,"message":"success","data":{"version":{"latestVersion":"1.2.0","updateType":"REQUIRED","updateMessage":"請透過 MDM 更新 APP"},"maintenance":{"enabled":false,"message":null}}}
```

以 active policy 的 min_supported_build、build_number 判斷：小於最低 REQUIRED；最低至最新之前 OPTIONAL；大於等於最新 NONE（不限制高於最新的開發版，仍由 MDM 控管可安裝對象）。同 OS 不允許無有效配置就默認放行：回 11001 並阻止啟動。maintenance.enabled=true 時顯示訊息並阻止進入；維護時間窗由 Backend 的時鐘計算，不靠 APP 時鐘。兩種限制同時存在時，APP 顯示兩者必要訊息，不繼續登入。啟動前不回 Token、角色、個人資料、關聯設備、應用授權或內部配置。MDM 安裝與套件下載不是本接口的責任。

### 3.2 Exchange（候選：Platform 代換授權碼）

POST /api/auth/v1/exchange

Request：
```json
{"authCode":"DEMO_AUTH_CODE","codeVerifier":"mYtpjRHj7BUaq5sPL8Af3ve9Lk-QRHqjCIhWR-8A6rE","nonce":"DEMO_LOGIN_NONCE"}
```

- authCode 必填，一次性；codeVerifier 必填，43–128 個 RFC 7636 unreserved 字元；Native 產生高熵 verifier、S256 challenge、state，iOS 用系統授權會話而非嵌入業務 WebView。Native 先驗 state 和 callback，避免混淆。
- nonce：使用 OIDC 時必填，Native 產生並綁定該次登入，Backend 比對 ID token nonce。公司若不使用 OIDC，必須先議定實際驗證格式，不能接受未驗證的身份 JSON。
- client_id、redirect_uri、SSO issuer、token endpoint 由後端部署配置固定（與 Native 註冊一致）；不得由使用者指定任意 endpoint/redirect。公司若規定 Native SDK 直接換證，改走經共同確認的 token exchange 合約，不混用兩種未驗證 payload。
- Backend 驗證 SSO 回傳簽署、issuer、audience、有效期限、nonce 及核准身份映射；驗證成功後 User Service 基於可信身份同步 users、保留 DISABLED 狀態；建立 Session 後才發放 Platform 憑證。不記錄憑證、authorization code、verifier、raw token、個人資料明文到日誌。Exchange 失敗或已消耗的授權碼不能自動重送，重新發起 SSO 流程。

Token Response（Exchange / Refresh 共用）：
```json
{"code":0,"message":"success","data":{"accessToken":"DEMO_PLATFORM_ACCESS_TOKEN","refreshToken":"DEMO_OPAQUE_REFRESH_TOKEN","tokenType":"Bearer","expiresIn":1800,"refreshExpiresIn":604800}}
```

上述均為非可用示例，TTL 是初始建議值（30 min / 7d absolute），由公司安全政策與部署設定管理；Access 不得超過 Session 到期時間。APP 用 Keychain 保存完整組合，不將 Token 放 URL、WebView、localStorage 或日誌。

### 3.3 Refresh

POST /api/auth/v1/refresh

Request：
```json
{"refreshToken":"DEMO_OPAQUE_REFRESH_TOKEN"}
```

Response 同 Token Response。Backend 驗證 token、Session 期限/撤銷、users.status，交易內鎖定 Session，僅允許當前 generation 與 hash 匹配者原子旋轉一次。新 Access、Refresh 都在 commit 成功後回傳。Platform 自管 refresh 的推薦方案詳見[重放處理](../../docs/database/native-login.md#refresh-token-rotation)。APP 全域 single-flight，其他待處理請求等待結果；只允許原受保護請求在成功續期後重送一次，不能無限 401 循環。若旋轉已提交但回應遺失，舊 token 已失效，安全回到 SSO；不承諾憑證續期 exactly-once，也不儲存明文供重送。網路暫時不通不盲目刪除可用憑證或吞掉錯誤；憑證確實失效才重新登入。

### 3.4 Profile

POST /api/user/v1/profile
Authorization: Bearer {accessToken}

Request：`{}`

Response：
```json
{"code":0,"message":"success","data":{"userId":"10001","employeeId":"EMP-DEMO-001","displayName":"測試員工","email":null,"departmentId":"DEPT-DEMO","departmentName":"測試部門","site":null}}
```

所有示例是合成資料。userId 是 Platform 內部 users.id 的字串；employeeId 是公司員工識別碼，不混作 PK；departmentId 是授權匹配鍵，departmentName 僅顯示。個人資料由驗證的 token 所屬使用者取得，不接受 APP 指定 userId 或 employeeId。若缺失必要且可信的身份欄位則拒絕登入，不能臨時以姓名、郵箱或 APP 提交欄位代替。角色、設備、應用清單各有自己的權限與接口，不在 Profile 混合。

### 3.5 Logout

POST /api/auth/v1/logout
```json
{"refreshToken":"DEMO_OPAQUE_REFRESH_TOKEN"}
```
```json
{"code":0,"message":"success","data":null}
```

驗證當前 Session 的持有證據後撤銷該 Session；已撤銷、過期或不可辨識的無效 token 統一成功，不揭露會話存在性。其他手機的 Session 不受影響，APP 即使離線或服務端暫時不可達仍立即清除本機 Keychain 和個人快取；後端未收到請求的 Session 可能持續有效至到期，不能謊稱已遠端撤銷。Logout 不等同公司 SSO 全域登出，是否需要單一登出由企業 IAM 決定。

## 4. 錯誤與前端行為

| HTTP / code | 語意 | Native |
|---|---|---|
| 200 / 0 | 成功 | 讀 data；Bootstrap 依政策處理，不是永遠可用 |
| 200 / 10001 | SSO code 無效/已使用 | 重新 SSO，勿重送舊 code |
| 200 / 10002 | Refresh 失效或已撤銷 | 清除憑證，重新 SSO |
| 200 / 10003 | Platform 停權 | 顯示後端訊息，停止登入 |
| 200 / 11001 | OS 無有效版本/配置 | 顯示安全提示，停止啟動 |
| 200 / 11002 | Build 或版本資訊不合法 | 提示更新／正確 App |
| 200 / 11003 | 業務接口版本/維護限制 | 回啟動檢查，不進行業務操作 |
| 400 / 400 | 格式錯誤 | 不自動重送 |
| 401 / 401 | Access 未認證/到期/撤銷 | 受保護 API 最多一次 Refresh，不在 Refresh 本身遞迴 |
| 403 / 403 | 無權限 | 顯示拒絕，不刷新重試 |
| 429 / 429、503 / 503 | 限流或依賴暫不可用 | 提示稍後再試；不把寫入失敗當作可安全重送 |

## 5. 公司 SSO 必須確認的 Gate

1. 實際 OIDC/OAuth2 或企業 SDK 的 client 註冊、redirect URI、PKCE、issuer / audience、token endpoint 及由誰換證；不能在未知情況下宣稱接通公司 SSO。
2. 公司是否已有核准的 Token 發放、續期、撤銷和立即吊銷能力；若可直接用公司 token，避免重複造一套 Platform auth_sessions/token。
3. 員工固定識別碼、departmentId/departmentName、displayName、site 等真實欄位和可信來源；離職、調部門或停權同步策略。
4. MDM buildNumber 及最低允許版本的政策；版本標頭僅相容性控制，不替代設備核准。
5. Native 實際 SSO、兩裝置獨立登入、並發 Refresh/重放、登出/停權後 401、錯誤 issuer/PKCE、Bootstrap 無敏感資料、版本切換，以及新版/舊版部署切換測試均需通過後才能標為正式。

參考：[RFC 8252 Native Apps](https://www.rfc-editor.org/rfc/rfc8252.html)、[RFC 9700 §4.14 Refresh Token Protection](https://www.rfc-editor.org/rfc/rfc9700.html#section-4.14)、[OIDC Core](https://openid.net/specs/openid-connect-core-1_0.html)。
