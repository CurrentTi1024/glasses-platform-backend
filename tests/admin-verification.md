# Native / Platform Admin v0.1 實作驗收

2026-12-27 · Cloud Linux x64，.NET SDK 10.0.405 / ASP.NET Core runtime 10.0.16。合成資料，非企業正式環境。

| 項目 | 實測結果 |
| --- | --- |
| Native 合同 | 五支原有操作與 v0.1 原有 catalog；原三份 contract 檔案 byte-identical |
| Admin 合同 | 六支路徑實作，原 OpenAPI YAML / mock.json byte-identical；僅人員文件同步現行狀態 |
| .NET Release build | 0 warnings，0 errors |
| 第一輪完整 HTTP + SQLite | 19/19 PASS，17.674s |
| 第二輪（URL/seed/Unicode 修正） | 19/19 PASS，19.145s |
| 第三輪（seed 錯誤啟動、audit、dependency lock） | 20/20 PASS，19.198s |
| SQLite transaction | 兩個 Kestrel 程序共用本機 DB，同 revision 並行只一個成功，另一個 409；重開仍保留資料 |
| NuGet advisories | 官方 NuGet source，direct + transitive，無已知 vulnerable packages（查詢當下）；不代表完整供應鏈安全審計 |

python -m unittest discover -s tests -p 'test_*.py' -v 執行真實 localhost Kestrel / SQLite；
不是前端假回覆。HTTP 200 與契約中定義的 Admin 錯誤 status 均以對應 OpenAPI Schema 驗證。

## 審查檢查

1. 原始 Native 五支路徑保留，新增唯一既有 catalog，以便 Admin 上架驗收。
2. Admin 六支嚴格 JSON 驗證；多餘、重複、錯型、null、非法文字皆拒絕。HTTP 與業務 code 分離。
3. Admin 身分由明確啟用的 loopback Development server fixture 提供，非瀏覽器輸入角色；Native bearer 不能越權。
4. 管理範圍和應用 audience 分離；每個管理方法檢查管理權限與當下 scope。
5. SQLite 唯一 ID、單交易 CAS、更新及上/下架 no-op 不增 revision；兩程序測試競爭寫入。
6. 按 request 的當下政策快照執行；政策變更後續 Native 請求重新校核，不將 revision 當授權 token。
7. URL 以標準 URI parser、核准 HTTPS 精確 origin（含有效 port）比對，修正 query 值內 '?' 隱藏敏感鍵，
   檢查 SPA fragment 和 URI 正規化長度；禁止 userinfo、不抓取 URL。Native 仍須驗真正 WebView origin/redirect。
8. 動態撤權／origin／能力失效後 Native catalog/mine/launch 否決；仍可下架失效應用。
9. invalid initial seed 不啟動；符合 shape 但後來失效的資料保留，以便安全下架與修正。
10. 所有 Development HTTP 強制 loopback；Production fail closed；write log 記錄 actor alias、
    AppId、操作、revision，不記錄 request body 或 token。無企業憑證、無公司 SSO、無正式多 Pod DB 模擬宣稱。

原 Native 設計驗證記錄保留為 tests/verification.md；當前十項 Native 測試中，名稱更新使用實際 Admin mutation，
而非重複配置源；origin 政策失效後拒絕 launch，保持原 Native 401/403 status 契約。

## 尚未完成

真實公司 SSO/Gateway/Cookie/CSRF、管理群組/真實身份映射、企業 DB、K8s、多 Pod policy transaction consistency、
正式 audit 保留與監管、實機 Native/WebView、業務 Plugin、真正可兌換票據及業務 API、設備及 WSS。
本機 SQLite 只用於 Development prototype integration，不是公司 DB 選型與上線憑證。
