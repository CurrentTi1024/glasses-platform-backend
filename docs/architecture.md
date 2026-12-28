# tGlasses-Go｜五倉系統架構與首輪聯調

以已建立的五個 GitHub 倉庫為準，沿用已討論的 Native + WebView Plugin + Platform 架構。
本文件是開發責任與接口邊界，並非宣稱正式環境已部署。

## 責任邊界

| 倉庫 | 責任 | 不負責 |
| --- | --- | --- |
| glasses-mobile | iOS Native、眼鏡 SDK、連線/音訊、WebView 與 Bridge host | AI 服務、應用業務與權限決策 |
| glasses-platform-backend | 認證、應用權限、配置、版本/設備策略、API、內部服務 adapters | 眼鏡原生 SDK、複製 AI 模型 |
| glasses-platform-frontend | 平台管理/設定介面 | iOS Bridge host 與各業務 App UI |
| glasses-app-knowledge | 知識庫 App/WebView UI 與需求相關呼叫 | SSO、設備連線、自行實作模型 |
| glasses-app-translation | 翻譯 App UI 與互動 | 自行實作 ASR/LLM、繞過 Native 音訊或 Platform 權限 |

管理網頁與兩個 App 是獨立的前端程式邊界；不是多增加三個通用後端服務。
部署細節按各團隊實際需求確認，不能因 Git 倉數量而推導微服務數量。

```mermaid
flowchart LR
    G[智慧眼鏡] <-->|原生 SDK| M[glasses-mobile<br/>iOS Native]
    subgraph W[WebView App]
      K[glasses-app-knowledge]
      T[glasses-app-translation]
    end
    M <-->|受控 JS Bridge| K
    M <-->|受控 JS Bridge| T
    M <-->|Native HTTP / WSS| B[glasses-platform-backend]
    F[glasses-platform-frontend<br/>管理介面] <-->|七支管理 API v0.2| B
    K <-->|知識庫業務 API：待確認| B
    T <-->|翻譯業務操作：待確認| B
    B <-->|Adapters| E[既有企業服務]
```

## 唯一契約

- `contracts/openapi.yaml`、`contracts/realtime.yaml`、`contracts/Glasses_Native_API_v0.1.md`：現有 Native–Platform v0.1 實作基線。
- 12/28 [登入／初始化 v0.2 候選](../contracts/native-login/Glasses_Native_Login_API_v0.2.md) 與 [OpenAPI](../contracts/native-login/openapi.json) 為下一版登入專屬契約；[資料表與 ERD](database/native-login.md)。待真實 SSO 與 Mobile/Backend 聯調後統一切換，不平行維護兩套正式接口。
- 管理 API：`contracts/admin/openapi.yaml`、原始 MD/Mock，是前後端共同契約，七支已完成本機 Development 實作。
- Bridge、知識庫業務 API、Web launchTicket 的兌換方式：另行共同確認，未定案不擅自新增或複製契約。
- 需要共享 JS Bridge client 時，先確認 Bridge 契約及實際共用需求，再考慮獨立版本化套件；首期不新開倉、不先抽象多餘 SDK。

## 第一里程碑：五個 Native HTTP 操作

```mermaid
sequenceDiagram
    participant N as iOS Native
    participant P as Platform
    participant W as Knowledge 測試頁
    N->>P: 01 登入交換（開發 fixture）
    P-->>N: 憑證
    N->>P: 05 版本檢查
    P-->>N: supported / force update
    N->>P: 04 初始化
    P-->>N: 初始設定
    N->>P: 10 我的應用
    P-->>N: 已授權清單
    N->>P: 12 啟動應用（每次重新驗權）
    P-->>N: 核准 HTTPS entryUrl、mock ticket
    N->>W: 開啟核准測試入口
```

目前後端原五個操作保留並新增原 Native v0.1 之 09 catalog，Admin v0.2（六支 JSON 操作及一支 multipart uploadIcon）透過共用 PostgreSQL App Registry 與 MinIO 私有圖示物件儲存。其他 10 個 Native HTTP 操作與 1 個 WSS 未實作；
真實 iOS、企業 SSO、MDM、眼鏡 SDK、公司持久化及業務 App 聯調尚未完成。管理 API 與 Native 查詢都讀取同一 registry。
首期 Native–Platform 與管理七支接口先聯調；其他同事可獨立開發自己的 App。
真實入口、證件與 SDK 需經核准開發環境驗證。

## 設計審查準則

1. 倉庫與部署不等同；先使用一個 Platform 部署單位。
2. Native owns hardware；後端 owns authorization；App owns UI。
3. API only from canonical contract; no speculative endpoints.
4. 身分與裝置/應用授權留在 Platform，前端不作安全邊界。
5. WebView 固定核准 origin，不能把 token/ticket 放 URL；Bridge 驗證來源、能力與 lifecycle。
6. 合成 fixture 不可開在生產，多 Pod 持久化與 SSO 必須另驗。
7. 軟體先以可運行最小範圍交付，不生成大量空目錄或模板。
8. 每次更改接口要更新規格與相應契約測試。
9. 先驗正常流，再驗過期、重放、撤權、版本與失敗恢復。
10. 機密不進 Git；明確分辨本機 mock、CI、真實環境驗收。

後端採 Python 3.12 / FastAPI + SQLAlchemy AsyncEngine / asyncpg + Alembic。圖示用私有 MinIO；部署資料庫 migration 由獨立進版命令處理。

## 下一版 Native 登入流程（2026-12-28 Review 候選）

Bootstrap（公開、版本與維護）→ 公司 SSO / PKCE → Exchange → Profile → 各業務 API；憑證到期 Refresh，Logout 撤銷當前 Session。管理 Web 仍由公司核准 Gateway/SSO。舊流程 01→05→04 是現有 fixture 基線，不代表新版契約仍要求獨立 05。只有公司 SSO 能力確認後才決定是否自管 Token、Session；相關程式和 migration 尚未改動。
