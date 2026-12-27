# 智慧眼鏡｜Native APP ↔ Platform 接口確認單

**v0.1 待雙方確認 · 2026-12-24**　16 個 HTTP 接口與 1 個 WSS 通道。只涵蓋 iOS Native 與 Platform。

## 先確認這四件事

| 待確認 | 本版預設 | 不符合時怎麼做 |
|---|---|---|
| 公司登入由誰換 Token？ | Platform 代換授權碼，效期以秒計 | 若公司 SDK 已代辦，先調整 01、02，聯調先模擬登入 |
| 眼鏡可以提供哪些欄位？ | 廠商、型號、穩定序號必填，韌體與電量選填 | 取不到序號先停用正式綁定，確認可用的穩定識別碼 |
| 眼鏡是否跨班共用？ | 一副眼鏡同時綁一人 | 需要共用時先確認交班與解除規則 |
| 音訊兩端能否配合？ | Native 送單聲道 PCM，16 kHz、16 bit、40 ms | 用 SDK 實錄樣本和 ASR 實測，再決定轉碼位置 |

**首輪聯調**　測試登入 01 → 版本 05 → 初始化 04 → 我的應用 10 → 啟動 12。預置已加入的知識庫和模擬設備能力。測試環境可用模擬憑證，入口指向核准的測試頁。

**驗收**　正常時能開頁。改掉後端應用名稱後，重新整理即可看到新名稱。撤銷權限後，即使舊首頁還有圖示，12 也應拒絕啟動。低於最低版本時應停在更新提示。

## 共用規則

- 除 14 外，統一 HTTPS POST，Content-Type 為 application/json，UTF-8。01、02 以請求內容換證，其餘含 WSS 握手帶 Authorization: Bearer <accessToken>。
- 欄位採 camelCase。ID、版本為字串，時間為 UTC。空清單用 []，選填欄位缺值時省略。APP 忽略新增的回傳欄位。
- HTTP 200 時先判斷 code。0 才解析 data，非 0 顯示 message，data 為 null。401 最多更新一次憑證，403 禁止操作，5xx 提示稍後重試。
- HTTP 初始逾時 10 秒。查詢可重試一次。06、07、11、13、15、16 必帶 Idempotency-Key，每次新操作產生 UUID，同一次重送沿用。平台按使用者、路徑與鍵保留結果 24 小時，同鍵不同內容回 409。其餘寫入不自動重送。
- 範例均為虛構資料。下方每個接口先列請求，再列成功回應。? 表示選填，型別以開發包內的規格為準。

## 接口總覽

| 編號 | 動作 | 路徑 | 呼叫時機 |
|---|---|---|---|
| 01 | 登入交換 | `/api/auth/v1/exchange` | 公司登入完成 |
| 02 | 更新憑證 | `/api/auth/v1/refresh` | 到期前或首次收到 401 |
| 03 | 個人資料 | `/api/user/v1/profile` | 登入後、開啟我的頁面 |
| 04 | 初始化 | `/api/config/v1/bootstrap` | 登入後冷啟動 |
| 05 | 版本檢查 | `/api/version/v1/check` | 登入後、從 MDM 更新後 |
| 06 | 綁定眼鏡 | `/api/device/v1/bind` | 藍牙配對後使用者確認 |
| 07 | 解除綁定 | `/api/device/v1/unbind` | 使用者確認解除 |
| 08 | 狀態上報 | `/api/device/v1/report` | 連線或斷線時 |
| 09 | 應用中心 | `/api/app/v1/catalog` | 進入應用中心或下拉刷新 |
| 10 | 我的應用 | `/api/app/v1/mine` | 開啟首頁或變更後 |
| 11 | 加入或移除 | `/api/app/v1/update` | 點選加入或移除 |
| 12 | 啟動應用 | `/api/app/v1/launch` | 每次點開 Plugin |
| 13 | 建立翻譯任務 | `/api/session/v1/create` | 開始翻譯前 |
| 14 | 翻譯串流 | `/api/realtime/v1/stream` | 取得 sessionId 後 |
| 15 | 結束任務 | `/api/session/v1/close` | 停止、切換或異常中斷 |
| 16 | 回報異常 | `/api/log/v1/report` | 發生可診斷異常時 |
| 17 | 韌體策略 | `/api/firmware/v1/check` | 已連線且可取得韌體版本時 |

## 四條操作流程

| 情境 | 接口順序 |
|---|---|
| 登入 | 01 → 05 → 04 → 03，憑證過期使用 02 |
| 設備 | 06 → 08 → 17，主動解除才呼叫 07 |
| 應用 | 09 → 11 → 10 → 12 |
| 翻譯 | 13 → 14 → 15，異常按需回報 16 |

## 接口明細

### 01　登入交換 · POST `/api/auth/v1/exchange`

公司登入完成。假設由 Platform 代換一次性授權碼。Native 先核對 state。授權碼失效時重新登入。

**請求**　authCode (string)、codeVerifier (string)、redirectUri (string)

```json
{
  "authCode": "demo-code",
  "codeVerifier": "demo-verifier",
  "redirectUri": "https://app.example.com/callback"
}
```

**回應 data**　accessToken (string)、refreshToken (string)、expiresIn (integer)

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "accessToken": "demo-access",
    "refreshToken": "demo-refresh",
    "expiresIn": 3600
  }
}
```

**業務錯誤範例**　10001 授權碼無效

### 02　更新憑證 · POST `/api/auth/v1/refresh`

到期前或首次收到 401。同時只允許一次更新。成功後整組替換。更新失敗且憑證失效時重新登入。

**請求**　refreshToken (string)

```json
{
  "refreshToken": "demo-refresh"
}
```

**回應 data**　accessToken (string)、refreshToken (string)、expiresIn (integer)

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "accessToken": "new-access",
    "refreshToken": "new-refresh",
    "expiresIn": 3600
  }
}
```

**業務錯誤範例**　10002 更新憑證失效

### 03　個人資料 · POST `/api/user/v1/profile`

登入後、開啟我的頁面。依登入身分查詢。角色供畫面顯示，授權由後端判斷。

**請求**　{}

```json
{}
```

**回應 data**　userId (string)、displayName (string)、department? (string)、roles (array)

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "userId": "u-01",
    "displayName": "測試人員",
    "department": "EE",
    "roles": [
      "USER"
    ]
  }
}
```

**業務錯誤範例**　10003 帳號停用

### 04　初始化 · POST `/api/config/v1/bootstrap`

登入後冷啟動。回傳功能開關、政策允許的能力與已綁定 ID。沒有設備時回空陣列。

**請求**　appVersion (string)、bridgeVersion (string)

```json
{
  "appVersion": "1.0.0",
  "bridgeVersion": "1.0.0"
}
```

**回應 data**　enabledAppIds (array)、allowedCapabilities (array)、boundDeviceIds (array)

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "enabledAppIds": [
      "knowledge"
    ],
    "allowedCapabilities": [
      "display"
    ],
    "boundDeviceIds": [
      "dev-01"
    ]
  }
}
```

**業務錯誤範例**　11001 配置暫不可用

### 05　版本檢查 · POST `/api/version/v1/check`

登入後、從 MDM 更新後。低於最低版本時 forceUpdate 為 true，停止啟動 Plugin 並引導至 MDM。

**請求**　appVersion (string)

```json
{
  "appVersion": "1.0.0"
}
```

**回應 data**　minAppVersion (string)、latestAppVersion (string)、forceUpdate (boolean)

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "minAppVersion": "1.0.0",
    "latestAppVersion": "1.1.0",
    "forceUpdate": false
  }
}
```

**業務錯誤範例**　11002 版本格式無效

### 06　綁定眼鏡 · POST `/api/device/v1/bind`

藍牙配對後使用者確認。以廠商與序號識別。同一人重綁返回原 ID，其他人已綁定時禁止覆蓋。

**請求**　vendor (string)、model (string)、serialNumber (string)、firmwareVersion? (string)、capabilities? (array)

```json
{
  "vendor": "EVEN",
  "model": "G2",
  "serialNumber": "TEST-01",
  "firmwareVersion": "1.0.0",
  "capabilities": [
    "display",
    "microphone"
  ]
}
```

**回應 data**　deviceId (string)、bindStatus (string)、bindTime (string)

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "deviceId": "dev-01",
    "bindStatus": "BOUND",
    "bindTime": "2026-12-24T08:00:00Z"
  }
}
```

**業務錯誤範例**　20001 已由他人綁定

### 07　解除綁定 · POST `/api/device/v1/unbind`

使用者確認解除。先關閉進行中的任務。藍牙斷線不解綁，同一人重複解除回成功。

**請求**　deviceId (string)

```json
{
  "deviceId": "dev-01"
}
```

**回應 data**　deviceId (string)、bindStatus (string)

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "deviceId": "dev-01",
    "bindStatus": "UNBOUND"
  }
}
```

**業務錯誤範例**　20005 任務尚未結束

### 08　狀態上報 · POST `/api/device/v1/report`

連線或斷線時。電量為 0–100 的整數。缺值省略，舊時間的回報不覆寫新狀態。

**請求**　deviceId (string)、connection (string)、batteryPct? (integer)、observedAt (string)、firmwareVersion? (string)

```json
{
  "deviceId": "dev-01",
  "connection": "CONNECTED",
  "batteryPct": 85,
  "observedAt": "2026-12-24T08:00:00Z",
  "firmwareVersion": "1.0.0"
}
```

**回應 data**　accepted (boolean)

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "accepted": true
  }
}
```

**業務錯誤範例**　20006 設備未綁定

### 09　應用中心 · POST `/api/app/v1/catalog`

進入應用中心或下拉刷新。只返回有權查看的項目。Native 依 Bridge 版本及可用硬體能力判斷能否開啟。

**請求**　appVersion (string)、bridgeVersion (string)

```json
{
  "appVersion": "1.0.0",
  "bridgeVersion": "1.0.0"
}
```

**回應 data**　apps (array)

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "apps": [
      {
        "appId": "knowledge",
        "appName": "企業知識庫",
        "iconUrl": "https://apps.example.com/kb.png",
        "minBridgeVersion": "1.0.0",
        "requiredCapabilities": [
          "display"
        ]
      }
    ]
  }
}
```

**業務錯誤範例**　30001 應用目錄暫不可用

### 10　我的應用 · POST `/api/app/v1/mine`

開啟首頁或變更後。回傳已加入且仍有權限的項目，按陣列順序顯示。

**請求**　{}

```json
{}
```

**回應 data**　apps (array)

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "apps": [
      {
        "appId": "knowledge",
        "appName": "企業知識庫",
        "iconUrl": "https://apps.example.com/kb.png",
        "minBridgeVersion": "1.0.0",
        "requiredCapabilities": [
          "display"
        ]
      }
    ]
  }
}
```

**業務錯誤範例**　30002 清單暫不可用

### 11　加入或移除 · POST `/api/app/v1/update`

點選加入或移除。ADD 加入，REMOVE 移除。重複操作結果不變，成功後重新呼叫 mine。

**請求**　appId (string)、action (string)

```json
{
  "appId": "knowledge",
  "action": "ADD"
}
```

**回應 data**　appId (string)、added (boolean)

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "appId": "knowledge",
    "added": true
  }
}
```

**業務錯誤範例**　30003 應用已下架

### 12　啟動應用 · POST `/api/app/v1/launch`

每次點開 Plugin。再次驗權。Native 限定核准來源並檢查實際能力。一次性票據限該應用，禁止放入 URL。

**請求**　appId (string)、appVersion (string)、bridgeVersion (string)、deviceId? (string)

```json
{
  "appId": "knowledge",
  "appVersion": "1.0.0",
  "bridgeVersion": "1.0.0",
  "deviceId": "dev-01"
}
```

**回應 data**　entryUrl (string)、grantedCapabilities (array)、launchTicket (string)、expiresIn (integer)

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "entryUrl": "https://apps.example.com/knowledge",
    "grantedCapabilities": [
      "display"
    ],
    "launchTicket": "demo-ticket",
    "expiresIn": 60
  }
}
```

**業務錯誤範例**　30004 版本或能力不符

### 13　建立翻譯任務 · POST `/api/session/v1/create`

開始翻譯前。一台手機同時一個前景任務。回傳確認的音訊格式，未取得 ready 不送音訊。

**請求**　appId (string)、deviceId (string)、sourceLanguage (string)、targetLanguage (string)、audio (object)

```json
{
  "appId": "translation",
  "deviceId": "dev-01",
  "sourceLanguage": "ja",
  "targetLanguage": "zh-Hant",
  "audio": {
    "encoding": "PCM_S16LE",
    "sampleRateHz": 16000,
    "channels": 1,
    "frameMs": 40
  }
}
```

**回應 data**　sessionId (string)、streamPath (string)、audio (object)

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "sessionId": "session-01",
    "streamPath": "/api/realtime/v1/stream",
    "audio": {
      "encoding": "PCM_S16LE",
      "sampleRateHz": 16000,
      "channels": 1,
      "frameMs": 40
    }
  }
}
```

**業務錯誤範例**　40001 音訊格式不支援

### 14　翻譯串流 · WSS `/api/realtime/v1/stream`

取得 sessionId 後。一條連線對應一個任務。下方另列二進位音訊與字幕事件。

連線後 Native 先送 start，Platform 驗證任務歸屬後回 ready。
```json
{
  "type": "start",
  "sessionId": "session-01"
}
```

```json
{
  "type": "ready",
  "sessionId": "session-01"
}
```

### 15　結束任務 · POST `/api/session/v1/close`

停止、切換或異常中斷。先停收音，關閉連線後釋放任務。重複關閉回成功，斷線未關閉時服務端 60 秒後回收。

**請求**　sessionId (string)、reason (string)

```json
{
  "sessionId": "session-01",
  "reason": "USER_STOP"
}
```

**回應 data**　sessionId (string)、status (string)

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "sessionId": "session-01",
    "status": "CLOSED"
  }
}
```

**業務錯誤範例**　40003 任務不存在

### 16　回報異常 · POST `/api/log/v1/report`

發生可診斷異常時。按 eventId 去重。不上傳原始音訊、問答文字或憑證。失敗不阻塞使用者。

**請求**　eventId (string)、occurredAt (string)、appVersion (string)、errorCode (string)、deviceId? (string)

```json
{
  "eventId": "evt-01",
  "occurredAt": "2026-12-24T08:00:00Z",
  "appVersion": "1.0.0",
  "errorCode": "BLE_LOST",
  "deviceId": "dev-01"
}
```

**回應 data**　accepted (boolean)

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "accepted": true
  }
}
```

**業務錯誤範例**　50001 事件格式無效

### 17　韌體策略 · POST `/api/firmware/v1/check`

已連線且可取得韌體版本時。只查詢升級建議。無更新時省略 targetVersion，實際升級另由廠商能力決定。

**請求**　deviceId (string)、firmwareVersion (string)

```json
{
  "deviceId": "dev-01",
  "firmwareVersion": "1.0.0"
}
```

**回應 data**　updateAvailable (boolean)、targetVersion? (string)

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "updateAvailable": true,
    "targetVersion": "1.1.0"
  }
}
```

**業務錯誤範例**　60001 此機型尚無策略

## 14 補充｜WSS 訊息

Native 收到 ready 後，每 40 ms 傳一個 1,280 bytes 的二進位音訊訊框。平台回傳 JSON。相同 segmentId 覆寫同一句，sequence 在任務內遞增，捨棄重複與較舊的訊息。final 後鎖定該句。收到 error 或斷線即停收音並執行 15，使用者重啟時建立新任務。

```json
{
  "type": "translation.partial",
  "sessionId": "session-01",
  "segmentId": "seg-1",
  "sequence": 1,
  "translatedText": "早"
}
```

```json
{
  "type": "translation.final",
  "sessionId": "session-01",
  "segmentId": "seg-1",
  "sequence": 2,
  "translatedText": "早安"
}
```

```json
{
  "type": "error",
  "sessionId": "session-01",
  "code": 40002,
  "message": "任務已失效"
}
```
