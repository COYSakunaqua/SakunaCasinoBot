// src/app/page.tsx
'use client';

import React, { useEffect, useState } from 'react';
import { useStore } from '@/store/useStore';
import { BankView } from '@/components/views/BankView';
import { RankView } from '@/components/views/RankView';
import { ArenaView } from '@/components/views/ArenaView';
import { TreesView } from '@/components/views/TreesView';
import { AuthBridge } from '@/components/views/AuthBridge';
import { TacticalManualModal } from '@/components/TacticalManualModal';
import { DebouncedButton } from '@/components/DebouncedButton';
import { PwaInstallControl } from '@/components/PwaInstallPrompt';
import { DiscordInviteButton } from '@/components/DiscordInviteButton';
import { ViewState } from '@/types/casino';

export default function HomePage() {
  const {
    user,
    matches,
    currentView,
    setCurrentView,
    setManualOpen,
    isAdminModalOpen,
    setAdminModalOpen,
    adminExecute,
    system,
    isWakingServer,
    wakeStatusText,
    toastMessage,
    restoreSession,
    syncForegroundData,
    logoutSession,
    isAuthenticated,
  } = useStore();

  const [revertEventId, setRevertEventId] = useState<string>('');
  const [settleEventId, setSettleEventId] = useState<string>('');
  const [settleChoice, setSettleChoice] = useState<'A' | 'B' | 'C'>('A');
  const [grantPropCode, setGrantPropCode] = useState<string>('P08');
  const [grantPropTier, setGrantPropTier] = useState<'greater' | 'weaker'>('greater');
  const [nowMs, setNowMs] = useState<number>(Date.now());

  useEffect(() => {
    restoreSession();
  }, [restoreSession]);

  useEffect(() => {
    if (!isAuthenticated) return;
    const handleVisibilityChange = () => {
      if (document.visibilityState === 'visible') {
        void syncForegroundData();
      }
    };
    const handleFocus = () => {
      void syncForegroundData();
    };
    const handlePageShow = (event: PageTransitionEvent) => {
      if (event.persisted) {
        void syncForegroundData();
      }
    };

    document.addEventListener('visibilitychange', handleVisibilityChange);
    window.addEventListener('focus', handleFocus);
    window.addEventListener('pageshow', handlePageShow);
    const syncTimer = setInterval(() => {
      if (document.visibilityState === 'visible') {
        void syncForegroundData();
      }
    }, 20000);
    return () => {
      document.removeEventListener('visibilitychange', handleVisibilityChange);
      window.removeEventListener('focus', handleFocus);
      window.removeEventListener('pageshow', handlePageShow);
      clearInterval(syncTimer);
    };
  }, [isAuthenticated, syncForegroundData]);

  useEffect(() => {
    const timer = setInterval(() => setNowMs(Date.now()), 5000);
    return () => clearInterval(timer);
  }, []);

  const isLiveBloodMoon = Boolean(
    system.is_blood_moon &&
      (!system.blood_moon_expires_at ||
        new Date(system.blood_moon_expires_at).getTime() > nowMs)
  );

  const navTabs: { id: ViewState; label: string }[] = [
    { id: 'RANK', label: 'RANK' },
    { id: 'BANK', label: 'BANK' },
    { id: 'ARENA', label: 'ARENA' },
    { id: 'TREES', label: 'TREES' },
  ];

  const isMastermind = Boolean(user?.is_admin);

  return (
    <div
      className={`relative w-full max-w-[420px] mx-auto min-h-screen flex flex-col border-x shadow-2xl terminal-grid transition-all duration-500 ${
        isLiveBloodMoon
          ? 'bg-[#100508] border-rose-500/40 shadow-[0_0_45px_rgba(244,63,94,0.28)]'
          : 'bg-zinc-950 border-white/5'
      }`}
    >
      {/* Global [?] Tactical Manual & 10-Prop Codex Modal */}
      <TacticalManualModal />

      {/* Mastermind Admin & UAT Sandbox Console Modal (Only accessible when logged in via Mastermind PIN) */}
      {isAuthenticated && isMastermind && isAdminModalOpen && (
        <div className="fixed inset-0 z-50 bg-black/85 backdrop-blur-md flex items-center justify-center p-4 font-mono">
          <div className="w-full max-w-[400px] max-h-[85vh] bg-zinc-950 border border-amber-500/40 border-l-2 border-l-amber-400 flex flex-col shadow-2xl">
            <div className="px-4 py-3 border-b border-white/10 flex items-center justify-between bg-black/80">
              <div className="flex items-center gap-2">
                <span className="w-2 h-2 bg-amber-400 status-pulse"></span>
                <span className="text-xs font-bold text-amber-300 tracking-wider">
                  // MASTERMIND_ADMIN_CONSOLE
                </span>
              </div>
              <button
                type="button"
                onClick={() => setAdminModalOpen(false)}
                className="px-2 py-0.5 bg-white/5 hover:bg-white/15 border border-white/15 text-[10px] text-zinc-300"
              >
                [CLOSE X]
              </button>
            </div>

            <div className="p-4 overflow-y-auto space-y-4 text-[11px] text-zinc-300">
              {/* 1. REFUND & SETTLEMENT MANAGEMENT */}
              <div className="space-y-2 bg-black/60 border border-white/10 p-3">
                <div className="text-[10px] font-bold text-rose-400 uppercase tracking-wider">
                  // 01. REFUND / REVERT &amp; RESPEC OPS
                </div>

                <form onSubmit={(e) => e.preventDefault()} className="space-y-1.5">
                  <input
                    type="number"
                    enterKeyHint="done"
                    value={revertEventId}
                    onChange={(e) => setRevertEventId(e.target.value)}
                    placeholder="Event ID to Refund / Revert / Void..."
                    className="w-full bg-zinc-900 border border-white/20 px-2.5 py-1.5 text-xs text-zinc-100"
                  />
                  <div className="grid grid-cols-2 gap-1.5">
                    <DebouncedButton
                      type="submit"
                      disabled={!revertEventId.trim()}
                      onAsyncClick={async () => {
                        await adminExecute('REVERT_EVENT', { event_id: revertEventId.trim() });
                        setRevertEventId('');
                      }}
                      className="px-2.5 py-1.5 bg-rose-500/20 hover:bg-rose-500/30 border border-rose-500 text-rose-200 text-[10px] font-bold"
                    >
                      ↺ REVERT MATCH
                    </DebouncedButton>
                    <DebouncedButton
                      disabled={!revertEventId.trim()}
                      onAsyncClick={async () => {
                        await adminExecute('VOID_EVENT', { event_id: revertEventId.trim() });
                        setRevertEventId('');
                      }}
                      className="px-2.5 py-1.5 bg-orange-500/20 hover:bg-orange-500/30 border border-orange-400 text-orange-200 text-[10px] font-bold"
                    >
                      🚫 VOID &amp; REFUND
                    </DebouncedButton>
                  </div>
                </form>

                <DebouncedButton
                  onAsyncClick={() => adminExecute('RESPEC_ALL')}
                  className="w-full py-2 bg-amber-500/15 hover:bg-amber-500/25 border border-amber-500/40 text-amber-300 text-[10px] font-bold uppercase tracking-wider"
                >
                  [ ♻️ REFUND ALL PLAYERS SPENT TP &amp; PP (RESPEC_ALL) ]
                </DebouncedButton>
              </div>

              {/* 2. PROP ARSENAL SPAWNER & BELT RESET */}
              <div className="space-y-2 bg-black/60 border border-white/10 p-3">
                <div className="text-[10px] font-bold text-cyan-400 uppercase tracking-wider">
                  // 02. TACTICAL PROP SPAWNER (P01 ~ P10)
                </div>

                <div className="grid grid-cols-3 gap-1.5">
                  <select
                    value={grantPropCode}
                    onChange={(e) => setGrantPropCode(e.target.value)}
                    className="bg-zinc-900 border border-white/20 text-xs text-zinc-100 p-1.5"
                  >
                    {['P01', 'P02', 'P03', 'P04', 'P05', 'P06', 'P07', 'P08', 'P09', 'P10'].map(
                      (c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      )
                    )}
                  </select>
                  <select
                    value={grantPropTier}
                    onChange={(e) => setGrantPropTier(e.target.value as 'greater' | 'weaker')}
                    className="bg-zinc-900 border border-white/20 text-xs text-zinc-100 p-1.5"
                  >
                    <option value="greater">GREATER</option>
                    <option value="weaker">WEAKER</option>
                  </select>
                  <DebouncedButton
                    onAsyncClick={() =>
                      adminExecute('GRANT_PROP', {
                        prop_code: grantPropCode,
                        tier: grantPropTier,
                      })
                    }
                    className="bg-cyan-500/20 hover:bg-cyan-500/30 border border-cyan-400 text-cyan-200 text-[10px] font-bold"
                  >
                    [ + SPAWN ]
                  </DebouncedButton>
                </div>

                <DebouncedButton
                  onAsyncClick={() => adminExecute('CLEAR_BELT_AND_COOLDOWNS')}
                  className="w-full py-2 bg-white/5 hover:bg-white/15 border border-white/20 text-zinc-200 text-[10px] font-bold uppercase"
                >
                  [ 🧹 CLEAR 5-SLOT BELT &amp; RESET ALL DAILY COOLDOWNS ]
                </DebouncedButton>
              </div>

              {/* 3. ACCOUNT SANDBOX TWEAKS */}
              <div className="space-y-2 bg-black/60 border border-white/10 p-3">
                <div className="text-[10px] font-bold text-emerald-400 uppercase tracking-wider">
                  // 03. SANDBOX FUNDS, VIP &amp; STREAK TWEAKER
                </div>

                <div className="grid grid-cols-2 gap-1.5">
                  <DebouncedButton
                    onAsyncClick={() => adminExecute('TWEAK_SELF', { add_bank: 500000 })}
                    className="py-1.5 bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 text-[10px] font-bold"
                  >
                    [ +$500,000 BANK ]
                  </DebouncedButton>
                  <DebouncedButton
                    onAsyncClick={() => adminExecute('TWEAK_SELF', { add_tp: 5, add_pp: 5 })}
                    className="py-1.5 bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 text-[10px] font-bold"
                  >
                    [ +5 TP &amp; +5 PP ]
                  </DebouncedButton>
                  <DebouncedButton
                    onAsyncClick={() =>
                      adminExecute('TWEAK_SELF', { set_vip: user?.vip === 1 ? 8 : 1 })
                    }
                    className="py-1.5 bg-white/5 border border-white/15 text-zinc-200 text-[10px]"
                  >
                    [ TOGGLE VIP 1 / VIP 8 ]
                  </DebouncedButton>
                  <DebouncedButton
                    onAsyncClick={() =>
                      adminExecute('TWEAK_SELF', { set_streak: (user?.streak ?? 0) >= 7 ? 2 : 7 })
                    }
                    className="py-1.5 bg-white/5 border border-white/15 text-zinc-200 text-[10px]"
                  >
                    [ TOGGLE STREAK 2D / 7D ]
                  </DebouncedButton>
                </div>
              </div>

              {/* 4. MATCH ORACLE, FORCE SETTLE & BLOOD MOON */}
              <div className="space-y-2 bg-black/60 border border-white/10 p-3">
                <div className="text-[10px] font-bold text-amber-400 uppercase tracking-wider">
                  // 04. MATCHES, FORCE SETTLE &amp; BLOOD MOON
                </div>

                <div className="grid grid-cols-2 gap-1.5">
                  <DebouncedButton
                    onAsyncClick={() => adminExecute('SEED_MOCK_MATCHES')}
                    className="py-1.5 bg-amber-500/15 border border-amber-500/40 text-amber-300 text-[10px] font-bold"
                  >
                    [ ⚽ SEED 5 MOCK MATCHES ]
                  </DebouncedButton>
                  <DebouncedButton
                    onAsyncClick={() => adminExecute('FETCH_LIVE_MATCHES')}
                    className="py-1.5 bg-white/5 border border-white/15 text-zinc-200 text-[10px]"
                  >
                    [ 📡 FETCH LIVE ODDS API ]
                  </DebouncedButton>
                </div>

                <DebouncedButton
                  onAsyncClick={() => adminExecute('SETTLE_LIVE_MATCHES')}
                  className="w-full py-1.5 bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 text-[10px] font-bold"
                >
                  [ ⚖️ AUTO-SETTLE FINISHED ]
                </DebouncedButton>

                <div className="flex items-center gap-1.5 pt-1">
                  <select
                    value={settleEventId}
                    onChange={(e) => setSettleEventId(e.target.value)}
                    className="flex-1 bg-zinc-900 border border-white/20 text-[10px] text-zinc-100 p-1.5 truncate"
                  >
                    <option value="">-- Select Open Match to Settle --</option>
                    {matches.map((m) => (
                      <option key={m.event_id} value={String(m.event_id)}>
                        #{m.event_id} [{m.league}] {m.clean_title || m.title}
                      </option>
                    ))}
                  </select>
                  <select
                    value={settleChoice}
                    onChange={(e) => setSettleChoice(e.target.value as 'A' | 'B' | 'C')}
                    className="bg-zinc-900 border border-white/20 text-[10px] text-zinc-100 p-1.5"
                  >
                    <option value="A">WIN: A</option>
                    <option value="B">WIN: B</option>
                    <option value="C">WIN: C</option>
                  </select>
                  <DebouncedButton
                    disabled={!settleEventId}
                    onAsyncClick={async () => {
                      await adminExecute('FORCE_SETTLE_EVENT', {
                        event_id: settleEventId,
                        winning_choice: settleChoice,
                      });
                      setSettleEventId('');
                    }}
                    className="px-2.5 py-1.5 bg-emerald-500/20 border border-emerald-500 text-emerald-300 text-[10px] font-bold shrink-0"
                  >
                    [ SETTLE ]
                  </DebouncedButton>
                </div>

                <div className="grid grid-cols-2 gap-1.5 pt-1">
                  <DebouncedButton
                    onAsyncClick={() => adminExecute('TOGGLE_BLOOD_MOON')}
                    className="py-1.5 bg-rose-500/20 border border-rose-500/50 text-rose-300 text-[10px] font-bold"
                  >
                    [ 🩸 TOGGLE BLOOD MOON ]
                  </DebouncedButton>
                  <DebouncedButton
                    onAsyncClick={() => adminExecute('FUND_TREASURY')}
                    className="py-1.5 bg-white/5 border border-white/15 text-zinc-200 text-[10px]"
                  >
                    [ 🏦 +$200K TREASURY ]
                  </DebouncedButton>
                </div>

                <DebouncedButton
                  onAsyncClick={() => adminExecute('TEST_WEEKLY_PODIUM')}
                  className="w-full py-1.5 bg-amber-500/15 border border-amber-500/40 text-amber-200 text-[10px] font-bold"
                >
                  [ 🏆 FORCE PAYOUT WEEKLY TOP-3 PODIUM NOW ]
                </DebouncedButton>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Ultra-Clean Top Bar (Only shown when authenticated) */}
      {isAuthenticated && user && (
        <header
          className={`sticky top-0 z-30 backdrop-blur-md border-b px-4 py-2.5 flex items-center justify-between font-mono transition-colors duration-500 ${
            isLiveBloodMoon
              ? 'bg-[#120609]/95 border-rose-500/30'
              : 'bg-zinc-950/95 border-white/10'
          }`}
        >
          {/* Left: Player Callsign & VIP + Blood Moon Indicator */}
          <div className="flex items-center space-x-2">
            <span className="text-xs font-bold text-zinc-100">
              {user.username}
            </span>
            <span className="text-[10px] px-1.5 py-0.5 bg-white/5 border border-white/10 text-zinc-400">
              VIP {user.vip}
            </span>
            {isLiveBloodMoon && (
              <span className="text-[9px] px-1.5 py-0.5 bg-rose-500/20 border border-rose-500 text-rose-300 font-bold status-pulse">
                BLOOD MOON
              </span>
            )}
          </div>

          {/* Right: Arena Balance (only in ARENA) + [⚡ ADMIN] + [?] Manual + Logout */}
          <div className="flex items-center space-x-1.5 text-xs">
            {currentView === 'ARENA' && (
              <span className="text-emerald-400 font-bold text-[11px] mr-1">
                $ {user.bank.toLocaleString()}
              </span>
            )}
            {isMastermind && (
              <button
                type="button"
                onClick={() => setAdminModalOpen(true)}
                className="px-2 py-0.5 bg-amber-500/20 hover:bg-amber-500/30 border border-amber-400 text-amber-300 text-[10px] font-bold"
                title="Mastermind Admin & Sandbox Console"
              >
                ⚡ ADMIN
              </button>
            )}
            <PwaInstallControl variant="header" />
            <DiscordInviteButton variant="header" />
            <button
              type="button"
              onClick={() => setManualOpen(true)}
              className="px-2 py-0.5 bg-white/5 hover:bg-white/15 border border-white/20 text-zinc-200 text-[11px] font-bold"
              title="Rules & Props Info"
            >
              ?
            </button>
            <button
              type="button"
              onClick={logoutSession}
              className="px-1.5 py-0.5 bg-white/5 hover:bg-rose-950/40 border border-white/10 text-zinc-500 hover:text-rose-300 text-[10px]"
              title="Sign Out"
            >
              ⏻
            </button>
          </div>
        </header>
      )}

      {/* Server Cold-Start Wake-Up Banner */}
      {isWakingServer && (
        <div className="mx-4 mt-2 p-2.5 border border-amber-500/60 bg-amber-950/75 text-amber-200 font-mono text-xs tracking-wide z-20 flex items-center gap-2">
          <span className="w-2 h-2 bg-amber-400 status-pulse shrink-0"></span>
          <span>{wakeStatusText || '正在喚醒雲端伺服器，請稍候...'}</span>
        </div>
      )}

      {/* Global Toast Notification */}
      {toastMessage && (
        <div
          className={`mx-4 mt-2 p-2.5 border font-mono text-xs tracking-wide z-20 ${
            toastMessage.type === 'error'
              ? 'bg-rose-950/80 border-rose-500 text-rose-200'
              : 'bg-emerald-950/80 border-emerald-500 text-emerald-200'
          }`}
        >
          &gt;&gt; {toastMessage.text}
        </div>
      )}

      {/* Main View Switcher */}
      {!isAuthenticated || currentView === 'AUTH' ? (
        <>
          <AuthBridge />
          <DiscordInviteButton variant="banner" />
          <PwaInstallControl variant="banner" />
        </>
      ) : currentView === 'RANK' ? (
        <RankView />
      ) : currentView === 'ARENA' ? (
        <ArenaView />
      ) : currentView === 'TREES' ? (
        <TreesView />
      ) : (
        <BankView />
      )}

      {/* Bottom 4-Tab Navigation Dock (Only shown when authenticated) */}
      {isAuthenticated && (
        <nav
          className={`fixed bottom-0 left-1/2 -translate-x-1/2 w-full max-w-[420px] z-40 border-t grid grid-cols-4 h-12 text-[11px] font-mono transition-colors duration-500 ${
            isLiveBloodMoon
              ? 'bg-[#120609] border-rose-500/30'
              : 'bg-zinc-950 border-white/10'
          }`}
        >
          {navTabs.map((tab) => {
            const isActive = currentView === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setCurrentView(tab.id)}
                className={`flex items-center justify-center transition-colors ${
                  isActive
                    ? 'text-emerald-400 bg-emerald-500/10 border-t-2 border-emerald-500 font-bold tracking-wider'
                    : 'text-zinc-500 hover:text-zinc-300'
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </nav>
      )}
    </div>
  );
}