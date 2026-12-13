# CasinOYS V6.5 待辦事項與執行藍圖 (TODO & Roadmap)

> **當前專案階段**：**Step 6（Production 雲端部署）**
> 根目錄 `C:\Users\okop6\SakunaBot` 已完成 V6.5 前後端核心實裝與離線創世金鑰遷移（Step 5）。以下為正式部署與開服後優化清單。

---

## 🔴 P0：Step 4.5 全系統 QA、安全加固與小瑕疵清理（開服前必做）

* **[x] 確認涓滴效應 (Trickle-down) 階梯金額方向**
  * 定案：維持現行 `backend/routers/economy.py` 設計 `tiers = [(1, 10000), (2, 20000), (3, 30000)]`（VIP 1 拿 $\$10,000$、VIP 2 拿 $\$20,000$、VIP 3 拿 $\$30,000$）。
* **[x] Production 安全後門環境變數鎖死**
  * 說明：已確保 [dependencies.py](file:///c:/Users/okop6/SakunaBot/backend/utils/dependencies.py) 的 `DEV_UAT_TOKEN` 字串後門受 `ENV != "production"` 鎖死（Production 回傳 401）；已於 [internal.py](file:///c:/Users/okop6/SakunaBot/backend/routers/internal.py) 建立 `PRODUCTION_ALLOWED_ADMIN_ACTIONS` 白名單，在 Production 環境下全面禁用測試作弊指令（`TWEAK_SELF`、`GRANT_PROP`、`SEED_MOCK_MATCHES`、`CLEAR_BELT_AND_COOLDOWNS`、`FUND_TREASURY`、`TEST_WEEKLY_PODIUM` 均回傳 403），僅保留合法維運指令（`REVERT_EVENT`、`RESPEC_ALL`、`FETCH_LIVE_MATCHES`、`TOGGLE_BLOOD_MOON`、`FORCE_SETTLE_EVENT`）。
* **[x] 清理 `backend/main.py` 標題版本號**
  * 說明：已將 `FastAPI(title="CasinOYS V5 Backend")` 更新為 `FastAPI(title="CasinOYS V6.5 Backend")`。
* **[x] 全系統邊界測試 (QA & Boundary Tests)**
  * 驗收條件（已完成全系統 6 大模組邏輯校對、邊界測試、高併發 CAS 壓測與 30/90 天總經模擬）：
    * 已驗證 403 雙邊防套利、開賽鎖盤、禁止加注盲盒、VIP 盲盒限購、天賦 5% 物理底線與血月期間禁用 P08（回傳 403）。
    * 已驗證 5 格戰術腰帶佔用計算（含 P01/P04/P05/P09/P10）、原子 CAS 結算與倒帶冪等、Mastermind 隱形隔離與滿格週冠獎勵強制轉 PP 機制。
    * 前端執行 `npx tsc --noEmit` 通過，確保 Zero Errors。

---

## 🟠 P1：Step 5 離線創世金鑰遷移 (Offline Migration)

> 詳細執行步驟請參閱 `@docs/MIGRATION_RUNBOOK.md`。

* **[x] 清除 Supabase UAT 測試帳號**
  * 說明：已完成全庫快照備份（`backups/pre_step5_snapshot_*.json`），保留 8 位舊 Discord 玩家的 `glory_points` 歷史資料與系統實體（`TREASURY`、`Mastermind`），清除 QA 階段產生的 6 筆測試帳號與 4 筆測試帳本紀錄，並重置 Rank 1 測試殘留的 `app_uuid`。
* **[x] 批次生成離線 4 位數創世金鑰**
  * 說明：已新增 [genesis_migration.py](file:///c:/Users/okop6/SakunaBot/scripts/genesis_migration.py) 並批次寫入 8 組 30 天效期之 Burn-on-Use 驗證碼至 `AppVerification`（匯出至 `backups/genesis_keys_*.csv`）；已調整 [auth.py](file:///c:/Users/okop6/SakunaBot/backend/routers/auth.py) 使 `glory_points <= 0` 舊玩家統一獲得 `VIP 2 + $5,000 + 1 TP/PP`，並完成端到端驗證（含 `'0000'` 新手入口與 Burn-on-Use 銷毀）。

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
* **[ ] 新功能解鎖時向玩家介紹引導 (Feature Unlock Onboarding)**
  * 說明：當玩家達成條件解鎖新功能時（例如升至 VIP 5 解鎖核動力盲盒 `mystery_box`），主動向玩家展示新功能介紹與操作說明。
* **[ ] 新增最愛球隊功能 (Favourite Team)**
  * 說明：新增玩家設定與管理最愛球隊 (Favourite Team) 的相關功能。
* **[ ] when the squad is announced (1.25 hours befor ekick off), lower the odds