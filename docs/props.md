# CasinOYS V6.5 道具系統規格書 (Props System Spec)

> **狀態**：**已 100% 開發完成並整合進 V6.5（開服即上線）**，規格基準完全對齊 `backend/routers/props.py`。

---

## 1. 取得途徑、5 格戰術腰帶與機率配點規則

### 1.1 道具與研發點數 (`prop_points`, PP) 取得途徑
1. **每日戰術補給 (`POST /economy/daily_supply`)**：
   * 與每日領錢 (`POST /economy/daily`) 獨立分拆；每日 `00:00 HKT` 重置 1 次。
   * 玩家直接二選一：
     * `draw_prop`：抽 1 個道具（$85\%$ Weaker / $15\%$ Greater）；若當前已佔用格數已達 5 格上限，系統回傳 `400` 拒絕抽取並提示先使用道具騰出空間或改領 `+1` PP。
     * `prop_point`：直接獲得 `+1` PP（道具研發點數）。
2. **VIP 升級獎勵 (`POST /economy/upgrade`)**：
   * 每次成功升級 VIP 等級，除獲得 `+1` 點 RNG 天賦點數 (`talent_points`) 外，亦同步獲得 `+1` PP。
3. **週冠三甲獎勵（每週一 `07:00 HKT` 結算）**：
   * 第 1 名：獲得隨機 Greater 道具（若 5 格腰帶已滿，強制轉化為 `+2` PP）及 `+2` TP（外加現金獎勵與國庫 $10\%$ 分紅）。
   * 第 2 名：獲得隨機 Weaker 道具（若 5 格腰帶已滿，強制轉化為 `+1` PP）及 `+1` TP（外加現金獎勵）。
   * 第 3 名：$50\%$ 機率獲得 `+1` PP 或 $50\%$ 機率獲得 `+1` TP（外加現金獎勵）。
4. **P07 動態遺物 (`Dynamic Relic`)**：
   * 未滿 7 天連勝（`current_streak < 7`）時使用：作為「🔥 Ignite Your Streak! (連勝點火器)」，立即將簽到連勝拉滿至 `7` 天。
   * 已達 7 天連勝（`current_streak >= 7`）時使用：作為「📦 Mystery Prop Crate (道具增殖箱)」，依玩家當前 `prop_probabilities` 權重隨機轉化為同品質（Weaker / Greater）的 1 個其他道具（強制排除 `P07`，即 `exclude_p07=True`）。

### 1.2 硬核 5 格戰術腰帶（Inventory Cap = 5）
* **上限**：強制鎖死 **5 格**（`MAX_INVENTORY_SIZE = 5`），**嚴禁手動丟棄**。
* **總佔用格數計算公式**（對應 `get_user_occupied_slots_count`）：
  $$\text{Used Slots} = \text{len(inventory)} + \text{Active\_Effects}(\text{P01\_LEECH}, \text{P04\_CAPSULE}, \text{P05\_HEIST}) + \mathbb{I}(\text{tax\_free\_until} > \text{now})$$
  * `len(inventory)`：包含所有尚未消耗的道具，以及**已啟用監控中、尚未於隔日 `07:00 HKT` 銷毀的 `P10` 情報窺探鏡**（`P10` 使用後仍留在 `inventory` 直至 `expires_at_0700` 被 `cleanup_expired_p10_items` 自動清除）。
  * `Active_Effects`（`status = 0`）：生效中之 `P01_LEECH`，以及選擇延遲結算倒數中之 `P04_CAPSULE`、`P05_HEIST` 各佔 **1 格**。
  * `P09` 免稅金牌：只要 `active_buffs.tax_free_until > now_utc`，無論疊加多少時數，生效期間固定佔 **1 格**。
  * **不佔格之即時效果**：`P03`、`P06`（主動使用寫入 `upgrade_discount_pct` 後）、`P07`（點火模式）、`P08`（寫入 `boosted_matches` 後），以及選擇 `delay_hours = 0` 立即結算的 `P04` / `P05`，執行後即移出 `inventory` 且不佔用額外腰帶格位。

### 1.3 道具機率樹與配點規則 (`prop_probabilities` & PP)
* 10 大道具初始機率權重總和為 $100\%$（`DEFAULT_PROP_PROBS`）。
* **零和微調 (`POST /props/allocate_probability`)**：每消耗 `1` 點 `prop_points` (PP)，可指定一個道具權重 `+1%`（不可超過該道具 `max` 上限），同時指定另一個不同道具權重 `-1%`（不可低於該道具 `min` 底線），並累加記錄於 `active_buffs.spent_prop_points`。
* **免費重置 (`POST /props/reset_probabilities`)**：隨時可免費將 `prop_probabilities` 重置回初始預設值 `DEFAULT_PROP_PROBS`，並將 `spent_prop_points` 歸零（**已消耗之 PP 點數不予退還**；唯有管理員執行全服洗點 `/internal/respec_all` 時才會退還 `spent_prop_points`）。

---

## 2. 道具稀有度、機率邊界與效果總表 (P01 ~ P10)

道具品質分為兩大階級：**Weaker ($85\%$)** 與 **Greater ($15\%$)**。

| 編號 | 名稱 (`PROP_DEFINITIONS`) | 權重 Base (Min ~ Max) | Weaker ($85\%$) | Greater ($15\%$) |
| :--- | :--- | :--- | :--- | :--- |
| **P01** | **Parasite Contract (寄生抽成契約)** | $5\%$ ($2\% \sim 9\%$) | 指定一名活躍玩家（不可為自己、國庫或系統管理員），未來 24 小時奪取其贏單總派彩 (`gross_payout`) 的 $20\%$（扣稅前吸血，生效期間佔用 1 格） | 指定一名活躍玩家（不可為自己、國庫或系統管理員），未來 24 小時奪取其贏單總派彩 (`gross_payout`) 的 $40\%$（扣稅前吸血，生效期間佔用 1 格） |
| **P02** | **Blood Moon Horn (血月號角)** | $1\%$ ($1\% \sim 2\%$) | 設定 `force_blood_moon_next_day = True`，預約隔日 `07:00 HKT` 無視場次與國庫門檻強制啟動 24 小時血月狂熱 | 與 Weaker 完全一致：預約隔日 `07:00 HKT` 無視場次與國庫門檻強制啟動 24 小時血月狂熱 |
| **P03** | **Tome of Talent (天賦之書)** | $8\%$ ($4\% \sim 14\%$) | 立即獲得 $1$ 點 RNG 天賦點數 (`talent_points`) | 立即獲得 $2$ 點 RNG 天賦點數 (`talent_points`) |
| **P04** | **Time Capsule (時間複利膠囊)** | $7\%$ ($3\% \sim 12\%$) | 三選一 `delay_hours`：`0h` 領當前存款 $2\%$ / `24h` 後自動結算當下存款 $4\%$ / `48h` 後自動結算當下存款 $8\%$（計息本金上限 $20 \times B_{\text{norm}}$，倒數期間佔用 1 格） | 三選一 `delay_hours`：`0h` 領當前存款 $2\%$ / `12h` 後自動結算當下存款 $4\%$ / `24h` 後自動結算當下存款 $8\%$（計息本金上限 $20 \times B_{\text{norm}}$，倒數期間佔用 1 格） |
| **P05** | **Treasury Heist (國庫劫掠令)** | $9\%$ ($4\% \sim 15\%$) | 三選一 `delay_hours`：`0h` 立即偷取國庫 $5\%$ / `24h` 後自動偷 $10\%$ / `48h` 後自動偷 $15\%$（倒數期間佔用 1 格） | 三選一 `delay_hours`：`0h` 立即偷取國庫 $10\%$ / `24h` 後自動偷 $15\%$ / `48h` 後自動偷 $20\%$（倒數期間佔用 1 格） |
| **P06** | **VIP Discount Coupon (階級折價券)** | $6\%$ ($3\% \sim 11\%$) | 下次 VIP 升級費用減免 $8\%$ ($\text{VIP} \le 10$) / $4\%$ ($\text{VIP} > 10$)，可無限疊加 | 下次 VIP 升級費用減免 $16\%$ ($\text{VIP} \le 10$) / $8\%$ ($\text{VIP} > 10$)，可無限疊加 |
| **P07** | **Dynamic Relic (連勝火種 / 增殖箱)** | $14\%$ ($6\% \sim 22\%$) | `streak < 7`：立即將簽到連勝拉滿至 `7` 天！｜`streak >= 7`：隨機獲得 1 個 **Weaker** 非 P07 道具 | `streak < 7`：立即將簽到連勝拉滿至 `7` 天！｜`streak >= 7`：隨機獲得 1 個 **Greater** 非 P07 道具 |
| **P08** | **Odds Amplifier x1.5 (單場賠率增幅卡)** | $6\%$ ($3\% \sim 11\%$) | **隨機**一場尚未強化且未開賽之賽事 (`status = 0`, `commence_time > now`) 全選項標準賠率 $\times 1.5$（僅自己生效，不可與盲盒併用，血月禁用） | **自選**指定 `event_id` 的一場尚未強化且未開賽之賽事 (`status = 0`, `commence_time > now`) 全選項標準賠率 $\times 1.5$（僅自己生效，不可與盲盒併用，血月禁用） |
| **P09** | **Tax Shield (免稅金牌)** | $20\%$ ($8\% \sim 28\%$) | 未來 24 小時內所有贏單派彩 $0\%$ 免稅（生效期間佔用 1 格） | 未來 48 小時內所有贏單派彩 $0\%$ 免稅（生效期間佔用 1 格） |
| **P10** | **Spy Glass (情報窺探鏡)** | $24\%$ ($12\% \sim 34\%$) | 鎖定 $1$ 名玩家（不可為自己、國庫或系統管理員，`charges = 1`）持續即時監看其未結算注單（含賽事名稱）與 VIP 等級，佔用 1 格並於鎖定後隔日 `07:00 HKT` 自動銷毀 | 鎖定最多 $2$ 名玩家（不可為自己、國庫或系統管理員，`charges = 2`）持續即時監看其未結算注單（含賽事名稱）與 VIP 等級，佔用 1 格並於鎖定後隔日 `07:00 HKT` 自動銷毀 |

---

## 3. 實裝邊界條件與疊加鐵律 (V6.5 現行基準)

1. **P02（血月號角）**：
   * Weaker 與 Greater 效果**完全一致**，皆設定 `System_State.force_blood_moon_next_day = True`。
   * 隔日 `07:00 HKT` 結算引擎執行時強制開啟 24 小時血月狂熱並將該旗標重設為 `False`；由 P02 手動點火時，**不會燃燒國庫 (`TREASURY`) 餘額，也不會讓 `fever_count + 1`**。
2. **P04（時間複利膠囊）與 P05（國庫劫掠令）延遲結算機制**：
   * 發動時為**三選一鎖定機制**：選 `delay_hours = 0` 時立即依當下餘額結算入帳並移除道具；選延遲時數 (`12` / `24` / `48`) 則寫入 `Active_Effects` (`status = 0`, `matures_at`) 並佔用 1 格腰帶。
   * **P04 本金封頂（反巨鯨無上限印鈔）**：比照模組 2 活期階梯息基準，P04 無論即時或延遲結算，計息本金皆鎖死上限為 $\min(\text{curr\_bank},\ 20 \times B_{\text{norm}}(\text{VIP}, \text{streak}))$，斷連勝時上限同步砍半。
   * **懶結算與原子 CAS 併發鎖 (`process_matured_vaults`)**：每次呼叫 `/props/status`、`/props/use`、`/economy/*`、`/betting/*` 或每日 `07:00 HKT` 排程時，系統自動掃描到期 (`matures_at <= now_utc`) 的 `P04_CAPSULE` 與 `P05_HEIST`，先以原子 CAS 更新 `.eq("status", 0)` 搶佔結算權再入帳，杜絕前端並發請求造成雙重派錢。
   * **國庫歸零防呆**：P05 計算式為 `steal_amount = int(t_bank * rate)`；若結算瞬間國庫餘額為 $0$ 或算得 `0`，實拿 `$0`（延遲結算時不寫入 0 元交易；立即結算時僅記錄玩家 `0` 元 `treasury_heist_gain` 且不扣國庫），絕不造成國庫負數或系統報錯。
3. **P08（單場賠率增幅卡 $\times 1.5$）防呆與血月互斥**：
   * 強化紀錄存於 `Users.active_buffs.boosted_matches`（不佔用腰帶槽位），同一場賽事不可重複強化，且自動排除已開賽賽事 (`commence_time <= now_ts`)；若場上沒有尚未強化且未開賽之賽事，回傳 `400` 拒絕發動且不消耗道具。
   * **血月期間全面禁用 P08**：血月期間發動回傳 `403`；已強化的場次在血月期間亦暫停 $\times 1.5$ 效果，不可與血月 All-in 公式 $1.0 + (\text{base\_a2} - 1.0) \times 2.20$ 疊加。
   * **非血月期間**：Formula A2 基底賠率直接 $\times 1.5$（四捨五入至小數第 2 位），且與**核動力盲盒完全互斥（任何順序皆不可併用）**：`P08` 排除盲盒鎖定場次，盲盒亦排除已套用 `P08` 之場次。
4. **同類持續型與累積型道具疊加規則**：
   * **P01（寄生抽成契約）**：不可對自己、國庫 (`TREASURY`) 或系統管理員 (`Mastermind` / `is_admin`) 施放（回傳 `400`），且管理員不會出現在 `targetable_players` 清單中。可同時存在多份契約，每份獨立寫入 `Active_Effects` 佔用 **1 格**直至 24 小時到期（`expires_at <= now_utc` 時自動轉為 `status = 1` 釋放槽位）。若同一贏家被多份 P01 鎖定，於**扣稅前**各自依 `int(gross_payout * leech_rate)` 從 `gross_payout` 吸血，贏家剩餘派彩 `max(0, gross_payout - total_leeched)` 再計算富人稅。**（已拍板設計：因強效 P01 單抽機率僅約 $0.75\%$ 且受 5 格腰帶與 24 小時限限制，實務幾乎不可能出現多張強效同時疊加超過 $100\%$ 之情況，Mastermind 已定案維持此簡潔公式、不做 $100\%$ 封頂。）**
   * **P06（階級折價券）**：可透過 `POST /props/use` 主動使用將折扣累加進 `active_buffs.upgrade_discount_pct`（依**使用當下**的 VIP 等級判定 $\le 10$ 或 $> 10$，並騰出腰帶格位）；若留在背包中未使用，執行 `POST /economy/upgrade` 時亦會自動掃描並一次消耗背包內所有 `P06` 合併折抵（總折抵上限為 $100\%$ 即 `$0`），升級完成後 `upgrade_discount_pct` 歸零。
   * **P09（免稅金牌）**：時間累加疊加。若當前 `tax_free_until` 尚未過期，新時數（`24h` / `48h`）直接從原 `tax_free_until` 往後順延；若已過期或無護盾則從 `now_utc` 起算。無論疊加多少時數，生效期間全期僅佔 **1 格**。
   * **P10（情報窺探鏡）**：不可對自己、國庫 (`TREASURY`) 或系統管理員 (`Mastermind` / `is_admin`) 使用（回傳 `400`）。背包可同時持有多個，每個獨立佔 **1 格**。首次成功鎖定目標時才寫入下一個 `07:00 HKT` 作為 `expires_at_0700`（尚未鎖定任何目標前不會自動過期）；Greater 品質可分次鎖定最多 2 名不同玩家（每鎖定 1 名新目標扣除 1 點 `charges`）。在 `07:00 HKT` 銷毀前，對已鎖定目標再次呼叫 `/props/use`（或未帶 `target_username` 時預設查詢第一位已鎖定目標）不會再扣 `charges`，可無限次即時重抓其未結算注單 (`Bets.status = 0`，回傳自動附帶 `event_title` 賽事名稱) 與 VIP 等級。

---

## 4. `/props/*` 路由端點總覽 (`backend/routers/props.py`)

| 方法與路徑 | 功能說明 | 核心規則與輸入/輸出重點 |
| :--- | :--- | :--- |
| `GET /props/status` | 查詢道具系統完整狀態 | 先執行 `process_matured_vaults()` 與過期 P10 清理；回傳 `current_streak`、`is_on_7day_streak`、`prop_points`、`inventory_count` / `inventory_max` (`5`)、格式化後背包（含 P07 連勝變異名稱）、`probabilities`、`prop_limits`、`active_buffs`、`pending_effects` 與 `targetable_players`。 |
| `POST /props/username` | 修改玩家代號 (`new_username`) | 長度限制 `2 ~ 20` 字元、禁用系統保留字 `TREASURY` 與 `MASTERMIND`、不可與其他玩家重複；受 `active_buffs.last_username_change` 限制，每週一 `07:00 HKT` 重置，**每週限改 1 次**（超限回傳 `403`）。 |
| `POST /props/allocate_probability` | 消耗 1 PP 微調道具機率 | 指定 `increase_prop` (`+1%`) 與 `decrease_prop` (`-1%`)，兩者不可相同且須介於 `P01 ~ P10`；嚴格檢查各道具 `min` / `max` 物理邊界並累加 `spent_prop_points`。 |
| `POST /props/reset_probabilities` | 重置道具機率樹 | 免費將 `prop_probabilities` 還原為 `DEFAULT_PROP_PROBS` 並將 `spent_prop_points` 歸零；**已消耗之 `prop_points` 不予退還**。 |
| `POST /props/use` | 發動背包內指定道具 (`item_uid`) | 依 `prop_code` 受理選填參數 `target_username`（P01/P10）、`delay_hours`（P04/P05）、`event_id`（Greater P08），回傳執行結果 `result`、更新後 `inventory` 與 `active_buffs`。 |
