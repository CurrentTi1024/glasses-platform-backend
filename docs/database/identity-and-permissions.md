# 公司 SSO 身分與授權

已確認 SSO 提供員工識別碼（公司固定識別碼/NT ID）、部門 ID、部門名稱。
實際 JWT/Cookie/Gateway 可信頭欄位拼法、群組與公司目錄 API、有效期和撤權循環仍由公司確認；
本文是內部標準語意，不是自訂 SSO 協議。

| 內部語意欄位 | 來源 | 原則 |
|---|---|---|
| userId | 已驗證公司 SSO 穩定員工 ID | PK/FK 外部參照，不存密碼、不依顯示名稱判斷 |
| departmentId | 已驗證公司 SSO 部門 ID | DEPARTMENT 授權匹配，員工調動後依新有效身分 |
| departmentName | 公司 SSO 部門名稱 | 顯示用，不作 identity key、不建重複部門表 |
| displayName | 已驗證公司身分展示資料（實際欄位待確認） | 前端畫面使用，不作授權 |
| 管理權限 | 公司核准管理規則 | 服務端計算，APP_READ/APP_WRITE；不信任瀏覽器提交 |

USER / DEPARTMENT / ALL 規則匹配：PUBLISHED + 實際可用 icon + 有效入口與能力政策 + 任一已驗證授權規則才允許；
ALL 指明確核准的已驗證員工，而非匿名；沒有規則拒絕。GROUP 尚未確認，不能假設所有群組聲明可用。
管理員可選部門的全量目錄必須來自公司正式目錄服務或核准 pilot 部門 ID/label；SSO 本人部門不等於全公司部門查詢。
前端的角色/部門輸入不可信；每次服務端從受信任 Gateway/SSO 身分驗證與授權。未取得真實公司 SSO 契約前，只能隔離 Development fixture，正式環境 fail closed。

Native v0.1 已定義 catalog 查可用應用、mine 查個人已加入且可用、launch 再驗權。用戶移除 app 只刪 user_apps 關聯。
管理權限與應用使用（audience）不同；Admin 可管理但不自動獲業務使用資格。
業務 WebView 票據兌換與即時撤權仍需真實協議，不能聲稱可強制關閉離線畫面。

## Native 登入 v0.2 目標（與管理 Web SSO 區分）

已審查的 [Native 登入候選契約](../../contracts/native-login/Glasses_Native_Login_API_v0.2.md) 新增 Platform 內部 users.id、公司 employee_id／單 issuer 的 sso_subject、department_id／department_name；部門 ID 仍是使用者授權鍵，顯示名稱不參與判斷。公司 SSO token 交換、驗證與撤銷方式尚待 IAM 確認。若由 Platform 自管 Session，遵守 [登入四表方案](native-login.md) 的 rotation/replay 以及即時撤權要求；若公司已提供合規能力則不重複建立自管 token。既有管理前端可信 Gateway/SSO 和 Admin v0.2 授權不改。
