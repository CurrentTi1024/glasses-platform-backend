# glasses-platform-backend | tGlasses-Go

企業智慧眼鏡統一後端。Native 控制眼鏡硬體與應用容器，Web Plugin 負責業務 UI，
Platform 集中身分、應用授權、設定與既有服務轉接。本倉與其他 Workshop 專案獨立。
跨五倉責任邊界：[docs/architecture.md](docs/architecture.md)。

## 目前實作範圍

- [Native v0.1 原始契約](contracts/Glasses_Native_API_v0.1.md)：五個原首期 HTTP 操作（登入交換、版本檢查、初始化、我的應用、啟動）以及既有 09 應用中心 `/api/app/v1/catalog`。新增 catalog 僅支援上架驗收，未更動 Native v0.1 路徑或其他契約。
- [管理接口 v0.1](contracts/admin/Glasses_Platform_Admin_API_v0.1.md)：context、list、detail、create、update、setStatus 六支 POST 已實作。OpenAPI 與 Mock 保持審定原檔；人員說明已同步實作狀態，設計當日驗證記錄保留。
- 一份共用 App Registry。管理變更、Native catalog/mine/launch 的查詢均讀取相同 SQLite Development 資料，不再把 appName 等欄位讀自 seed 設定。
- 單一 ASP.NET Core / .NET 10 LTS 程序；`src/Api` HTTP/envelope；`src/Modules/{Identity,Startup,Apps,Admin}` 按功能組織；`src/Adapters` 合成身分與政策配置。公司資料庫、真正 SSO、Web 業務授權、票據兌換、設備管理、翻譯及 WSS 仍未實作。
- SQLite `Microsoft.Data.Sqlite` 用於本機 Development 持久化；單交易 revision 比較與寫入、唯一 App ID、兩程序 CAS 驗證。這不是公司正式 DB 選型，禁止把本機 file 當多 Pod 儲存。

## 本機開發：Native

需 .NET SDK 10.0.405（10.0.4xx 最新修補版允許）及 Python 3.12+（只用於測試）。

Bash：

```bash
ASPNETCORE_ENVIRONMENT=Development DevelopmentFixture__Enabled=true \
  dotnet run --project src/Platform.csproj -- --urls http://127.0.0.1:5080
```

PowerShell：

```powershell
$env:ASPNETCORE_ENVIRONMENT = "Development"
$env:DevelopmentFixture__Enabled = "true"
dotnet run --project src/Platform.csproj -- --urls http://127.0.0.1:5080
```

非 Development 或未明確 Enable，直接拒絕程序啟動；所有 Development HTTP 請求均強制 loopback
來源。禁止將 mock 暴露公網、公司內網或生產環境。Native 使用 v0.1 合成 code/verifier/redirectUri 交換
隨機 accessToken，一個程序只可交換一次；逾期需重新啟動隔離 mock。refreshToken 僅為結構佔位，
未提供 refresh。後續 Native 请求帶 `Authorization: Bearer <accessToken>`；Admin 不以這個 bearer 作為身分。

## 本機 Admin 跨倉聯調

使用新的空白本機 SQLite 路徑，開啟 server-owned 測試管理身分。此配置不能從前端修改；無端點可登入、改角色或偽造身分。

```bash
ASPNETCORE_ENVIRONMENT=Development \
  DevelopmentFixture__Enabled=true \
  DevelopmentFixture__AdminEnabled=true \
  DevelopmentFixture__AdminAccess=WRITE \
  DevelopmentFixture__SeedKnowledge=false \
  DevelopmentFixture__RegistryPath=/tmp/glasses-admin-isolated.sqlite \
  dotnet run --project src/Platform.csproj -- --urls http://127.0.0.1:5080
```

RegistryPath 必須是 .sqlite 本機檔案，預設 `src/data/dev-app-registry.sqlite`（忽略於 Git）。新檔才 seed，
Native fixture 預設 `SeedKnowledge=true` 建立 knowledge PUBLISHED rev1；空白 Admin fixture 設為 false
才能重新驗收新增 knowledge → 上架。不要共用各人驗收檔。管理端 Vite 從本機同源 `/api/...` proxy 至 5080，
不把 Token、固定密鑰、身份頭或權限塞入瀏覽器。AdminEnabled=false → 401；AdminAccess=NONE → 403；
READ 只能讀；WRITE 才可新增、編輯、上/下架。正式公司 SSO 未接入、不可部署。AdminManageAppIds 可配置限制
pilot 管理範圍，與 ApprovedAudienceAppIds/JoinedAppIds 不同；`*` 僅是隔離 synthetic pilot 中明確全管理
測試資料的預設值。

測試中可在 `src/appsettings.Development.json` 改 ApprovedAudienceAppIds、AppGranted、CapabilityOptions 或
ApprovedOrigin，監視器於後續請求重新檢查（測試需等待配置載入）。AppName、EntryUrl 等配置只在首次 seed 使用；
後續變更必須透過 Admin API。預設 knowledge 已加入測試員工的清單；上架不自動加入其他 app。
若撤權或政策失效，Native catalog/mine 隱藏、launch 拒絕，管理 revision 不因政策變更而改變，
仍可下架失效應用。URL 不由服務端抓取；必須通過核准 HTTPS origin、合法 URI 和敏感參數檢查，Native
仍須檢查重導向與真正 WebView origin。示例位址 apps.example.com 不代表可達公司真實頁面。
launchTicket 尚不可兌換，不放入 URL。

Admin 每次寫入成功記錄測試 actor alias、操作、appId、revision（含 no-op 驗證）。這僅是 Development log，
正式審計、SSO、角色範圍、CSRF、K8s、分散式持久化與企業安全標準需另行完成。

## 驗收

```bash
dotnet build src/Platform.csproj --configuration Release
python -m pip install -r tests/requirements.txt -r contracts/admin/requirements.txt
python contracts/admin/validate_contract.py
python -m unittest discover -s tests -p 'test_*.py' -v
```

真實 Kestrel HTTP + SQLite：Native 原有十項回歸，Admin 十項新增流程、範圍/權限、嚴格 Schema/錯誤 envelope、
上下架、動態政策、無 audience、no-op、兩程序 CAS、持久化重開、URL、能力、分頁。測試以原始 OpenAPI 驗證響應。
CI 同樣執行本機合同測試。已完成的驗收請見 [tests/admin-verification.md](tests/admin-verification.md)。

另啟動前端 Vite/本後端（SeedKnowledge=false 且使用全新隔離資料庫；Default local 5173/5080）後：

```bash
GLASSES_ALLOW_DEVELOPMENT_SMOKE=true python tests/smoke_cross_stack.py
```

可覆寫 GLASSES_FRONTEND_BASE、GLASSES_BACKEND_BASE，僅接受 loopback。Smoke 會修改合成資料，不可指向既有測試
資料庫。真實公司 SSO、iOS/EVEN SDK、K8s 及企業業務服務未驗收。

## 擴充原則

先完成 Native + Admin 的共同 App Registry 串接；其他模組只在需求確認時增加。
Realtime 於需要真正音訊時才實作，Worker 於有真正非同步任務時才新增，不先拆微服務。
