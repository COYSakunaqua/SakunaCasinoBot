// src/components/views/TreesView.tsx
'use client';

import React, { useState, useEffect } from 'react';
import { useStore } from '@/store/useStore';
import { DebouncedButton } from '@/components/DebouncedButton';
import { PropItem, PendingEffect } from '@/types/casino';
import { getChoiceLabel } from '@/utils/matchLabels';

export const TreesView: React.FC = () => {
  const {
    user,
    activeTreeTab,
    setActiveTreeTab,
    setManualOpen,
    propProbabilities,
    propLimits,
    inventory,
    pendingEffects,
    activeBuffs,
    targetablePlayers,
    matches,
    myBets,
    spyResultModal,
    closeSpyModal,
    allocateTalent,
    allocatePropProbability,
    resetPropProbabilities,
    useProp,
  } = useStore();

  const [incProp, setIncProp] = useState<string>('P08');
  const [decProp, setDecProp] = useState<string>('P10');

  const [selectedPropUid, setSelectedPropUid] = useState<string | null>(null);
  const selectedProp = inventory.find((i) => i.item_uid === selectedPropUid) ?? null;
  const [targetUsername, setTargetUsername] = useState<string>('');
  const [delayHours, setDelayHours] = useState<number>(0);
  const [targetEventId, setTargetEventId] = useState<string>('');
  const [showResetConfirm, setShowResetConfirm] = useState<boolean>(false);
  const [nowMs, setNowMs] = useState<number>(Date.now());

  useEffect(() => {
    const timer = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  const tpCount = user?.talent_points ?? 0;
  const ppCount = user?.prop_points ?? 0;
  const talents = user?.rng_talents ?? {
    normal: 50.0,
    lucky: 25.0,
    unlucky: 15.0,
    jackpot: 1.0,
    redraw: 9.0,
  };

  const redrawRate = Number(talents.redraw ?? 9.0);

  const talentRows = [
    {
      key: 'jackpot' as const,
      label: 'JACKPOT',
      mult: '20.0x FIXED',
      val: Number(talents.jackpot ?? 1.0),
      rule: '1.0% ~ 5.0%',
      accent: 'border-l-amber-400 text-amber-300',
      canAggressive:
        tpCount >= 1 &&
        Number((talents.jackpot + 1.5).toFixed(2)) <= 5.0 &&
        Number((redrawRate - 1.5).toFixed(2)) > 5.0,
      canDefensive:
        tpCount >= 1 &&
        Number((talents.jackpot - 2.0).toFixed(2)) >= 1.0 &&
        Number((redrawRate + 2.0).toFixed(2)) <= 15.0,
    },
    {
      key: 'lucky' as const,
      label: 'LUCKY',
      mult: '1.5x ~ 2.0x',
      val: Number(talents.lucky ?? 25.0),
      rule: '> 5.0%',
      accent: 'border-l-emerald-400 text-emerald-300',
      canAggressive:
        tpCount >= 1 && Number((redrawRate - 1.5).toFixed(2)) > 5.0,
      canDefensive:
        tpCount >= 1 &&
        Number((talents.lucky - 2.0).toFixed(2)) > 5.0 &&
        Number((redrawRate + 2.0).toFixed(2)) <= 15.0,
    },
    {
      key: 'normal' as const,
      label: 'NORMAL',
      mult: '0.9x ~ 1.1x',
      val: Number(talents.normal ?? 50.0),
      rule: '> 5.0%',
      accent: 'border-l-zinc-400 text-zinc-200',
      canAggressive:
        tpCount >= 1 && Number((redrawRate - 1.5).toFixed(2)) > 5.0,
      canDefensive:
        tpCount >= 1 &&
        Number((talents.normal - 2.0).toFixed(2)) > 5.0 &&
        Number((redrawRate + 2.0).toFixed(2)) <= 15.0,
    },
    {
      key: 'unlucky' as const,
      label: 'UNLUCKY',
      mult: '0.4x ~ 0.7x',
      val: Number(talents.unlucky ?? 15.0),
      rule: '> 5.0%',
      accent: 'border-l-rose-500 text-rose-300',
      canAggressive:
        tpCount >= 1 && Number((redrawRate - 1.5).toFixed(2)) > 5.0,
      canDefensive:
        tpCount >= 1 &&
        Number((talents.unlucky - 2.0).toFixed(2)) > 5.0 &&
        Number((redrawRate + 2.0).toFixed(2)) <= 15.0,
    },
  ];

  const propCodes = [
    'P01',
    'P02',
    'P03',
    'P04',
    'P05',
    'P06',
    'P07',
    'P08',
    'P09',
    'P10',
  ];

  const incCurr = propProbabilities[incProp] ?? propLimits[incProp]?.base ?? 10;
  const incMax = propLimits[incProp]?.max ?? 30;
  const decCurr = propProbabilities[decProp] ?? propLimits[decProp]?.base ?? 10;
  const decMin = propLimits[decProp]?.min ?? 1;

  const canCommitPropShift =
    ppCount >= 1 &&
    incProp !== decProp &&
    incCurr + 1 <= incMax &&
    decCurr - 1 >= decMin;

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

  const totalUsedSlots =
    inventory.length + activeEffectSlots.length + (isTaxFreeActive ? 1 : 0);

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

  const formatShortCountdown = (isoStr?: string | null) => {
    if (!isoStr) return '0h';
    const diffSec = Math.max(0, Math.floor((new Date(isoStr).getTime() - nowMs) / 1000));
    if (diffSec >= 3600) return `${Math.floor(diffSec / 3600)}h`;
    return `${Math.floor(diffSec / 60)}m`;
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

  return (
    <>
      <main className="relative z-20 flex-1 overflow-y-auto pb-48 space-y-4 p-4 text-xs font-mono">
        <section className="bg-black/50 backdrop-blur-md border border-white/15 p-1.5 grid grid-cols-2 gap-1.5">
          <button
            type="button"
            onClick={() => setActiveTreeTab('TALENT')}
            className={`py-2.5 px-2 text-[10px] uppercase tracking-wider transition-colors border ${
              activeTreeTab === 'TALENT'
                ? 'bg-emerald-500/20 border-emerald-500 text-emerald-300 font-bold shadow-[inset_0_0_10px_rgba(16,185,129,0.15)]'
                : 'bg-white/5 border-white/10 text-zinc-400 hover:text-zinc-200'
            }`}
          >
            🎰 TALENT TREE (TP: {tpCount})
          </button>

          <button
            type="button"
            onClick={() => setActiveTreeTab('PROP')}
            className={`py-2.5 px-2 text-[10px] uppercase tracking-wider transition-colors border ${
              activeTreeTab === 'PROP'
                ? 'bg-cyan-500/20 border-cyan-400 text-cyan-300 font-bold shadow-[inset_0_0_10px_rgba(6,182,212,0.15)]'
                : 'bg-white/5 border-white/10 text-zinc-400 hover:text-zinc-200'
            }`}
          >
            🎲 PROP TREE (PP: {ppCount})
          </button>
        </section>

        {activeTreeTab === 'TALENT' ? (
          <section className="bg-black/40 backdrop-blur-md border border-white/10 border-l-2 border-l-emerald-500 p-4 space-y-3.5">
            <div className="flex items-center justify-between border-b border-white/10 pb-2.5">
              <div className="flex items-center gap-2">
                <span className="w-1.5 h-1.5 bg-emerald-500"></span>
                <span className="text-[10px] uppercase tracking-[0.2em] text-zinc-400 font-semibold">
                  DAILY RNG ODDS
                </span>
              </div>
              <span className="px-2 py-0.5 bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 text-[9px] font-bold">
                TP: {tpCount}
              </span>
            </div>

            <div className="bg-zinc-950/90 border border-white/10 p-3 space-y-2">
              <div className="flex items-center justify-between">
                <div>
                  <div className="text-[10px] uppercase tracking-widest text-cyan-400 font-bold">
                    REDRAW POOL
                  </div>
                  <div className="text-[9px] text-zinc-500">
                    LIMIT: &gt; 5.0% ~ 15.0%
                  </div>
                </div>
                <span className="text-lg font-extrabold text-cyan-300">
                  {redrawRate.toFixed(1)}%
                </span>
              </div>
              <div className="w-full h-1.5 bg-white/5 border border-white/10 overflow-hidden">
                <div
                  className="h-full bg-cyan-500 transition-all duration-300"
                  style={{
                    width: `${Math.min(100, Math.max(0, ((redrawRate - 5) / 10) * 100))}%`,
                  }}
                ></div>
              </div>
            </div>

            <div className="space-y-2.5">
              {talentRows.map((row) => (
                <div
                  key={row.key}
                  className={`bg-black/60 border border-white/10 border-l-2 ${row.accent} p-3 space-y-2.5`}
                >
                  <div className="flex items-center justify-between">
                    <div>
                      <div className="text-xs font-bold text-zinc-100">{row.label}</div>
                      <div className="text-[9px] text-zinc-500">
                        MULT: {row.mult} | LIMIT: {row.rule}
                      </div>
                    </div>
                    <span className="text-base font-extrabold text-zinc-100">
                      {row.val.toFixed(1)}%
                    </span>
                  </div>

                  <div className="grid grid-cols-2 gap-2">
                    <DebouncedButton
                      disabled={!row.canAggressive}
                      onAsyncClick={() => allocateTalent(row.key, 'aggressive')}
                      className="py-2 px-2 bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/40 text-emerald-300 text-[9px] font-bold uppercase tracking-wider text-center"
                    >
                      +1.5% (-1.5% REDRAW)
                    </DebouncedButton>

                    <DebouncedButton
                      disabled={!row.canDefensive}
                      onAsyncClick={() => allocateTalent(row.key, 'defensive')}
                      className="py-2 px-2 bg-amber-500/15 hover:bg-amber-500/25 border border-amber-500/40 text-amber-300 text-[9px] font-bold uppercase tracking-wider text-center"
                    >
                      -2.0% (+2.0% REDRAW)
                    </DebouncedButton>
                  </div>
                </div>
              ))}
            </div>
          </section>
        ) : (
          <section className="bg-black/40 backdrop-blur-md border border-white/10 border-l-2 border-l-cyan-500 p-4 space-y-3.5">
            <div className="flex items-center justify-between border-b border-white/10 pb-2.5">
              <div className="flex items-center gap-2">
                <span className="w-1.5 h-1.5 bg-cyan-400"></span>
                <span className="text-[10px] uppercase tracking-[0.2em] text-zinc-400 font-semibold">
                  PROP DROP RATES (100%)
                </span>
              </div>
              <button
                type="button"
                onClick={() => setManualOpen(true)}
                className="px-2 py-0.5 bg-cyan-500/15 border border-cyan-500/40 text-cyan-300 text-[9px] font-bold hover:bg-cyan-500/25"
              >
                ? PROP INFO
              </button>
            </div>

            <div className="bg-zinc-950/90 border border-cyan-500/30 p-3 space-y-2.5">
              <div className="flex items-center justify-between text-[9px] uppercase tracking-widest text-zinc-400">
                <span>SHIFT RATES</span>
                <span className="text-cyan-300 font-bold">PP: {ppCount}</span>
              </div>
              <div className="grid grid-cols-2 gap-2 text-[10px]">
                <div className="p-2 bg-emerald-950/30 border border-emerald-500/40 flex items-center justify-between">
                  <span className="text-zinc-400">BOOST (+1%):</span>
                  <strong className="text-emerald-300">
                    {incProp} ({incCurr}% &rarr; {incCurr + 1}%)
                  </strong>
                </div>
                <div className="p-2 bg-rose-950/30 border border-rose-500/40 flex items-center justify-between">
                  <span className="text-zinc-400">LOWER (-1%):</span>
                  <strong className="text-rose-300">
                    {decProp} ({decCurr}% &rarr; {decCurr - 1}%)
                  </strong>
                </div>
              </div>

              <DebouncedButton
                disabled={!canCommitPropShift}
                onAsyncClick={() => allocatePropProbability(incProp, decProp)}
                className="w-full py-2.5 bg-cyan-500/20 hover:bg-cyan-500/30 border border-cyan-400 text-cyan-200 text-[10px] font-bold uppercase tracking-widest"
              >
                APPLY SHIFT (1 PP)
              </DebouncedButton>
            </div>

            <div className="space-y-1.5">
              {propCodes.map((code) => {
                const limitObj: any = propLimits[code] || {
                  min: 1,
                  max: 30,
                  base: 10,
                };
                const currPct = propProbabilities[code] ?? limitObj.base;
                const isIncSelected = incProp === code;
                const isDecSelected = decProp === code;
                const atMax = currPct >= limitObj.max;
                const atMin = currPct <= limitObj.min;

                return (
                  <div
                    key={code}
                    className="bg-black/60 border border-white/10 p-2.5 flex items-center justify-between gap-2"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5">
                        <span className="text-xs font-bold text-cyan-400">{code}</span>
                        <span className="text-[11px] font-semibold text-zinc-100 truncate">
                          {limitObj.name || code}
                        </span>
                      </div>
                      <div className="text-[9px] text-zinc-500">
                        RANGE: {limitObj.min}% ~ {limitObj.max}% (BASE {limitObj.base}%)
                      </div>
                    </div>

                    <div className="text-right mr-1">
                      <span className="text-sm font-extrabold text-zinc-100">
                        {currPct}%
                      </span>
                    </div>

                    <div className="flex items-center gap-1 shrink-0">
                      <button
                        type="button"
                        disabled={atMax}
                        onClick={() => setIncProp(code)}
                        className={`px-2 py-1 text-[9px] font-bold border transition-colors ${
                          atMax
                            ? 'bg-zinc-900 border-white/5 text-zinc-600 cursor-not-allowed'
                            : isIncSelected
                            ? 'bg-emerald-500/30 border-emerald-400 text-emerald-200'
                            : 'bg-white/5 border-white/15 text-zinc-400 hover:text-white'
                        }`}
                      >
                        +1%
                      </button>
                      <button
                        type="button"
                        disabled={atMin}
                        onClick={() => setDecProp(code)}
                        className={`px-2 py-1 text-[9px] font-bold border transition-colors ${
                          atMin
                            ? 'bg-zinc-900 border-white/5 text-zinc-600 cursor-not-allowed'
                            : isDecSelected
                            ? 'bg-rose-500/30 border-rose-400 text-rose-200'
                            : 'bg-white/5 border-white/15 text-zinc-400 hover:text-white'
                        }`}
                      >
                        -1%
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>

            <button
              type="button"
              onClick={() => setShowResetConfirm(true)}
              className="w-full py-2.5 bg-white/5 hover:bg-rose-950/30 border border-white/15 hover:border-rose-500/40 text-zinc-400 hover:text-rose-300 text-[9px] uppercase tracking-wider transition-colors"
            >
              ↺ RESET TO DEFAULTS (NO PP REFUND)
            </button>
          </section>
        )}
      </main>

      <aside className="fixed bottom-12 left-1/2 -translate-x-1/2 w-full max-w-[420px] z-30 bg-zinc-950/95 backdrop-blur-md border-t border-white/15 px-3 py-2 space-y-1.5 shadow-[0_-4px_16px_rgba(0,0,0,0.8)] font-mono">
        <div className="flex items-center justify-between text-[9px] tracking-wider">
          <span className="text-zinc-400 uppercase tracking-widest">
            PROP BELT ({totalUsedSlots}/5)
          </span>
          <span className="text-emerald-400 font-semibold">TAP TO USE</span>
        </div>

        <div className="grid grid-cols-5 gap-1.5">
          {slots.map((slot, index) => {
            if (slot.type === 'PROP') {
              const item = slot.data;
              const isGreater = item.tier === 'greater';
              const isSelected = selectedProp?.item_uid === item.item_uid;
              const isP10Active =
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
                  className={`border-l-2 ${
                    isGreater ? 'border-l-amber-500' : 'border-l-cyan-500'
                  } ${
                    isSelected
                      ? 'bg-white/20 border-white'
                      : isP10Active
                      ? 'bg-cyan-950/40 border-cyan-500/40'
                      : 'bg-white/5 border-white/10'
                  } border px-2 py-1.5 flex justify-between items-center text-[10px] transition-colors`}
                >
                  <span
                    className={`font-bold ${
                      isGreater ? 'text-amber-400' : 'text-cyan-400'
                    }`}
                  >
                    {item.prop_code}
                  </span>
                  <span className="text-[9px] text-zinc-300 font-semibold">
                    {item.prop_code === 'P10' ? '👁️' : isGreater ? 'GRT' : 'WKR'}
                  </span>
                </button>
              );
            }

            if (slot.type === 'EFFECT') {
              const eff = slot.data;
              const codeLabel =
                eff.effect_type === 'P04_CAPSULE'
                  ? 'P04'
                  : eff.effect_type === 'P05_HEIST'
                  ? 'P05'
                  : 'P01';
              const targetIso =
                eff.effect_type === 'P01_LEECH' ? eff.expires_at : eff.matures_at;

              return (
                <div
                  key={`eff-${eff.effect_id}`}
                  className="border-l-2 border-l-rose-500 bg-rose-500/10 border border-rose-500/30 px-2 py-1.5 flex justify-between items-center text-[10px]"
                >
                  <span className="font-bold text-rose-400">{codeLabel}</span>
                  <span className="text-[9px] text-rose-300">
                    {formatShortCountdown(targetIso)}
                  </span>
                </div>
              );
            }

            if (slot.type === 'SHIELD') {
              return (
                <div
                  key="shield-p09"
                  className="border-l-2 border-l-emerald-500 bg-emerald-500/10 border border-emerald-500/30 px-2 py-1.5 flex justify-between items-center text-[10px]"
                >
                  <span className="font-bold text-emerald-400">P09</span>
                  <span className="text-[9px] text-emerald-300">
                    {formatShortCountdown(slot.until)}
                  </span>
                </div>
              );
            }

            return (
              <div
                key={`empty-${index}`}
                className="border border-dashed border-white/10 bg-transparent px-2 py-1.5 flex items-center justify-center text-[9px] text-zinc-700 select-none"
              >
                EMPTY
              </div>
            );
          })}
        </div>

        {selectedProp && (
          <div className="pt-2 border-t border-white/15 space-y-2 text-[11px]">
            <div className="flex items-center justify-between">
              <span className="font-bold text-zinc-100">
                {selectedProp.prop_code} {selectedProp.display_name}
              </span>
              <button
                type="button"
                onClick={() => setSelectedPropUid(null)}
                className="text-[10px] text-zinc-400 hover:text-white"
              >
                ✕
              </button>
            </div>

            {selectedProp.prop_code === 'P10' &&
              (selectedProp.spied_targets?.length ?? 0) > 0 && (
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
                      className="px-2 py-1 bg-cyan-500/20 border border-cyan-400 text-cyan-200 text-[10px] font-bold"
                    >
                      👁️ VIEW {tName}
                    </DebouncedButton>
                  ))}
                </div>
              )}

            {(selectedProp.prop_code === 'P01' ||
              (selectedProp.prop_code === 'P10' &&
                (selectedProp.spied_targets?.length ?? 0) <
                  (selectedProp.tier === 'greater' ? 2 : 1))) && (
              <select
                value={targetUsername}
                onChange={(e) => setTargetUsername(e.target.value)}
                className="w-full bg-zinc-900 border border-white/20 text-xs text-zinc-100 p-1.5"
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
            )}

            {(selectedProp.prop_code === 'P04' || selectedProp.prop_code === 'P05') && (
              <div className="grid grid-cols-3 gap-1">
                {(selectedProp.prop_code === 'P04' && selectedProp.tier === 'greater'
                  ? [0, 12, 24]
                  : [0, 24, 48]
                ).map((hr) => (
                  <button
                    key={hr}
                    type="button"
                    onClick={() => setDelayHours(hr)}
                    className={`py-1 text-[10px] border ${
                      delayHours === hr
                        ? 'bg-white/15 border-white text-white font-bold'
                        : 'bg-white/5 border-white/10 text-zinc-400'
                    }`}
                  >
                    {hr === 0 ? 'NOW' : `+${hr}H`}
                  </button>
                ))}
              </div>
            )}

            {selectedProp.prop_code === 'P08' && (
              <div className="text-[10px] text-amber-300/90 bg-amber-500/10 border border-amber-500/25 px-2 py-1 leading-snug">
                ⚠ P08 不可與 MYSTERY BOX 併用（盲盒場次已排除，強化後亦不會被盲盒抽中）
              </div>
            )}

            {selectedProp.prop_code === 'P08' && selectedProp.tier === 'greater' && (
              <select
                value={targetEventId}
                onChange={(e) => setTargetEventId(e.target.value)}
                className="w-full bg-zinc-900 border border-white/20 text-xs text-zinc-100 p-1.5"
              >
                <option value="">-- SELECT MATCH (1.5X BOOST) --</option>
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
            )}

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
                  if (res && selectedProp.prop_code !== 'P10') setSelectedPropUid(null);
                }}
                className="w-full py-1.5 bg-emerald-500/20 border border-emerald-500/50 text-emerald-300 text-[10px] uppercase font-bold"
              >
                USE PROP
              </DebouncedButton>
            )}
          </div>
        )}

        {spyResultModal && (
          <div className="pt-2 border-t border-cyan-500/40 space-y-1.5 text-[10px]">
            <div className="flex items-center justify-between text-cyan-400 font-bold">
              <span>SPY FEED: {spyResultModal.target_username}</span>
              <button type="button" onClick={closeSpyModal} className="text-zinc-400">
                ✕
              </button>
            </div>
            {spyResultModal.target_active_bets.length === 0 ? (
              <div className="text-zinc-500">NO PENDING BETS.</div>
            ) : (
              spyResultModal.target_active_bets.map((b: any) => (
                <div
                  key={b.bet_id}
                  className="flex justify-between items-center gap-2 bg-black/60 p-1.5 border border-white/10"
                >
                  <span className="truncate">
                    {b.event_title || `EVENT #${b.event_id}`} | PICK: {getChoiceLabel(b.event_title, b.choice)}
                  </span>
                  <span className="text-emerald-400 shrink-0">
                    ${Number(b.amount).toLocaleString()} @ {b.locked_odds}x
                  </span>
                </div>
              ))
            )}
          </div>
        )}
      </aside>

      {showResetConfirm && (
        <div
          className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4 font-mono"
          onClick={() => setShowResetConfirm(false)}
        >
          <div
            className="w-full max-w-sm bg-zinc-950 border border-rose-500/60 p-4 space-y-4 shadow-[0_0_24px_rgba(244,63,94,0.2)]"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-rose-500/30 pb-2">
              <span className="text-xs font-bold uppercase tracking-wider text-rose-400">
                ⚠ RESET PROP RATES
              </span>
              <button
                type="button"
                onClick={() => setShowResetConfirm(false)}
                className="text-[10px] text-zinc-400 hover:text-white"
              >
                ✕
              </button>
            </div>

            <div className="space-y-2 text-xs text-zinc-200 leading-relaxed">
              <p>確定要將所有道具的掉落機率重置為初始預設值嗎？</p>
              <p className="text-rose-300 font-bold">
                注意：已消耗的 PP 點數不會退還，此操作無法復原。
              </p>
            </div>

            <div className="grid grid-cols-2 gap-2 pt-1">
              <button
                type="button"
                onClick={() => setShowResetConfirm(false)}
                className="py-2 bg-white/5 hover:bg-white/10 border border-white/20 text-zinc-300 text-[10px] font-bold uppercase tracking-wider transition-colors"
              >
                取消
              </button>
              <DebouncedButton
                onAsyncClick={async () => {
                  await resetPropProbabilities();
                  setShowResetConfirm(false);
                }}
                className="py-2 bg-rose-500/20 hover:bg-rose-500/30 border border-rose-500 text-rose-300 text-[10px] font-bold uppercase tracking-wider"
              >
                確認重置
              </DebouncedButton>
            </div>
          </div>
        </div>
      )}
    </>
  );
};