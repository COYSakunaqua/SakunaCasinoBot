# CasinOYS V6.5 待辦事項與執行藍圖 (TODO & Roadmap)

> **當前專案階段**：**Step 6 已完成（Production 正式上線）→ 進入 P3 開服後優化**
> 根目錄 `C:\Users\okop6\SakunaBot` 已完成 V6.5 前後端核心實裝、離線創世金鑰遷移（Step 5）與免費雲端上線驗收（Step 6）。以下為開服後優化清單。

---

## 🔴 P0：Step 4.5 全系統 QA、安全加固與小瑕疵清理（開服前必做）

* **[x] 確認涓滴效應 (Trickle-down) 階梯金額方向**
  * 定案：維持現行 `backend/routers/economy.py` 設計 `tiers = [(1, 10000), (2, 20000), (3, 30000)]`（VIP 1 拿 $\$10,000$、VIP 2 拿 $\$20,000$、VIP 3 拿 $\$30,000$）。
* **[x] Production 安全後門環境變數鎖死**
  * 說明：已確保 [dependencies.py](file:///c:/Users/okop6/SakunaBot/backend/utils/dependencies.py) 的 `DEV_UAT_TOKEN` 字串後門受 `ENV != "production"` 鎖死（Production 回傳 401）；`Mastermind` Admin 面板（[internal.py](file:///c:/Users/okop6/SakunaBot/backend/routers/internal.py)）受 `UAT_MASTER_PIN` 與管理員 JWT 驗證保護，並已依測試需求於 Production 環境全面解鎖所有 Admin 管理與沙盒測試指令。
* **[x] 清理 `backend/main.py` 標題版本號**
  * 說明：已將 `FastAPI(title="CasinOYS V5 Backend")` 更新為 `FastAPI(title="CasinOYS V6.5 Backend")`。
* **[x] 全系統邊界測試 (QA & Boundary Tests)**
  * 驗收條件（已完成全系統 6 大模組邏輯校對、邊界測試、高併發 CAS 壓測與 30/90 天總經模擬）：
    * 已驗證 403 雙邊防套利、開賽鎖盤、禁止加注盲盒、VIP 盲盒限購、天賦 5% 物理底線與血月期間禁用 P08（回傳 403）。
    * 已驗證 5 格戰術腰帶佔用計算（含 P01/P04/P05/P09/P10）、原子 CAS 結算與倒帶冪等、Mastermind 隱形隔離與滿格週冠獎勵強制轉 PP 機制。
    * 前端執行 `npx tsc --noEmit` 通過，確保 Zero Errors。

---

## 🟠 P1：Step 5 離線創世金鑰遷移 (Offline Migration)

> 詳細執行步驟與部署檢查清單請參閱 `@docs/Migration & Deployment.md`。

* **[x] 清除 Supabase UAT 測試帳號**
  * 說明：已完成全庫快照備份（`backups/pre_step5_snapshot_*.json`），保留 8 位舊 Discord 玩家的 `glory_points` 歷史資料與系統實體（`TREASURY`、`Mastermind`），清除 QA 階段產生的 6 筆測試帳號與 4 筆測試帳本紀錄，並重置 Rank 1 測試殘留的 `app_uuid`。
* **[x] 批次生成離線 4 位數創世金鑰**
  * 說明：已新增 [genesis_migration.py](file:///c:/Users/okop6/SakunaBot/scripts/genesis_migration.py) 並批次寫入 8 組 30 天效期之 Burn-on-Use 驗證碼至 `AppVerification`（匯出至 `backups/genesis_keys_*.csv`）；已調整 [auth.py](file:///c:/Users/okop6/SakunaBot/backend/routers/auth.py) 使 `glory_points <= 0` 舊玩家統一獲得 `VIP 2 + $5,000 + 1 TP/PP`，並完成端到端驗證（含 `'0000'` 新手入口與 Burn-on-Use 銷毀）。

---

## 🟡 P2：Step 6 Production 雲端部署 (Deployment)

> 詳細部署檢查清單請參閱 `@docs/Migration & Deployment.md`。

* **[x] 後端部署至常駐容器 (Render Free Tier - Singapore)**
  * 說明：已透過 [Dockerfile](file:///c:/Users/okop6/SakunaBot/Dockerfile) 與 [render.yaml](file:///c:/Users/okop6/SakunaBot/render.yaml) 部署至 `https://casinoys-v65-backend.onrender.com`，設定 `ENV=production`、非預設值 `UAT_MASTER_PIN` / `CRON_SECRET`、`CORS_ORIGINS=https://casinoys.vercel.app` 與 Supabase / 預言機金鑰；實測 `/api/health` 回傳 `200`（`ACAO=https://casinoys.vercel.app`）、`DEV_UAT_TOKEN` 回傳 `401`、錯誤 `x-cron-secret` 回傳 `401`。
* **[x] 前端部署至 Vercel (Hobby)**
  * 說明：已部署 Next.js 14.2.15 至 `https://casinoys.vercel.app`，設定環境變數 `BACKEND_URL` 指向 Render 後端網址；實測首頁 `200`、`/api/health` Rewrite 代理 `200`、`/api/betting/matches` 連通 Supabase 回傳 `200`。
* **[x] 設定 GitHub Actions Cron 定時排程**
  * 說明：已建立 [daily-settlement.yml](file:///c:/Users/okop6/SakunaBot/.github/workflows/daily-settlement.yml) 於 `main` 分支（每日 **07:00 HKT** / UTC `23:00`），內建 `/api/health` 喚醒重試後發送 `POST /api/internal/daily_settlement`（帶 `x-cron-secret` Header）。

---

## 🔵 P2.5：Beta 上線前深度測試與穩定性驗證 (Pre-Beta QA & Observability)

* **[ ] A. Production 環境變數與外部依賴啟動健檢（Live Config & Oracle Health Check）**
  * 說明：檢查 Render 環境變數格式（防止貼上時產生頭尾空白或開頭誤植 `=`）；提供受 `CRON_SECRET` 保護的線上診斷端點／Smoke Test 腳本，實測 Production 環境下 Supabase 讀寫、API-Football 與 The Odds API 金鑰有效性及剩餘配額。
* **[ ] B. 真實線上端到端結算閉環演練（Production E2E Settlement Drill）**
  * 說明：於正式環境實際跑過完整閉環：`FETCH_LIVE_MATCHES` → 測試標準下注、盲盒、`P08` 強化、`P01` 吸血與血月狀態 → 手動觸發 GitHub Actions `workflow_dispatch` → 核對回傳 `summary` JSON、`Bets` 狀態與 `Transactions` 帳本。
* **[ ] C. 外部依賴故障與降級測試（Chaos & Fallback Testing）**
  * 說明：驗證當 API-Football 金鑰無效、逾時或超過免費方案日期限制時，`auto_settle_pending_events()` 是否確實輸出明確警告並無縫切換 The Odds API `/scores` 補結算；測試 Render Free Tier 冷啟動喚醒時前端首屏與排程逾時表現。
* **[ ] D. 排程冪等性與時間邊界測試（Cron Idempotency & Edge Timing）**
  * 說明：驗證同日重複觸發 `POST /api/internal/daily_settlement` 不會重複派彩（CAS 驗證）、不重複發放週冠獎勵、亦不會重複扣國庫觸發血月；實測賽前 75 分鐘降賠與開賽鎖盤在 UTC/HKT 邊界下的精準切換。
* **[ ] E. 真實裝置與 PWA 跨平台人工走查（Real-Device Walkthrough）**
  * 說明：於 iOS Safari、Android Chrome 與桌面瀏覽器走查完整玩家旅程（創世金鑰登入、新手 `'0000'` 入口、每日簽到、下注、盲盒、戰術腰帶道具、PWA 安裝與 [sw.js](file:///c:/Users/okop6/SakunaBot/public/sw.js) 更新後不快取舊版 `/api/*` 回應）。
* **[ ] F. 自動化失敗告警機制（Observability & Alerting）**
  * 說明：當 `daily_settlement` 回傳 `error != null`、出現未解析賽事 `unresolved_event_ids` 或 GitHub Actions workflow 失敗時，自動推播告警通知（例如 Discord Webhook），確保異常能即時發現。

---

## 🟢 P3：開服後優化項目 (Post-Launch)

* **[ ] 實作 Supabase Realtime 即時全域跑馬燈**
  * 說明：串接 Supabase Realtime，於前端即時推播血月觸發、週冠誕生與大獎通知。
* **[ ] 新功能解鎖時向玩家介紹引導 (Feature Unlock Onboarding)**
  * 說明：當玩家達成條件解鎖新功能時（例如升至 VIP 5 解鎖核動力盲盒 `mystery_box`），主動向玩家展示新功能介紹與操作說明。
* **[ ] 新增最愛球隊功能 (Favourite Team)**
  * 說明：新增玩家設定與管理最愛球隊 (Favourite Team) 的相關功能。
* **[x] 賽前 1.25 小時（首發名單公布後）動態下調賠率**
  * 說明：已於 [betting.py](file:///c:/Users/okop6/SakunaBot/backend/routers/betting.py) 實作開賽前 75 分鐘（`4500` 秒）單段式降賠（淨利潤 $\times 0.80$ 並搭配冷門抑制係數，下限鎖定 `1.01x`；核動力盲盒豁免），並於 [ArenaView.tsx](file:///c:/Users/okop6/SakunaBot/src/components/views/ArenaView.tsx) 顯示「首發名單階段・賠率已下調」警示條與原價劃線對照。
* **[x] 瀏覽器直接安裝 App（PWA 化）**
  * 說明：已完成 [manifest.json](file:///c:/Users/okop6/SakunaBot/public/manifest.json)、[sw.js](file:///c:/Users/okop6/SakunaBot/public/sw.js)（`/api/*` 嚴格直連不快取）、`public/icons/` PNG 圖示、[layout.tsx](file:///c:/Users/okop6/SakunaBot/src/app/layout.tsx) PWA Metadata 設定與 [PwaInstallPrompt.tsx](file:///c:/Users/okop6/SakunaBot/src/components/PwaInstallPrompt.tsx)（支援 Android/桌面一鍵安裝與 iOS Safari 加入主畫面指引）。
* **[x] 下注選項與歷史紀錄改為顯示球隊名稱（取代 A/B/C）**
  * 說明：已新增 [matchLabels.ts](file:///c:/Users/okop6/SakunaBot/src/utils/matchLabels.ts) 解析賽事主客隊名，並同步更新 [ArenaView.tsx](file:///c:/Users/okop6/SakunaBot/src/components/views/ArenaView.tsx)（賠率按鈕、鎖定標籤、下注抽屜、歷史紀錄）與 [useStore.ts](file:///c:/Users/okop6/SakunaBot/src/store/useStore.ts)（盲盒開獎通知）；和局暫維持 `DRAW`。
* **[x] 移除預設下注金額 `10000` 並新增比例快捷鍵**
  * 說明：已於 [ArenaView.tsx](file:///c:/Users/okop6/SakunaBot/src/components/views/ArenaView.tsx) 移除點選選項時自動預填 `10000` 的邏輯，並新增 `25%`、`50%`、`75%` 搭配 `ALL-IN` 快捷按鈕列。
* **[x] 將 `LAST_10_BETS` 移出聯賽清單並固定於右側**
  * 說明：已將 [ArenaView.tsx](file:///c:/Users/okop6/SakunaBot/src/components/views/ArenaView.tsx) 頂部篩選列拆分為左側可橫向捲動的聯賽清單與右側常駐固定的 `LAST_10_BETS` 按鈕。
* **[ ] 全站 UI 文案校對與修正（取代 AI 生硬用詞）**
  * 說明：逐頁修正主畫面文案（取代隨機生成的 AI 術語，改為符合玩家語感的指定用詞）。
    * [x] 登入／註冊頁（`AuthBridge.tsx`）
    * [ ] 全域框架（Header / Bottom Nav / PWA 提示）
    * [ ] `RANK` 頁（`RankView.tsx`）
    * [ ] `BANK` 頁（`BankView.tsx`）
    * [ ] `ARENA` 頁（`ArenaView.tsx`）
    * [ ] `TREES` 頁（`TreesView.tsx`）
* **[ ] 延伸文案校對與修正（後續處理）**
  * 說明：待主畫面 UI 文案完成後再處理以下區塊：
    * 道具名稱與效果說明（`backend/routers/props.py`、`TacticalManualModal.tsx`）
    * `[?]` 說明書內文（`TacticalManualModal.tsx`）
    * Toast 與後端錯誤／成功提示訊息（`useStore.ts`、`backend/routers/*.py`）
    * Admin 面板（`src/app/page.tsx`）