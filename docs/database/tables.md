# 八張 PostgreSQL 核心業務表（001 現行實作）

2026-12-28 更新方向：[登入四表與切換影響](native-login.md)。本頁對應實際 001 DDL；未執行新 migration 前不以未實作的目標 schema 取代本頁。

Schema：`glasses`。SQL 以 [001_init.sql](../../migrations/001_init.sql) 為機器可執行來源。所有時間均 timestamptz；API 仍 camelCase，PG 使用 snake_case。表之間不存在對公司員工/部門主檔外鍵。

## 01 apps — 應用註冊主檔（P0）

| 欄位 | 型別 | 約束／用途 |
|---|---|---|
| app_id | varchar(64) | PK，不變 ID，小寫字母開頭及小寫字母/數字/短橫 |
| app_name | varchar(100) | NOT NULL、不允許空白；顯示名稱 |
| icon_object_key | text | UNIQUE（非 NULL）；DRAFT 可空；PUBLISHED 必須非空且經 MinIO 驗證；不是 URL |
| entry_url | varchar(2048) | NOT NULL；經後端核准 HTTPS origin，拒絕 userinfo、敏感參數 |
| min_bridge_version | varchar(29) | NOT NULL，三段數字版本 |
| required_capabilities | text[] | NOT NULL，預設空陣列，最多32項；服務層去重、排序、核准能力 |
| status | varchar(16) | DRAFT / PUBLISHED，預設 DRAFT |
| revision | bigint | NOT NULL，預設1；CAS，1 至 2^53-1 |
| created_by, updated_by | text | NOT NULL，已驗證 SSO 穩定員工 ID（隔離 fixture 為 synthetic actor） |
| created_at, updated_at | timestamptz | NOT NULL，預設 now()；交易時更新 |

不存 iconUrl、hasApprovedAudience 或 forceUpdate。iconUrl 是 API 衍生短效讀取 URL；上架狀態不是授權。
更新 app 本體、上架/下架、更新 icon key 以 WHERE app_id=? AND revision=? 原子更新，真正變更 +1，同值不增加。
應用資料量預期有限，以 PK 及查詢條件排序即可，不先建立 trigram/Gin 索引。

## 02 app_access_rules — 應用使用權限（P0）

| 欄位 | 型別 | 約束／用途 |
|---|---|---|
| app_id | varchar(64) | FK apps.app_id，ON DELETE RESTRICT |
| principal_type | varchar(16) | USER / DEPARTMENT / ALL |
| principal_id | text | 公司員工或部門穩定 ID；ALL 固定 *，其他類型不得使用 * |
| created_by | text | NOT NULL，管理員固定 ID |
| created_at | timestamptz | NOT NULL，now() |

PK(app_id,principal_type,principal_id)；reverse index(principal_type,principal_id,app_id)。任一規則匹配即可，無規則預設拒絕。
不支援尚未確認的 GROUP；不存部門名稱作授權鍵。上架與授權變動按 app row lock 同序；即使已上架，撤銷規則後也必須重新驗權。規則以精確 PK add/remove，不以無版本全量覆蓋。

## 03 user_apps — 個人加入清單（P0）

| 欄位 | 型別 | 約束／用途 |
|---|---|---|
| user_id | text | SSO 固定 ID、NOT NULL |
| app_id | varchar(64) | FK apps，RESTRICT |
| added_at | timestamptz | NOT NULL，now() |

PK(user_id,app_id)，支援 Native mine。首版排序 added_at、app_id 作穩定次序；沒有排序異動 API 前不加 sort_order。
加入清單並不代表授權；下架、撤權時保留清單，但 Native catalog/mine/launch 仍按有效授權與政策即時計算。

## 04 devices — 實體眼鏡主檔（P1，schema 預先建立）

| 欄位 | 型別 | 約束／用途 |
|---|---|---|
| device_id | uuid | PK，由平台生成 |
| serial_number | text | NOT NULL，暫定 UNIQUE（單一產品 SN namespace） |
| firmware_version | text | 可空 |
| capabilities | text[] | NOT NULL，預設空陣列 |
| enabled | boolean | NOT NULL，預設 false；啟停由平台管理 |
| battery_pct | smallint | 可空，0–100 |
| reported_connection_status | varchar(16) | CONNECTED / DISCONNECTED / UNKNOWN，最後回報值 |
| last_observed_at | timestamptz | 可空，最近有效狀態發生時間 |
| last_seen_at | timestamptz | 可空，後端收到最近有效狀態的時間 |
| created_by, updated_by | text | NOT NULL，管理異動人 |
| created_at, updated_at | timestamptz | NOT NULL，now() |

單一企業產品；不存 vendor/model/model_code，公共顯示名稱可由 common_configs 配置。正式啟用綁定前須確認 SN 唯一性與大小寫規則；
若未來不同硬體序號撞號，再協調內部資產識別，不先擴張。Native 既有 vendor/model 尚在 v0.1，未實作設備 API 前由兩端確認精簡方式。
有效在線狀態按 reported_connection_status＋last_seen_at 新鮮度計算，不把 ONLINE/OFFLINE 快取成第二欄。
last_seen/observed 皆空時狀態必為 UNKNOWN；有有效上報時雙時間成對存在。上報必須為當下綁定人與有效設備、接受合理 clock skew；舊/重播事件不刷新有效在線狀態，telemetry 不覆蓋管理者 updated_by。

## 05 device_bindings — 目前有效綁定（P1）

| 欄位 | 型別 | 約束／用途 |
|---|---|---|
| device_id | uuid | PK / FK devices，RESTRICT |
| user_id | text | NOT NULL，員工固定 ID |
| bound_at | timestamptz | NOT NULL，now() |
| bound_by | text | NOT NULL，執行人 |

索引 user_id；一副眼鏡同時只綁定一人，一位員工可否多設備暫不限制。交易內先鎖設備列，驗 enabled 與目前 owner，
禁止 upsert 搶占。解除綁定帶 device_id 且比對當下 user_id；舊請求不可解除新 owner 的關聯。歷史由稽核而非重複綁定表保存。

## 06 app_version_policies — Native APP 版本策略（P1）

| 欄位 | 型別 | 約束／用途 |
|---|---|---|
| platform | varchar(16) | PK，首期 IOS |
| min_app_version, latest_app_version | varchar(29) | NOT NULL，三段版本；PG CHECK 與服務層雙重確認數值 min ≤ latest |
| revision | bigint | NOT NULL，預設 1，CAS |
| updated_by | text | NOT NULL |
| updated_at | timestamptz | NOT NULL，now() |

forceUpdate 以當前 APP 版本數值比較衍生，不能用文字字典序。MDM 發佈及眼鏡韌體策略不混在此表。

## 07 operation_logs — 重要業務異動稽核

| 欄位 | 型別 | 約束／用途 |
|---|---|---|
| id | bigint identity | PK |
| actor_id | text | 操作者 ID；system/無法辨識時可空 |
| action | varchar(32) | NOT NULL，業務操作 |
| target_type | varchar(32) | NOT NULL，業務標的類別 |
| target_id | text | NOT NULL，標的 ID |
| result | varchar(16) | SUCCESS / FAILURE / DENIED |
| request_id | text | NOT NULL，追蹤關聯 |
| details | jsonb | 可空，物件 ≤8192 bytes，僅核准異動摘要 |
| occurred_at | timestamptz | NOT NULL，now() |

索引(target_type,target_id,occurred_at DESC)。成功業務異動+稽核同一 PG 交易；失敗另行紀錄，不能冒稱已提交。
不存 raw request、憑證、圖片 bytes、音訊或敏感問答；不把每次狀態心跳或普通查詢記為重要 DB 稽核。
正式保留周期及 append-only DB 權限由維運/資安確認，量測需求前不做分區或額外索引。

## 08 common_configs — 共用選項及展示配置（P1）

| 欄位 | 型別 | 約束／用途 |
|---|---|---|
| config_group | varchar(64) | PK part |
| config_key | varchar(64) | PK part |
| display_name | varchar(100) | NOT NULL |
| config_value | jsonb | NOT NULL，服務層按 group 驗證型別 |
| sort_order | integer | ≥0，default 0 |
| enabled | boolean | NOT NULL，default true |
| revision | bigint | NOT NULL，default 1 |
| updated_by | text | NOT NULL |
| updated_at | timestamptz | NOT NULL，now() |

PK(config_group,config_key)。只放顯示/選項，例如統一眼鏡產品名稱、已核准能力、語言選項。
不放 SSO secret、DB 密碼、簽名金鑰，也不當泛用授權引擎；重要政策由明確表及程序驗證。
