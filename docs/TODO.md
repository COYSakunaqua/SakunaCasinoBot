# CasinOYS V6.5 待辦事項與執行藍圖 (TODO & Roadmap)

> **當前專案階段**：**Step 4.5（全系統 QA 與邊界測試）**
> 根目錄 `C:\Users\okop6\SakunaBot` 已完成 V6.5 前後端核心實裝（含 4 大核心視圖、Props 道具系統、雙樹配點、Formula A2 與 Mastermind 後台）。以下為開服前剩餘之收尾、安全加固與部署清單。

---

## 🔴 P0：Step 4.5 全系統 QA、安全加固與小瑕疵清理（開服前必做）

* **[x] 確認涓滴效應 (Trickle-down) 階梯金額方向**
  * 定案：維持現行 `backend/routers/economy.py` 設計 `tiers = [(1, 10000), (2, 20000), (3, 30000)]`（VIP 1 拿 $\$10,000$、VIP 2 拿 $\$20,000$、VIP 3 拿 $\$30,000$）。
* **[ ] Production 安全後門環境變數鎖死**
  * 說明：確保 `dependencies.py` 的 `DEV_UAT_TOKEN` 字串後門受 `ENV != "production"` 鎖死；確保 `POST /internal/admin_action` 內的測試作弊指令（`TWEAK_SELF`、`GRANT_PROP`、`SEED_MOCK_MATCHES`、`CLEAR_BELT_AND_COOLDOWNS`）在 Production 環境下完全禁用，僅保留合法維運指令（`REVERT_EVENT`、`RESPEC_ALL`、`FETCH_LIVE_MATCHES`、`TOGGLE_BLOOD_MOON`）。
* **[ ] 清理 `backend/main.py` 標題版本號**
  * 說明：將 `FastAPI(title="CasinOYS V5 Backend")` 更新為 `FastAPI(title="CasinOYS V6.5 Backend")`。
* **[ ] 全系統邊界測試 (QA & Boundary Tests)**
  * 驗收條件：
    * 驗證 403 雙邊防套利、VIP 盲盒限購、天賦 5% 物理底線與血月期間禁用 P08（回傳 403）。
    * 驗證 5 格戰術腰帶佔用計算（含 P01/P04/P05/P09/P10）與滿格週冠獎勵強制轉 PP 機制。
    * 前端執行 `tsc --noEmit` 確保 Zero Errors。

---

## 🟠 P1：Step 5 離線創世金鑰遷移 (Offline Migration)

> 詳細執行步驟請參閱 `@docs/MIGRATION_RUNBOOK.md`。

* **[ ] 清除 Supabase UAT 測試帳號**
  * 說明：保留現有 Supabase 專案與舊 Discord 玩家的 `glory_points` 歷史資料，清除 QA 階段產生的測試帳號與假注單。
* **[ ] 批次生成離線 4 位數創世金鑰**
  * 說明：從舊 Discord 名單提取 `glory_points` 排名，批次寫入 `AppVerification` 表生成專屬 4 位數 Burn-on-Use 驗證碼；確認新玩家通用碼 `'0000'` 運作正常。

---

## 🟡 P2：Step 6 Production 雲端部署 (Deployment)

> 詳細部署檢查清單請參閱 `@docs/MIGRATION_RUNBOOK.md`。

* **[ ] 後端部署至常駐容器 (Render / Railway / Fly.io)**
  * 說明：部署 FastAPI，設定 `ENV=production`、非預設值 `UAT_MASTER_PIN`、`x-cron-secret` 與 Supabase / 預言機金鑰，確保 `BackgroundTasks` 穩定執行。
* **[ ] 前端部署至 Vercel**
  * 說明：部署 Next.js 14.2.15，設定環境變數 `BACKEND_URL` 指向後端常駐網址，驗證 `/api/:path*` Rewrite 代理正常。
* **[ ] 設定 GitHub Actions Cron 定時排程**
  * 說明：設定每日 **07:00 HKT** 準時發送 `POST /api/internal/daily_settlement`（帶 `x-cron-secret` Header）。

---

## 🟢 P3：開服後優化項目 (Post-Launch)

* **[ ] 實作 Supabase Realtime 即時全域跑馬燈**
  * 說明：串接 Supabase Realtime，於前端即時推播血月觸發、週冠誕生與大獎通知。