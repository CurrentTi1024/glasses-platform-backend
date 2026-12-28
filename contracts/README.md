# Native ↔ Platform contracts

`Glasses_Native_API_v0.1.md`、`openapi.yaml`、`realtime.yaml` 直接使用 2026-12-24 原始契約包。
原始 ZIP SHA-256：`50112ba4352a7f11c28e5918441069f44a51f1f049f774dd961fba1c6a4b7598`。
這是待雙方確認的 v0.1，不是已經完成公司正式驗收的契約。

目前支援原 01、05、04、10、12 五個 HTTP 操作及既有 09 catalog。其他 10 HTTP 與 1 WSS 定義留待後續實作。
Admin v0.2 七支接口（六支 JSON + multipart uploadIcon）的審定規格保存在 `admin/`，管理與 Native 使用同一 App Registry。
Web Plugin 業務 API、JS Bridge 以及 launchTicket 的兌換規格是獨立的待確認範疇，
不得為了 mock 而擅自新增到 Native API。

## Native 登入／初始化 v0.2（2026-12-28 候選）

- [最新五支登入接口設計](native-login/Glasses_Native_Login_API_v0.2.md) · [OpenAPI 3.1](native-login/openapi.json) · [Review 與驗證](native-login/Review_and_Verification.md)
- [登入四表與 ERD](../docs/database/native-login.md)
- 合併 Bootstrap + Version Check，新增 Logout；其他業務界面和 WSS 不變。舊 v0.1 是現有 fixture 的可執行基線；v0.2 尚待公司 SSO 與 Mobile/Backend 聯調確認，不宣稱已實作。
