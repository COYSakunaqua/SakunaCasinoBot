# CasinOYS V6.5 離線遷移與雲端部署手冊 (Migration & Deployment Runbook)

本文件專責記錄 **Step 5（離線創世金鑰遷移）** 與 **Step 6（Production 雲端部署）** 之標準作業程序（SOP），與長期系統架構分離。

---

## 1. Step 5：Supabase 清理與離線金鑰遷移 (Offline Migration)

舊版 Discord Bot 已停運並封存至 `_old_archive/`，本專案全面採用**離線名單遷移**並沿用現有 Supabase 專案：

1. **備份與清理 UAT 資料**：
   * 保留現有 Supabase 專案內舊 Discord 玩家的 `glory_points` 與歷史紀錄。
   * 清除 Step 4.5 QA 測試期間建立的 UAT 測試帳號、測試注單（`Bets`）、測試賽事（`Events`）與測試帳本紀錄（`Transactions`）。
   * 確認 `System_State` (`id = 1`) 初始值與國庫帳號 `TREASURY` 餘額正確。
2. **離線生成 4 位數創世金鑰**：
   * 讀取舊 Discord 玩家名單與最終 `glory_points` 排名。
   * 批次生成專屬 4 位數驗證碼並寫入 `AppVerification` 表（`code`, `user_id`, `expires_at`），驗證成功後即刻物理刪除（Burn-on-Use）。
   * 驗證老玩家透過 `POST /auth/app-bind` 領取階梯空投（Rank 1 ~ Rank 6+），舊債務與連勝自動歸零。
3. **全新玩家入口驗證**：
   * 確認未曾參與 Discord 舊版的新玩家，於 `AuthBridge` 輸入通用碼 `'0000'` 後，正確建立帳號並以 **VIP 1 + $\$0$** 起步。

---

## 2. Step 6：Production 雲端部署架構

### 2.1 Backend（FastAPI）— Render / Railway / Fly.io
> **警告**：嚴禁將 FastAPI 部署於 Vercel Serverless，否則 `economy.py` 涓滴效應與 `internal.py` 每日結算的 `BackgroundTasks` 將在 HTTP 回應結束後遭強制中斷。

* **必要環境變數檢查清單**：
  * `ENV=production`（強制鎖死 `DEV_UAT_TOKEN` 與測試作弊指令 `TWEAK_SELF`, `GRANT_PROP`, `SEED_MOCK_MATCHES`, `CLEAR_BELT_AND_COOLDOWNS`）
  * `UAT_MASTER_PIN=<非預設值機密 4 位數 PIN>`
  * `CRON_SECRET=<供 GitHub Actions 驗證的 x-cron-secret>`
  * `SUPABASE_URL` / `SUPABASE_SERVICE_ROLE_KEY`
  * `ODDS_API_KEY`（The Odds API）
  * `API_FOOTBALL_KEY`（API-Football）

### 2.2 Frontend（Next.js 14.2.15）— Vercel
* 連結 GitHub Repository 並部署 `src/` 前端。
* 設定環境變數 `BACKEND_URL` 指向 Render / Railway / Fly.io 的正式後端網址。
* 驗證 `next.config.mjs` 的 `/api/:path*` Rewrite 代理可正常轉發請求且無 CORS 問題。

### 2.3 定時排程（GitHub Actions Cron）
* 建立 `.github/workflows/daily-settlement.yml`。
* 設定 Cron 排程為每日 **07:00 HKT**（UTC `23:00`）。
* 執行指令：發送 `POST ${BACKEND_URL}/api/internal/daily_settlement`，並於 Header 夾帶 `x-cron-secret: ${{ secrets.CRON_SECRET }}`，觸發雙預言機結算、每週一週冠派獎與血月引擎判定。