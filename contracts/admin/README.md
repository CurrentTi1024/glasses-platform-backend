# Glasses Platform Admin API v0.2

權威接口：[Glasses_Platform_Admin_API_v0.2.md](Glasses_Platform_Admin_API_v0.2.md)、[openapi.yaml](openapi.yaml)、[mock.json](mock.json)。現有六路徑及 uploadIcon；資料模型見 [docs/database](../../docs/database/README.md)。既有 Native v0.1 不改。

驗證：

```bash

python -m pip install -r requirements.txt
python validate_contract.py

```

Mock 僅合成輸入/輸出，不是運行後端。multipart 示例 file 為 @icon.png 示意，測試需真圖片。真正公司 SSO 通道尚待整合；不存企業憑證。舊版 v0.1 由 Git 歷史保留。
