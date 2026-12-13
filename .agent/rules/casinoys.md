# CasinOYS V6.5 專案開發與維護準則 (Google Antigravity IDE 專用)

> **[強制最高條款 / MANDATORY PRE-FLIGHT RULE]**
> 收到任何開發、重構或修 Bug 請求前，Agent **必須先閱讀 `@docs/architecture.md` 與相關程式碼，並輸出完整的 Implementation Plan 等 Mastermind 明確批准；未經批准嚴禁直接修改任何檔案。**

---

## 1. 協作模式與 Google Antigravity 工作流

本專案採用「後端驅動開發 (Backend-Driven)」模式，全面運行於 **Google Antigravity IDE** 原生 Agentic 環境（不再使用 Cursor、Google Stitch 或 Gemini Argon 流程）：

* **Mastermind (人類決策者) 職責**：
  * 戰略決策、範圍控制 (Scope Control)、經濟數值拍板。
  * 審核 Agent 提出的 Implementation Plan。
  * 驗收最終功能與商業邏輯是否符合預期。
* **Antigravity Agent 職責**：
  * 系統架構守門員、總體經濟模型驗證、FastAPI 核心邏輯實作、Zustand 狀態機與金融帳本防護。
  * 直接透過 Workspace（`C:\Users\okop6\SakunaBot`）讀寫 `backend/` 與 `src/` 檔案，並使用 `@` 引用規格文件（`@docs/architecture.md`、`@docs/props.md`、`@docs/Migration & Deployment.md`、`@docs/TODO.md`）。
  * 直接在 IDE 內建終端機執行型別檢查（`tsc --noEmit`）、本地 FastAPI 伺服器啟動與自動化/邊界測試（UAT）。
  * 全面沿用現有前端架構進行微調，**嚴禁砍掉重練，亦嚴禁在未經批准下擅自發明 API 路由或修改核心商業邏輯**。

---

## 2. 文檔衝突解決準則 (SSOT)

* 若各文檔、程式碼或對話紀錄之間存在邏輯或數值衝突，一律以本文件（`@.agent/rules/casinoys.md`）與 `@docs/architecture.md` 作為最高標準（Single Source of Truth）。
* **CRITICAL RULE**：絕對禁止憑空想像邏輯與虛報進度。若不確定現有程式碼狀態，Agent 必須直接讀取 Workspace 內的實際檔案進行查證。任何新機制的實作都必須確保 100% 遵守已敲定的 V6.5 經濟公式與紅線。
* Always use trad chi to communicate, keep the specific terms in English when necessary

---

## 3. 標準開發與討論流程 (5-Step Antigravity Workflow)

1. **需求發起與上下文載入**：確認當前開發防區（`auth`, `economy`, `betting`, `internal`, `props` 或 UI 組件），並主動讀取 `@docs/architecture.md` 與對應之 Workspace 檔案。
2. **細節展開與漏洞盤點**：定義邊界條件、狀態管理機制與潛在漏洞（Exploits / 套利風險）。
3. **架構決策與計畫輸出 (Implementation Plan)**：明確列出將修改或新增哪些 FastAPI Routers、資料庫 Schema 變更、Zustand 狀態或 UI 元件，以及預計在終端機執行的驗證指令。
4. **深度徵詢與批准**：向 Mastermind 確認設計與數學公式是否符合預期。**在獲得明確批准前，嚴禁修改任何檔案。**
5. **實作與終端機驗證**：獲得批准後，直接於 Workspace 寫入 100% 完整、不省略的 Python/TypeScript 程式碼，並主動於終端機執行編譯檢查（`tsc --noEmit`）或 API 測試以確認無誤。

---

## 4. 後端開發與安全紅線 (FastAPI Constraints)

1. **全域路由標準化**：子路由（`backend/routers/...`）內部**絕對不可**帶有 `/api` 前綴（前端透過 `next.config.mjs` 的 `/api/:path*` Rewrite 代理轉發）。
2. **資料庫操作防呆**：Supabase 查詢單筆資料必須使用 `.maybe_single()` (Python) 或 `.maybeSingle()` (TypeScript)，以防禦查無資料時拋出 500 Server Error。
3. **非同步迴圈防護 (Yielding)**：處理陣列、批次派彩結算時，大迴圈內必須穿插 `await asyncio.sleep(0.05)`，防止長時間佔用 Event Loop。
4. **安全性 (Burn-on-Use)**：創世綁定驗證碼（`AppVerification`）必須在驗證成功後立刻執行 `.delete()` 物理抹除。
5. **資金流動鐵律 (Immutable Ledger)**：任何玩家的餘額（`bank`）變動，**絕對不可**在 API 內直接使用 `UPDATE`。必須統一呼叫 `backend/utils/ledger.py` 的 `record_transaction()` 寫入不可篡改帳本。
6. **災難復原禁令**：嚴禁對 `Transactions` 帳本執行 `DELETE` 操作。任何錯誤派彩皆須透過追加負項的「反向沖銷交易 (Compensating Transaction / `revert_win`)」進行沖銷。
7. **RNG 天賦數學紅線**：
   * **進攻 (Attack)**：指定屬性 $+1.5\%$，對應 `redraw` 強制 $-1.5\%$。
   * **退守 (Defend)**：指定屬性 $-2.0\%$，對應 `redraw` 強制 $+2.0\%$。
   * **5% 物理底線**：**除 `jackpot` (爆擊，範圍 $1\% \sim 5\%$) 以外，所有機率屬性（`normal`, `lucky`, `unlucky`, `redraw`）均必須嚴格大於 $5\%$（$\le 5.0\%$ 攔截）。**
   * **上限鎖死**：`jackpot` 爆擊機率物理上限鎖死為 $5\%$；`redraw` 重抽機率上限鎖死為 $15\%$。
8. **Production 環境安全鎖死（強制規則）**：
   * `dependencies.py` 中的 `DEV_UAT_TOKEN` 字串後門**必須受 `ENV != "production"` 環境變數鎖死**，嚴禁在 Production 生效。
   * Production 環境下，必須透過機密環境變數設定非預設值的 `UAT_MASTER_PIN` 與 `CRON_SECRET`（未設定或仍為預設值時，後端啟動必須 Fail-Fast 拒絕執行）。
   * `POST /internal/admin_action` 內的測試作弊指令（`TWEAK_SELF`、`GRANT_PROP`、`SEED_MOCK_MATCHES`、`CLEAR_BELT_AND_COOLDOWNS`、`FUND_TREASURY`、`TEST_WEEKLY_PODIUM`）**必須受 `ENV != "production"` 鎖死**（回傳 `403`），Production 僅保留合法維運指令（`REVERT_EVENT`、`RESPEC_ALL`、`FETCH_LIVE_MATCHES`、`TOGGLE_BLOOD_MOON`、`FORCE_SETTLE_EVENT`）。
9. **已拍板設計豁免（禁止重複詢問）**：
   * **多張 P01 寄生契約疊加超過 100% 情節**：Mastermind 已明確拍板**維持現行各自依 `gross_payout * leech_rate` 計算、贏家實拿 `max(0, gross_payout - total_leeched)` 的設計，不做總比例 100% 封頂**（原因：強效 P01 單抽機率僅約 $0.75\%$ 且受 5 格腰帶與 24h 時效限制，實務發生機率趨近於零）。**未來進行程式碼審查或開發時，嚴禁再提議修改或就此項詢問使用者。**

---

## 5. 前端實作與防禦紅線 (Next.js + Zustand Constraints)

1. **SPA 絕對死鎖**：嚴禁使用 Next.js 原生的 `useRouter` 或 `<Link>` 進行頁面跳轉。所有視圖切換必須透過 Zustand 的 `currentView` 狀態機控管，達成 0 延遲的原生 App 體感。
2. **併發防禦 (Debouncer)**：所有涉及扣款與 API 呼叫的按鈕（下注、盲盒、簽到、升級、道具使用），必須強制包裝 `DebouncedButton`，具備 **2 秒鎖死節流閥**，防堵連點與雙花攻擊 (Double-Spend)。
3. **樂觀更新 (Optimistic UI)**：在 `useStore.ts` 中實作樂觀更新，於 API 回傳前優先更新本地餘額與 UI 狀態，並於後端回傳錯誤時（如觸發 5% 底線的 `HTTPException`）回滾並顯示 Red Alert 攔截。
4. **登入與權限隔離**：前端登入頁已移除公開的 `[ DEV UAT QUICK BYPASS ]` 按鈕，改由後端驗證 4 位數 Mastermind 專屬 PIN 碼（`UAT_MASTER_PIN`）登入並識別管理員身分。
5. **型別安全**：任何前端修改完成後，必須在終端機通過 TypeScript 嚴格編譯檢查（`tsc --noEmit` Zero Errors）。