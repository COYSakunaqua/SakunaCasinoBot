// src/components/TacticalManualModal.tsx
'use client';

import React from 'react';
import { useStore } from '@/store/useStore';

const STATIC_PROPS_CODEX = [
  {
    code: 'P01',
    name: 'Parasite Contract (寄生抽成契約)',
    bounds: '2% ~ 9% (Base 5%)',
    wkr: '奪取指定玩家未來 24h 下注贏單總派彩的 20% (扣稅前吸血，佔用 1 格槽位)',
    grt: '奪取指定玩家未來 24h 下注贏單總派彩的 40% (扣稅前吸血，佔用 1 格槽位)',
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
    name: 'Tome of Talent (天賦之書)',
    bounds: '4% ~ 14% (Base 8%)',
    wkr: '立即獲得 +1 點 RNG 天賦點數 (TP)',
    grt: '立即獲得 +2 點 RNG 天賦點數 (TP)',
  },
  {
    code: 'P04',
    name: 'Time Capsule (時間複利膠囊)',
    bounds: '3% ~ 12% (Base 7%)',
    wkr: '自選：立即領取當前存款 2% / 24h 後結算 4% / 48h 後結算 8% (計息本金上限 20×B_norm，佔用 1 格槽位)',
    grt: '自選：立即領取當前存款 2% / 12h 後結算 4% / 24h 後結算 8% (計息本金上限 20×B_norm，佔用 1 格槽位)',
  },
  {
    code: 'P05',
    name: 'Treasury Heist (國庫劫掠令)',
    bounds: '4% ~ 15% (Base 9%)',
    wkr: '自選：立即偷取國庫 5% / 24h 後偷 10% / 48h 後偷 15% (佔用 1 格槽位)',
    grt: '自選：立即偷取國庫 10% / 24h 後偷 15% / 48h 後偷 20% (佔用 1 格槽位)',
  },
  {
    code: 'P06',
    name: 'VIP Discount Coupon (階級折價券)',
    bounds: '3% ~ 11% (Base 6%)',
    wkr: '下次 VIP 升級費減免 8% (VIP<=10) / 4% (VIP>10)，無上限疊加',
    grt: '下次 VIP 升級費減免 16% (VIP<=10) / 8% (VIP>10)，無上限疊加',
  },
  {
    code: 'P07',
    name: 'Dynamic Relic (連勝火種 / 增殖箱)',
    bounds: '6% ~ 22% (Base 14%)',
    wkr: '未滿 7 天連勝：立即將連勝拉滿至 7 天！｜已滿 7 天：隨機抽 1 個 Weaker 道具',
    grt: '未滿 7 天連勝：立即將連勝拉滿至 7 天！｜已滿 7 天：隨機抽 1 個 Greater 道具',
  },
  {
    code: 'P08',
    name: 'Odds Amplifier x1.5 (單場賠率增幅卡)',
    bounds: '3% ~ 11% (Base 6%)',
    wkr: '隨機單場未強化賽事之全選項總賠率 x1.5 (可配盲盒，血月期間禁用)',
    grt: '自選單場未強化賽事之全選項總賠率 x1.5 (可配盲盒，血月期間禁用)',
  },
  {
    code: 'P09',
    name: 'Tax Shield (免稅金牌)',
    bounds: '8% ~ 28% (Base 20%)',
    wkr: '未來 24 小時內所有贏單派彩 0% 免稅 (生效期間佔用 1 格槽位)',
    grt: '未來 48 小時內所有贏單派彩 0% 免稅 (生效期間佔用 1 格槽位)',
  },
  {
    code: 'P10',
    name: 'Spy Glass (情報窺探鏡)',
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
              // TACTICAL_MANUAL [{currentView}]
            </span>
          </div>
          <button
            type="button"
            onClick={() => setManualOpen(false)}
            className="px-2 py-0.5 bg-white/5 hover:bg-white/15 border border-white/15 text-[10px] text-zinc-300"
          >
            [CLOSE X]
          </button>
        </div>

        <div className="p-4 overflow-y-auto space-y-4 text-[11px] text-zinc-300 leading-relaxed">
          {currentView === 'RANK' && (
            <div className="space-y-3">
              <div className="text-emerald-400 font-bold uppercase tracking-wider">
                &gt;&gt; 01. WEEKLY CHAMPIONSHIP (MON 07:00 HKT)
              </div>
              <p className="text-zinc-400">
                • <strong>參賽門檻</strong>：僅計算本週一 07:00 HKT 起算的「純賭球收支 (Betting Net = 贏單派彩 - 下注/盲盒本金)」，不含簽到、退水與 P01 吸血。本週純賭球淨利必須 <strong>&gt; $0</strong> 始具領獎資格 (設合格總人數為 <strong>N</strong>)。
              </p>
              <p className="text-zinc-400">
                • <strong>反壟斷加權公式 (Option B)</strong>：積分 = <code>Weekly Betting Net / (VIP²)</code>，徹底打破高 VIP 大戶本金壟斷。
              </p>
              <div className="bg-black/60 border border-amber-500/30 p-2.5 space-y-1 text-[10px]">
                <div className="text-amber-300 font-bold">// TOP_3_PODIUM_BOUNTIES:</div>
                <div>🥇 <strong>1st (Champ)</strong>: $10,000 × VIP × N + 10% 國庫分紅 + 隨機 Greater 道具 (滿5格強制轉 +2 PP) + 2 TP</div>
                <div>🥈 <strong>2nd (Runner-up)</strong>: $5,000 × VIP × N + 隨機 Weaker 道具 (滿5格強制轉 +1 PP) + 1 TP</div>
                <div>🥉 <strong>3rd (2nd Runner-up)</strong>: $2,500 × VIP × N + 隨機 (+1 PP 或 +1 TP)</div>
              </div>
              <div className="text-rose-400 font-bold uppercase tracking-wider pt-1">
                &gt;&gt; 02. TREASURY &amp; BLOOD MOON RADAR
              </div>
              <p className="text-zinc-400">
                • 每日 07:00 HKT 結算時，若國庫累積富人稅達門檻 <code>min(500k, 10k × FeverCount²)</code> 且待開賽事 &ge; 5 場（或有人吹響 P02 血月號角），將強制點燃 24 小時<strong>血月狂熱</strong>！
              </p>
              <p className="text-zinc-400">
                • <strong>代號修改限制</strong>：每位探員每週僅限修改 1 次公開代號 (每週一 07:00 HKT 重置額度)。
              </p>
            </div>
          )}

          {currentView === 'BANK' && (
            <div className="space-y-3">
              <div className="text-emerald-400 font-bold uppercase tracking-wider">
                &gt;&gt; 01. DAILY SYNC &amp; TIERED INTEREST
              </div>
              <p className="text-zinc-400">
                • <strong>方案 C 央行逆週期動態日薪</strong>：隨 VIP 階級平滑成長（連勝滿 <strong>7 天</strong>翻倍），並依「個人總資產（含未結算注單）／下一級升級費」自動調節（破產救濟最高 1.22x、囤幣巨鯨遞減至 0.60x）；再乘上 RNG 倍率 (Normal 0.9~1.1x / Lucky 1.5~2.0x / Unlucky 0.4~0.7x / Jackpot 20.0x；連續重抽 3 次後，第 4 次將 <code>redraw</code> 機率全數併入 <code>jackpot</code>！)。
              </p>
              <p className="text-zinc-400">
                • <strong>階梯活期息（反囤幣封頂）</strong>：簽到時自動以 <code>B_norm</code> 錨定分段計息（前 3× 享 5% &rarr; 接續 5× 享 3% &rarr; 接續 12× 享 1%，超過 <code>20× B_norm</code> 封頂 0% 不計息）。VIP 5+ 簽到時會自動觸發涓滴效應補助 VIP 1~3 玩家。
              </p>
              <p className="text-zinc-400">
                • <strong>每日二選一與硬核 5 格法則</strong>：簽到可選「抽 1 個道具」或「+1 道具點 (PP)」。注意：<strong>現有道具 + 生效中的 P01/P04/P05/P09 + 監控至 07:00 HKT 的 P10 全部佔用這 5 格空間，且無法手動丟棄！</strong>滿 5 格時強制只能拿 +1 PP。
              </p>
              <div className="text-amber-400 font-bold uppercase tracking-wider pt-1">
                &gt;&gt; 02. VIP CLEARANCE UPGRADE
              </div>
              <p className="text-zinc-400">
                • <strong>升級公式</strong>：<code>$12,500 × (VIP²)</code>。升級時會自動疊加並消耗背包內所有 P06 折價券，成功後獲得 <strong>+1 TP &amp; +1 PP</strong>。
              </p>
            </div>
          )}

          {currentView === 'ARENA' && (
            <div className="space-y-3">
              <div className="text-emerald-400 font-bold uppercase tracking-wider">
                &gt;&gt; 01. FORMULA A2 ODDS &amp; ANTI-ARBITRAGE
              </div>
              <p className="text-zinc-400">
                • <strong>配方 A2 強弱極端化賠率</strong>：<code>1 + 1.05 × (Raw - 1)^1.18</code>。壓縮無腦買超強熱門隊的蚊子肉，同時讓冷門弱隊賠率指數級飆升！僅計算常規 90 分鐘 (+傷停補時) 賽果。
              </p>
              <p className="text-zinc-400">
                • <strong>首發名單降賠機制（賽前 75 分鐘）</strong>：開賽前 1.25 小時（首發公布階段），盤口淨利將單段式下調 20% 並收斂高倍冷門紅利（下限 1.01x），P08 與血月 All-in 皆以此調整後基底疊加；<strong>提早於 75 分鐘前下注可鎖定原價</strong>，核動力盲盒維持原價豁免。
              </p>
              <p className="text-zinc-400">
                • <strong>防套利與鎖盤鐵律</strong>：同一場賽事僅能押注單一方向（允許同方向手動加注，但<strong>禁止對核動力盲盒場次手動加注</strong>）；且<strong>開賽時間一到即鎖盤</strong>，無法再下注或抽盲盒。
              </p>
              <p className="text-zinc-400">
                • <strong>富人稅與血月異象</strong>：VIP 1~4 免稅，VIP 5+ 贏單徵收 <code>-2 + 3 × sqrt(VIP - 4)%</code> 富人稅 (最高 10%)。<strong>血月期間：全服 0% 免稅、輸家退水 20%、All-in 享暴擊賠率加成！</strong>
              </p>
              <div className="text-amber-400 font-bold uppercase tracking-wider pt-1">
                &gt;&gt; 02. NUCLEAR MYSTERY SNIPER (VIP 5+)
              </div>
              <p className="text-zinc-400">
                • <strong>限額與售價</strong>：僅對 VIP 5+ 開放，每日限購 <code>min(5, VIP - 4)</code> 次（每日 <strong>07:00 HKT 自動重置</strong>）。售價為 $5,000 × VIP (連勝滿 7 天為 $10,000 × VIP)。隨機狙擊一場未下注賽事並賦予 <strong>1.5x ~ 5.0x</strong> 倍率 (血月保底 <strong>3.0x ~ 7.0x</strong>)，可疊加 P08 的 x1.5 強化！
              </p>
            </div>
          )}

          {currentView === 'TREES' && (
            <div className="space-y-3">
              <div className="text-emerald-400 font-bold uppercase tracking-wider">
                &gt;&gt; 01. RNG TALENT TREE (TP)
              </div>
              <p className="text-zinc-400">
                • 消耗 1 TP 可對目標屬性選擇 <strong>進攻 (+1.5% 目標 / -1.5% Redraw)</strong> 或 <strong>退守 (-2.0% 目標 / +2.0% Redraw)</strong>。
              </p>
              <p className="text-zinc-400">
                • <strong>5% 物理紅線</strong>：Jackpot 鎖定於 <code>1.0% ~ 5.0%</code>；其餘所有屬性 (Normal, Lucky, Unlucky, Redraw) 必須嚴格 <strong>&gt; 5.0%</strong> (Redraw 上限 15.0%)。
              </p>
              <div className="text-cyan-400 font-bold uppercase tracking-wider pt-1">
                &gt;&gt; 02. ARSENAL PROBABILITY TREE (PP)
              </div>
              <p className="text-zinc-400">
                • 消耗 1 PP 可將任一道具機率 <strong>+1%</strong>，並將另一道具機率 <strong>-1%</strong> (維持總和 100% 守恆)。每次抽道具時，固定有 <strong>85% 機率為 Weaker 品質、15% 機率為 Greater 頂階品質</strong>。
              </p>
            </div>
          )}

          <div className="pt-3 border-t border-white/15 space-y-2.5">
            <div className="text-cyan-400 font-bold uppercase tracking-wider">
              &gt;&gt; TACTICAL ARSENAL CODEX (P01 ~ P10)
            </div>
            <div className="space-y-2">
              {STATIC_PROPS_CODEX.map((p) => (
                <div
                  key={p.code}
                  className="bg-black/60 border border-white/10 p-2.5 space-y-1 text-[10px]"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-zinc-100">
                      [{p.code}] {p.name}
                    </span>
                    <span className="text-[9px] text-zinc-500">{p.bounds}</span>
                  </div>
                  <div className="text-cyan-300/90">
                    <strong>[WKR 85%]</strong>: {p.wkr}
                  </div>
                  <div className="text-amber-300/90">
                    <strong>[GRT 15%]</strong>: {p.grt}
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