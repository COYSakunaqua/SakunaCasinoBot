# CasinOYS 版本演進紀錄 (CHANGELOG)

本文件統一記錄 CasinOYS 自 Discord Bot 時期至 V6.5 現行基準的架構演進脈絡。

---

## [V6.5] — 現行生產基準 (Production Live)
* **登入與體驗升級**：實裝零摩擦 4 位數 PIN 登入（老玩家專屬創世金鑰 / 新玩家通用碼 `'0000'`，含 `glory_points <= 0` 舊玩家保底規則）；移除前端公開 Dev Bypass 按鈕，改為後端驗證 `UAT_MASTER_PIN` 並整合 Mastermind 專屬管理測試後台。
* **每日經濟分拆**：將「每日資金簽到 (`/economy/daily`)」與「每日戰術補給 (`/economy/daily_supply`)」獨立分離。
* **道具系統 100% 實裝**：完成 P01~P10 道具、硬核 5 格戰術腰帶（含 P10 持續監控至隔日 07:00 HKT 並附帶賽事標題）、`Active_Effects` 資料表與雙樹全服洗點協議。
* **賽事、週冠與預言機升級**：引入 Formula A2 賠率模型、8 大聯賽/盃賽篩選，以及反壟斷週冠榜（Option B，每週一 07:00 HKT 派獎，採週期內已結算賽事 `status = 2` 損益歸屬計算）；升級雙預言機隊名去歐語重音、8 大聯賽別名對照防撞名與 3 日完賽查詢視窗。
* **血月公式與視覺修正**：血月 All-in 賠率更新為 $1.0 + (\text{base\_a2} - 1.0) \times 2.20$（淨利 $2.2$ 倍）、血月期間全面禁用 P08 道具，並於前端主容器實裝血月深紅發光警戒模式。
* **Production 安全加固與免費雲端上線**：完成 `ENV=production` Fail-Fast 啟動檢核、`DEV_UAT_TOKEN` 與測試作弊指令封鎖；完成 Step 5 離線創世金鑰遷移與 Step 6 免費雲端部署（Vercel Hobby `https://casinoys.vercel.app` + Render Free Singapore `https://casinoys-v65-backend.onrender.com` + GitHub Actions 每日 07:00 HKT 自動結算）。
* **前端架構定型**：Next.js 14.2.15 App Router + Zustand SPA 四大核心視圖（`RankView`、`BankView`、`ArenaView`、`TreesView`）與 `TacticalManualModal` 實裝完成，全面收斂由 Google Antigravity IDE 維護。

## [V6.3] — 道具與雙預言機雛形
* 引入 Props 道具系統、雙樹配點（RNG 天賦樹與 Props 機率樹）概念。
* 確立雙預言機分離架構（The Odds API 開盤 + API-Football `score.fulltime` 結算）與不可篡改帳本 (`Transactions`) 災難倒帶協議 (`/revert`)。

## [V5.0] — App Edition 架構轉型
* 徹底捨棄 Discord 框架，遷移至 FastAPI + Next.js Headless SPA 架構。
* 確立雙曲線經濟模型：Glory Points 創世重置、VIP 二次方緩燃燒升級、平滑凹函數富人稅、活期階梯息與涓滴效應。

## [V4.x] — Legacy Discord Bot 時期
* 初代 Discord 機器人版本，負責世界盃「The Last Dance」Glory Points 累積。
* 現已停運並完整封存於 `_old_archive/` 目錄。