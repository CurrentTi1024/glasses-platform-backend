# tGlasses-Go Platform 專案規範

1. 先閱讀 README.md 及 contracts/ 下的 Native v0.1／Admin v0.2；此倉只屬於 tGlasses-Go。
2. 精簡設計、核心完整、異常處理完善。使用既有四個業務模組，新增具體需求才加程式。
3. 契約優先：路徑、POST、camelCase、HTTP status、code/message/data 必須與原始規格一致。
   API 改動先由 Native/Platform 共同確認，更新唯一契約與實測。
4. Native 操作硬體與通用展示；Web Plugin 業務 UI；Platform 集中權限與業務邏輯，
   並轉接企業既有服務。第三方 SDK 或上游細節不得跨越適配邊界。
5. 不將 Development mock 鑑權、票據或記憶體資料當生產機制。不提交公司憑證、Token、真實錄音。
6. 版本、失效憑證與權限判斷均由後端確認。Admin 與 Native 共用 App Registry，首期不再新增未經確認接口或部署單元。
7. 先在專案獨立分支修改，執行 README 的依賴安裝／HTTP tests，保留失敗與實際驗證證據。
   明確區分本機 fixture 通過和公司環境驗收。未確認不聲稱已上 PROD。

## Cross-repository source of truth
- Architecture and Native–Platform and Admin contracts: https://github.com/CurrentTi1024/glasses-platform-backend (docs/architecture.md and contracts/).
- This repository has one ownership boundary; do not copy application or business implementation from another repository. Never invent a new cross-team API without agreement.

使用 Python 3.12、FastAPI、SQLAlchemy asyncpg、Alembic 與 MinIO；不得恢復 .NET 或 SQLite 執行路徑。
