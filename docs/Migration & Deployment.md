# CasinOYS V6.5 離線遷移與雲端部署手冊 (Migration & Deployment Runbook)

> **當前狀態**：**Step 5（離線創世金鑰遷移）與 Step 6（Production 免費雲端部署）均已全數完成並上線。**
> * **Frontend (Vercel Hobby)**：`https://casinoys.vercel.app`
> * **Backend (Render Free Tier - Singapore)**：`https://casinoys-v65-backend.onrender.com`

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

## 2. Step 6：Production 雲端部署架構（100% 免費且免綁信用卡方案）

### 2.1 Backend（FastAPI）— Render Free Tier（`singapore` 節點，已上線）
> **警告**：嚴禁將 FastAPI 部署於 Vercel Serverless，否則 `economy.py` 涓滴效應與 `internal.py` 每日結算的 `BackgroundTasks` 將在 HTTP 回應結束後遭強制中斷。本專案已移除舊版 `vercel.json` 與 `api/`，並提供 [Dockerfile](file:///c:/Users/okop6/SakunaBot/Dockerfile) 與 [render.yaml](file:///c:/Users/okop6/SakunaBot/render.yaml)（Render Blueprint，追蹤 `main` 分支、免費方案每月 750 小時）。
>
> **免費方案特性**：Render Free Tier 閒置 15 分鐘會休眠（喚醒約 50 秒），前端 Axios timeout 已放寬至 `65000ms`，GitHub Actions 亦已內建 `/api/health` 喚醒重試。

* **必要環境變數檢查清單**：
  * `ENV=production`（強制鎖死 `DEV_UAT_TOKEN` 與測試作弊指令 `TWEAK_SELF`, `GRANT_PROP`, `SEED_MOCK_MATCHES`, `CLEAR_BELT_AND_COOLDOWNS`, `FUND_TREASURY`, `TEST_WEEKLY_PODIUM`）
  * `UAT_MASTER_PIN=<非預設值機密 4 位數 PIN>`（`ENV=production` 時若仍為預設 `9999` 將 Fail-Fast 拒絕啟動）
  * `CRON_SECRET=<供 GitHub Actions 驗證的 x-cron-secret>`（`ENV=production` 時若仍為預設字串將 Fail-Fast 拒絕啟動）
  * `SUPABASE_URL` / `SUPABASE_KEY`（後端亦相容 `SUPABASE_SERVICE_ROLE_KEY`）
  * `ODDS_API_KEY`（The Odds API）
  * `API_FOOTBALL_KEY`（API-Football）
  * `CORS_ORIGINS`（逗號分隔之允許來源，已設定正式網域 `https://casinoys.vercel.app`）

### 2.2 Frontend（Next.js 14.2.15）— Vercel Hobby（免費方案，已上線）
* 已連結 GitHub Repository（`main` 分支）部署至 `https://casinoys.vercel.app`。
* 已設定環境變數 `BACKEND_URL` 指向 `https://casinoys-v65-backend.onrender.com`。
* 已實測 `/api/health` 與 `/api/betting/matches` 透過 `next.config.mjs` 的 `/api/:path*` Rewrite 代理正常轉發請求且無 CORS 問題（已自動清除尾端斜線）。

### 2.3 定時排程（GitHub Actions Cron）
* 工作流程檔：[daily-settlement.yml](file:///c:/Users/okop6/SakunaBot/.github/workflows/daily-settlement.yml)（必須存在於預設分支 `main` 才會依排程自動執行）。
* 設定 Cron 排程為每日 **07:00 HKT**（UTC `23:00`），並支援手動 `workflow_dispatch`。
* 需於 GitHub Repo Settings → Secrets and variables → Actions 設定 `BACKEND_URL` 與 `CRON_SECRET`。
* 執行步驟：先呼叫 `GET ${BACKEND_URL}/api/health` 喚醒容器並重試，再發送 `POST ${BACKEND_URL}/api/internal/daily_settlement`（帶 `x-cron-secret` Header），觸發雙預言機結算、每週一週冠派獎與血月引擎判定。