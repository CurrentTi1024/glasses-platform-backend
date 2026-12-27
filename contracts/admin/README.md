# Glasses Platform Admin API v0.1

首期 6 支管理 API，供 Platform 前後端平行開發。所有 URL、員工與資料均為合成示例。

| 檔案 | 用途 |
|---|---|
| Glasses_Platform_Admin_API_v0.1.md | 人員審查、流程、欄位、錯誤與驗收 |
| openapi.yaml | OpenAPI 3.1，匯入 Swagger Editor / 支援 OpenAPI 3.1 的工具 |
| mock.json | 六支接口獨立成功/錯誤範例、七步資料情境、邊界情境 |
| validate_contract.py | 重現 Schema、OpenAPI 與 mock 範例驗證 |
| requirements.txt | 驗證工具版本 |

驗證：
```bash
python -m pip install -r requirements.txt
python validate_contract.py
```

mock.json **不是** 可運行後端或狀態機服務。前端可按 operations/flow/errors/negativeScenarios/policyScenarios
選擇請求及回應 fixture；實際 HTTP status 與 body 分開設定。所有範例只作測試資料。
不包含公司 SSO 連線資料、密鑰或正式部署資訊。六支管理 API 已於隔離 Development fixture 實作，與 Native 共用 SQLite Registry，已進行真實 HTTP 合約驗證。公司 SSO、正式持久化選型及真機仍待整合驗收。
