# CasinOYS V6.5 待辦事項與發佈清單 (TODO & Release Checklist)

> **當前專案階段**：**V6.5.1 本週正式發佈衝刺 (Pre-Release QA & Polish)**
> 已完成的 V6.5 核心實裝、Step 4.5 QA、Step 5 創世遷移、Step 6 雲端部署與 V6.5.1 決策紀錄已統一歸檔至 [change log.md](file:///c:/Users/okop6/SakunaBot/docs/change%20log.md)；詳細部署檢查與步驟請參閱 [Migration & Deployment.md](file:///c:/Users/okop6/SakunaBot/docs/Migration%20%26%20Deployment.md)。
>
> 圖例：`🤖` 可自主執行與驗證 ／ `👤` 需你參與實測或拍板

---

## 🔴 發佈前必做（Release Blockers）

* **[x] P2.5-A：Production 環境變數與外部依賴啟動健檢 (`🤖`)**
  * 狀態：已完成線上 [prod_smoke_test.py](file:///c:/Users/okop6/SakunaBot/scripts/prod_smoke_test.py) 實測 **4/4 全數通過**（`/api/health` 200、`DEV_UAT_TOKEN` 401、無效 `x-cron-secret` 401、`/api/internal/diagnostics` `status: ok`）；Render 8 項環境變數（含 `ALERT_WEBHOOK_URL`）無空白／`=` 格式錯誤、Supabase 連線正常、API-Football (`0/100`) 與 The Odds API (`416` remaining / `84` used) 皆為綠燈。
* **[x] P2.5-B：真實線上端到端結算閉環演練 (`👤`)**
  * 說明：於正式環境實際跑過完整閉環：`FETCH_LIVE_MATCHES` → 測試標準下注、盲盒、`P08` 強化、`P01` 吸血與血月狀態 → 手動觸發 GitHub Actions `workflow_dispatch` → 核對回傳 `summary` JSON、`Bets` 狀態與 `Transactions` 帳本。
* **[x] P2.5-C：外部依賴故障與降級測試 (`🤖`)**
  * 狀態：已於 [test_pre_beta_qa.py](file:///c:/Users/okop6/SakunaBot/tests/test_pre_beta_qa.py) 完成自動化降級驗證（API-Football `errors`／超限／`TimeoutException` 警告輸出與無縫切換 The Odds API `/scores` 結算、隊名正規化比對、雙預言機均未命中時回報 `unresolved_event_ids` 並觸發告警）。
* **[x] P2.5-D：排程冪等性與時間邊界測試 (`🤖`)**
  * 狀態：已於 [test_pre_beta_qa.py](file:///c:/Users/okop6/SakunaBot/tests/test_pre_beta_qa.py) 完成自動化邊界驗證（`settle_single_event_by_choice` CAS 重複執行冪等、`process_weekly_championship_rewards` 同週不重複派獎、血月同日不重複燃燒國庫、賽前 75 分鐘降賠與開賽鎖盤邊界、週一 07:00 HKT / 23:00 UTC 跨週切割邊界）。
* **[x] P2.5-E：真實裝置與 PWA 跨平台人工走查 (`👤`)**
  * 說明：於 iOS Safari、Android Chrome 與桌面瀏覽器走查完整玩家旅程（創世金鑰登入、新手 `'0000'` 入口、每日簽到、下注、盲盒、戰術腰帶道具、PWA 安裝與 [sw.js](file:///c:/Users/okop6/SakunaBot/public/sw.js) 更新後不快取舊版 `/api/*` 回應）。
* **[x] P2.5-F：自動化失敗告警機制 (`🤖`)**
  * 狀態：已實作 `send_alert_webhook()` 與 [daily-settlement.yml](file:///c:/Users/okop6/SakunaBot/.github/workflows/daily-settlement.yml) 失敗告警並通過單元測試；已實測發送 Discord Webhook（HTTP `204`）、確認 Render 與 GitHub Secrets 之 `ALERT_WEBHOOK_URL` 就緒，且已於線上觸發 GitHub Actions Run `50338639354` 驗證通過（`"status": "success"`、`"error": null`、`new_matches_opened: 11`）。
* **[x] 全站 UI 文案校對與修正 (`👤`)**
  * 說明：逐頁修正主畫面文案（取代隨機生成的 AI 術語，改為符合玩家語感的指定用詞）。
    * [x] 登入／註冊頁（`AuthBridge.tsx`）
    * [x] 全域框架（Header / Bottom Nav / PWA 提示）
    * [x] `RANK` 頁（`RankView.tsx`）
    * [x] `BANK` 頁（`BankView.tsx`）
    * [x] `ARENA` 頁（`ArenaView.tsx`）
    * [x] `TREES` 頁（`TreesView.tsx`）

---

## 🟡 本週衝刺加分項（Nice-to-Have）

* **[x] App 內新增 Discord 快速入口按鈕 (`🤖` + `👤` 提供邀請連結)**
  * 說明：已新增 [DiscordInviteButton.tsx](file:///c:/Users/okop6/SakunaBot/src/components/DiscordInviteButton.tsx) 並掛載於登入頁下方與頂部 Header（連結：`https://discord.gg/fzpHdvTNnm`，亦支援 `NEXT_PUBLIC_DISCORD_INVITE_URL` 覆寫）。
* **[ ] 修正血月手動輸入全額未觸發 All-in 暴擊問題 (`🤖`)**
  * 說明：於 `ArenaView.tsx` 中，當玩家手動輸入金額等於全額存款（`bankAmount`）時，未自動將 `isAllIn` 設為 `true`（目前僅點擊快捷列 `🔥 ALL-IN` 按鈕才會觸發血月 2.2 倍淨利暴擊）；應同步判斷輸入金額是否等於全額存款（或於後端/前端統一判定）。
* **[ ] 修正 `P08` 隨機抽中已下注／盲盒鎖定場次導致道具浪費問題 (`🤖`)**
  * 說明：調整 `backend/routers/props.py` 中 Weaker `P08`（並評估 Greater `P08`）的篩選邏輯，排除玩家已有未結算注單（特別是盲盒鎖定無法再加注）的場次，避免稀有道具浪費。
* **[ ] 優化 `MY BETS` 同場多次加注顯示體驗（合併或分組顯示） (`🤖`)**
  * 說明：目前對同一場賽事分次加注（例如下注後開 `P08` 再補注）會在 `MY BETS` 列出多筆獨立注單（2 筆、3 筆…），介面雜亂；後續應改為依同場賽事合併／收合顯示（呈現總投入、加權平均賠率或可展開檢視各筆明細）。
* **[ ] 修正跨裝置操作後前端餘額與注單未自動同步問題 (`🤖`)**
  * 說明：當玩家於另一裝置（例如手機）下注後，原裝置（電腦）畫面仍停留在舊餘額，且下注失敗時 `useStore.ts` 僅回滾為過期的 `prevUser`；後續應加上分頁切回前景（`visibilitychange` / `focus`）自動呼叫 `fetchAllData()`，並於扣款／下注 API 失敗時同步重拉最新狀態。
* **[ ] 實作 Supabase Realtime 即時全域跑馬燈 (`🤖`)**
  * 說明：串接 Supabase Realtime，於前端即時推播血月觸發、週冠誕生與大獎通知。
* **[ ] 新功能解鎖時向玩家介紹引導 (Feature Unlock Onboarding) (`👤`)**
  * 說明：當玩家達成條件解鎖新功能時（例如升至 VIP 5 解鎖核動力盲盒 `mystery_box`），主動向玩家展示新功能介紹與操作說明。
* **[ ] 延伸文案校對與修正 (`👤`)**
  * 說明：待主畫面 UI 文案完成後再處理以下區塊：
    * [x] 道具名稱與效果說明（`backend/routers/props.py`、`TacticalManualModal.tsx`）
    * [x] `[?]` 說明書內文（`TacticalManualModal.tsx`）
    * [x] Toast 與後端錯誤／成功提示訊息（`useStore.ts`、`backend/routers/*.py`）
    * [ ] Admin 面板（`src/app/page.tsx`）

---

## 🟢 發佈後排程（Post-Release Backlog）

### Beta → 正式版 (V1.0) 可行升級

* **[ ] 改用 Discord（+ Google）OAuth 一鍵登入，並評估整合 Passkey（Face ID / 指紋） (`🤖`)**
  * 說明：透過 Supabase Auth 內建 Discord / Google Provider 登入作為跨裝置備援，並評估以 WebAuthn Passkey 提供 0.5 秒生物辨識重登；徹底根治「註冊時 PIN 重複檢查暴露他人 PIN」問題，同時免打字、免記密碼、突破 1 萬人上限。
* **[x] 賽事卡片開賽倒數計時 (`🤖`)**
  * 說明：已於 `ArenaView.tsx` 實裝 HKT 開賽時間與即時倒數（含 `Starting XI` 倒數）。
* **[ ] `MY BETS` 顯示完賽比數（如 `2 - 1`） (`🤖`)**
  * 說明：後端於 `Events` 新增 `final_score` 欄位並在結算時寫入實際比數。
* **[ ] 補接第二免費足球比分預言機 (`🤖`)**
  * 說明：串接允許雲端 IP 的免費比分來源（如 `football-data.org` 或 ESPN Scoreboard），補回盃賽 90 分鐘比分雙保險。
* **[ ] `P10` 偷窺鏡一鍵跟單／反買按鈕 (`🤖` + `👤`)**
  * 說明：於 Spy Feed 直接提供一鍵跳轉下注同邊或對邊，強化群組互動樂趣。
* **[ ] 新增最愛球隊功能 (Favourite Team) (`👤`)**
  * 說明：新增玩家設定與管理最愛球隊 (Favourite Team) 的相關功能。
* **[ ] 個人戰績與資產成長折線圖 (`🤖`)**
  * 說明：依 `Transactions` 與 `Bets` 繪製資產曲線、各聯賽勝率與累計盈虧。
* **[ ] 關鍵寫入升級為 Supabase PostgreSQL RPC 原子交易 (`🤖`)**
  * 說明：將扣款、寫注單與記帳本合併為單一資料庫交易，支援未來多節點水平擴展。

### 若未來公開發佈（Public Launch）前必補

* **[ ] 登入速率限制與防小號機制 (`🤖`)**
  * 說明：對公開流量加上 IP Rate Limit，並設計防小號刷涓滴補助與週榜的驗證機制。
* **[ ] 錯誤監控（Sentry 免費方案）與自動每日資料庫快照備份 (`🤖`)**
  * 說明：主動捕捉前後端異常，並透過 GitHub Actions 定期備份 Supabase。
* **[ ] 常駐不休眠主機升級 + PWA Web Push 通知 (`👤` + `🤖`)**
  * 說明：升級常駐方案消除 ~50 秒冷啟動，並支援血月開啟／最愛球隊開賽推播。
* **[ ] 公開版合規頁與階段式新手引導 (`👤`)**
  * 說明：補上 Privacy Policy / Terms of Service（註明純虛擬遊戲幣無真錢交易）與依 VIP 漸進解鎖教學。
