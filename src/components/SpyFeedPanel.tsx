// src/components/SpyFeedPanel.tsx
'use client';

import React, { useEffect, useState } from 'react';
import { useStore } from '@/store/useStore';
import { getChoiceLabel } from '@/utils/matchLabels';

interface SpyFeedPanelProps {
  variant?: 'compact' | 'card';
}

export const SpyFeedPanel: React.FC<SpyFeedPanelProps> = ({ variant = 'compact' }) => {
  const { spyResultModal, closeSpyModal, matches, myBets, focusArenaMatch } = useStore();
  const [expandedFadeKey, setExpandedFadeKey] = useState<string | null>(null);
  const [nowSec, setNowSec] = useState<number>(() => Math.floor(Date.now() / 1000));

  useEffect(() => {
    const timer = setInterval(() => setNowSec(Math.floor(Date.now() / 1000)), 5000);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    setExpandedFadeKey(null);
  }, [spyResultModal?.target_username]);

  if (!spyResultModal) return null;

  const isCard = variant === 'card';
  const containerClass = isCard
    ? 'mt-3 p-3 bg-zinc-900 border border-cyan-500/50 space-y-2 font-mono text-xs'
    : 'pt-2 border-t border-cyan-500/40 space-y-1.5 text-[10px] font-mono';

  const getMatchOdds = (match: (typeof matches)[number] | undefined, choice: 'A' | 'B' | 'C') => {
    if (!match) return null;
    if (choice === 'A') return match.odds_a;
    if (choice === 'B') return match.odds_b;
    return match.odds_c;
  };

  return (
    <div className={containerClass}>
      <div
        className={`flex items-center justify-between ${
          isCard ? 'border-b border-white/10 pb-1.5' : ''
        }`}
      >
        <span className="text-cyan-400 font-bold">
          SPY FEED · {spyResultModal.target_username} (VIP {spyResultModal.target_vip})
        </span>
        <button
          type="button"
          onClick={closeSpyModal}
          className="text-[10px] text-zinc-400 hover:text-white px-1"
          aria-label="關閉偷窺鏡結果"
        >
          ✕
        </button>
      </div>

      {spyResultModal.target_active_bets.length === 0 ? (
        <p className={`${isCard ? 'text-[11px]' : 'text-[10px]'} text-zinc-500`}>
          目前沒有進行中的注單。
        </p>
      ) : (
        <div
          className={`space-y-1.5 overflow-y-auto pr-0.5 ${
            isCard ? 'max-h-[45vh]' : 'max-h-[38vh]'
          }`}
        >
          {spyResultModal.target_active_bets.map((b: any) => {
            const eventId = Number(b.event_id);
            const targetChoice = b.choice as 'A' | 'B' | 'C';
            const title = b.event_title || `Event #${eventId}`;
            const betKey = String(b.bet_id ?? `${eventId}-${targetChoice}`);

            const match = matches.find((m) => Number(m.event_id) === eventId);
            const commenceTime = match?.commence_time ?? b.commence_time ?? null;
            const isEventLocked =
              !match ||
              (b.event_status !== undefined &&
                b.event_status !== null &&
                Number(b.event_status) !== 0) ||
              (commenceTime !== null && Number(commenceTime) <= nowSec);

            const myPendingOnEvent = (myBets || []).filter(
              (mb) => mb.status === 'pending' && Number(mb.event_id) === eventId
            );
            const isMysteryLocked = myPendingOnEvent.some((mb) => Boolean(mb.is_mystery_box));
            const myLockedChoice = myPendingOnEvent[0]?.choice;

            const canFollow =
              !isEventLocked &&
              !isMysteryLocked &&
              (!myLockedChoice || myLockedChoice === targetChoice);

            const fadeChoices = (['A', 'B', 'C'] as const).filter((c) => c !== targetChoice);
            const hasAnyValidFade =
              !isEventLocked &&
              !isMysteryLocked &&
              fadeChoices.some((c) => !myLockedChoice || myLockedChoice === c);

            const isFadeExpanded = expandedFadeKey === betKey && hasAnyValidFade;

            return (
              <div
                key={betKey}
                className={`${
                  isCard ? 'p-2 text-[11px]' : 'p-1.5 text-[10px]'
                } bg-black/60 border border-white/10 space-y-1.5`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0 flex-1 space-y-0.5">
                    <div className="text-zinc-100 font-bold leading-snug break-words">
                      {title}
                    </div>
                    <div className="text-zinc-400">
                      押注：<strong className="text-white">{getChoiceLabel(title, targetChoice)}</strong>
                    </div>
                  </div>
                  <span className="text-emerald-400 shrink-0 font-bold">
                    ${Number(b.amount).toLocaleString()} @ {b.locked_odds}x
                  </span>
                </div>

                {isEventLocked ? (
                  <div className="w-full py-1 text-center bg-zinc-900/80 border border-white/10 text-zinc-500 text-[10px]">
                    🔒 已鎖盤
                  </div>
                ) : isMysteryLocked ? (
                  <div className="w-full py-1 text-center bg-amber-500/10 border border-amber-500/30 text-amber-300/80 text-[10px]">
                    🎁 盲盒鎖定
                  </div>
                ) : (
                  <div className="space-y-1.5">
                    <div className="grid grid-cols-2 gap-1.5">
                      <button
                        type="button"
                        disabled={!canFollow}
                        onClick={() => focusArenaMatch(eventId, targetChoice, 'follow')}
                        className={`py-1 px-2 border text-[10px] font-bold transition-colors ${
                          canFollow
                            ? 'bg-emerald-500/15 hover:bg-emerald-500/25 border-emerald-500/50 text-emerald-300'
                            : 'bg-zinc-900/60 border-white/10 text-zinc-500 cursor-not-allowed'
                        }`}
                      >
                        {!canFollow
                          ? '已押對邊'
                          : myLockedChoice === targetChoice
                          ? '⚡ 跟單（加注）'
                          : '⚡ 跟單'}
                      </button>
                      <button
                        type="button"
                        disabled={!hasAnyValidFade}
                        onClick={() =>
                          setExpandedFadeKey((prev) => (prev === betKey ? null : betKey))
                        }
                        className={`py-1 px-2 border text-[10px] font-bold transition-colors ${
                          hasAnyValidFade
                            ? 'bg-rose-500/15 hover:bg-rose-500/25 border-rose-500/50 text-rose-300'
                            : 'bg-zinc-900/60 border-white/10 text-zinc-500 cursor-not-allowed'
                        }`}
                      >
                        {!hasAnyValidFade
                          ? '已押同邊'
                          : isFadeExpanded
                          ? '⚔ 反買 ▴'
                          : '⚔ 反買 ▾'}
                      </button>
                    </div>

                    {isFadeExpanded && (
                      <div className="grid grid-cols-2 gap-1.5 pt-0.5">
                        {fadeChoices.map((c) => {
                          const choiceAllowed = !myLockedChoice || myLockedChoice === c;
                          const liveOdds = getMatchOdds(match, c);
                          const label = getChoiceLabel(title, c);
                          return (
                            <button
                              key={c}
                              type="button"
                              disabled={!choiceAllowed}
                              onClick={() => focusArenaMatch(eventId, c, 'fade')}
                              className={`py-1 px-1.5 border text-[10px] leading-tight break-words transition-colors ${
                                choiceAllowed
                                  ? 'bg-cyan-500/15 hover:bg-cyan-500/25 border-cyan-500/50 text-cyan-200 font-bold'
                                  : 'bg-zinc-900/60 border-white/10 text-zinc-500 cursor-not-allowed'
                              }`}
                            >
                              <div>買 {label}</div>
                              {liveOdds !== null && (
                                <div className="text-[9px] text-amber-300 font-normal">
                                  {Number(liveOdds).toFixed(2)}x
                                </div>
                              )}
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
