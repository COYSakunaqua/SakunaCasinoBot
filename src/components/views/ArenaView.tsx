// src/components/views/ArenaView.tsx
'use client';

import React, { useState, useEffect, useMemo, useRef } from 'react';
import { useStore } from '@/store/useStore';
import { DebouncedButton } from '@/components/DebouncedButton';
import { PropItem, PendingEffect, MatchEvent, ActiveBet } from '@/types/casino';
import { getChoiceLabel } from '@/utils/matchLabels';
import { SpyFeedPanel } from '@/components/SpyFeedPanel';

const LINEUP_WINDOW_SECONDS = 4500;
const LINEUP_NET_MULTIPLIER = 0.8;
const LINEUP_UPSET_DAMPING = 0.04;

function calcBaseA2(rawOdds: number): number {
  if (!rawOdds || rawOdds <= 1.01) return 1.01;
  return Math.max(1.01, Math.round((1.0 + 1.05 * Math.pow(rawOdds - 1.0, 1.18)) * 100) / 100);
}

function applyLineupAdjustment(baseA2: number): number {
  if (baseA2 <= 1.01) return 1.01;
  const net = baseA2 - 1.0;
  const dUpset = 1.0 / (1.0 + LINEUP_UPSET_DAMPING * Math.max(0, net - 1.0));
  return Math.max(1.01, Math.round((1.0 + net * LINEUP_NET_MULTIPLIER * dUpset) * 100) / 100);
}

function isMatchInLineupWindow(match: MatchEvent, nowMs: number): boolean {
  if (match.commence_time !== undefined && match.commence_time !== null) {
    const remaining = match.commence_time - Math.floor(nowMs / 1000);
    if (remaining > 0 && remaining <= LINEUP_WINDOW_SECONDS) return true;
  }
  return Boolean(match.is_lineup_window);
}

function formatKickoffCountdown(
  commenceTime: number | undefined | null,
  nowSec: number
): string | null {
  if (commenceTime === undefined || commenceTime === null) return null;
  const diff = Math.floor(commenceTime - nowSec);
  if (diff <= 0) return null;
  const days = Math.floor(diff / 86400);
  const hrs = Math.floor((diff % 86400) / 3600);
  const mins = Math.floor((diff % 3600) / 60);
  const secs = diff % 60;
  if (days > 0) return `${days}d ${hrs}h`;
  if (hrs > 0) return `${hrs}h ${String(mins).padStart(2, '0')}m`;
  return `${mins}m ${String(secs).padStart(2, '0')}s`;
}

function formatKickoffTimeHkt(commenceTime: number | undefined | null): string | null {
  if (commenceTime === undefined || commenceTime === null) return null;
  const d = new Date(commenceTime * 1000);
  return new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Asia/Hong_Kong',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(d);
}

function getDisplayOddsForChoice(
  match: MatchEvent,
  choice: 'A' | 'B' | 'C',
  inLineupWindow: boolean,
  isBloodMoon: boolean
): { activeOdds: number; normalOdds: number } {
  const rawOdds =
    choice === 'A' ? match.raw_odds_a : choice === 'B' ? match.raw_odds_b : match.raw_odds_c;
  const serverOdds =
    choice === 'A' ? match.odds_a : choice === 'B' ? match.odds_b : match.odds_c;
  const serverNormal =
    choice === 'A' ? match.normal_odds_a : choice === 'B' ? match.normal_odds_b : match.normal_odds_c;
  const normalOdds = serverNormal ?? serverOdds;

  if (!inLineupWindow) {
    return { activeOdds: normalOdds, normalOdds };
  }
  if (match.is_lineup_window) {
    return { activeOdds: serverOdds, normalOdds };
  }

  const baseA2 = calcBaseA2(rawOdds);
  let adjusted = applyLineupAdjustment(baseA2);
  if (match.is_p08_boosted && !isBloodMoon) {
    adjusted = Math.round(adjusted * 1.5 * 100) / 100;
  }
  return { activeOdds: adjusted, normalOdds };
}

export const ArenaView: React.FC = () => {
  const {
    user,
    system,
    matches,
    myBets,
    inventory,
    pendingEffects,
    activeBuffs,
    targetablePlayers,
    pendingArenaFocus,
    clearPendingArenaFocus,
    placeBet,
    buyMysteryBox,
    useProp,
    syncForegroundData,
  } = useStore();

  // 頂部篩選器狀態：'ALL' | 動態聯賽代碼 ('EPL', 'UCL'...) | 'LAST_10_BETS'
  const [activeFilter, setActiveFilter] = useState<string>('ALL');

  // 當前選中的球賽與選項 ('A' | 'B' | 'C')
  const [selectedMatchId, setSelectedMatchId] = useState<number | null>(null);
  const [selectedChoice, setSelectedChoice] = useState<'A' | 'B' | 'C' | null>(null);
  const [betAmountStr, setBetAmountStr] = useState<string>('');
  const [expandedBetGroups, setExpandedBetGroups] = useState<Record<string, boolean>>({});
  const [highlightedMatchId, setHighlightedMatchId] = useState<number | null>(null);

  // 懸浮戰術腰帶選中道具狀態
  const [selectedPropUid, setSelectedPropUid] = useState<string | null>(null);
  const selectedProp = inventory.find((i) => i.item_uid === selectedPropUid) ?? null;
  const [targetUsername, setTargetUsername] = useState<string>('');
  const [delayHours, setDelayHours] = useState<number>(0);
  const [targetEventId, setTargetEventId] = useState<string>('');
  const [nowMs, setNowMs] = useState<number>(Date.now());
  const beltRef = useRef<HTMLElement | null>(null);
  const [beltHeight, setBeltHeight] = useState<number>(0);

  useEffect(() => {
    const el = beltRef.current;
    if (!el) return;
    const updateHeight = () => {
      setBeltHeight(el.getBoundingClientRect().height);
    };
    updateHeight();
    if (typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver((entries) => {
      const h = entries[0]?.target.getBoundingClientRect().height ?? el.getBoundingClientRect().height;
      setBeltHeight(h);
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const timer = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  const vipNum = user?.vip ?? 1;
  const streakNum = user?.streak ?? 0;
  const bankAmount = user?.bank ?? 0;
  const mysteryCount = user?.daily_mystery_count ?? 0;
  const isBloodMoon = Boolean(
    system?.is_blood_moon &&
      (!system.blood_moon_expires_at ||
        new Date(system.blood_moon_expires_at).getTime() > nowMs)
  );

  // 計算盲盒限額與動態售價
  const isMysteryUnlocked = vipNum >= 5;
  const maxMysteryQuota = isMysteryUnlocked ? Math.min(5, vipNum - 4) : 0;
  const remainingMysteryQuota = Math.max(0, maxMysteryQuota - mysteryCount);
  const mysteryRollCost = (streakNum >= 7 ? 10000 : 5000) * vipNum;

  const nowSec = Math.floor(nowMs / 1000);
  const openMatches = useMemo(() => {
    return (matches || []).filter(
      (m) => m.commence_time === undefined || m.commence_time === null || m.commence_time > nowSec
    );
  }, [matches, nowSec]);

  // 動態提取當日所有待開賽事中出現的聯賽/盃賽清單
  const availableLeagues = useMemo(() => {
    const set = new Set<string>();
    openMatches.forEach((m) => {
      if (m.league) set.add(m.league);
    });
    return Array.from(set);
  }, [openMatches]);

  // 找出玩家目前未結算注單中已押注過的賽事方向 (防套利前端鎖定提示) 與盲盒鎖定場次
  const lockedChoiceByEvent = useMemo(() => {
    const map: Record<string, 'A' | 'B' | 'C'> = {};
    (myBets || []).forEach((b) => {
      if (b.status === 'pending' && b.event_id) {
        map[String(b.event_id)] = b.choice;
      }
    });
    return map;
  }, [myBets]);

  const mysteryLockedEvents = useMemo(() => {
    const set = new Set<string>();
    (myBets || []).forEach((b) => {
      if (b.status === 'pending' && b.is_mystery_box && b.event_id) {
        set.add(String(b.event_id));
      }
    });
    return set;
  }, [myBets]);

  useEffect(() => {
    if (!pendingArenaFocus) return;
    if (matches.length === 0) return;

    setActiveFilter('ALL');
    const targetMatch = openMatches.find(
      (m) => Number(m.event_id) === Number(pendingArenaFocus.eventId)
    );
    clearPendingArenaFocus();
    if (!targetMatch) return;

    const eidKey = String(targetMatch.event_id);
    const lockedSide = lockedChoiceByEvent[eidKey];
    const isMysteryLocked = mysteryLockedEvents.has(eidKey);
    if (isMysteryLocked || (lockedSide && lockedSide !== pendingArenaFocus.choice)) {
      return;
    }

    setSelectedMatchId(targetMatch.event_id);
    setSelectedChoice(pendingArenaFocus.choice);
    setBetAmountStr('');
    setHighlightedMatchId(targetMatch.event_id);
  }, [
    pendingArenaFocus,
    matches,
    openMatches,
    lockedChoiceByEvent,
    mysteryLockedEvents,
    clearPendingArenaFocus,
  ]);

  useEffect(() => {
    if (highlightedMatchId === null) return;

    const scrollTimer = setTimeout(() => {
      document
        .getElementById(`match-card-${highlightedMatchId}`)
        ?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }, 100);

    const clearHighlightTimer = setTimeout(() => {
      setHighlightedMatchId((prev) => (prev === highlightedMatchId ? null : prev));
    }, 2600);

    return () => {
      clearTimeout(scrollTimer);
      clearTimeout(clearHighlightTimer);
    };
  }, [highlightedMatchId]);

  const groupedMyBets = useMemo(() => {
    const groups: {
      key: string;
      bets: ActiveBet[];
    }[] = [];
    const indexByKey = new Map<string, number>();

    (myBets || []).forEach((bet) => {
      const key = `${bet.event_id}::${bet.choice}::${bet.status}::${bet.is_mystery_box ? 'box' : 'std'}`;
      const oddsKey = Number(bet.locked_odds).toFixed(2);
      const paid = bet.paid ?? bet.amount;
      const income = bet.income ?? bet.expected_payout;
      const existingIdx = indexByKey.get(key);

      if (existingIdx === undefined) {
        indexByKey.set(key, groups.length);
        groups.push({
          key,
          bets: [
            {
              ...bet,
              amount: paid,
              paid,
              expected_payout: bet.expected_payout,
              income,
              net: income - paid,
            },
          ],
        });
      } else {
        const tierList = groups[existingIdx].bets;
        const sameOddsIdx = tierList.findIndex(
          (b) => Number(b.locked_odds).toFixed(2) === oddsKey
        );
        if (sameOddsIdx === -1) {
          tierList.push({
            ...bet,
            amount: paid,
            paid,
            expected_payout: bet.expected_payout,
            income,
            net: income - paid,
          });
        } else {
          const target = tierList[sameOddsIdx];
          const mergedPaid = target.paid + paid;
          const mergedIncome = target.income + income;
          tierList[sameOddsIdx] = {
            ...target,
            amount: mergedPaid,
            paid: mergedPaid,
            expected_payout: target.expected_payout + bet.expected_payout,
            income: mergedIncome,
            net: mergedIncome - mergedPaid,
          };
        }
      }
    });

    return groups;
  }, [myBets]);

  // 根據頂部篩選器過濾球賽列表
  const filteredMatches = useMemo(() => {
    if (activeFilter === 'ALL') return openMatches;
    return openMatches.filter((m) => (m.league || 'MATCH') === activeFilter);
  }, [openMatches, activeFilter]);

  const parsedBetAmount =
    parseInt(betAmountStr.split('.')[0].replace(/\D/g, ''), 10) || 0;
  const effectiveIsAllIn = bankAmount > 0 && parsedBetAmount === bankAmount;

  // 計算當前展開下注抽屜的鎖定賠率、預計總派彩 (EST. INCOME) 與預計淨利 (EST. NET)
  const betPreview = useMemo(() => {
    if (selectedMatchId === null || !selectedChoice) return null;
    const match = openMatches.find((m) => m.event_id === selectedMatchId);
    if (!match) return null;

    const cleanAmt = parsedBetAmount;
    const inLineupWindow = isMatchInLineupWindow(match, nowMs);
    const { activeOdds: displayOdds } = getDisplayOddsForChoice(
      match,
      selectedChoice,
      inLineupWindow,
      isBloodMoon
    );

    // 若血月期間且金額等於全額存款 (All-in)，賠率套用血月暴擊公式
    let effectiveOdds = displayOdds;
    if (isBloodMoon && effectiveIsAllIn) {
      const rawOdds =
        selectedChoice === 'A'
          ? match.raw_odds_a
          : selectedChoice === 'B'
          ? match.raw_odds_b
          : match.raw_odds_c;
      const baseA2 = calcBaseA2(rawOdds);
      const baseEff = inLineupWindow ? applyLineupAdjustment(baseA2) : baseA2;
      effectiveOdds = Math.round((1.0 + (baseEff - 1.0) * 2.2) * 100) / 100;
    }

    const estIncome = Math.floor(cleanAmt * effectiveOdds);
    const estNet = estIncome - cleanAmt;

    return {
      amount: cleanAmt,
      effectiveOdds,
      estIncome,
      estNet,
    };
  }, [
    selectedMatchId,
    selectedChoice,
    parsedBetAmount,
    effectiveIsAllIn,
    isBloodMoon,
    openMatches,
    nowMs,
  ]);

  // 處理懸浮 5 格戰術腰帶資料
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
      <main
        className="relative z-20 flex-1 overflow-y-auto space-y-4 p-4 text-xs font-mono"
        style={{ paddingBottom: `${Math.max(192, Math.ceil(beltHeight) + 72)}px` }}
      >
        {/* SECTION 1: NUCLEAR MYSTERY BOX TERMINAL */}
        <section className="bg-black/50 backdrop-blur-md border border-white/10 border-l-2 border-l-amber-500 p-4 space-y-3 relative group">
          <div className="absolute top-0 right-0 w-2 h-2 border-t border-r border-amber-500/60"></div>
          <div className="absolute bottom-0 right-0 w-2 h-2 border-b border-r border-white/20"></div>

          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="w-1.5 h-1.5 bg-amber-500"></span>
              <span className="text-[10px] uppercase tracking-[0.2em] text-zinc-400 font-semibold">
                MYSTERY BOX{' '}
                <span className="text-amber-400/90">(VIP 5+)</span>
              </span>
            </div>
            <span className="text-[9px] tracking-wider px-2 py-0.5 bg-amber-500/10 border border-amber-500/30 text-amber-300">
              {isMysteryUnlocked
                ? `LEFT: ${remainingMysteryQuota}/${maxMysteryQuota}`
                : 'VIP 5+ ONLY'}
            </span>
          </div>

          <div className="bg-zinc-950/70 border border-white/5 p-3 flex flex-col gap-2">
            <div className="flex items-baseline justify-between">
              <span className="text-[10px] uppercase tracking-[0.15em] text-zinc-500">
                COST {streakNum >= 7 ? '(7D STREAK 2X)' : ''}
              </span>
              <span className="text-sm font-bold text-zinc-100 tracking-wide">
                $ {mysteryRollCost.toLocaleString()}{' '}
                <span className="text-[10px] text-zinc-500 font-normal">/ BOX</span>
              </span>
            </div>
            <div className="h-px bg-white/5 border-t border-dashed border-white/10"></div>
            <div className="flex items-center justify-between text-[10px]">
              <span className="text-zinc-500 uppercase tracking-widest">ODDS RANGE</span>
              <div className="text-right">
                <span className="text-zinc-200 font-bold">1.5x ~ 5.0x</span>
                <div className="text-[9px] text-rose-400 font-semibold tracking-tight">
                  (BLOOD MOON: 3.0x ~ 7.0x)
                </div>
              </div>
            </div>
          </div>

          <div className="text-[10px] text-amber-300/90 bg-amber-500/10 border border-amber-500/25 px-2.5 py-1.5 leading-snug">
            ⚠ 僅抽取未下注且未套用 <strong>P08</strong> 之賽事（P08 與盲盒不可併用）
          </div>

          <DebouncedButton
            disabled={
              !isMysteryUnlocked ||
              remainingMysteryQuota <= 0 ||
              bankAmount < mysteryRollCost
            }
            onAsyncClick={() => buyMysteryBox()}
            className="w-full bg-amber-500/15 hover:bg-amber-500/25 active:bg-amber-500/30 border border-amber-500/40 text-amber-300 py-2.5 text-xs uppercase font-bold tracking-wider transition-colors flex items-center justify-center gap-2"
          >
            <span>
              {!isMysteryUnlocked
                ? '🔒 UNLOCKS AT VIP 5'
                : remainingMysteryQuota <= 0
                ? 'DAILY LIMIT REACHED'
                : bankAmount < mysteryRollCost
                ? 'NOT ENOUGH CASH'
                : 'OPEN MYSTERY BOX >>'}
            </span>
          </DebouncedButton>
        </section>

        {/* TOP FILTER BAR: [ALL + DYNAMIC LEAGUES] | FIXED LAST 10 BETS */}
        <section className="bg-black/40 border border-white/10 p-2 flex items-center gap-2">
          <div className="flex items-center gap-1.5 overflow-x-auto flex-1 min-w-0">
            <button
              type="button"
              onClick={() => setActiveFilter('ALL')}
              className={`px-2.5 py-1.5 text-[10px] uppercase tracking-wider shrink-0 border transition-colors ${
                activeFilter === 'ALL'
                  ? 'bg-emerald-500/20 border-emerald-500 text-emerald-300 font-bold'
                  : 'bg-white/5 border-white/10 text-zinc-400 hover:text-zinc-200'
              }`}
            >
              ALL ({openMatches.length})
            </button>

            {availableLeagues.map((lg) => (
              <button
                key={lg}
                type="button"
                onClick={() => setActiveFilter(lg)}
                className={`px-2.5 py-1.5 text-[10px] uppercase tracking-wider shrink-0 border transition-colors ${
                  activeFilter === lg
                    ? 'bg-emerald-500/20 border-emerald-500 text-emerald-300 font-bold'
                    : 'bg-white/5 border-white/10 text-zinc-400 hover:text-zinc-200'
                }`}
              >
                {lg}
              </button>
            ))}
          </div>

          <div className="shrink-0 pl-2 border-l border-white/15">
            <button
              type="button"
              onClick={() => {
                setActiveFilter('LAST_10_BETS');
                void syncForegroundData();
              }}
              className={`px-2.5 py-1.5 text-[10px] uppercase tracking-wider shrink-0 border transition-colors ${
                activeFilter === 'LAST_10_BETS'
                  ? 'bg-amber-500/20 border-amber-400 text-amber-300 font-bold'
                  : 'bg-white/5 border-white/15 text-amber-400/80 hover:text-amber-300'
              }`}
            >
              📋 MY BETS ({groupedMyBets.length})
            </button>
          </div>
        </section>

        {/* CENTER CONTENT SWITCHER: LAST_10_BETS VIEW vs LIVE ORACLE MARKETS */}
        {activeFilter === 'LAST_10_BETS' ? (
          <section className="bg-black/40 backdrop-blur-md border border-white/10 p-3.5 space-y-3">
            <div className="flex items-center justify-between border-b border-white/10 pb-2">
              <div className="flex items-center gap-2">
                <span className="w-1.5 h-1.5 bg-amber-400"></span>
                <span className="text-[10px] uppercase tracking-[0.2em] text-zinc-300 font-semibold">
                  MY BETS (LAST 3 DAYS)
                </span>
              </div>
              <span className="text-[9px] text-zinc-500">PAID / INCOME / NET</span>
            </div>

            {groupedMyBets.length === 0 ? (
              <div className="p-6 text-center text-zinc-500 border border-dashed border-white/10">
                NO BETS YET
              </div>
            ) : (
              <div className="space-y-2.5">
                {groupedMyBets.map((group) => {
                  const newestBet = group.bets[0];
                  const olderBets = group.bets.slice(1);
                  const isMulti = olderBets.length > 0;
                  const isExpanded = Boolean(expandedBetGroups[group.key]);
                  const toggleExpand = () =>
                    setExpandedBetGroups((prev) => ({
                      ...prev,
                      [group.key]: !prev[group.key],
                    }));

                  const getBorderAccent = (status: ActiveBet['status']) => {
                    if (status === 'won') return 'border-l-emerald-500 border-emerald-500/30 bg-emerald-950/15';
                    if (status === 'void') return 'border-l-zinc-400 border-white/15 bg-zinc-900/60';
                    if (status === 'lost') return 'border-l-rose-500 border-rose-500/30 bg-rose-950/15';
                    return 'border-l-amber-400 border-white/10 bg-zinc-950/80';
                  };

                  const renderBetCard = (
                    bet: ActiveBet,
                    opts?: { badgeLabel?: string; isNested?: boolean }
                  ) => {
                    const isPending = bet.status === 'pending';
                    const isWon = bet.status === 'won';
                    const isVoid = bet.status === 'void';
                    const paidAmt = bet.paid ?? bet.amount;
                    const incAmt = bet.income ?? bet.expected_payout;
                    const netAmt = bet.net ?? incAmt - paidAmt;
                    const accent = getBorderAccent(bet.status);

                    return (
                      <div
                        className={`border border-l-2 ${accent} p-3 space-y-2 ${
                          opts?.isNested ? 'opacity-95' : 'relative z-10'
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="flex items-start flex-wrap gap-x-1.5 gap-y-0.5 min-w-0 flex-1">
                            {bet.is_mystery_box && (
                              <span className="text-amber-400 font-bold text-[10px]">🎁 BOX</span>
                            )}
                            <span className="text-[10px] text-zinc-400">[{bet.league || 'MATCH'}]</span>
                            <span className="text-[11px] font-bold text-zinc-100 leading-snug break-words">
                              {bet.event_title || `Event #${bet.event_id}`}
                            </span>
                            {opts?.badgeLabel && isMulti && !opts.isNested && (
                              <button
                                type="button"
                                onClick={toggleExpand}
                                className="px-1.5 py-0.5 bg-white/10 hover:bg-white/20 border border-white/15 text-[9px] font-bold text-amber-300 transition-colors"
                              >
                                {opts.badgeLabel}
                              </button>
                            )}
                            {opts?.badgeLabel && opts.isNested && (
                              <span className="px-1 py-0.5 bg-white/5 border border-white/10 text-[9px] text-zinc-400">
                                {opts.badgeLabel}
                              </span>
                            )}
                          </div>
                          <div className="flex items-center gap-1.5 shrink-0">
                            {!isPending && bet.final_score && (
                              <span className="px-1.5 py-0.5 bg-white/10 border border-white/20 text-[9px] font-bold text-zinc-100 tracking-wider">
                                FT {bet.final_score}
                              </span>
                            )}
                            <span
                              className={`shrink-0 px-1.5 py-0.5 text-[9px] font-bold uppercase border ${
                                isPending
                                  ? 'bg-amber-500/15 border-amber-500/40 text-amber-300'
                                  : isWon
                                  ? 'bg-emerald-500/20 border-emerald-500/50 text-emerald-300'
                                  : isVoid
                                  ? 'bg-zinc-500/20 border-zinc-400/50 text-zinc-200'
                                  : 'bg-rose-500/20 border-rose-500/50 text-rose-300'
                              }`}
                            >
                              {isPending ? '⏳ PENDING' : isWon ? '✔ WON' : isVoid ? '⊘ VOID' : '✖ LOST'}
                            </span>
                          </div>
                        </div>

                        <div className="flex items-center justify-between text-[10px] text-zinc-400 border-t border-white/5 pt-1.5">
                          <span>
                            PICK:{' '}
                            <strong className="text-white">
                              {getChoiceLabel(bet.event_title, bet.choice)}
                            </strong>{' '}
                            @ <strong className="text-amber-300">{bet.locked_odds}x</strong>
                          </span>
                          <span>PAID: -${paidAmt.toLocaleString()}</span>
                        </div>

                        <div className="grid grid-cols-2 gap-2 bg-black/50 p-2 border border-white/5 text-[10px]">
                          <div>
                            <span className="text-zinc-500 block text-[9px]">
                              {isPending ? 'EST. PAYOUT' : 'PAYOUT'}
                            </span>
                            <span className="font-bold text-zinc-100">
                              + $ {incAmt.toLocaleString()}
                            </span>
                          </div>
                          <div className="text-right">
                            <span className="text-zinc-500 block text-[9px]">
                              {isPending ? 'EST. PROFIT' : 'NET PROFIT'}
                            </span>
                            <span
                              className={`font-bold ${
                                netAmt > 0
                                  ? 'text-emerald-400'
                                  : netAmt < 0
                                  ? 'text-rose-400'
                                  : 'text-zinc-300'
                              }`}
                            >
                              {netAmt >= 0 ? '+ $ ' : '- $ '}
                              {Math.abs(netAmt).toLocaleString()}
                            </span>
                          </div>
                        </div>
                      </div>
                    );
                  };

                  const sharedAccent = getBorderAccent(newestBet.status);
                  const peekBet = olderBets[0];
                  const peekPaid = peekBet ? peekBet.paid ?? peekBet.amount : 0;

                  return (
                    <div key={group.key}>
                      {renderBetCard(newestBet, {
                        badgeLabel: isMulti
                          ? isExpanded
                            ? '▴ STACK'
                            : `LATEST · +${olderBets.length}`
                          : undefined,
                      })}

                      {isMulti && peekBet && (
                        <>
                          {/* Collapsed peeking tail of the older bet card underneath */}
                          <div
                            className={`grid transition-[grid-template-rows,opacity] duration-200 ease-out ${
                              !isExpanded
                                ? 'grid-rows-[1fr] opacity-100'
                                : 'grid-rows-[0fr] opacity-0 pointer-events-none'
                            }`}
                          >
                            <div className="overflow-hidden">
                              <button
                                type="button"
                                onClick={toggleExpand}
                                className={`mx-2 w-[calc(100%-1rem)] border border-t-0 border-l-2 ${sharedAccent} px-3 py-1.5 flex items-center justify-between text-[10px] hover:brightness-125 transition-all cursor-pointer`}
                              >
                                <span className="text-zinc-400 truncate">
                                  OLDER: -${peekPaid.toLocaleString()} @{' '}
                                  <strong className="text-amber-300/90">{peekBet.locked_odds}x</strong>
                                  {olderBets.length > 1 && (
                                    <span className="text-zinc-500"> +{olderBets.length - 1}</span>
                                  )}
                                </span>
                                <span className="text-[9px] text-zinc-400 uppercase tracking-wider shrink-0 ml-2">
                                  ▾ EXPAND
                                </span>
                              </button>
                              {olderBets.length > 1 && (
                                <div
                                  className={`mx-4 h-1.5 border border-t-0 border-l-2 ${sharedAccent} opacity-55`}
                                />
                              )}
                            </div>
                          </div>

                          {/* Smoothly expanding older bet card(s) */}
                          <div
                            className={`grid transition-[grid-template-rows,opacity,margin] duration-300 ease-out ${
                              isExpanded
                                ? 'grid-rows-[1fr] opacity-100 mt-1.5'
                                : 'grid-rows-[0fr] opacity-0 mt-0 pointer-events-none'
                            }`}
                          >
                            <div className="overflow-hidden space-y-1.5">
                              <div className="space-y-1.5 pl-2 border-l border-white/10">
                                {olderBets.map((olderBet, idx) => (
                                  <div key={olderBet.id}>
                                    {renderBetCard(olderBet, {
                                      badgeLabel: olderBets.length === 1 ? 'PREV' : `OLD #${idx + 1}`,
                                      isNested: true,
                                    })}
                                  </div>
                                ))}
                              </div>
                              <button
                                type="button"
                                onClick={toggleExpand}
                                className="w-full py-1 bg-white/5 hover:bg-white/10 border border-white/10 text-[9px] text-zinc-400 hover:text-zinc-200 uppercase tracking-wider transition-colors"
                              >
                                ▴ COLLAPSE STACK
                              </button>
                            </div>
                          </div>
                        </>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        ) : (
          /* SECTION 2: LIVE ORACLE MARKETS (Formula A2 Odds) */
          <section className="space-y-3">
            <div className="flex items-center justify-between px-1">
              <div className="flex items-center gap-2">
                <span className="w-1.5 h-1.5 bg-emerald-500"></span>
                <h2 className="text-[10px] uppercase tracking-[0.2em] text-zinc-500 font-semibold">
                  LIVE MATCHES (90 MIN)
                </h2>
              </div>
              <span className="text-[9px] text-zinc-500 tracking-widest">
                {filteredMatches.length} OPEN
              </span>
            </div>

            <div className="px-2.5 py-1.5 bg-orange-500/10 border border-orange-500/30 text-[10px] text-orange-200/90 leading-snug">
              <strong className="text-orange-300">Starting XI</strong>：開賽前 <strong>75 分鐘</strong>內賠率會下調 📉
            </div>

            {filteredMatches.length === 0 ? (
              <div className="p-6 text-center text-zinc-500 border border-dashed border-white/10">
                NO OPEN MATCHES
              </div>
            ) : (
              filteredMatches.map((match: MatchEvent) => {
                const matchTitle = match.clean_title || match.title;
                const isBoosted = Boolean(match.is_p08_boosted);
                const inLineupWindow = isMatchInLineupWindow(match, nowMs);
                const kickoffCountdown = formatKickoffCountdown(match.commence_time, nowSec);
                const kickoffHkt = formatKickoffTimeHkt(match.commence_time);
                const isThisMatchSelected = selectedMatchId === match.event_id;
                const lockedSide = lockedChoiceByEvent[String(match.event_id)];
                const isMysteryLocked = mysteryLockedEvents.has(String(match.event_id));

                const handleSelectOption = (choice: 'A' | 'B' | 'C') => {
                  if (isMysteryLocked) return;
                  if (lockedSide && lockedSide !== choice) return;
                  if (isThisMatchSelected && selectedChoice === choice) {
                    setSelectedMatchId(null);
                    setSelectedChoice(null);
                  } else {
                    setSelectedMatchId(match.event_id);
                    setSelectedChoice(choice);
                  }
                };

                return (
                  <div
                    key={match.event_id}
                    id={`match-card-${match.event_id}`}
                    className={`backdrop-blur-md border p-3.5 space-y-3 relative transition-all duration-300 ${
                      isBoosted
                        ? 'bg-black/60 border-amber-500/40 border-l-2 border-l-amber-400'
                        : 'bg-black/40 border-white/10 border-l-2 border-l-white/20'
                    } ${
                      highlightedMatchId === match.event_id
                        ? 'ring-2 ring-cyan-400/80 shadow-[0_0_20px_rgba(34,211,238,0.25)]'
                        : ''
                    }`}
                  >
                    {/* Card Header */}
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-start gap-1.5 min-w-0 flex-1">
                        <span className="shrink-0 text-[9px] px-1.5 py-0.5 bg-white/5 border border-white/10 text-emerald-400">
                          {match.league || 'MATCH'}
                        </span>
                        <span className="text-[11px] font-bold text-zinc-100 tracking-wider leading-snug break-words">
                          {match.clean_title || match.title}
                        </span>
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0">
                        {isBoosted && (
                          <div className="inline-flex items-center gap-1 px-2 py-0.5 bg-amber-500/15 border border-amber-500/40 text-amber-300 text-[9px] font-semibold">
                            <span>⚡</span> P08: 1.5x
                          </div>
                        )}
                        {isMysteryLocked ? (
                          <span className="text-[9px] px-1.5 py-0.5 bg-amber-500/15 border border-amber-500/40 text-amber-300 font-bold">
                            🎁 BOX LOCKED
                          </span>
                        ) : !isBoosted && lockedSide ? (
                          <span
                            className="text-[9px] text-emerald-400 text-right leading-tight max-w-[130px] break-words"
                            title={`PICKED: ${getChoiceLabel(matchTitle, lockedSide)}`}
                          >
                            PICKED: {getChoiceLabel(matchTitle, lockedSide)}
                          </span>
                        ) : null}
                      </div>
                    </div>

                    {inLineupWindow ? (
                      <div className="flex items-center justify-between gap-2 px-2 py-1 bg-orange-500/10 border border-orange-500/35 text-orange-300 text-[9px] font-semibold tracking-wide">
                        <span>📉 Starting XI・賠率已下調</span>
                        <span className="text-orange-400/90 uppercase">
                          {kickoffCountdown ? `KICKOFF IN ${kickoffCountdown}` : 'STARTING XI (<75m)'}
                        </span>
                      </div>
                    ) : (
                      (kickoffCountdown || kickoffHkt) && (
                        <div className="flex items-center justify-between text-[9px] text-zinc-400">
                          <span>🕒 {kickoffHkt} HKT</span>
                          {kickoffCountdown && (
                            <span className="text-emerald-400/90 font-semibold">
                              KICKOFF IN {kickoffCountdown}
                            </span>
                          )}
                        </div>
                      )
                    )}

                    {/* 3-Way Odds Grid */}
                    <div className="grid grid-cols-3 gap-2">
                      {(
                        [
                          { code: 'A', label: getChoiceLabel(matchTitle, 'A') },
                          { code: 'B', label: 'DRAW' },
                          { code: 'C', label: getChoiceLabel(matchTitle, 'C') },
                        ] as const
                      ).map((opt) => {
                        const { activeOdds, normalOdds } = getDisplayOddsForChoice(
                          match,
                          opt.code,
                          inLineupWindow,
                          isBloodMoon
                        );
                        const hasLineupDiscount = inLineupWindow && normalOdds > activeOdds;
                        const isPicked =
                          isThisMatchSelected && selectedChoice === opt.code;
                        const isBlocked =
                          isMysteryLocked || (Boolean(lockedSide) && lockedSide !== opt.code);

                        return (
                          <button
                            key={opt.code}
                            type="button"
                            disabled={isBlocked}
                            onClick={() => handleSelectOption(opt.code)}
                            className={`p-2 text-center transition-colors relative border flex flex-col items-center justify-between ${
                              isBlocked
                                ? 'bg-zinc-950/50 border-white/5 opacity-35 cursor-not-allowed'
                                : isPicked
                                ? 'bg-emerald-500/20 border-emerald-500 shadow-[inset_0_0_12px_rgba(16,185,129,0.15)]'
                                : 'bg-white/5 hover:bg-white/10 border-white/15'
                            }`}
                          >
                            {isPicked && (
                              <div className="absolute -top-1 -right-1 w-2 h-2 bg-emerald-400"></div>
                            )}
                            <div
                              title={opt.label}
                              className={`text-[9px] uppercase tracking-wide leading-tight break-words w-full ${
                                isPicked ? 'text-emerald-300 font-bold' : 'text-zinc-400'
                              }`}
                            >
                              {opt.label}
                            </div>
                            <div className="mt-1">
                              {hasLineupDiscount && (
                                <div className="text-[9px] text-zinc-500 line-through leading-none">
                                  {normalOdds.toFixed(2)}x
                                </div>
                              )}
                              <div
                                className={`text-sm font-bold mt-0.5 ${
                                  isPicked
                                    ? 'text-emerald-400'
                                    : isBoosted
                                    ? 'text-amber-400'
                                    : hasLineupDiscount
                                    ? 'text-orange-300'
                                    : 'text-zinc-100'
                                }`}
                              >
                                {activeOdds.toFixed(2)}x
                              </div>
                            </div>
                          </button>
                        );
                      })}
                    </div>

                    {/* Expanded Bet Slip Drawer */}
                    {isThisMatchSelected && selectedChoice && betPreview && (
                      <form
                        onSubmit={(e) => e.preventDefault()}
                        className="bg-zinc-950/90 border border-white/15 p-3 space-y-2.5 mt-2"
                      >
                        <div className="flex items-start justify-between gap-2 text-[10px] text-zinc-400">
                          <span className="min-w-0 break-words leading-snug">
                            BET ON {getChoiceLabel(matchTitle, selectedChoice)} @{' '}
                            <strong className="text-emerald-400">
                              {betPreview.effectiveOdds.toFixed(2)}x
                            </strong>
                          </span>
                          <span className="text-zinc-300 shrink-0">
                            BANK: $ {bankAmount.toLocaleString()}
                          </span>
                        </div>

                        {/* Stake Input & Quick Percentage Buttons */}
                        <div className="space-y-2">
                          <div className="bg-zinc-900 border border-white/20 px-3 py-2 flex items-center justify-between">
                            <span className="text-zinc-500 text-xs">$</span>
                            <input
                              type="text"
                              inputMode="numeric"
                              pattern="[0-9]*"
                              enterKeyHint="done"
                              value={betAmountStr}
                              onChange={(e) => {
                                const digits = e.target.value
                                  .split('.')[0]
                                  .replace(/\D/g, '')
                                  .replace(/^0+/, '')
                                  .slice(0, 12);
                                setBetAmountStr(digits);
                              }}
                              placeholder="Enter stake..."
                              className="w-full bg-transparent text-right text-xs text-zinc-100 font-bold focus:outline-none"
                            />
                          </div>
                          <div className="grid grid-cols-4 gap-1.5">
                            {([0.25, 0.5, 0.75] as const).map((pct) => {
                              const pctAmt = Math.floor(bankAmount * pct);
                              const isPctActive =
                                !effectiveIsAllIn && pctAmt > 0 && betAmountStr === String(pctAmt);
                              return (
                                <button
                                  key={pct}
                                  type="button"
                                  disabled={bankAmount <= 0}
                                  onClick={() => {
                                    setBetAmountStr(pctAmt > 0 ? String(pctAmt) : '');
                                  }}
                                  className={`py-1.5 text-[10px] uppercase font-semibold border transition-colors ${
                                    bankAmount <= 0
                                      ? 'bg-zinc-950/50 border-white/5 text-zinc-600 cursor-not-allowed'
                                      : isPctActive
                                      ? 'bg-emerald-500/20 border-emerald-500 text-emerald-300 font-bold'
                                      : 'bg-white/5 hover:bg-white/10 border-white/20 text-zinc-200'
                                  }`}
                                >
                                  {Math.round(pct * 100)}%
                                </button>
                              );
                            })}
                            <button
                              type="button"
                              disabled={bankAmount <= 0}
                              onClick={() => {
                                setBetAmountStr(String(bankAmount));
                              }}
                              className={`py-1.5 text-[10px] uppercase font-semibold border transition-colors ${
                                bankAmount <= 0
                                  ? 'bg-zinc-950/50 border-white/5 text-zinc-600 cursor-not-allowed'
                                  : effectiveIsAllIn
                                  ? 'bg-rose-500/25 border-rose-500 text-rose-300 font-bold'
                                  : 'bg-white/5 hover:bg-white/10 border-white/20 text-zinc-200'
                              }`}
                            >
                              🔥 ALL-IN
                            </button>
                          </div>
                        </div>

                        {/* Expected Income & Expected Net Dual Preview */}
                        <div className="grid grid-cols-2 gap-2 bg-black/60 p-2 border border-white/10 text-[10px]">
                          <div>
                            <span className="text-zinc-500 block text-[9px]">
                              EST. PAYOUT
                            </span>
                            <span className="text-zinc-100 font-bold">
                              $ {betPreview.estIncome.toLocaleString()}
                            </span>
                          </div>
                          <div className="text-right">
                            <span className="text-zinc-500 block text-[9px]">
                              EST. PROFIT
                            </span>
                            <span className="text-emerald-400 font-bold">
                              + $ {Math.max(0, betPreview.estNet).toLocaleString()}
                            </span>
                          </div>
                        </div>

                        <DebouncedButton
                          type="submit"
                          disabled={
                            betPreview.amount <= 0 || betPreview.amount > bankAmount
                          }
                          onAsyncClick={async () => {
                            await placeBet(
                              match.event_id,
                              selectedChoice,
                              betPreview.amount,
                              effectiveIsAllIn
                            );
                            setSelectedMatchId(null);
                            setSelectedChoice(null);
                            setBetAmountStr('');
                          }}
                          className="w-full bg-emerald-500/20 hover:bg-emerald-500/30 border border-emerald-500/80 text-emerald-300 py-2.5 text-xs font-bold uppercase tracking-wider transition-colors flex items-center justify-center gap-2"
                        >
                          <span>PLACE BET</span>
                          <span className="text-emerald-400">
                            (+$ {Math.max(0, betPreview.estNet).toLocaleString()})
                          </span>
                        </DebouncedButton>
                      </form>
                    )}
                  </div>
                );
              })
            )}
          </section>
        )}
      </main>

      {/* SECTION 4: FLOATING TACTICAL UTILITY BELT (Sticky right above the bottom 4-tab dock) */}
      <aside
        ref={beltRef}
        className="fixed bottom-12 left-1/2 -translate-x-1/2 w-full max-w-[420px] z-30 bg-zinc-950/95 backdrop-blur-md border-t border-white/15 px-3 py-2 space-y-1.5 shadow-[0_-4px_16px_rgba(0,0,0,0.8)] font-mono"
      >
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

        {/* Popup Drawer inside Floating Belt when a Prop is clicked */}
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
                {openMatches
                  .filter(
                    (m) =>
                      !m.is_p08_boosted &&
                      !mysteryLockedEvents.has(String(m.event_id))
                  )
                  .map((m) => (
                    <option key={m.event_id} value={String(m.event_id)}>
                      [{m.league}] {m.clean_title || m.title}
                      {lockedChoiceByEvent[String(m.event_id)] ? ' (已下注)' : ''}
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

        {/* P10 Spy Intercept Overlay */}
        <SpyFeedPanel variant="compact" />
      </aside>
    </>
  );
};