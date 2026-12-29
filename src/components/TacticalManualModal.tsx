// src/components/TacticalManualModal.tsx
'use client';

import React from 'react';
import { useStore } from '@/store/useStore';

const STATIC_PROPS_CODEX = [
  {
    code: 'P01',
    name: 'Leech (吸血卡)',
    bounds: '2% ~ 9% (Base 5%)',
    wkr: '須於開賽前啟動：奪取指定玩家未來 24h 下注贏單總派彩的 20% (扣稅前吸血，佔用 1 格槽位)',
    grt: '須於開賽前啟動：奪取指定玩家未來 24h 下注贏單總派彩的 40% (扣稅前吸血，佔用 1 格槽位)',
  },
  {
    code: 'P02',
    name: 'Blood Moon Horn (血月號角)',
    bounds: '1% ~ 2% (Base 1%)',
    wkr: '預約隔日 07:00 HKT 強制啟動 24h 血月狂熱 (無視場次與國庫門檻)',
    grt: '預約隔日 07:00 HKT 強制啟動 24h 血月狂熱 (無視場次與國庫門檻)',
  },
  {
    code: 'P03',
    name: 'Talent Book (天賦書)',
    bounds: '4% ~ 14% (Base 8%)',
    wkr: '立即獲得 +1 點 RNG 天賦點數 (TP)',
    grt: '立即獲得 +2 點 RNG 天賦點數 (TP)',
  },
  {
    code: 'P04',
    name: 'Time Vault (定存膠囊)',
    bounds: '3% ~ 12% (Base 7%)',
    wkr: '自選：立即領取當前存款 2% / 24h 後結算 4% / 48h 後結算 8% (計息本金依 VIP 設上限，佔用 1 格槽位)',
    grt: '自選：立即領取當前存款 2% / 12h 後結算 4% / 24h 後結算 8% (計息本金依 VIP 設上限，佔用 1 格槽位)',
  },
  {
    code: 'P05',
    name: 'Treasury Heist (劫國庫)',
    bounds: '4% ~ 15% (Base 9%)',
    wkr: '自選：立即偷取國庫 5% / 24h 後偷 10% / 48h 後偷 15% (佔用 1 格槽位)',
    grt: '自選：立即偷取國庫 10% / 24h 後偷 15% / 48h 後偷 20% (佔用 1 格槽位)',
  },
  {
    code: 'P06',
    name: 'VIP Coupon (VIP 折扣券)',
    bounds: '3% ~ 11% (Base 6%)',
    wkr: '下次 VIP 升級費減免 8% (VIP<=10) / 4% (VIP>10)，無上限疊加',
    grt: '下次 VIP 升級費減免 16% (VIP<=10) / 8% (VIP>10)，無上限疊加',
  },
  {
    code: 'P07',
    name: 'Streak Spark (連勝點火 / 換道具)',
    bounds: '6% ~ 22% (Base 14%)',
    wkr: '未滿 7 天連勝：立即將連勝拉滿至 7 天！｜已滿 7 天：隨機抽 1 個 Weaker 道具',
    grt: '未滿 7 天連勝：立即將連勝拉滿至 7 天！｜已滿 7 天：隨機抽 1 個 Greater 道具',
  },
  {
    code: 'P08',
    name: '1.5x Odds Boost (賠率 1.5x)',
    bounds: '3% ~ 11% (Base 6%)',
    wkr: '隨機單場未強化賽事之全選項總賠率 x1.5 (不可與盲盒併用，血月期間禁用)',
    grt: '自選單場未強化賽事之全選項總賠率 x1.5 (不可與盲盒併用，血月期間禁用)',
  },
  {
    code: 'P09',
    name: 'Tax Shield (免稅卡)',
    bounds: '8% ~ 28% (Base 20%)',
    wkr: '須於開賽前啟動：未來 24 小時內所有贏單派彩 0% 免稅 (生效期間佔用 1 格槽位)',
    grt: '須於開賽前啟動：未來 48 小時內所有贏單派彩 0% 免稅 (生效期間佔用 1 格槽位)',
  },
  {
    code: 'P10',
    name: 'Spy Glass (偷窺鏡)',
    bounds: '12% ~ 34% (Base 24%)',
    wkr: '鎖定 1 名玩家持續即時監看其未結算注單，佔用槽位並於隔日 07:00 HKT 自動銷毀',
    grt: '鎖定最多 2 名玩家持續即時監看其未結算注單，佔用槽位並於隔日 07:00 HKT 自動銷毀',
  },
];

export const TacticalManualModal: React.FC = () => {
  const { isManualOpen, setManualOpen, currentView } = useStore();

  if (!isManualOpen) return null;

  return (
    <div className="fixed inset-0 z-50 bg-black/85 backdrop-blur-md flex items-center justify-center p-4 font-mono">
      <div className="w-full max-w-[400px] max-h-[82vh] bg-zinc-950 border border-white/20 border-l-2 border-l-emerald-500 flex flex-col shadow-2xl">
        <div className="px-4 py-3 border-b border-white/10 flex items-center justify-between bg-black/60">
          <div className="flex items-center gap-2">
            <span className="w-2 h-2 bg-emerald-500 status-pulse"></span>
            <span className="text-xs font-bold text-zinc-100 tracking-wider">
              GUIDE · {currentView}
            </span>
          </div>
          <button
            type="button"
            onClick={() => setManualOpen(false)}
            className="px-2 py-0.5 bg-white/5 hover:bg-white/15 border border-white/15 text-[10px] text-zinc-300"
          >
            ✕
          </button>
        </div>

        <div className="p-4 overflow-y-auto space-y-4 text-[11px] text-zinc-300 leading-relaxed">
          {currentView === 'RANK' && (
            <div className="space-y-3">
              <div className="text-emerald-400 font-bold uppercase tracking-wider">
                01. WEEKLY LEADERBOARD (MON 07:00 HKT)
              </div>
              <p className="text-zinc-400">
                • <strong>結算範圍</strong>：僅計算本週一 07:00 HKT 起「已完賽結算」的純賭球淨利（贏單派彩 − 下注／盲盒本金），不含簽到、退水與 P01 吸血。本週賭球淨利須 <strong>&gt; $0</strong> 才具領獎資格（合格人數為 <strong>N</strong>）。
              </p>
              <p className="text-zinc-400">
                • <strong>週榜積分</strong>：<code>本週賭球淨利 ÷ VIP²</code>（避免高 VIP 靠本金壟斷排名）。
              </p>
              <div className="bg-black/60 border border-amber-500/30 p-2.5 space-y-1 text-[10px]">
                <div className="text-amber-300 font-bold">TOP 3 REWARDS:</div>
                <div>🥇 <strong>1st</strong>: <code>$10,000 × VIP × N</code> + 10% 國庫分紅 + 隨機 Greater 道具（滿 5 格改發 +2 PP）+ 2 TP</div>
                <div>🥈 <strong>2nd</strong>: <code>$5,000 × VIP × N</code> + 隨機 Weaker 道具（滿 5 格改發 +1 PP）+ 1 TP</div>
                <div>🥉 <strong>3rd</strong>: <code>$2,500 × VIP × N</code> + 隨機 +1 PP 或 +1 TP</div>
              </div>
              <div className="text-rose-400 font-bold uppercase tracking-wider pt-1">
                02. TREASURY &amp; BLOOD MOON
              </div>
              <p className="text-zinc-400">
                • 每日 07:00 HKT 結算時，若國庫累積富人稅達目標且待開賽事 &ge; 5 場（或有人使用 P02 血月號角），將啟動 24 小時 <strong>BLOOD MOON</strong>。
              </p>
              <details className="bg-black/40 border border-white/10 px-2.5 py-1.5 text-[10px] text-zinc-400">
                <summary className="cursor-pointer text-zinc-300 font-semibold select-none">
                  查看計算公式
                </summary>
                <div className="pt-1.5 space-y-1">
                  <div>
                    血月國庫目標 = <code>min($500,000, $10,000 × 累計次數²)</code>
                  </div>
                </div>
              </details>
              <p className="text-zinc-400">
                • <strong>修改名稱 (USERNAME)</strong>：每週限改 1 次，每週一 07:00 HKT 重置。
              </p>
            </div>
          )}

          {currentView === 'BANK' && (
            <div className="space-y-3">
              <div className="text-emerald-400 font-bold uppercase tracking-wider">
                01. DAILY CHECK-IN &amp; SUPPLY
              </div>
              <p className="text-zinc-400">
                • <strong>每日簽到 (DAILY CHECK-IN)</strong>：領取動態日薪與活期存款利息。連勝滿 <strong>7 天</strong>日薪翻倍；簽到時會隨機骰出 RNG 倍率（Normal <code>0.9~1.1x</code> / Lucky <code>1.5~2.0x</code> / Unlucky <code>0.4~0.7x</code> / Jackpot <code>20.0x</code>；連續重抽 3 次後，第 4 次將 Redraw 機率併入 Jackpot）。
              </p>
              <p className="text-zinc-400">
                • <strong>活期利息 &amp; 涓滴補助</strong>：存款按分段利率計息（超過上限部分不計息）；VIP 5+ 簽到時會自動發放額外補助給 VIP 1~3 玩家。
              </p>
              <details className="bg-black/40 border border-white/10 px-2.5 py-1.5 text-[10px] text-zinc-400">
                <summary className="cursor-pointer text-zinc-300 font-semibold select-none">
                  查看計算公式
                </summary>
                <div className="pt-1.5 space-y-1">
                  <div>
                    基準日薪 <code>B_norm = (10,000 + 2,600 × (VIP − 1)^1.15) × (連勝≥7 ? 2 : 1)</code>，再依「總資產 ÷ 升級費」自動微調 <code>0.60x ~ 1.22x</code>（救濟新手、抑制囤幣）。
                  </div>
                  <div>
                    活期分段息：前 <code>3× B_norm</code> 享 5% &rarr; 接續 <code>5×</code> 享 3% &rarr; 接續 <code>12×</code> 享 1% &rarr; 超過 <code>20× B_norm</code> 封頂 0%。
                  </div>
                </div>
              </details>
              <p className="text-zinc-400">
                • <strong>每日補給 (DAILY SUPPLY)</strong>：每天可於「抽 1 個道具」或「+1 PP」之間二選一。<strong>PROP BELT 上限 5 格</strong>（道具、生效中的 P01/P04/P05/P09 與監控中的 P10 皆佔格，不可手動丟棄），滿格時僅可領取 +1 PP。
              </p>
              <div className="text-amber-400 font-bold uppercase tracking-wider pt-1">
                02. VIP LEVEL
              </div>
              <p className="text-zinc-400">
                • <strong>升級費用</strong>：<code>$12,500 × VIP²</code>。升級時自動套用並消耗所有 P06 折價券，成功後獲得 <strong>+1 TP &amp; +1 PP</strong>。
              </p>
            </div>
          )}

          {currentView === 'ARENA' && (
            <div className="space-y-3">
              <div className="text-emerald-400 font-bold uppercase tracking-wider">
                01. LIVE MATCHES &amp; BETTING
              </div>
              <p className="text-zinc-400">
                • <strong>賠率機制</strong>：越熱門的選項賠率越保守、越冷門的賠率放大幅度越高；僅計算 90 分鐘正規時間（含傷停補時）賽果。
              </p>
              <p className="text-zinc-400">
                • <strong>Starting XI 降賠</strong>：開賽前 <strong>75 分鐘</strong>內（首發公布階段）盤口賠率會自動下調，提早下注可鎖定原價（<strong>MYSTERY BOX</strong> 豁免）。
              </p>
              <p className="text-zinc-400">
                • <strong>防套利與鎖盤</strong>：同場賽事僅能押單一方向（可同方向加注，但盲盒抽中的場次不可手動加注）；開賽即鎖盤。
              </p>
              <p className="text-zinc-400">
                • <strong>富人稅與 BLOOD MOON</strong>：VIP 1~4 免稅；VIP 5+ 贏單抽 <strong>1% ~ 10%</strong> 富人稅。<strong>BLOOD MOON 期間</strong>：全服 0% 免稅、輸單退水 20%、All-in 享暴擊賠率（淨利 ×2.2）！
              </p>
              <details className="bg-black/40 border border-white/10 px-2.5 py-1.5 text-[10px] text-zinc-400">
                <summary className="cursor-pointer text-zinc-300 font-semibold select-none">
                  查看計算公式
                </summary>
                <div className="pt-1.5 space-y-1">
                  <div>
                    基礎賠率：<code>1 + 1.05 × (Raw − 1)^1.18</code>（Starting XI 階段淨利 ×0.80 並收斂高倍冷門，下限 <code>1.01x</code>）。
                  </div>
                  <div>
                    富人稅率（VIP 5+）：<code>clamp(-2 + 3 × √(VIP − 4), 1%, 10%)</code>。
                  </div>
                </div>
              </details>
              <div className="text-amber-400 font-bold uppercase tracking-wider pt-1">
                02. MYSTERY BOX (VIP 5+)
              </div>
              <p className="text-zinc-400">
                • VIP 5 起解鎖，每日限開 <code>min(5, VIP − 4)</code> 次（07:00 HKT 重置），單次費用 <strong><code>$5,000 × VIP</code></strong>（連勝滿 7 天為 <strong><code>$10,000 × VIP</code></strong>）。
              </p>
              <p className="text-zinc-400">
                • 隨機狙擊一場未下注且未套用 P08 之賽事並賦予 <strong>1.5x ~ 5.0x</strong> 賠率（BLOOD MOON 保底 <strong>3.0x ~ 7.0x</strong>）；不可與 P08 併用。
              </p>
            </div>
          )}

          {currentView === 'TREES' && (
            <div className="space-y-3">
              <div className="text-emerald-400 font-bold uppercase tracking-wider">
                01. TALENT TREE (TP)
              </div>
              <p className="text-zinc-400">
                • 消耗 1 TP 可對單一屬性選擇 <strong>+1.5%（從 Redraw 扣 1.5%）</strong> 或 <strong>−2.0%（補回 Redraw 2.0%）</strong>。
              </p>
              <p className="text-zinc-400">
                • <strong>邊界限制</strong>：Jackpot 範圍 <code>1.0% ~ 5.0%</code>；Normal / Lucky / Unlucky / Redraw 皆須 <strong>&gt; 5.0%</strong>（Redraw 上限 <code>15.0%</code>）。
              </p>
              <div className="text-cyan-400 font-bold uppercase tracking-wider pt-1">
                02. PROP TREE (PP)
              </div>
              <p className="text-zinc-400">
                • 消耗 1 PP 可將任一道具掉落率 <strong>+1%</strong>、另一道具 <strong>−1%</strong>（總和維持 100%）。抽道具時品質機率固定為 <strong>Weaker 85% / Greater 15%</strong>。
              </p>
            </div>
          )}

          <div className="pt-3 border-t border-white/15 space-y-2.5">
            <div className="text-cyan-400 font-bold uppercase tracking-wider">
              PROPS GUIDE (P01 ~ P10)
            </div>
            <div className="space-y-2">
              {STATIC_PROPS_CODEX.map((p) => (
                <div
                  key={p.code}
                  className="bg-black/60 border border-white/10 p-2.5 space-y-1 text-[10px]"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-zinc-100">
                      {p.code} {p.name}
                    </span>
                    <span className="text-[9px] text-zinc-500">{p.bounds}</span>
                  </div>
                  <div className="text-cyan-300/90">
                    <strong>Weaker (85%):</strong> {p.wkr}
                  </div>
                  <div className="text-amber-300/90">
                    <strong>Greater (15%):</strong> {p.grt}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
