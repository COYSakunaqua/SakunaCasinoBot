# CasinOYS V6.5 系統架構與技術白皮書 (Architecture & Tech Spec)

---

## 1. 專案目標與架構理念 (Headless & SPA)

CasinOYS V6.5 已徹底捨棄 Discord 機器人的框架束縛（舊版檔案封存於 `_old_archive/`），轉型為「無頭金融引擎 (Headless Financial Engine)」，邁向 **FastAPI + Next.js 14.2.15** 架構，實現業務邏輯與介面的徹底解耦：

* **後端驅動開發 (Backend-Driven)**：API 金庫負責絕對的安全性、防套利驗證、金融帳本寫入與所有數學模型計算。
* **單頁面應用程式 (SPA)**：前端採用 Next.js 14.2.15 (App Router) 搭配 Zustand，捨棄所有網頁跳轉機制，利用全域視圖狀態 (`currentView`) 搭配 Optimistic UI 與 2 秒防連點節流閥 (`DebouncedButton`)，提供暗黑極簡風格與 0 延遲體感。
* **部署與排程架構（Production 已正式上線 — 100% 免費方案）**：
  * **Frontend (Next.js 14.2.15)**：部署至 **Vercel Hobby**（`https://casinoys.vercel.app`），設定環境變數 `BACKEND_URL` 指向後端網址（由 `next.config.mjs` 的 `/api/:path*` Rewrite 代理轉發）。
  * **Backend (FastAPI)**：透過根目錄 [Dockerfile](file:///c:/Users/okop6/SakunaBot/Dockerfile) 與 [render.yaml](file:///c:/Users/okop6/SakunaBot/render.yaml) 部署至 **Render Free Tier (Singapore 節點)**（`https://casinoys-v65-backend.onrender.com`），設定 `ENV=production`、`CORS_ORIGINS=https://casinoys.vercel.app` 及機密金鑰（**嚴禁部署於 Vercel Serverless**，以確保 `economy.py` 涓滴效應與 `internal.py` 每日結算的 `BackgroundTasks` 不會因 HTTP 回應結束而被強制中斷；前端 Axios timeout 設為 `65000ms` 以相容免費容器冷啟動喚醒）。
  * **定時排程 (每日 07:00 HKT)**：使用 **GitHub Actions Cron**（[daily-settlement.yml](file:///c:/Users/okop6/SakunaBot/.github/workflows/daily-settlement.yml)）每日 UTC `23:00` 先喚醒 `/api/health` 並重試，再準時發送 `POST /api/internal/daily_settlement`（夾帶 `x-cron-secret` Header）觸發雙預言機結算、週一週冠派獎與血月引擎。
  * **Database**：沿用現有 **Supabase (PostgreSQL)** 專案（保留舊 Discord 玩家的 `glory_points` 與歷史資料；每日 07:00 排程存取亦確保免費資料庫維持活躍）。

---

## 2. Workspace 結構與核心模組

本地 Workspace 根目錄位於 `C:\Users\okop6\SakunaBot`：

### 2.1 後端核心 (`backend/`) — FastAPI RESTful
* `backend/main.py`：FastAPI 進入點（`title="CasinOYS V6.5 Backend"`），動態載入 `CORS_ORIGINS` 與根路徑 `/` 狀態檢查。
* `backend/utils/dependencies.py`：Token 驗證與管理員權限判斷（含 `DEV_UAT_TOKEN` 在 `ENV=production` 鎖死與 `UAT_MASTER_PIN` Fail-Fast 啟動檢核）。
* `backend/routers/auth.py`：零摩擦 4 位數 PIN 登入、Glory Points 階梯式轉移、Hard Reset 與 Burn-on-Use 驗證碼銷毀；新玩家通用碼 `'0000'`（VIP 1 + $\$0$ 起步）。
* `backend/routers/economy.py`：VIP 升級、每日簽到（RNG 老虎機、連勝判定、階梯息、涓滴效應）、每日戰術補給 (`/economy/daily_supply`)、總覽與即時週冠排行（採當週已結算賽事歸屬之純賭球淨利）。
* `backend/routers/props.py`：10 大道具執行（含 P10 窺探附帶賽事名稱）、5 格戰術腰帶管理、Props 機率樹微調與重置，以及週冠已結算賽事淨利共用計算函式 (`compute_cycle_settled_betting_net`)。
* `backend/routers/betting.py`：盤口下注防套利驗證（Formula A2 賠率、8 大聯賽/盃賽篩選）、盲盒物理限購與核動力倍率。
* `backend/routers/internal.py`：每日 07:00 HKT 排程雙預言機結算（含去歐語重音與 8 大聯賽球隊別名防撞名比對）、反壟斷週冠榜（Option B）每週一派獎、血月點火閾值判定、平滑富人稅收取、災難倒帶復原 (`/revert`) 與受 Production 白名單保護之 Mastermind 管理維運指令 (`/internal/admin_action`)。
* `backend/utils/ledger.py`：中央銀行與國稅局模組。統管所有 `Transactions` 不可篡改帳本的寫入與沖銷。

### 2.2 前端核心 (`src/`) — Next.js 14.2.15 + Zustand
* **全域大腦 (`useStore.ts`)**：掌管 `user`, `matches`, `system` 與 `currentView` 全域狀態，內建 `Axios` 攔截器（自動夾帶 `Bearer Token`）與 Optimistic UI 樂觀更新。
* **四大核心視圖 (Views)**：由 SPA 容器依 `currentView` 動態渲染，嚴禁原生 Router（血月期間主外框強制進入深紅發光警戒模式）：
  1. `RankView`：國庫儲備池與血月雷達警報、每週限 1 次公開代號修改、反壟斷週冠榜（Option B）與總資產雙模式排行榜。
  2. `BankView`：每日簽到領錢、每日戰術補給二選一、VIP 升級進度與折抵、每週收支帳本，以及 5 格戰術腰帶管理。
  3. `ArenaView`：地下賭場，呈現 8 大聯賽/盃賽未開打賽事、Formula A2 賠率卡片、防呆下注、近 10 筆戰績、核動力盲盒與懸浮 5 格戰術腰帶。
  4. `TreesView`：雙樹配點（RNG 天賦樹 / Props 機率樹）與懸浮 5 格戰術腰帶管理。
* **核心元件**：`AuthBridge`（4 位數 PIN 創世登入與空投面板）、`TacticalManualModal`（戰術手冊）、`DebouncedButton`（2 秒防連點節流閥）與 Mastermind 專屬管理測試後台。

### 2.3 封存目錄 (`_old_archive/`)
* 封存已停運的 Legacy Discord Bot (V4.x) 相關程式碼。

---

## 3. 資料庫綱要 (Supabase Schema — 現行 7 張資料表)

1. **`Users`**
   * `user_id`, `app_uuid` (PK，含系統實體 `'TREASURY'`), `username`, `glory_points`, `daily_lvl`, `bank`, `current_streak`, `last_claim`, `debt`, `daily_mystery_count`, `talent_points`, `prop_points`, `rng_talents` (JSONB), `prop_probabilities` (JSONB), `inventory` (JSONB), `active_buffs` (JSONB)
2. **`System_State`** (全域狀態機 - Singleton)
   * `id` (鎖死為 `1`), `fever_count`, `blood_moon_expires_at`, `force_blood_moon_next_day`, `updated_at`
3. **`Transactions`** (不可篡改帳本 / Event Sourcing)
   * `tx_id`, `app_uuid`, `target_uuid`, `event_id`, `tx_type`, `amount`, `balance_before`, `balance_after`, `created_at`
4. **`Events`** (賽事盤口)
   * `event_id`, `title`, `odds_a`, `odds_b`, `odds_c`, `status`, `winning_choice`, `creator_id`, `created_at`, `commence_time`
5. **`Bets`** (玩家注單)
   * `bet_id`, `app_uuid`, `event_id`, `choice`, `amount`, `locked_odds`, `status`, `is_mystery_box`
6. **`AppVerification`** (創世 4 位數綁定驗證碼)
   * `code`, `user_id`, `expires_at`
7. **`Active_Effects`** (持續型 / 延遲型道具狀態)
   * `effect_id`, `effect_type`, `owner_uuid`, `target_uuid`, `rate`, `status`, `expires_at`, `matures_at`

---

## 4. 核心商業邏輯與數學模型 (V6.5 現行基準)

### 4.1 雙曲線經濟模型 (The Dual-Curve Economy)
1. **創世重置 (Hard Reset)**：
   * 老玩家輸入離線配發之 4 位數金鑰，僅針對舊 Discord 帳號計算 `glory_points` 排名（排除 `TREASURY`、`Mastermind` / 管理員與 `ROOKIE_*` 新手帳號）發放階梯空投與初始雙樹點數（`VIP - 1` 點 TP 與 PP），領取後舊債務與連勝歸零，驗證碼物理刪除（Burn-on-Use + 原子防並發鎖）：
     * Rank 1：VIP 5 + $\$50,000$ + `4 TP / 4 PP`
     * Rank 2：VIP 4 + $\$30,000$ + `3 TP / 3 PP`
     * Rank 3：VIP 4 + `3 TP / 3 PP`
     * Rank 4：VIP 3 + $\$10,000$ + `2 TP / 2 PP`
     * Rank 5：VIP 3 + `2 TP / 2 PP`
     * Rank 6 以下（或舊帳號 `glory_points <= 0` 保底）：VIP 2 + $\$5,000$ + `1 TP / 1 PP`
   * 全新玩家輸入通用碼 `'0000'`：以 **VIP 1 + $\$0$ + `0 TP / 0 PP`** 起步。
   * 系統實體與隔離：`TREASURY` 國庫初始化餘額為 `$\$0$`；`Mastermind` 管理員帳號於排行榜、週冠榜、涓滴效應、P01/P10 目標清單中全系統徹底隱形隔離。
2. **回收端 (Sink — VIP 階級躍遷)**：
   * 二次方緩燃燒公式：
     $$\text{Cost} = 12,500 \times \text{VIP}^2$$
   * 扣款成功後發放 $1$ 點 `talent_points` 與 $1$ 點 `prop_points`（可疊加 P06 折價券，上限折抵至 $100\%$ 即 $\$0$）。
3. **稅收端 (Tax — 富人稅)**：
   * 平滑凹函數稅率：
     $$\text{Tax}(\%) = -2 + 3 \times \sqrt{\text{VIP} - 4}$$
   * **邊界條件**：VIP 1~4 絕對免稅 ($0\%$)，VIP 5 起徵，VIP 20 強制鎖死上限 $10\%$。稅金實體化直接流入國庫（`app_uuid = 'TREASURY'`）。
4. **涓滴效應 (Trickle-down)**：
   * VIP 5+ 玩家領取日薪時，觸發 `BackgroundTask` 由系統直接印鈔（寫入 `tx_type="trickle_down_subsidy"`，不扣除觸發者餘額）救濟 VIP 1~3 玩家。
   * **階梯救濟金額（定案）**：維持現行 `economy.py` 設計 `tiers = [(1, 10000), (2, 20000), (3, 30000)]`，即 VIP 1 拿 $\$10,000$、VIP 2 拿 $\$20,000$、VIP 3 拿 $\$30,000$。

### 4.2 每日簽到、RNG 老虎機與活期階梯息 (`economy.py`)
1. **方案 C：央行逆週期動態日薪 (`daily_base`)**：
   * **正常水位基準 ($B_{\text{norm}}$)**：
     $$B_{\text{norm}} = S \times \left(10,000 + 2,600 \times (\text{VIP} - 1)^{1.15}\right)$$
     （連勝 Day 1–6 時 $S = 1$、連勝滿 7 天起 $S = 2$；取百位數四捨五入。）
   * **逆週期調節係數 $K(R)$**：
     $$R = \frac{\text{bank} + \text{pending\_bets}}{12,500 \times \text{VIP}^2}, \qquad K(R) = 0.60 + \frac{0.80}{1 + e^{1.25 \times (R - 1.0)}}$$
     （計入未結算注單防堵押球偽裝破產；剛破產 $R=0 \to 1.22\times$、健康水位 $R=1 \to 1.00\times$、囤幣巨鯨 $R \ge 4 \to 0.62\times$ 趨近 $0.60\times$ 底線。）
   * 最終基礎日薪：`daily_base = round(B_norm * K(R) / 100) * 100`。
2. **RNG 老虎機預設機率與倍率 (`DEFAULT_TALENTS`)**：
   * `normal` ($50.0\%$)：$0.9\times \sim 1.1\times$
   * `lucky` ($25.0\%$)：$1.5\times \sim 2.0\times$
   * `unlucky` ($15.0\%$)：$0.4\times \sim 0.7\times$
   * `jackpot` ($1.0\%$)：固定 $20.0\times$
   * `redraw` ($9.0\%$)：重抽（最多連續重抽 3 次，第 4 次強制將 `redraw` 機率全數併入 `jackpot` 並將 `redraw` 歸零）
3. **單點天賦微調**：
   * 進攻 (Attack)：目標 $+1.5\%$，`redraw` $-1.5\%$；退守 (Defend)：目標 $-2.0\%$，`redraw` $+2.0\%$。
   * 除 `jackpot`（範圍 $1\% \sim 5\%$）外，其餘屬性（`normal`, `lucky`, `unlucky`, `redraw`）必須**嚴格大於 $5\%$**（$\le 5.0\%$ 攔截）；`redraw` 上限 $15\%$。
4. **活期階梯息（以 $B_{\text{norm}}$ 為錨點 + 反囤幣封頂）**：
   * **Tier A**（前 $3 \times B_{\text{norm}}$）：$5\%$
   * **Tier B**（接續 $5 \times B_{\text{norm}}$，累計至 $8\times$）：$3\%$
   * **Tier C**（接續 $12 \times B_{\text{norm}}$，累計至 $20\times$）：$1\%$
   * **囤幣封頂**：超過 $20 \times B_{\text{norm}}$ 的超額存款**不計息 ($0\%$)**。
   * **斷連勝懲罰**：一旦斷連勝，$B_{\text{norm}}$ 與三層高息/計息上限同步砍半。

### 4.3 盤口、盲盒與血月狂熱 (Betting & Blood Moon)
1. **盤口防套利與 Formula A2**：
   * 嚴格阻擋同一賽事雙邊下注（攔截回傳 403）；允許同方向手動加注，但禁止對核動力盲盒場次手動加注（回傳 403）。
   * 開賽時間一到即鎖盤（`commence_time <= now_ts` 不可下注與抽盲盒）；支援 8 大聯賽/盃賽篩選與 Formula A2 賠率計算。
   * **賽前 1.25 小時（75 分鐘）首發名單降賠**：當 `0 < commence_time - now <= 4500s`，基底賠率依 $\text{base\_late} = \max(1.01,\ 1.0 + \text{net} \times 0.80 / (1 + 0.04 \times \max(0, \text{net} - 1)))$ 單段式收斂（P08 $\times 1.5$ 與血月 All-in 皆以此有效基底疊加；核動力盲盒維持豁免採用原 `base_a2`）。
2. **盲盒核動力保底 (Mystery Box)**：
   * VIP 5 起開放（VIP 1–4 禁購）；每日物理限購 `min(5, VIP - 4)` 次（VIP 5 限 1 次、VIP 9+ 封頂 5 次），每日 **07:00 HKT** 自動重置。
   * 售價動態死鎖：未滿 7 天連勝 $\$5,000 \times \text{VIP}$；滿 7 天連勝 $\$10,000 \times \text{VIP}$。
   * 核動力倍率：平時 $1.5 + 3.5 \times (1 - \sqrt{r})$（$1.5\times \sim 5.0\times$）；血月 $3.0 + 4.0 \times (1 - \sqrt{r})$（$3.0\times \sim 7.0\times$），再乘上 Formula A2（非血月期間可疊加 P08 $\times 1.5$）。
3. **終局通縮戰役 —— 血月狂熱 (The Blood Moon Fever)**：
   * **自然點火條件**：國庫累積稅金達標 $\text{Threshold} = \min(500,000,\ 10,000 \times \text{FeverCount}^2)$ **且當日賽事 $\ge 5$ 場**。點火時物理燃燒門檻金額並將 `fever_count + 1`。
   * **道具點火 (P02)**：設定 `force_blood_moon_next_day = True`，於隔日 07:00 HKT 強制啟動 24h 血月，**不燃燒國庫且不增加 `fever_count`**。
   * **血月 24 小時異象**：
     * 贏家 $0\%$ 免稅。
     * **血月 All-in 賠率公式（V6.5 修正）**：
       $$\text{Odds}_{\text{All-in}} = 1.0 + (\text{base\_a2} - 1.0) \times 2.20$$
       （淨利倍率 $2.2$ 倍；血月期間全面禁用 P08 道具）。
     * 盲盒保底強制拉升至 $3.0\times$。
     * 敗者由系統憑空印鈔退水 $20\%$。
     * 前端大廳 UI 強制進入深紅發光模式。

### 4.4 雙預言機結算與災難復原
* **預言機分離**：The Odds API 專責高頻開盤；API-Football 專責 07:00 HKT 結算（查詢過去 2 天至今日共 3 日完賽紀錄），強制讀取 `score.fulltime`（常規 90 分鐘 + 傷停補時），並搭配歐語重音正規化、8 大聯賽球隊別名防撞名對照（嚴格區分同城球會如 Manchester City / United、Inter / AC Milan）及 36 小時開賽時間鄰近校驗。
* **週冠純賭球淨利歸屬鐵律**：排行榜與週一 `07:00 HKT` 週冠結算一律僅統計「該週期 `[start_utc, end_utc)` 內已完賽結算賽事（`Events.status = 2`，以 `(commence_time or created_at) + 6300s` 判定所屬週期）」的完整下注損益（`bet_win - bet_place - mystery_box - revert_win`），確保未開打預購注單不扣分、週日完賽週一早結算不跨週切割。
* **災難倒帶協議 (`/internal/revert`)**：遇預言機投毒時，對未沖銷淨額追加負項沖銷交易（涵蓋 `bet_win` / `revert_win`、`blood_moon_rebate` / `revert_rebate`、`parasite_leech_gain` / `revert_leech` 與國庫 `tax_collection` / `revert_tax`），達成 100% 冪等無損倒帶，嚴禁 `DELETE`。
* **道具系統詳情**：完整 10 種道具規格與 5 格戰術腰帶規則，請參閱 [props.md](file:///c:/Users/okop6/SakunaBot/docs/props.md)。