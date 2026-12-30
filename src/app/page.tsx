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
  const [pendingAdminConfirm, setPendingAdminConfirm] = useState<{
    title: string;
    warning: string;
    action: string;
    payload?: Record<string, any>;
    onSuccess?: () => void;
  } | null>(null);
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
                  管理員控制台 (ADMIN CONSOLE)
                </span>
              </div>
              <button
                type="button"
                onClick={() => {
                  setPendingAdminConfirm(null);
                  setAdminModalOpen(false);
                }}
                className="px-2 py-0.5 bg-white/5 hover:bg-white/15 border border-white/15 text-[10px] text-zinc-300"
              >
                關閉 ✕
              </button>
            </div>

            <div className="p-4 overflow-y-auto overflow-x-hidden space-y-4 text-[11px] text-zinc-300">
              {/* 01. 賽事盤口與結算（正式環境可用） */}
              <div className="space-y-2 bg-black/60 border border-white/10 p-3">
                <div className="text-[10px] font-bold text-emerald-400 tracking-wider">
                  01. 賽事盤口與結算（MATCHES &amp; SETTLEMENT）
                </div>

                <div className="grid grid-cols-2 gap-1.5">
                  <DebouncedButton
                    onAsyncClick={() => adminExecute('FETCH_LIVE_MATCHES')}
                    className="w-full py-1.5 px-2 bg-white/5 hover:bg-white/15 border border-white/15 text-zinc-200 text-[10px] font-bold leading-snug"
                  >
                    📡 抓取最新盤口
                  </DebouncedButton>
                  <button
                    type="button"
                    onClick={() =>
                      setPendingAdminConfirm({
                        title: '自動結算所有已完賽場次',
                        warning: '此操作將立即對所有已完賽賽事執行結算，並直接變動正式玩家的餘額、戰績與國庫稅收。',
                        action: 'SETTLE_LIVE_MATCHES',
                      })
                    }
                    className="w-full py-1.5 px-2 bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/40 text-emerald-300 text-[10px] font-bold leading-snug"
                  >
                    ⚖️ 自動結算已完賽
                  </button>
                </div>

                <div className="space-y-1.5 pt-1">
                  <select
                    value={settleEventId}
                    onChange={(e) => setSettleEventId(e.target.value)}
                    className="w-full min-w-0 bg-zinc-900 border border-white/20 text-[10px] text-zinc-100 p-1.5"
                  >
                    <option value="">-- 選擇待開賽場次 --</option>
                    {matches.map((m) => (
                      <option key={m.event_id} value={String(m.event_id)}>
                        #{m.event_id} [{m.league}] {m.clean_title || m.title}
                      </option>
                    ))}
                  </select>
                  <div className="grid grid-cols-2 gap-1.5">
                    <select
                      value={settleChoice}
                      onChange={(e) => setSettleChoice(e.target.value as 'A' | 'B' | 'C')}
                      className="w-full min-w-0 bg-zinc-900 border border-white/20 text-[10px] text-zinc-100 p-1.5"
                    >
                      <option value="A">主勝 (A)</option>
                      <option value="B">和局 (B)</option>
                      <option value="C">客勝 (C)</option>
                    </select>
                    <button
                      type="button"
                      disabled={!settleEventId}
                      onClick={() => {
                        const targetMatch = matches.find(
                          (m) => String(m.event_id) === settleEventId
                        );
                        const matchLabel = targetMatch
                          ? `#${targetMatch.event_id} [${targetMatch.league}] ${
                              targetMatch.clean_title || targetMatch.title
                            }`
                          : `#${settleEventId}`;
                        const choiceLabel =
                          settleChoice === 'A'
                            ? '主勝 (A)'
                            : settleChoice === 'B'
                            ? '和局 (B)'
                            : '客勝 (C)';
                        setPendingAdminConfirm({
                          title: '手動強制結算賽事',
                          warning: `確定將「${matchLabel}」強制結算為「${choiceLabel}」嗎？所有押注此場次的玩家注單將立即派彩或判輸。`,
                          action: 'FORCE_SETTLE_EVENT',
                          payload: {
                            event_id: settleEventId,
                            winning_choice: settleChoice,
                          },
                          onSuccess: () => setSettleEventId(''),
                        });
                      }}
                      className="w-full px-2 py-1.5 bg-emerald-500/20 hover:bg-emerald-500/30 disabled:opacity-40 disabled:cursor-not-allowed border border-emerald-500 text-emerald-300 text-[10px] font-bold"
                    >
                      強制結算 (SETTLE)
                    </button>
                  </div>
                </div>
              </div>

              {/* 02. 賽事沖銷、作廢與全體重置（正式環境可用） */}
              <div className="space-y-2 bg-black/60 border border-white/10 p-3">
                <div className="text-[10px] font-bold text-rose-400 tracking-wider">
                  02. 賽事沖銷、作廢與全體重置（REVERT / VOID &amp; RESPEC）
                </div>

                <form onSubmit={(e) => e.preventDefault()} className="space-y-1.5">
                  <input
                    type="number"
                    enterKeyHint="done"
                    value={revertEventId}
                    onChange={(e) => setRevertEventId(e.target.value)}
                    placeholder="輸入賽事 Event ID..."
                    className="w-full bg-zinc-900 border border-white/20 px-2.5 py-1.5 text-xs text-zinc-100"
                  />
                  <div className="grid grid-cols-2 gap-1.5">
                    <button
                      type="button"
                      disabled={!revertEventId.trim()}
                      onClick={() => {
                        const eid = revertEventId.trim();
                        setPendingAdminConfirm({
                          title: '賽果倒帶 (REVERT)',
                          warning: `確定將 Event ID #${eid} 執行賽果倒帶嗎？此操作將追回已派發獎金、還原帳本，並將賽事重新設為未結算狀態。`,
                          action: 'REVERT_EVENT',
                          payload: { event_id: eid },
                          onSuccess: () => setRevertEventId(''),
                        });
                      }}
                      className="w-full px-2 py-1.5 bg-rose-500/20 hover:bg-rose-500/30 disabled:opacity-40 disabled:cursor-not-allowed border border-rose-500 text-rose-200 text-[10px] font-bold"
                    >
                      ↺ 賽果倒帶 (REVERT)
                    </button>
                    <button
                      type="button"
                      disabled={!revertEventId.trim()}
                      onClick={() => {
                        const eid = revertEventId.trim();
                        setPendingAdminConfirm({
                          title: '作廢賽事並退款 (VOID)',
                          warning: `確定永久作廢 Event ID #${eid} 嗎？所有玩家的下注本金將全額退還，賽事無法恢復。`,
                          action: 'VOID_EVENT',
                          payload: { event_id: eid },
                          onSuccess: () => setRevertEventId(''),
                        });
                      }}
                      className="w-full px-2 py-1.5 bg-orange-500/20 hover:bg-orange-500/30 disabled:opacity-40 disabled:cursor-not-allowed border border-orange-400 text-orange-200 text-[10px] font-bold"
                    >
                      🚫 作廢並退款 (VOID)
                    </button>
                  </div>
                </form>

                <button
                  type="button"
                  onClick={() =>
                    setPendingAdminConfirm({
                      title: '全體重置並退還 TP 與 PP',
                      warning: '高風險操作：這將重置「所有玩家」的天賦樹與道具機率配置，並退還所有已消耗的 TP 與 PP。確定執行嗎？',
                      action: 'RESPEC_ALL',
                    })
                  }
                  className="w-full py-2 bg-amber-500/15 hover:bg-amber-500/25 border border-amber-500/40 text-amber-300 text-[10px] font-bold tracking-wider"
                >
                  ♻️ 全體退還已消耗 TP 與 PP (RESPEC_ALL)
                </button>
              </div>

              {/* 03. 系統狀態控制（正式環境可用） */}
              <div className="space-y-2 bg-black/60 border border-white/10 p-3">
                <div className="text-[10px] font-bold text-amber-400 tracking-wider">
                  03. 系統狀態控制（SYSTEM STATE）
                </div>

                <button
                  type="button"
                  onClick={() =>
                    setPendingAdminConfirm({
                      title: `${isLiveBloodMoon ? '關閉' : '開啟'}血月狂熱狀態`,
                      warning: `確定要立即「${
                        isLiveBloodMoon ? '關閉' : '開啟 24 小時'
                      }」血月狂熱嗎？此操作將立即影響所有玩家（全服 0% 免稅、輸單 20% 退水、All-in 2.2x 暴擊）。`,
                      action: 'TOGGLE_BLOOD_MOON',
                    })
                  }
                  className="w-full py-2 bg-rose-500/20 hover:bg-rose-500/30 border border-rose-500/50 text-rose-300 text-[10px] font-bold"
                >
                  🩸 切換血月狂熱狀態 (TOGGLE_BLOOD_MOON)
                </button>
              </div>

              {/* 測試沙盒工具（預設收合，僅 Mastermind 可用） */}
              <details className="bg-black/40 border border-dashed border-zinc-600/60 p-3">
                <summary className="cursor-pointer text-[10px] font-bold text-zinc-300 hover:text-white select-none">
                  🧪 測試沙盒工具 (SANDBOX · 正式環境可用)
                </summary>

                <div className="pt-3 space-y-3">
                  <div className="p-2 bg-cyan-500/10 border border-cyan-500/30 text-[10px] text-cyan-200/90 leading-snug">
                    ℹ 個人測試工具僅影響 Mastermind 帳號本身（不影響正式玩家）；下方全服測試指令會影響所有玩家，請謹慎使用。
                  </div>

                  {/* 道具發放與腰帶重置（僅限自身） */}
                  <div className="space-y-2 bg-black/60 border border-white/10 p-2.5">
                    <div className="text-[10px] font-bold text-cyan-400 tracking-wider">
                      道具發放與冷卻重置 (P01 ~ P10 · 僅限自身)
                    </div>
                    <div className="grid grid-cols-3 gap-1.5">
                      <select
                        value={grantPropCode}
                        onChange={(e) => setGrantPropCode(e.target.value)}
                        className="col-span-2 w-full min-w-0 bg-zinc-900 border border-white/20 text-[10px] text-zinc-100 p-1.5"
                      >
                        {[
                          { code: 'P01', label: 'P01 吸血卡' },
                          { code: 'P02', label: 'P02 血月號角' },
                          { code: 'P03', label: 'P03 天賦書' },
                          { code: 'P04', label: 'P04 定存膠囊' },
                          { code: 'P05', label: 'P05 劫國庫' },
                          { code: 'P06', label: 'P06 VIP 折扣券' },
                          { code: 'P07', label: 'P07 連勝點火' },
                          { code: 'P08', label: 'P08 賠率 1.5x' },
                          { code: 'P09', label: 'P09 免稅卡' },
                          { code: 'P10', label: 'P10 偷窺鏡' },
                        ].map((p) => (
                          <option key={p.code} value={p.code}>
                            {p.label}
                          </option>
                        ))}
                      </select>
                      <select
                        value={grantPropTier}
                        onChange={(e) => setGrantPropTier(e.target.value as 'greater' | 'weaker')}
                        className="w-full min-w-0 bg-zinc-900 border border-white/20 text-[10px] text-zinc-100 p-1.5"
                      >
                        <option value="greater">Greater</option>
                        <option value="weaker">Weaker</option>
                      </select>
                    </div>
                    <DebouncedButton
                      onAsyncClick={() =>
                        adminExecute('GRANT_PROP', {
                          prop_code: grantPropCode,
                          tier: grantPropTier,
                        })
                      }
                      className="w-full py-1.5 bg-cyan-500/20 hover:bg-cyan-500/30 border border-cyan-400 text-cyan-200 text-[10px] font-bold"
                    >
                      + 發放道具
                    </DebouncedButton>
                    <DebouncedButton
                      onAsyncClick={() => adminExecute('CLEAR_BELT_AND_COOLDOWNS')}
                      className="w-full py-1.5 px-2 bg-white/5 hover:bg-white/15 border border-white/20 text-zinc-200 text-[10px] font-bold leading-snug"
                    >
                      🧹 清空 5 格戰術腰帶並重置每日冷卻
                    </DebouncedButton>
                  </div>

                  {/* 帳號數值微調（僅限自身） */}
                  <div className="space-y-2 bg-black/60 border border-white/10 p-2.5">
                    <div className="text-[10px] font-bold text-emerald-400 tracking-wider">
                      測試帳號數值調整 (僅限自身)
                    </div>
                    <div className="grid grid-cols-2 gap-1.5">
                      <DebouncedButton
                        onAsyncClick={() => adminExecute('TWEAK_SELF', { add_bank: 500000 })}
                        className="w-full py-1.5 bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 text-[10px] font-bold"
                      >
                        +$500,000 存款
                      </DebouncedButton>
                      <DebouncedButton
                        onAsyncClick={() => adminExecute('TWEAK_SELF', { add_tp: 5, add_pp: 5 })}
                        className="w-full py-1.5 bg-emerald-500/15 border border-emerald-500/40 text-emerald-300 text-[10px] font-bold"
                      >
                        +5 TP &amp; +5 PP
                      </DebouncedButton>
                      <DebouncedButton
                        onAsyncClick={() =>
                          adminExecute('TWEAK_SELF', { set_vip: user?.vip === 1 ? 8 : 1 })
                        }
                        className="w-full py-1.5 bg-white/5 border border-white/15 text-zinc-200 text-[10px]"
                      >
                        切換 VIP 1 / VIP 8
                      </DebouncedButton>
                      <DebouncedButton
                        onAsyncClick={() =>
                          adminExecute('TWEAK_SELF', { set_streak: (user?.streak ?? 0) >= 7 ? 2 : 7 })
                        }
                        className="w-full py-1.5 bg-white/5 border border-white/15 text-zinc-200 text-[10px]"
                      >
                        切換連勝 2 天 / 7 天
                      </DebouncedButton>
                    </div>
                  </div>

                  {/* 全服測試指令（會影響正式玩家） */}
                  <div className="space-y-1.5 bg-black/60 border border-amber-500/30 p-2.5">
                    <div className="text-[10px] font-bold text-amber-400 tracking-wider">
                      ⚠ 全服測試指令（會影響正式玩家）
                    </div>
                    <div className="grid grid-cols-2 gap-1.5">
                      <button
                        type="button"
                        onClick={() =>
                          setPendingAdminConfirm({
                            title: '建立 5 場模擬賽事',
                            warning: '此操作會將 5 場模擬假賽事直接加入正式 ARENA 盤口，所有正式玩家都會看到且可下注。確定執行嗎？',
                            action: 'SEED_MOCK_MATCHES',
                          })
                        }
                        className="w-full py-1.5 px-1.5 bg-amber-500/15 hover:bg-amber-500/25 border border-amber-500/40 text-amber-300 text-[10px] font-bold leading-snug"
                      >
                        ⚽ 建立 5 場模擬賽事
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          setPendingAdminConfirm({
                            title: '國庫注資 +$200,000',
                            warning: '確定要向正式國庫注入 $200,000 嗎？這可能會影響隔日血月觸發判定與 P05 劫國庫的金額。',
                            action: 'FUND_TREASURY',
                          })
                        }
                        className="w-full py-1.5 px-1.5 bg-white/5 hover:bg-white/15 border border-white/15 text-zinc-200 text-[10px] leading-snug"
                      >
                        🏦 國庫注資 +$200,000
                      </button>
                    </div>
                    <button
                      type="button"
                      onClick={() =>
                        setPendingAdminConfirm({
                          title: '立即強制結算週榜前 3 名',
                          warning: '高風險操作：將立即依目前淨利向正式玩家派發週冠獎勵（現金、10% 國庫分紅、道具與 TP）。確定執行嗎？',
                          action: 'TEST_WEEKLY_PODIUM',
                        })
                      }
                      className="w-full py-1.5 bg-amber-500/15 hover:bg-amber-500/25 border border-amber-500/40 text-amber-200 text-[10px] font-bold"
                    >
                      🏆 強制結算週榜前 3 名
                    </button>
                  </div>
                </div>
              </details>
            </div>
          </div>
        </div>
      )}

      {/* Dangerous Admin Action Confirmation Overlay */}
      {isAuthenticated && isMastermind && isAdminModalOpen && pendingAdminConfirm && (
        <div
          className="fixed inset-0 z-[60] bg-black/80 backdrop-blur-sm flex items-center justify-center p-4 font-mono"
          onClick={() => setPendingAdminConfirm(null)}
        >
          <div
            className="w-full max-w-[360px] bg-zinc-950 border border-rose-500/60 border-l-2 border-l-rose-500 p-4 space-y-3 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-white/10 pb-2">
              <span className="text-xs font-bold text-rose-400 tracking-wider">
                ⚠ 危險操作確認
              </span>
              <button
                type="button"
                onClick={() => setPendingAdminConfirm(null)}
                className="text-[10px] text-zinc-400 hover:text-white px-1"
              >
                ✕
              </button>
            </div>
            <div className="text-xs font-bold text-zinc-100">
              {pendingAdminConfirm.title}
            </div>
            <div className="p-2.5 bg-rose-950/50 border border-rose-500/50 text-[11px] text-rose-200 leading-relaxed">
              {pendingAdminConfirm.warning}
            </div>
            <div className="grid grid-cols-2 gap-2 pt-1">
              <button
                type="button"
                onClick={() => setPendingAdminConfirm(null)}
                className="py-2 bg-white/5 hover:bg-white/15 border border-white/20 text-zinc-200 text-xs font-bold"
              >
                取消
              </button>
              <DebouncedButton
                onAsyncClick={async () => {
                  const current = pendingAdminConfirm;
                  setPendingAdminConfirm(null);
                  const res = await adminExecute(current.action, current.payload);
                  if (res) {
                    current.onSuccess?.();
                  }
                }}
                className="py-2 bg-rose-600/30 hover:bg-rose-600/45 border border-rose-500 text-rose-100 text-xs font-bold"
              >
                確認執行
              </DebouncedButton>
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
                title="管理員控制台"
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
              title="規則與道具說明"
            >
              ?
            </button>
            <button
              type="button"
              onClick={logoutSession}
              className="px-1.5 py-0.5 bg-white/5 hover:bg-rose-950/40 border border-white/10 text-zinc-500 hover:text-rose-300 text-[10px]"
              title="登出"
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