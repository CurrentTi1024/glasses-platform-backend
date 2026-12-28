# Glasses Platform｜PostgreSQL + MinIO 資料設計 v0.2

**交付狀態：資料設計與 migration 已在隔離 PostgreSQL 17.12 真實建表驗證，八張表全數建立並通過約束測試。MinIO 與後端 runtime 切換另行驗收；不代表正式公司環境已部署。**

2026-12-27 · 依 12/24 Native v0.1、12/27 Admin v0.1 及本次八表三輪審查定案。
SSO、平台前後端、物件儲存是三個權責邊界；本設計不把本機 fixture 當正式 SSO 或企業部署。

| 文件 | 內容 |
|---|---|
| [tables.md](tables.md) | 當前 001 八張 PostgreSQL 業務表：欄位、型別、關聯、約束、索引 |
| [native-login.md](native-login.md) | 最新登入／初始化 v0.2 四表設計、ERD、ID、refresh rotation、遷移影響；候選未進版 |
| [identity-and-permissions.md](identity-and-permissions.md) | 公司 SSO 身分欄位、部門授權、管理員與 Native 權限 |
| [storage.md](storage.md) | MinIO 圖示上傳、PG 指標更新、清理與錯誤 |
| [001_init.sql](../../migrations/001_init.sql) | PostgreSQL canonical DDL；Python 以 Alembic `upgrade head` 進版（[revision](../../migrations/versions/001_initial_schema.py)） |
| [verify_001.sql](../../migrations/verify_001.sql) | 只在空白隔離資料庫執行的約束驗證（交易回滾） |

## 全貌

- PostgreSQL：唯一結構化業務資料來源。Admin API 與 Native API 共用 apps、授權與使用者應用資料，不保留 SQLite runtime。
- MinIO：私有 bucket 的圖示或將來確定需要的二進位檔案，不存應用 JSON、權限、Session 主檔。
- 公司 SSO：身分主檔由公司提供；平台不自行管理員工密碼、不複製部門主檔。

```mermaid
erDiagram
    APPS ||--o{ APP_ACCESS_RULES : grants
    APPS ||--o{ USER_APPS : membership
    DEVICES ||--o| DEVICE_BINDINGS : active_binding
    APPS {
        varchar app_id PK
        text icon_object_key UK
        varchar status
        bigint revision
    }
    APP_ACCESS_RULES {
        varchar app_id PK,FK
        varchar principal_type PK
        text principal_id PK
    }
    USER_APPS {
        text user_id PK
        varchar app_id PK,FK
    }
    DEVICES {
        uuid device_id PK
        text serial_number UK
        boolean enabled
    }
    DEVICE_BINDINGS {
        uuid device_id PK,FK
        text user_id
    }
    APP_VERSION_POLICIES {
        varchar platform PK
        varchar min_app_version
        varchar latest_app_version
    }
    OPERATION_LOGS {
        bigint id PK
        text actor_id
        text target_id
    }
    COMMON_CONFIGS {
        varchar config_group PK
        varchar config_key PK
        jsonb config_value
    }
```

```mermaid
flowchart LR
    SSO[公司 SSO<br/>員工 ID · 部門 ID · 部門名稱] --> B[Platform Backend<br/>受信任身分、授權]
    W[Platform 管理前端] -->|管理 API| B
    N[Native APP] -->|查詢／啟動 API| B
    B -->|交易、CAS、權限| P[(PostgreSQL<br/>glasses schema)]
    B -->|只存二進位物件| M[(MinIO<br/>private bucket)]
    P -. object key .-> M
```

## 分期

八張核心業務表目前先建立 schema，不等於全部功能已實作。首輪聚焦 apps / app_access_rules / user_apps / operation_logs，
版本策略在現有 Native 版本查詢中接入；設備、綁定及共用配置按確認的接口逐一實作。Native v0.1 指定的 06/07/11/13/15/16 寫入操作若日後實作，須同時加入可跨副本的 24h 冪等記錄；不提前新增背景任務/翻譯/知識庫資料表。

## PostgreSQL 實際驗證（2026-12-27）

在隔離本機 PostgreSQL 17.12 新資料庫執行 001_init.sql，COMMIT 成功；information_schema 核對八張業務表。verify_001.sql 真實驗證 PK/unique/FK、上架必須有 icon、revision CAS、部門規則、設備唯一 SN/綁定、數值版本順序、audit JSON、共用配置等約束，測試資料於 ROLLBACK 後不保留。此測試不涵蓋公司 SSO、MinIO 或生產負載。

## 2026-12-28 登入／初始化目標設計

最新 [Native 登入五接口](../../contracts/native-login/Glasses_Native_Login_API_v0.2.md) 與 [四表 ERD](native-login.md) 是候選方案。其 users/auth_sessions/app_versions/system_configs 並非目前 001 真實八表；舊 app_version_policies 等遷移以新設計的影響說明為準，不增加重複的版本與全域配置表。待確認企業 SSO 真實換證及續期模式，才決定是否建立自管 Session。
