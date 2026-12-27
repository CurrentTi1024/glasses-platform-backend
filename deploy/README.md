# 部署界線

當前程序只允許明確啟用的 Development fixture，拒絕 Production 啟動，並強制所有請求從 loopback。
SQLite 本機檔案和測試身份不是正式多 Pod 資料庫或公司 SSO。正式 K8s / HTTPS 須確認公司 SSO（含可信代理、防 CSRF）、DB 交易/部署/備份、可稽核管理授權範圍、密鑰配置及 Web launchTicket 的兌換安全，才可新增生產部署。開發環境 audit log 不等於正式審計；不複製其他專案的配置或憑證。
