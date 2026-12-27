// src/components/views/RankView.tsx
'use client';

import React, { useState, useMemo } from 'react';
import { useStore } from '@/store/useStore';
import { DebouncedButton } from '@/components/DebouncedButton';
import { LeaderboardEntry } from '@/types/casino';

export const RankView: React.FC = () => {
  const { user, leaderboard, system, activeBuffs, updateUsername } = useStore();

  const [sortMode, setSortMode] = useState<'WK_SCORE' | 'TOTAL_BANK'>('WK_SCORE');
  const [callsignInput, setCallsignInput] = useState<string>('');

  const isCallsignLockedThisWeek = useMemo(() => {
    const lastChangeIso = activeBuffs?.last_username_change;
    const weeklyAnchorIso = user?.weekly_reset_anchor;
    if (!lastChangeIso || !weeklyAnchorIso) return false;
    return new Date(lastChangeIso).getTime() >= new Date(weeklyAnchorIso).getTime();
  }, [activeBuffs?.last_username_change, user?.weekly_reset_anchor]);

  // 根據玩家選擇模式排序：WK_SCORE (Option B: Betting Net / VIP^2) vs TOTAL_BANK
  const sortedLeaderboard: LeaderboardEntry[] = useMemo(() => {
    const list = [...(leaderboard || [])];
    list.sort((a, b) => {
      if (sortMode === 'WK_SCORE') {
        const scoreA = a.weighted_score ?? 0;
        const scoreB = b.weighted_score ?? 0;
        if (scoreB !== scoreA) return scoreB - scoreA;
        if ((b.weekly_net ?? 0) !== (a.weekly_net ?? 0)) {
          return (b.weekly_net ?? 0) - (a.weekly_net ?? 0);
        }
        return b.bank - a.bank;
      } else {
        if (b.bank !== a.bank) return b.bank - a.bank;
        return (b.weighted_score ?? 0) - (a.weighted_score ?? 0);
      }
    });
    return list.map((item, idx) => ({ ...item, rank: idx + 1 }));
  }, [leaderboard, sortMode]);

  const treasuryBank = system?.treasury_bank ?? 0;
  const feverThreshold = Math.max(1, system?.fever_threshold ?? 500000);
  const feverPct = Math.min(100, Math.floor((treasuryBank / feverThreshold) * 100));
  const isBloodMoon = Boolean(system?.is_blood_moon);
  const isHornForced = Boolean(system?.force_blood_moon_next_day);
  const posPlayersCount = system?.positive_bet_players_count ?? 0;
  const treasury10Pct = Math.floor(treasuryBank * 0.1);

  return (
    <main className="flex-1 overflow-y-auto pb-28 space-y-4 p-4 relative z-10">
      {/* SECTION 1: SYSTEM TELEMETRY & BLOOD MOON RADAR */}
      <section className="bg-black/40 backdrop-blur-md border border-white/10 rounded-none p-4 space-y-3 relative overflow-hidden">
        <div className="absolute top-0 right-0 w-2 h-2 border-t border-r border-rose-500/60"></div>

        <div className="flex items-center justify-between">
          <span className="text-[10px] uppercase tracking-[0.2em] text-zinc-500 font-mono flex items-center gap-1.5">
            <span className="text-rose-400/80">■</span> TREASURY
          </span>
          <div
            className={`flex items-center gap-1.5 px-2 py-0.5 text-[9px] font-mono tracking-wider border ${
              isBloodMoon
                ? 'bg-rose-500/20 border-rose-500 text-rose-200 font-bold'
                : isHornForced
                ? 'bg-amber-500/20 border-amber-500/50 text-amber-300'
                : 'bg-rose-500/10 border-rose-500/30 text-rose-300'
            }`}
          >
            <span
              className={`w-1.5 h-1.5 rounded-full animate-pulse ${
                isBloodMoon ? 'bg-rose-500' : isHornForced ? 'bg-amber-400' : 'bg-rose-400'
              }`}
            ></span>
            <span>
              {isBloodMoon
                ? 'BLOOD MOON: ACTIVE'
                : isHornForced
                ? 'BLOOD MOON: 07:00'
                : 'BLOOD MOON: STANDBY'}
            </span>
          </div>
        </div>

        <div className="space-y-1 pt-1">
          <div className="text-2xl font-bold font-mono text-zinc-100 tracking-tight flex items-baseline justify-between">
            <span>$ {treasuryBank.toLocaleString()}</span>
            <span className="text-[10px] font-mono text-amber-400 font-normal">
              1ST BONUS (10%): $ {treasury10Pct.toLocaleString()}
            </span>
          </div>
          <div className="flex items-center justify-between text-[10px] font-mono text-zinc-400 tracking-wide">
            <span>
              BLOOD MOON GOAL:{' '}
              <span className="text-rose-300">$ {feverThreshold.toLocaleString()}</span>
            </span>
            <span className="text-rose-400 font-semibold">{feverPct}%</span>
          </div>
        </div>

        <div className="w-full h-1.5 bg-white/5 border border-white/10 overflow-hidden relative">
          <div
            className="h-full bg-gradient-to-r from-rose-500 to-amber-500 transition-all duration-500 relative"
            style={{ width: `${feverPct}%` }}
          >
            <div className="absolute right-0 top-0 bottom-0 w-1 bg-white"></div>
          </div>
        </div>

        <div className="pt-2 border-t border-white/5 flex items-center justify-between text-[9px] font-mono text-zinc-500 uppercase tracking-wider">
          <span>DAILY SETTLE: 07:00 HKT</span>
          <span className="text-zinc-600">|</span>
          <span>WEEKLY PAYOUT: MON 07:00 HKT</span>
        </div>
      </section>

      {/* SECTION 2: AGENT CALLSIGN OVERRIDE */}
      <section className="bg-black/40 backdrop-blur-md border border-white/10 rounded-none p-3 space-y-2">
        <div className="flex items-center justify-between text-[9px] font-mono">
          <span className="uppercase tracking-[0.2em] text-zinc-500">
            USERNAME: <strong className="text-zinc-200">{user?.username || 'UNBOUND'}</strong>
          </span>
          <span className={isCallsignLockedThisWeek ? 'text-rose-400/90' : 'text-emerald-400/90'}>
            {isCallsignLockedThisWeek ? 'LOCKED UNTIL MON 07:00' : '1 CHANGE LEFT (PER WEEK)'}
          </span>
        </div>

        <form onSubmit={(e) => e.preventDefault()} className="flex items-center justify-between gap-2">
          <input
            type="text"
            enterKeyHint="done"
            disabled={isCallsignLockedThisWeek}
            value={callsignInput}
            onChange={(e) => setCallsignInput(e.target.value)}
            placeholder={
              isCallsignLockedThisWeek
                ? 'Locked until Mon 07:00 HKT...'
                : 'New username (2-20 chars)...'
            }
            maxLength={20}
            className="flex-1 bg-zinc-900 border border-white/15 px-2.5 py-1.5 font-mono text-xs text-zinc-100 rounded-none focus:outline-none focus:border-emerald-500/50 disabled:opacity-50"
          />
          <DebouncedButton
            type="submit"
            disabled={isCallsignLockedThisWeek || callsignInput.trim().length < 2}
            onAsyncClick={async () => {
              await updateUsername(callsignInput.trim());
              setCallsignInput('');
            }}
            className="bg-white/5 hover:bg-white/10 border border-white/20 px-3 py-1.5 font-mono text-[10px] uppercase tracking-wider text-zinc-200 shrink-0 rounded-none"
          >
            UPDATE
          </DebouncedButton>
        </form>
      </section>

      {/* SECTION 3: WEEKLY CHAMPIONSHIP & GLOBAL HIERARCHY */}
      <section className="bg-black/40 backdrop-blur-md border border-white/10 rounded-none p-4 space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-white/5 pb-3">
          <div className="flex items-center gap-2">
            <span className="text-emerald-400 text-xs">■</span>
            <span className="text-[10px] uppercase tracking-[0.2em] text-zinc-400 font-mono font-bold">
              LEADERBOARD
            </span>
          </div>
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => setSortMode('WK_SCORE')}
              className={`px-2 py-1 text-[9px] font-mono uppercase tracking-wider transition-colors ${
                sortMode === 'WK_SCORE'
                  ? 'bg-amber-500/15 border border-amber-500/40 text-amber-300 font-semibold'
                  : 'bg-white/5 hover:bg-white/10 border border-white/10 text-zinc-500'
              }`}
            >
              🏆 WEEKLY SCORE
            </button>
            <button
              type="button"
              onClick={() => setSortMode('TOTAL_BANK')}
              className={`px-2 py-1 text-[9px] font-mono uppercase tracking-wider transition-colors ${
                sortMode === 'TOTAL_BANK'
                  ? 'bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 font-semibold'
                  : 'bg-white/5 hover:bg-white/10 border border-white/10 text-zinc-500'
              }`}
            >
              💰 TOTAL BANK
            </button>
          </div>
        </div>

        {/* Sub-banner: Top 3 Podium Bounty Rules */}
        <div className="bg-amber-500/10 border border-amber-500/30 p-2.5 text-[9px] font-mono text-amber-200 space-y-1.5">
          <div className="flex items-center justify-between text-amber-300 font-bold">
            <span>TOP 3 REWARDS (BET NET &gt; $0 • N={posPlayersCount})</span>
            <span>MON 07:00</span>
          </div>
          <div className="space-y-1 text-zinc-300 leading-snug">
            <div className="flex items-start gap-2">
              <span className="text-amber-300 font-bold shrink-0 w-10">🥇 1ST</span>
              <span>$10k×VIP×N + 10% Treasury + Greater Prop + 2 TP</span>
            </div>
            <div className="flex items-start gap-2">
              <span className="text-zinc-200 font-bold shrink-0 w-10">🥈 2ND</span>
              <span>$5k×VIP×N + Weaker Prop + 1 TP</span>
            </div>
            <div className="flex items-start gap-2">
              <span className="text-amber-500 font-bold shrink-0 w-10">🥉 3RD</span>
              <span>$2.5k×VIP×N + 1 TP or PP</span>
            </div>
          </div>
        </div>

        {/* Leaderboard Stack */}
        <div className="space-y-1.5 font-mono max-h-[380px] overflow-y-auto pr-1">
          {sortedLeaderboard.length === 0 ? (
            <div className="p-4 text-center text-xs text-zinc-500 border border-dashed border-white/10">
              NO PLAYERS YET
            </div>
          ) : (
            sortedLeaderboard.map((entry) => {
              const rankStr = String(entry.rank).padStart(2, '0');
              const streakStr = String(entry.streak).padStart(2, '0');
              const betNet = entry.weekly_net ?? 0;
              const wScore = entry.weighted_score ?? 0;
              const isQualified = betNet > 0;

              let rowStyle =
                'border border-white/5 border-l-2 border-l-white/20 bg-black/40 hover:bg-white/[0.02]';
              if (entry.is_me) {
                rowStyle =
                  'border border-emerald-500/40 border-l-2 border-l-emerald-500 bg-emerald-500/10 shadow-[inset_0_0_12px_rgba(16,185,129,0.05)]';
              } else if (entry.rank <= 3 && isQualified && sortMode === 'WK_SCORE') {
                rowStyle =
                  'border border-white/15 border-l-2 border-l-amber-400 bg-amber-500/[0.04] hover:bg-amber-500/[0.08]';
              } else if (betNet < 0) {
                rowStyle =
                  'border border-white/5 border-l-2 border-l-rose-500/40 bg-black/40 hover:bg-white/[0.02]';
              }

              return (
                <div
                  key={`${entry.username}-${entry.rank}`}
                  className={`${rowStyle} p-2.5 flex items-center justify-between transition-colors`}
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <span
                      className={`text-sm font-bold w-5 tracking-tighter ${
                        entry.rank <= 3 && isQualified && sortMode === 'WK_SCORE'
                          ? 'text-amber-400'
                          : entry.is_me
                          ? 'text-emerald-400'
                          : 'text-zinc-500'
                      }`}
                    >
                      {rankStr}
                    </span>
                    <div className="space-y-0.5 truncate">
                      <div className="flex items-center gap-1.5">
                        <span
                          className={`text-xs font-bold truncate ${
                            entry.is_me ? 'text-emerald-300' : 'text-zinc-100'
                          }`}
                        >
                          {entry.username}
                        </span>
                        {entry.is_me && (
                          <span className="text-[9px] bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 px-1 py-0 font-semibold">
                            YOU
                          </span>
                        )}
                        <span className="text-[9px] px-1 py-0 border bg-white/5 text-zinc-400 border-white/10">
                          VIP {entry.vip}
                        </span>
                      </div>
                      <div className="flex items-center gap-2 text-[9px] text-zinc-500">
                        <span
                          className={
                            entry.streak >= 7
                              ? 'text-amber-400/90 font-medium'
                              : entry.streak > 0
                              ? 'text-emerald-400/80'
                              : 'text-zinc-600'
                          }
                        >
                          {entry.streak > 0 ? `🔥 ${streakStr}D` : '00D'}
                        </span>
                        <span>•</span>
                        <span>
                          BET NET: {betNet >= 0 ? '+$' : '-$'}
                          {Math.abs(betNet).toLocaleString()}
                        </span>
                      </div>
                    </div>
                  </div>

                  <div className="text-right shrink-0">
                    {sortMode === 'WK_SCORE' ? (
                      <>
                        <div
                          className={`text-xs font-bold tracking-tight ${
                            wScore > 0
                              ? 'text-emerald-400'
                              : wScore < 0
                              ? 'text-rose-400'
                              : 'text-zinc-400'
                          }`}
                        >
                          SCORE: {wScore > 0 ? `+${wScore.toLocaleString()}` : wScore.toLocaleString()}
                        </div>
                        <div className="text-[10px] text-zinc-400">
                          BANK: $ {entry.bank.toLocaleString()}
                        </div>
                      </>
                    ) : (
                      <>
                        <div className="text-xs font-bold text-zinc-100 tracking-tight">
                          BANK: $ {entry.bank.toLocaleString()}
                        </div>
                        <div
                          className={`text-[10px] ${
                            wScore > 0
                              ? 'text-emerald-400'
                              : wScore < 0
                              ? 'text-rose-400'
                              : 'text-zinc-500'
                          }`}
                        >
                          SCORE: {wScore.toLocaleString()}
                        </div>
                      </>
                    )}
                  </div>
                </div>
              );
            })
          )}
        </div>
      </section>
    </main>
  );
};