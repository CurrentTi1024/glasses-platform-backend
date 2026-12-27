# Native ↔ Platform contract v0.1

`Glasses_Native_API_v0.1.md`、`openapi.yaml`、`realtime.yaml` 直接使用 2026-12-24 原始契約包。
原始 ZIP SHA-256：`50112ba4352a7f11c28e5918441069f44a51f1f049f774dd961fba1c6a4b7598`。
這是待雙方確認的 v0.1，不是已經完成公司正式驗收的契約。

目前支援原 01、05、04、10、12 五個 HTTP 操作及既有 09 catalog。其他 10 HTTP 與 1 WSS 定義留待後續實作。
Admin v0.2 七支接口（六支 JSON + multipart uploadIcon）的審定規格保存在 `admin/`，管理與 Native 使用同一 App Registry。
Web Plugin 業務 API、JS Bridge 以及 launchTicket 的兌換規格是獨立的待確認範疇，
不得為了 mock 而擅自新增到 Native API。
