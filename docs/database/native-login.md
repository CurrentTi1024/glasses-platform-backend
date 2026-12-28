# tGlasses-Go｜登入與初始化四表設計 v0.2（候選）

2026-12-28 · 對應 [Native 登入五接口](../../contracts/native-login/Glasses_Native_Login_API_v0.2.md)。以下是登入模組的目標設計，並非 001 migration 已建立的表。現有 [八表 DDL](../../migrations/001_init.sql) 仍是當前實作基線；本次只更新設計文件，不改 migration 或實際資料庫。

## 1. 模組權責及現有表的影響

| Module | Table | 粒度／職責 |
|---|---|---|
| User | users | 經驗證公司身份映射與 Platform 使用者主檔 |
| Authentication | auth_sessions | 一個 Native 登入 Session 一列，多手機獨立；僅 Platform 自管 token 時建立 |
| Configuration | app_versions | 同 OS 每個 MDM 發布版本一列，僅一筆有效策略 |
| Configuration | system_configs | 每個真正全域配置 key 一列 |

純登入只查寫 users/auth_sessions；Bootstrap 讀 app_versions/system_configs。Platform 採 Modular Monolith：Authentication 透過 UserService 同步員工資料，Configuration Service 讀自己的表，不新增微服務、Redis、ID Generator 或万能配置引擎。不存公司密碼、部門目錄、原始 SSO Token。

| 現有 001 表 | 切換影響 |
|---|---|
| app_version_policies | 由 app_versions 取代；原三段版本字串須經 MDM 確認 build mapping，不能猜測，不長期雙寫 |
| common_configs | system_configs 管全域配置；原顯示/選項按業務職責歸屬，僅轉入真正全域設定，同一配置不保留兩表。未確認現有資料與業務歸屬前，不宣稱總表數已定為 10 |
| user_apps、device_bindings | 現有 user_id 為公司外部文字 ID；目標內部 users.id BIGINT FK，遷移先取得可信外部 ID ↔ users 映射、回填、檢查孤兒及唯一性，不能猜測或刪資料 |
| app_access_rules | USER 規則可事先授權未登入員工，保留公司穩定員工識別碼作 policy matching；既有 Admin principalId 不改。DEPARTMENT 只用 departmentId |
| apps、devices、operation_logs | 非登入範疇，保留既有公開 appId/deviceId、audit 語意 |

新一般主鍵 id BIGINT GENERATED ALWAYS AS IDENTITY，新 Session id UUID DEFAULT gen_random_uuid()，FK {entity}_id，業務碼明確 UNIQUE；API BIGINT ID 用十進位字串。每張表 ID 不要求全域唯一。既有公開識別碼或合理 composite key 不為統一主鍵而重建。時間 TIMESTAMPTZ UTC，created_at/updated_at；updated_by 用於管理修改，不在 session 重複 owner。Alembic 應在逐欄 COMMENT、約束及索引驗收後進版。

## 2. ERD（登入目標，非已建表）

```mermaid
erDiagram
 users ||--o{ auth_sessions : owns
 users {
   bigint id PK
   varchar employee_id UK
   varchar sso_subject UK
   varchar display_name
   varchar email
   varchar department_id
   varchar department_name
   varchar site
   varchar status
   timestamptz last_login_at
   timestamptz created_at
   timestamptz updated_at
   bigint updated_by FK
 }
 auth_sessions {
   uuid id PK
   bigint user_id FK
   varchar refresh_token_hash UK
   bigint refresh_generation
   timestamptz expires_at
   timestamptz revoked_at
   timestamptz last_refreshed_at
   timestamptz created_at
   timestamptz updated_at
 }
 app_versions {
   bigint id PK
   varchar os_type
   varchar version
   bigint build_number
   bigint min_supported_build
   text update_message
   boolean is_active
   bigint created_by FK
   bigint updated_by FK
   timestamptz created_at
   timestamptz updated_at
 }
 system_configs {
   bigint id PK
   varchar config_key UK
   jsonb config_value
   text description
   bigint updated_by FK
   timestamptz created_at
   timestamptz updated_at
 }
 users o|--o{ app_versions : audit_actor
 users o|--o{ system_configs : audit_actor
```

## 3. Table definitions

### 3.1 users

| 欄位 | 型別 | 約束／必填 | 說明、合成範例 |
|---|---|---|---|
| id | BIGINT | PK Identity | Platform 內部 ID；10001，API 字串 |
| employee_id | VARCHAR(32) | NOT NULL UNIQUE | 公司固定員工識別碼 EMP-DEMO-001 |
| sso_subject | VARCHAR(255) | NOT NULL UNIQUE（單一固定 issuer） | 已驗證 OIDC sub；不自行生成 |
| display_name | VARCHAR(128) | NOT NULL | 測試員工 |
| email | VARCHAR(255) | NULL | 公司郵箱，非身份鍵 |
| department_id | VARCHAR(128) | NOT NULL | DEPT-DEMO，穩定授權鍵 |
| department_name | VARCHAR(128) | NULL | 測試部門，僅顯示 |
| site | VARCHAR(64) | NULL | 廠區，待可信欄位映射 |
| status | VARCHAR(16) | NOT NULL DEFAULT ACTIVE，CHECK ACTIVE/DISABLED | Platform 停權 |
| last_login_at | TIMESTAMPTZ | NULL | 登入成功時間 |
| created_at | TIMESTAMPTZ | NOT NULL DEFAULT now() | 建立時間 |
| updated_at | TIMESTAMPTZ | NOT NULL DEFAULT now() | 最後實際更新 |
| updated_by | BIGINT | NULL FK users.id RESTRICT | 管理者／本人，系統同步可空（service actor 記錄） |

基於驗證的 issuer + sub 身份匹配。單一固定 issuer 由部署配置管理；若引入多 issuer，受控遷移為 UNIQUE(sso_issuer,sso_subject)，不能把不同 issuer 的同 sub 視為同人。若公司確認 sub 等同永不重用的工號，可在實作前簡化；目前保留欄位待確認。employee_id 相同但 sub 不同時拒絕並核對，不能自動合併。首次登入由 UserService 交易內 insert/upsert；同步身份不可覆蓋 DISABLED。離職、部門異動同步需確認公司 IAM 提供的通知／定期同步能力，不宣稱首次登入同步表示即時撤權。

### 3.2 auth_sessions

| 欄位 | 型別 | 約束／必填 | 說明 |
|---|---|---|---|
| id | UUID | PK DEFAULT gen_random_uuid() | 一次登入會話，Access sid 綁定 |
| user_id | BIGINT | NOT NULL FK users.id RESTRICT | 使用者 |
| refresh_token_hash | VARCHAR(64) | NOT NULL UNIQUE CHECK 小寫 SHA256 hex | 保存雜湊值，不保存原始 token |
| refresh_generation | BIGINT | NOT NULL DEFAULT 0 CHECK >= 0 | Rotation 世代，成功 +1；不屬 API 欄位 |
| expires_at | TIMESTAMPTZ | NOT NULL | Session 絕對期限（建議初始 7d） |
| revoked_at | TIMESTAMPTZ | NULL | 撤銷時間 |
| last_refreshed_at | TIMESTAMPTZ | NULL | 最新成功續期 |
| created_at | TIMESTAMPTZ | NOT NULL DEFAULT now() | 登入時間 |
| updated_at | TIMESTAMPTZ | NOT NULL DEFAULT now() | 最近更新 |

有效 = now < expires_at、revoked_at IS NULL、users.status='ACTIVE'；不另存 status 或 Access Token。索引 user_id（撤銷/查詢）、expires_at（有界定期清理）；PK/UNIQUE 已提供 Session/hash 查詢。CHECK expires_at > created_at，updated_at >= created_at，非空 revoked_at/last_refreshed_at >= created_at。受保護接口除 JWT 簽章外還檢查 Session 和 user.status，才能立即撤權；共享 PG，不靠 Pod 記憶體。

#### Refresh token rotation

只有 Platform 自管 token 才適用。只覆蓋當前 hash 可拒絕舊 token，卻無法確認舊 token 所屬會話，不足以完整偵測重放。[RFC 9700 §4.14](https://www.rfc-editor.org/rfc/rfc9700.html#section-4.14) 對公用客戶端提出 sender-constrained 或 rotation 的 replay detection；候選採 rotation。

**精簡修正：只新增 refresh_generation 一欄，不新增 token-history 表。** 以安全亂數產生至少 32 bytes secret；token 對 APP 仍不透明，Backend 使用標準 HMAC-SHA256 驗證其內部 key version、sessionId、generation 和 random 的整體完整性。例如 v1.<sid>.<generation>.<random-base64url>.<mac>，固定 canonical encoding 和 domain separation；專用 256-bit HMAC key 由 Vault/KMS/Secret 管理，不存 PG/APP。PG hash 是完整原始 token 的 SHA256 hex，常數時間比較。先驗 MAC/格式，無效 MAC 不撤銷任何旁人會話，避免偽造 Session ID/世代引起 DoS。

```mermaid
sequenceDiagram
 participant N as Native APP
 participant A as AuthService
 participant D as PostgreSQL
 N->>A: Refresh
 A->>A: 驗 MAC、格式
 A->>D: Session FOR UPDATE、驗 user、期限
 alt current generation + hash 匹配
 A->>D: 新 hash、generation+1、時間，commit
 A-->>N: 新 Access / Refresh
 else 有效 MAC 的舊 generation
 A->>D: 撤銷該 Session，commit
 A-->>N: 10002 重新 SSO
 else 無效／過期／無權限
 A-->>N: 拒絕，不越權撤銷
 end
```

可辨識所有驗證成功的舊世代，不需無限保留 hash 清單。兩個 Pod 同時 Refresh 同一 token 僅一個可旋轉，另一個真實舊世代觸發撤銷，因此 APP 必須 single-flight。commit 成功才返回 token；回應丟失需重新 SSO，不假稱安全重放。HMAC key rotation 須定義有界驗證窗口或切換時撤銷舊會話，並遵守公司規範。若企業 IAM 已有合規 token 能力，則可不用 auth_sessions 或自訂 refresh，先確認公司 SSO；不冒稱此候選已定案。

### 3.3 app_versions

| 欄位 | 型別 | 約束／必填 | 說明 |
|---|---|---|---|
| id | BIGINT | PK Identity | 版本列 ID |
| os_type | VARCHAR(16) | NOT NULL CHECK IOS/ANDROID | Native OS，非 Backend 版本；首期 IOS |
| version | VARCHAR(32) | NOT NULL | 顯示版本 1.2.0 |
| build_number | BIGINT | NOT NULL CHECK 1..9007199254740991 | 單調整數 build，須核對 iOS MDM |
| min_supported_build | BIGINT | NOT NULL CHECK >0 AND <=build_number | 最低允許 build |
| update_message | TEXT | NULL | MDM 更新提示；普通文字 |
| is_active | BOOLEAN | NOT NULL DEFAULT false | 當前發布策略 |
| created_by | BIGINT | NULL FK users.id RESTRICT | 建立策略的人；system seed 可空 |
| updated_by | BIGINT | NULL FK users.id RESTRICT | 最新修改人 |
| created_at | TIMESTAMPTZ | NOT NULL DEFAULT now() | 建立時間 |
| updated_at | TIMESTAMPTZ | NOT NULL DEFAULT now() | 最新更新時間 |

UNIQUE(os_type,build_number)；partial unique index ON app_versions(os_type) WHERE is_active，每 OS 最多一筆 active；啟用策略在同一交易取消舊 active、設新 active，unique 失敗回滾。無 active policy 時 Bootstrap 回 11001，不默認放行。IOS 1.2.0 build120 min110：100 REQUIRED、110 OPTIONAL、120 NONE、130 NONE。不做 MDM 套件下載、灰度分群、Platform 部署版本或韌體版本混存。

### 3.4 system_configs

| 欄位 | 型別 | 約束／必填 | 說明 |
|---|---|---|---|
| id | BIGINT | PK Identity | DB 自動 ID，跨環境不固定 |
| config_key | VARCHAR(100) | NOT NULL UNIQUE，非空 | app_maintenance，Backend 按 key 查 |
| config_value | JSONB | NOT NULL | 依每個 key 強校驗型別、大小、時間窗 |
| description | TEXT | NULL | 配置用途 |
| updated_by | BIGINT | NULL FK users.id RESTRICT | 修改人（system seed 可空） |
| created_at | TIMESTAMPTZ | NOT NULL DEFAULT now() | 建立時間 |
| updated_at | TIMESTAMPTZ | NOT NULL DEFAULT now() | 修改時間 |

第一期只 seed app_maintenance：
```json
{"enabled":false,"message":null,"start_at":null,"end_at":null}
```
enabled=true 且時間窗有效時維護；start/end 都 null 表示立即持續，若設定必須時區明確且 start<end，由 Backend 時鐘判斷。Bootstrap 顯式投影 maintenance.enabled/message，不直接返回 JSONB；未知 key 不回公開端。後續 app_announcement、app_support、app_legal 只在需求確認後加入 typed config；業務專屬配置各模組管理。管理寫入需先經 UserService 解析/建立可信 actor 使用者，不能從 request 任意指定 updated_by；公司 Web Admin 若尚未 Native 登入同樣適用。無 config_id（id + config_key 已足夠）、is_public（明確投影）、sort_order（未有 UI 排序需求）、config_history（重要異動已有稽核）。DB 密碼、SSO secret、JWT/HMAC key 及服務地址由 Secret/部署 config 管理。

## 4. API CRUD

| API | users | auth_sessions | app_versions | system_configs |
|---|---|---|---|---|
| Bootstrap | — | — | R | R |
| Exchange | C/R/U (UserService) | C | R（政策） | R（政策） |
| Refresh | R | R/U | R（政策） | R（政策） |
| Profile | R | R（認證） | R（政策） | R（政策） |
| Logout | — | R/U | — | — |

Configuration Service 提供政策查詢，Auth 不直接跨模組寫表；MinIO 不保存憑證或配置。

## 5. 未完成 Gate

後續以 Alembic 新 revision 先建／回填／核對，再切換 Native v0.2；未核准不能刪既有公司資料。真實 PG 需驗 UNIQUE/partial index、雙 Pod 使用者建立、兩 Session 隔離、refresh 重放、登出/停權後拒絕、MDM 邊界與維護時間、配置 fail closed、API 契約與公司真實 SSO。此文件不是已執行的 DDL，不聲稱已完成正式 migration、SSO 或真實聯調。

參考：[OIDC Core 5.7 Claim Stability](https://openid.net/specs/openid-connect-core-1_0.html#ClaimStability)、[RFC 9700](https://www.rfc-editor.org/rfc/rfc9700.html#section-4.14)、[PostgreSQL Identity Columns](https://www.postgresql.org/docs/current/ddl-identity-columns.html)、[PostgreSQL Partial Indexes](https://www.postgresql.org/docs/current/indexes-partial.html)。
