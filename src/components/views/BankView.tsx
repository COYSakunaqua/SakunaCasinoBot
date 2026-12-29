// src/components/views/BankView.tsx
'use client';

import React, { useState, useEffect } from 'react';
import { useStore } from '@/store/useStore';
import { DebouncedButton } from '@/components/DebouncedButton';
import { PropItem, PendingEffect } from '@/types/casino';
import { getChoiceLabel } from '@/utils/matchLabels';

export const BankView: React.FC = () => {
  const {
    user,
    inventory,
    pendingEffects,
    activeBuffs,
    targetablePlayers,
    matches,
    myBets,
    spyResultModal,
    closeSpyModal,
    claimDaily,
    claimDailySupply,
    upgradeVip,
    useProp,
  } = useStore();

  const [selectedPropUid, setSelectedPropUid] = useState<string | null>(null);
  const selectedProp = inventory.find((i) => i.item_uid === selectedPropUid) ?? null;
  const [targetUsername, setTargetUsername] = useState<string>('');
  const [delayHours, setDelayHours] = useState<number>(0);
  const [targetEventId, setTargetEventId] = useState<string>('');
  const [nowMs, setNowMs] = useState<number>(Date.now());

  useEffect(() => {
    const timer = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  const activeEffectSlots: PendingEffect[] = pendingEffects.filter((eff) => {
    if (eff.effect_type === 'P04_CAPSULE' || eff.effect_type === 'P05_HEIST') return true;
    if (eff.effect_type === 'P01_LEECH') {
      return eff.expires_at ? new Date(eff.expires_at).getTime() > nowMs : true;
    }
    return false;
  });

  const isTaxFreeActive = Boolean(
    activeBuffs?.tax_free_until && new Date(activeBuffs.tax_free_until).getTime() > nowMs
  );

  // 【終極硬核 5 格限制】：背包道具 (含持續監控至 07:00 HKT 的 P10) + P04/P05/P01 + P09 免稅金牌
  const totalUsedSlots =
    inventory.length + activeEffectSlots.length + (isTaxFreeActive ? 1 : 0);
  const isBeltFull = totalUsedSlots >= 5;

  const nowSec = Math.floor(nowMs / 1000);
  const mysteryLockedEvents = new Set(
    (myBets || [])
      .filter((b) => b.status === 'pending' && b.is_mystery_box && b.event_id)
      .map((b) => String(b.event_id))
  );
  const pendingBetEvents = new Set(
    (myBets || [])
      .filter((b) => b.status === 'pending' && !b.is_mystery_box && b.event_id)
      .map((b) => String(b.event_id))
  );

  const todayHkt = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Hong_Kong',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date());

  const isClaimedToday = user?.last_claim === todayHkt;
  const lastSupplyClaim =
    (user as any)?.last_supply_claim || (activeBuffs as any)?.last_supply_claim || null;
  const isSupplyClaimedToday = lastSupplyClaim === todayHkt;

  const formatCountdown = (isoStr?: string | null) => {
    if (!isoStr) return '00:00';
    const targetMs = new Date(isoStr).getTime();
    const diffSec = Math.max(0, Math.floor((targetMs - nowMs) / 1000));
    if (diffSec <= 0) return '00:00';
    const hrs = String(Math.floor(diffSec / 3600)).padStart(2, '0');
    const mins = String(Math.floor((diffSec % 3600) / 60)).padStart(2, '0');
    const secs = String(diffSec % 60).padStart(2, '0');
    return diffSec >= 3600 ? `${hrs}h:${mins}m` : `${mins}m:${secs}s`;
  };

  type BeltSlot =
    | { type: 'PROP'; data: PropItem }
    | { type: 'EFFECT'; data: PendingEffect }
    | { type: 'SHIELD'; until: string }
    | { type: 'EMPTY' };

  const slots: BeltSlot[] = [];
  inventory.forEach((item) => {
    if (slots.length < 5) slots.push({ type: 'PROP', data: item });
  });
  activeEffectSlots.forEach((eff) => {
    if (slots.length < 5) slots.push({ type: 'EFFECT', data: eff });
  });
  if (isTaxFreeActive && activeBuffs.tax_free_until && slots.length < 5) {
    slots.push({ type: 'SHIELD', until: activeBuffs.tax_free_until });
  }
  while (slots.length < 5) {
    slots.push({ type: 'EMPTY' });
  }

  const streakNum = user?.streak ?? 0;
  const vipNum = user?.vip ?? 1;
  const nextCost = user?.next_upgrade_cost ?? 12500;
  const discountPct = user?.upgrade_discount_pct ?? 0;
  const bankAmount = user?.bank ?? 0;
  const incomeAmount = user?.income ?? 0;
  const outcomeAmount = user?.outcome ?? 0;
  const netAmount = user?.net ?? 0;

  const upgradeProgressPct =
    nextCost <= 0 ? 100 : Math.min(100, Math.floor((bankAmount / nextCost) * 100));

  return (
    <main className="flex-1 overflow-y-auto pb-24 space-y-4 p-4">
      {/* 1. DAILY PROTOCOL (Top - Separated Funds Sync & Tactical Supply) */}
      <section className="bg-black/40 backdrop-blur-md border border-white/10 rounded-none p-4 space-y-4 transition-all">
        <div className="flex items-center justify-between border-b border-white/5 pb-2.5">
          <div className="flex items-center space-x-2">
            <span className="relative flex h-2 w-2">
              <span className="status-pulse absolute inline-flex h-full w-full bg-emerald-400 opacity-75"></span>
              <span className="relative inline-flex h-2 w-2 bg-emerald-500"></span>
            </span>
            <span className="text-[10px] uppercase tracking-[0.2em] text-zinc-400 font-mono font-medium">
              DAILY CHECK-IN
            </span>
          </div>
          <div className="px-2 py-0.5 border border-white/15 bg-white/5 text-[9px] font-mono text-emerald-300/90 tracking-widest uppercase">
            STREAK {streakNum}D
          </div>
        </div>

        {/* 1A. 獨立每日簽到領錢按鈕 */}
        <DebouncedButton
          disabled={isClaimedToday}
          onAsyncClick={() => claimDaily()}
          className={`w-full py-3 px-4 bg-white/5 border border-white/20 border-l-2 ${
            isClaimedToday ? 'border-l-zinc-600' : 'border-l-emerald-500'
          } text-zinc-100 font-mono text-xs tracking-[0.15em] uppercase font-bold hover:bg-white/10 transition-all text-left flex items-center justify-between group rounded-none`}
        >
          <span>{isClaimedToday ? 'CLAIMED TODAY' : 'CLAIM DAILY'}</span>
          <span
            className={`text-[10px] font-mono ${
              isClaimedToday ? 'text-zinc-500' : 'text-emerald-400 group-hover:translate-x-0.5'
            } transition-transform`}
          >
            {isClaimedToday ? 'RESET 00:00' : 'CLAIM >>'}
          </span>
        </DebouncedButton>

        {/* 1B. 獨立每日戰術補給二選一 (直接點擊即領取，與領錢互不綁定) */}
        <div className="pt-2 border-t border-white/5">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[9px] uppercase tracking-[0.2em] text-zinc-500 font-mono">
              DAILY SUPPLY
            </span>
            <span
              className={`text-[9px] uppercase tracking-wider font-mono ${
                isSupplyClaimedToday ? 'text-zinc-500' : 'text-amber-500/80'
              }`}
            >
              {isSupplyClaimedToday ? '✓ CLAIMED TODAY' : 'Pick 1 per day'}
            </span>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <DebouncedButton
              disabled={isSupplyClaimedToday || isBeltFull}
              onAsyncClick={() => claimDailySupply('draw_prop')}
              className={`py-2.5 px-3 font-mono text-xs border text-center tracking-wider transition-colors rounded-none focus:outline-none ${
                isSupplyClaimedToday
                  ? 'bg-white/[0.02] text-zinc-600 border-white/5 cursor-not-allowed'
                  : isBeltFull
                  ? 'bg-rose-950/20 text-rose-500/60 border-rose-500/20 cursor-not-allowed'
                  : 'bg-cyan-500/10 text-cyan-300 border-cyan-500/30 hover:bg-cyan-500/20 font-semibold'
              }`}
            >
              {isSupplyClaimedToday
                ? 'CLAIMED'
                : isBeltFull
                ? 'BELT FULL (5/5)'
                : 'DRAW PROP'}
            </DebouncedButton>

            <DebouncedButton
              disabled={isSupplyClaimedToday}
              onAsyncClick={() => claimDailySupply('prop_point')}
              className={`py-2.5 px-3 font-mono text-xs border text-center tracking-wider transition-colors rounded-none focus:outline-none ${
                isSupplyClaimedToday
                  ? 'bg-white/[0.02] text-zinc-600 border-white/5 cursor-not-allowed'
                  : 'bg-amber-500/10 text-amber-300 border-amber-500/30 hover:bg-amber-500/20 font-semibold'
              }`}
            >
              {isSupplyClaimedToday ? 'CLAIMED' : '+1 PP'}
            </DebouncedButton>
          </div>
        </div>
      </section>

      {/* 2. CLEARANCE LEVEL (Middle-Top) */}
      <section className="bg-black/40 backdrop-blur-md border border-white/10 rounded-none p-4 space-y-3.5">
        <div className="flex items-center justify-between">
          <span className="text-[10px] uppercase tracking-[0.2em] text-zinc-500 font-mono font-medium">
            VIP LEVEL
          </span>
          <span className="text-[9px] font-mono text-zinc-400">
            TP: {user?.talent_points ?? 0} | PP: {user?.prop_points ?? 0}
          </span>
        </div>

        <div className="py-1">
          <div className="text-3xl font-extrabold tracking-tight text-zinc-100 font-mono flex items-baseline justify-between">
            <span>VIP {vipNum}</span>
            <span className="text-xs text-zinc-500 font-normal font-mono">
              {upgradeProgressPct}% READY
            </span>
          </div>
          <div className="mt-1.5 w-full bg-white/5 h-1 border border-white/5">
            <div
              className="bg-emerald-500 h-full transition-all duration-500"
              style={{ width: `${upgradeProgressPct}%` }}
            ></div>
          </div>
        </div>

        <DebouncedButton
          disabled={bankAmount < nextCost}
          onAsyncClick={() => upgradeVip()}
          className="w-full py-2.5 px-3 bg-white/5 border border-white/20 hover:bg-white/10 transition-colors text-zinc-200 font-mono text-xs tracking-wider uppercase font-semibold text-center rounded-none"
        >
          UPGRADE TO VIP {vipNum + 1} ($ {nextCost.toLocaleString()})
        </DebouncedButton>

        {discountPct > 0 && (
          <div className="text-amber-500/80 font-mono text-xs tracking-wide flex items-center space-x-1.5 pt-0.5">
            <span className="text-amber-500">&gt;&gt;</span>
            <span>P06 DISCOUNT: -{discountPct}% ACTIVE</span>
          </div>
        )}
      </section>

      {/* 3. FINANCIAL LEDGER - WEEKLY RESET MONDAY 07:00 HKT (Middle-Bottom) */}
      <section className="bg-black/40 backdrop-blur-md border border-white/10 rounded-none p-4 space-y-3">
        <div className="flex items-center justify-between border-b border-white/5 pb-2">
          <span className="text-[10px] uppercase tracking-[0.2em] text-zinc-500 font-mono font-medium">
            WEEKLY LEDGER
          </span>
          <span className="text-[9px] font-mono text-zinc-500 tracking-wider">
            RESET MON 07:00 HKT
          </span>
        </div>

        <div className="space-y-2 pt-1 font-mono text-xs">
          <div className="flex items-center justify-between">
            <span className="text-[10px] uppercase tracking-[0.2em] text-zinc-500">
              INCOME
            </span>
            <span className="font-mono text-emerald-400 font-medium tracking-wide">
              + $ {incomeAmount.toLocaleString()}
            </span>
          </div>

          <div className="flex items-center justify-between">
            <span className="text-[10px] uppercase tracking-[0.2em] text-zinc-500">
              OUTCOME
            </span>
            <span className="font-mono text-rose-400 font-medium tracking-wide">
              - $ {outcomeAmount.toLocaleString()}
            </span>
          </div>

          <hr className="border-t border-dashed border-white/20 my-3" />

          <div className="flex items-center justify-between">
            <span className="text-[10px] uppercase tracking-[0.2em] text-zinc-400 font-semibold">
              WEEKLY NET
            </span>
            <span
              className={`font-mono font-bold tracking-wide ${
                netAmount >= 0 ? 'text-emerald-300' : 'text-rose-400'
              }`}
            >
              {netAmount >= 0 ? '+ ' : '- '}$ {Math.abs(netAmount).toLocaleString()}
            </span>
          </div>
        </div>

        <div className="bg-black/60 p-3 mt-3 border border-white/5 rounded-none flex items-center justify-between">
          <span className="text-[10px] uppercase tracking-[0.2em] text-zinc-500 font-mono font-medium">
            TOTAL BANK
          </span>
          <span className="font-mono text-xl font-bold text-zinc-100 tracking-tight">
            $ {bankAmount.toLocaleString()}
          </span>
        </div>
      </section>

      {/* 4. TACTICAL INVENTORY (Bottom - Zero Discard, P10 Live Watch Till 07:00 HKT!) */}
      <section className="bg-black/40 backdrop-blur-md border border-white/10 rounded-none p-4 space-y-3">
        <div className="flex items-center justify-between">
          <span className="text-[10px] uppercase tracking-[0.2em] text-zinc-500 font-mono font-medium">
            PROP BELT ({totalUsedSlots}/5)
          </span>
        </div>

        <div className="grid grid-cols-5 gap-2 pt-1">
          {slots.map((slot, index) => {
            if (slot.type === 'PROP') {
              const item = slot.data;
              const isGreater = item.tier === 'greater';
              const isSelected = selectedProp?.item_uid === item.item_uid;
              const isP07Ignite = item.prop_code === 'P07' && streakNum < 7;
              const isP10ActiveLink =
                item.prop_code === 'P10' && (item.spied_targets?.length ?? 0) > 0;

              return (
                <button
                  key={item.item_uid}
                  type="button"
                  onClick={() => {
                    setSelectedPropUid(isSelected ? null : item.item_uid);
                    setDelayHours(0);
                    setTargetUsername('');
                    setTargetEventId('');
                  }}
                  className={`aspect-square border ${
                    isSelected ? 'border-white bg-white/15' : 'border-white/10'
                  } ${
                    isP10ActiveLink ? 'bg-cyan-950/30' : 'bg-white/5'
                  } border-l-2 ${
                    isGreater ? 'border-l-amber-500' : 'border-l-cyan-500'
                  } p-1.5 flex flex-col justify-between rounded-none text-left hover:bg-white/10 transition-colors`}
                >
                  <div className="flex items-center justify-between">
                    <span
                      className={`text-[9px] font-mono font-semibold leading-none ${
                        isGreater ? 'text-amber-400/90' : 'text-cyan-400/90'
                      }`}
                    >
                      {item.prop_code}
                    </span>
                    {isP10ActiveLink && (
                      <span className="w-1.5 h-1.5 bg-cyan-400 status-pulse"></span>
                    )}
                  </div>

                  {isP07Ignite ? (
                    <div className="flex items-center justify-center text-cyan-400">
                      <svg className="w-3.5 h-3.5" viewBox="0 0 24 24" fill="currentColor">
                        <path d="M12 23c-4.97 0-9-3.8-9-8.5 0-3.52 2.37-6.53 4-8.5.63-.76 1.83-.55 2.14.41.34 1.05.97 2.09 1.86 2.09.78 0 1.34-.69 1.25-1.5-.15-1.34.61-2.6 1.8-3.08 1.15-.46 2.45.05 3.05 1.08 1.63 2.82 3.9 6.26 3.9 9.5 0 4.7-4.03 8.5-9 8.5z" />
                      </svg>
                    </div>
                  ) : isP10ActiveLink ? (
                    <span className="text-center font-mono text-[8px] font-bold text-cyan-300 leading-none w-full">
                      {formatCountdown(item.expires_at_0700)}
                    </span>
                  ) : (
                    <span className="text-center font-mono text-[10px] font-bold text-zinc-100 leading-none w-full">
                      {isGreater ? 'GRT' : 'WKR'}
                    </span>
                  )}

                  <div
                    className={`h-0.5 w-full ${
                      isP10ActiveLink
                        ? 'bg-cyan-400 status-pulse'
                        : isGreater
                        ? 'bg-amber-500/40'
                        : 'bg-cyan-500/40'
                    }`}
                  ></div>
                </button>
              );
            }

            if (slot.type === 'EFFECT') {
              const eff = slot.data;
              const isLeech = eff.effect_type === 'P01_LEECH';
              const codeLabel =
                eff.effect_type === 'P04_CAPSULE'
                  ? 'P04'
                  : eff.effect_type === 'P05_HEIST'
                  ? 'P05'
                  : 'P01';
              const targetIso = isLeech ? eff.expires_at : eff.matures_at;

              return (
                <div
                  key={`eff-${eff.effect_id}`}
                  className="aspect-square bg-rose-500/10 border border-rose-500/30 border-l-2 border-l-rose-500 p-1.5 flex flex-col justify-between rounded-none"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-[9px] font-mono font-semibold text-rose-400 leading-none">
                      {codeLabel}
                    </span>
                    <span className="text-[8px] font-mono text-rose-300">
                      {Math.round(eff.rate * 100)}%
                    </span>
                  </div>
                  <div className="text-center font-mono text-[9px] font-bold text-rose-200 leading-none flex items-center justify-center">
                    {formatCountdown(targetIso)}
                  </div>
                  <div className="h-0.5 w-full bg-rose-500 status-pulse"></div>
                </div>
              );
            }

            if (slot.type === 'SHIELD') {
              return (
                <div
                  key="shield-p09"
                  className="aspect-square bg-emerald-500/10 border border-emerald-500/30 border-l-2 border-l-emerald-500 p-1.5 flex flex-col justify-between rounded-none"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-[9px] font-mono font-semibold text-emerald-400 leading-none">
                      P09
                    </span>
                    <span className="text-[8px] font-mono text-emerald-300">0%TX</span>
                  </div>
                  <div className="text-center font-mono text-[9px] font-bold text-emerald-200 leading-none flex items-center justify-center">
                    {formatCountdown(slot.until)}
                  </div>
                  <div className="h-0.5 w-full bg-emerald-500 status-pulse"></div>
                </div>
              );
            }

            return (
              <div
                key={`empty-${index}`}
                className="aspect-square border border-dashed border-white/10 bg-transparent p-1.5 flex flex-col items-center justify-center rounded-none"
              >
                <span className="font-mono text-[9px] text-zinc-700 tracking-wider font-semibold">
                  EMPTY
                </span>
              </div>
            );
          })}
        </div>

        {/* Tactical Execution Drawer (點擊道具時展開 — 無手動丟棄按鈕！) */}
        {selectedProp && (
          <div className="mt-3 p-3 bg-black/80 border border-white/15 border-l-2 border-l-emerald-500 space-y-3 font-mono">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold text-zinc-100">
                {selectedProp.prop_code} {selectedProp.display_name}
              </span>
              <button
                type="button"
                onClick={() => setSelectedPropUid(null)}
                className="text-[10px] text-zinc-500 hover:text-zinc-300"
              >
                ✕
              </button>
            </div>
            <p className="text-[11px] text-zinc-400 leading-relaxed">
              {selectedProp.effect_description}
            </p>

            {/* 若為 P10 且已有鎖定監控中的目標：提供一鍵即時重看按鈕 */}
            {selectedProp.prop_code === 'P10' &&
              (selectedProp.spied_targets?.length ?? 0) > 0 && (
                <div className="space-y-1.5 border border-cyan-500/30 bg-cyan-950/20 p-2">
                  <div className="flex items-center justify-between text-[9px] text-cyan-400">
                    <span>SPYING (UNTIL 07:00 HKT)</span>
                    <span>{formatCountdown(selectedProp.expires_at_0700)}</span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {selectedProp.spied_targets!.map((tName) => (
                      <DebouncedButton
                        key={tName}
                        onAsyncClick={async () => {
                          await useProp({
                            item_uid: selectedProp.item_uid,
                            target_username: tName,
                          });
                        }}
                        className="px-2.5 py-1.5 bg-cyan-500/20 border border-cyan-400 text-cyan-200 text-[10px] font-bold hover:bg-cyan-500/30"
                      >
                        👁️ VIEW {tName}
                      </DebouncedButton>
                    ))}
                  </div>
                </div>
              )}

            {/* P01 寄生契約 或 尚有新鎖定名額的 P10：選擇目標玩家 */}
            {(selectedProp.prop_code === 'P01' ||
              (selectedProp.prop_code === 'P10' &&
                (selectedProp.spied_targets?.length ?? 0) <
                  (selectedProp.tier === 'greater' ? 2 : 1))) && (
              <div className="space-y-1">
                <label className="text-[9px] uppercase tracking-widest text-zinc-500">
                  TARGET PLAYER
                </label>
                <select
                  value={targetUsername}
                  onChange={(e) => setTargetUsername(e.target.value)}
                  className="w-full bg-zinc-900 border border-white/20 text-xs text-zinc-100 p-2 rounded-none focus:outline-none"
                >
                  <option value="">-- SELECT PLAYER --</option>
                  {targetablePlayers
                    .filter((p) => p.username !== user?.username)
                    .map((p) => (
                      <option key={p.username} value={p.username}>
                        {p.username} (VIP {p.vip})
                      </option>
                    ))}
                </select>
              </div>
            )}

            {(selectedProp.prop_code === 'P04' || selectedProp.prop_code === 'P05') && (
              <div className="space-y-1">
                <label className="text-[9px] uppercase tracking-widest text-zinc-500">
                  DELAY
                </label>
                <div className="grid grid-cols-3 gap-1.5">
                  {(selectedProp.prop_code === 'P04' && selectedProp.tier === 'greater'
                    ? [0, 12, 24]
                    : [0, 24, 48]
                  ).map((hr) => (
                    <button
                      key={hr}
                      type="button"
                      onClick={() => setDelayHours(hr)}
                      className={`py-1.5 text-[10px] border ${
                        delayHours === hr
                          ? 'bg-white/15 border-white text-white font-bold'
                          : 'bg-white/5 border-white/10 text-zinc-400'
                      }`}
                    >
                      {hr === 0 ? 'NOW (0H)' : `+${hr} HOURS`}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {selectedProp.prop_code === 'P08' && (
              <div className="text-[10px] text-amber-300/90 bg-amber-500/10 border border-amber-500/25 px-2 py-1 leading-snug">
                ⚠ P08 不可與 MYSTERY BOX 併用（盲盒場次已排除，強化後亦不會被盲盒抽中）
              </div>
            )}

            {selectedProp.prop_code === 'P08' && selectedProp.tier === 'greater' && (
              <div className="space-y-1">
                <label className="text-[9px] uppercase tracking-widest text-zinc-500">
                  TARGET MATCH
                </label>
                <select
                  value={targetEventId}
                  onChange={(e) => setTargetEventId(e.target.value)}
                  className="w-full bg-zinc-900 border border-white/20 text-xs text-zinc-100 p-2 rounded-none focus:outline-none"
                >
                  <option value="">-- SELECT MATCH --</option>
                  {matches
                    .filter(
                      (m) =>
                        !m.is_p08_boosted &&
                        (m.commence_time == null || m.commence_time > nowSec) &&
                        !mysteryLockedEvents.has(String(m.event_id))
                    )
                    .map((m) => (
                      <option key={m.event_id} value={String(m.event_id)}>
                        [{m.league}] {m.clean_title || m.title}
                        {pendingBetEvents.has(String(m.event_id)) ? ' (已下注)' : ''}
                      </option>
                    ))}
                </select>
              </div>
            )}

            {/* 若不是已滿額的 P10，顯示主執行按鈕 */}
            {!(
              selectedProp.prop_code === 'P10' &&
              (selectedProp.spied_targets?.length ?? 0) >=
                (selectedProp.tier === 'greater' ? 2 : 1)
            ) && (
              <DebouncedButton
                onAsyncClick={async () => {
                  const res = await useProp({
                    item_uid: selectedProp.item_uid,
                    target_username: targetUsername || undefined,
                    delay_hours: delayHours,
                    event_id: targetEventId || undefined,
                  });
                  setDelayHours(0);
                  setTargetUsername('');
                  setTargetEventId('');
                  if (res && selectedProp.prop_code !== 'P10') {
                    setSelectedPropUid(null);
                  }
                }}
                className="w-full py-2 bg-emerald-500/20 border border-emerald-500/50 text-emerald-300 text-xs uppercase tracking-widest font-bold hover:bg-emerald-500/30"
              >
                {selectedProp.prop_code === 'P10' ? 'LOCK TARGET >>' : 'USE PROP'}
              </DebouncedButton>
            )}
          </div>
        )}

        {/* P10 Spy Glass Live Intercept Modal */}
        {spyResultModal && (
          <div className="mt-3 p-3 bg-zinc-900 border border-cyan-500/50 space-y-2 font-mono text-xs">
            <div className="flex items-center justify-between border-b border-white/10 pb-1.5">
              <span className="text-cyan-400 font-bold">
                SPY FEED: {spyResultModal.target_username} (VIP {spyResultModal.target_vip})
              </span>
              <button
                type="button"
                onClick={closeSpyModal}
                className="text-[10px] text-zinc-400 hover:text-white"
              >
                ✕
              </button>
            </div>
            {spyResultModal.target_active_bets.length === 0 ? (
              <p className="text-[11px] text-zinc-500">NO PENDING BETS.</p>
            ) : (
              <div className="space-y-1.5">
                {spyResultModal.target_active_bets.map((b: any) => (
                  <div
                    key={b.bet_id}
                    className="p-2 bg-black/60 border border-white/10 flex items-center justify-between gap-2 text-[11px]"
                  >
                    <span className="truncate">
                      {b.event_title || `EVENT #${b.event_id}`} | PICK: <strong className="text-white">{getChoiceLabel(b.event_title, b.choice)}</strong>
                    </span>
                    <span className="text-emerald-400 shrink-0">
                      ${Number(b.amount).toLocaleString()} @ {b.locked_odds}x
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </section>
    </main>
  );
};