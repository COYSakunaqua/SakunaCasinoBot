// src/store/useStore.ts
import { create } from 'zustand';
import axios, { InternalAxiosRequestConfig } from 'axios';
import {
  ViewState,
  TreeSubTab,
  UserProfile,
  LeaderboardEntry,
  SystemState,
  PropItem,
  PropLimit,
  PendingEffect,
  ActiveBuffs,
  MatchEvent,
  ActiveBet,
} from '../types/casino';
import { getChoiceLabel } from '@/utils/matchLabels';

const API_BASE = process.env.NEXT_PUBLIC_API_URL || '/api';

const LS_TOKEN_KEY = 'casinoys_v65_jwt';
const LS_USERNAME_KEY = 'casinoys_v65_callsign';

const api = axios.create({
  baseURL: API_BASE,
  // 涵蓋 Render Free Tier 冷啟動 (~50 秒) 與 8 大聯賽預言機抓取
  timeout: 65000,
});

interface RetryableRequestConfig extends InternalAxiosRequestConfig {
  _retryCount?: number;
  _silentWarmup?: boolean;
  _silentBackground?: boolean;
}

const SLOW_HINT_MS = 3500;
const MAX_WAKE_RETRIES = 10;
const WAKE_RETRY_DELAY_MS = 9000;

let hasTriggeredWarmup = false;

interface CasinoStore {
  token: string | null;
  cachedCallsign: string | null;
  isAuthenticated: boolean;
  currentView: ViewState;
  activeTreeTab: TreeSubTab;
  isManualOpen: boolean;
  isAdminModalOpen: boolean;
  isLoading: boolean;
  isWakingServer: boolean;
  wakeStatusText: string | null;
  toastMessage: { text: string; type: 'success' | 'error' | 'info' } | null;

  user: (UserProfile & { is_admin?: boolean; last_supply_claim?: string | null }) | null;
  leaderboard: LeaderboardEntry[];
  system: SystemState;

  inventory: PropItem[];
  propProbabilities: Record<string, number>;
  propLimits: Record<string, PropLimit>;
  activeBuffs: ActiveBuffs;
  pendingEffects: PendingEffect[];
  targetablePlayers: { username: string; vip: number }[];
  spyResultModal: {
    target_username: string;
    target_vip: number;
    target_active_bets: any[];
  } | null;
  pendingArenaFocus: {
    eventId: number;
    choice: 'A' | 'B' | 'C';
    mode: 'follow' | 'fade';
    requestedAt: number;
  } | null;

  matches: MatchEvent[];
  myBets: ActiveBet[];

  setToken: (token: string) => void;
  setCurrentView: (view: ViewState) => void;
  setActiveTreeTab: (tab: TreeSubTab) => void;
  setManualOpen: (open: boolean) => void;
  setAdminModalOpen: (open: boolean) => void;
  clearToast: () => void;
  closeSpyModal: () => void;
  focusArenaMatch: (eventId: number, choice: 'A' | 'B' | 'C', mode: 'follow' | 'fade') => void;
  clearPendingArenaFocus: () => void;
  restoreSession: () => Promise<void>;
  wakeBackend: () => void;
  logoutSession: () => void;

  fetchAllData: (opts?: { silent?: boolean }) => Promise<boolean>;
  syncForegroundData: () => Promise<void>;
  bindAccount: (code: string, username: string, pin: string) => Promise<any>;
  loginWithPin: (pin: string) => Promise<any>;
  claimDaily: () => Promise<any>;
  claimDailySupply: (rewardChoice: 'draw_prop' | 'prop_point') => Promise<any>;
  upgradeVip: () => Promise<any>;
  allocateTalent: (targetStat: string, route: 'aggressive' | 'defensive') => Promise<void>;
  placeBet: (
    eventId: number | string,
    choice: 'A' | 'B' | 'C',
    amount: number,
    isAllIn: boolean
  ) => Promise<void>;
  buyMysteryBox: () => Promise<any>;
  updateUsername: (newUsername: string) => Promise<void>;
  allocatePropProbability: (incProp: string, decProp: string) => Promise<void>;
  resetPropProbabilities: () => Promise<void>;
  useProp: (payload: {
    item_uid: string;
    target_username?: string;
    delay_hours?: number;
    event_id?: number | string;
  }) => Promise<any>;
  adminExecute: (action: string, payload?: Record<string, any>) => Promise<any>;
}

export const useStore = create<CasinoStore>((set, get) => {
  let inFlightCount = 0;
  let slowTimer: ReturnType<typeof setTimeout> | null = null;
  let fetchAllPromise: Promise<boolean> | null = null;
  let lastFetchCompletedAt = 0;
  const FOREGROUND_SYNC_COOLDOWN_MS = 2000;

  const scheduleSlowHint = () => {
    if (slowTimer) return;
    slowTimer = setTimeout(() => {
      slowTimer = null;
      if (inFlightCount > 0) {
        const currentText = get().wakeStatusText;
        set({
          isWakingServer: true,
          wakeStatusText:
            currentText && currentText.includes('自動重試')
              ? currentText
              : '正在喚醒雲端伺服器，首次啟動約需 20~90 秒，請稍候...',
        });
      }
    }, SLOW_HINT_MS);
  };

  const finishRequest = (cfg?: RetryableRequestConfig) => {
    if (cfg?._silentWarmup || cfg?._silentBackground) return;
    inFlightCount = Math.max(0, inFlightCount - 1);
    if (inFlightCount === 0) {
      if (slowTimer) {
        clearTimeout(slowTimer);
        slowTimer = null;
      }
      if (get().isWakingServer || get().wakeStatusText) {
        set({ isWakingServer: false, wakeStatusText: null });
      }
    }
  };

  const canRetryForWakeup = (cfg: RetryableRequestConfig | undefined, err: any): boolean => {
    if (!cfg || cfg._silentWarmup || cfg._silentBackground) return false;
    const status = err?.response?.status;
    const isGatewayErr = status === 502 || status === 503 || status === 504;
    const isRetryableWriteErr = status === 502 || status === 503;
    const isNetworkErr =
      !err?.response && (err?.code === 'ERR_NETWORK' || err?.code === 'ECONNABORTED');
    const method = (cfg.method || 'get').toLowerCase();
    const url = cfg.url || '';
    const isSafeEndpoint =
      method === 'get' ||
      url.includes('/auth/login') ||
      url.includes('/auth/app-bind') ||
      url.includes('/health');
    if (isSafeEndpoint) {
      return isGatewayErr || isNetworkErr;
    }
    // 非冪等寫入請求僅於 502/503 重試，排除可能已送達後端執行的 504 逾時
    return isRetryableWriteErr;
  };

  api.interceptors.request.use((config) => {
    const cfg = config as RetryableRequestConfig;
    const token = get().token;
    if (token) {
      cfg.headers.Authorization = `Bearer ${token}`;
    }
    if (!cfg._silentWarmup && !cfg._silentBackground && !cfg._retryCount) {
      inFlightCount += 1;
      scheduleSlowHint();
    }
    return cfg;
  });

  api.interceptors.response.use(
    (res) => {
      finishRequest(res.config as RetryableRequestConfig);
      return res;
    },
    async (err) => {
      const cfg = err?.config as RetryableRequestConfig | undefined;
      const retryCount = cfg?._retryCount ?? 0;
      if (canRetryForWakeup(cfg, err) && retryCount < MAX_WAKE_RETRIES) {
        cfg!._retryCount = retryCount + 1;
        if (slowTimer) {
          clearTimeout(slowTimer);
          slowTimer = null;
        }
        set({
          isWakingServer: true,
          wakeStatusText: `伺服器從休眠喚醒中，自動重試 (${cfg!._retryCount}/${MAX_WAKE_RETRIES})，請稍候...`,
        });
        await new Promise((r) => setTimeout(r, WAKE_RETRY_DELAY_MS));
        return api.request(cfg!);
      }
      finishRequest(cfg);
      return Promise.reject(err);
    }
  );

  const showToast = (text: string, type: 'success' | 'error' | 'info' = 'info') => {
    set({ toastMessage: { text, type } });
    setTimeout(() => {
      if (get().toastMessage?.text === text) {
        set({ toastMessage: null });
      }
    }, 4000);
  };

  const extractErr = (err: any) => {
    const detail = err?.response?.data?.detail;
    if (detail) return detail;
    const status = err?.response?.status;
    if (status === 502 || status === 503 || status === 504) {
      return '伺服器仍在啟動中（502/503），請稍候幾秒後再試一次。';
    }
    if (err?.code === 'ECONNABORTED') {
      return '連線逾時，伺服器可能正在喚醒，請再試一次。';
    }
    if (!err?.response) {
      return '網路連線異常或伺服器喚醒中，請稍候再試。';
    }
    return err?.message || '發生未知網路錯誤';
  };

  return {
    token: null,
    cachedCallsign: null,
    isAuthenticated: false,
    currentView: 'AUTH',
    activeTreeTab: 'TALENT',
    isManualOpen: false,
    isAdminModalOpen: false,
    isLoading: false,
    isWakingServer: false,
    wakeStatusText: null,
    toastMessage: null,

    user: null,
    leaderboard: [],
    system: {
      is_blood_moon: false,
      blood_moon_expires_at: null,
      force_blood_moon_next_day: false,
      treasury_bank: 0,
      fever_threshold: 10000,
    },

    inventory: [],
    propProbabilities: {},
    propLimits: {},
    activeBuffs: { tax_free_until: null, upgrade_discount_pct: 0, boosted_matches: [] },
    pendingEffects: [],
    targetablePlayers: [],
    spyResultModal: null,
    pendingArenaFocus: null,

    matches: [],
    myBets: [],

    setToken: (token: string) => {
      if (typeof window !== 'undefined') {
        localStorage.setItem(LS_TOKEN_KEY, token);
      }
      set({ token });
    },

    setCurrentView: (view: ViewState) => {
      if (!get().isAuthenticated && view !== 'AUTH') {
        showToast('請先完成登入！', 'error');
        return;
      }
      set({ currentView: view });
      if (view !== 'AUTH') {
        void get().syncForegroundData();
      }
    },

    setActiveTreeTab: (tab: TreeSubTab) => set({ activeTreeTab: tab }),
    setManualOpen: (open: boolean) => set({ isManualOpen: open }),
    setAdminModalOpen: (open: boolean) => set({ isAdminModalOpen: open }),
    clearToast: () => set({ toastMessage: null }),
    closeSpyModal: () => set({ spyResultModal: null }),
    focusArenaMatch: (eventId, choice, mode) => {
      if (!get().isAuthenticated) {
        showToast('請先完成登入！', 'error');
        return;
      }
      set({
        pendingArenaFocus: {
          eventId,
          choice,
          mode,
          requestedAt: Date.now(),
        },
        spyResultModal: null,
        currentView: 'ARENA',
      });
      void get().syncForegroundData();
    },
    clearPendingArenaFocus: () => set({ pendingArenaFocus: null }),

    wakeBackend: () => {
      if (hasTriggeredWarmup) return;
      hasTriggeredWarmup = true;
      api
        .get('/health', {
          _silentWarmup: true,
          timeout: 90000,
        } as Partial<RetryableRequestConfig> as any)
        .catch(() => {});
    },

    restoreSession: async () => {
      if (typeof window === 'undefined') return;
      const savedToken = localStorage.getItem(LS_TOKEN_KEY);
      const savedName = localStorage.getItem(LS_USERNAME_KEY);
      if (savedName) {
        set({ cachedCallsign: savedName });
      }
      if (savedToken) {
        set({ token: savedToken });
        await get().fetchAllData();
      } else {
        get().wakeBackend();
      }
    },

    logoutSession: () => {
      if (typeof window !== 'undefined') {
        localStorage.removeItem(LS_TOKEN_KEY);
      }
      lastFetchCompletedAt = 0;
      set({
        token: null,
        isAuthenticated: false,
        user: null,
        isAdminModalOpen: false,
        currentView: 'AUTH',
      });
      showToast('已登出帳號。', 'info');
    },

    fetchAllData: async (opts?: { silent?: boolean }) => {
      if (!get().token) return false;
      if (fetchAllPromise) return fetchAllPromise;

      const isSilent = Boolean(opts?.silent);
      const reqCfg = isSilent
        ? ({ _silentBackground: true } as Partial<RetryableRequestConfig> as any)
        : undefined;

      fetchAllPromise = (async () => {
        if (!isSilent) {
          set({ isLoading: true });
        }
        try {
          const [overviewRes, propsRes, matchesRes, betsRes] = await Promise.all([
            api.get('/economy/overview', reqCfg),
            api.get('/props/status', reqCfg),
            api.get('/betting/matches', reqCfg),
            api.get('/betting/my_bets', reqCfg),
          ]);

          const fetchedUser = overviewRes.data.user;
          if (typeof window !== 'undefined' && fetchedUser?.username) {
            localStorage.setItem(LS_USERNAME_KEY, fetchedUser.username);
          }

          lastFetchCompletedAt = Date.now();
          set({
            user: fetchedUser,
            cachedCallsign: fetchedUser?.username || get().cachedCallsign,
            leaderboard: overviewRes.data.leaderboard,
            system: overviewRes.data.system,
            inventory: propsRes.data.inventory || [],
            propProbabilities: propsRes.data.probabilities || {},
            propLimits: propsRes.data.prop_limits || {},
            activeBuffs: propsRes.data.active_buffs || {
              tax_free_until: null,
              upgrade_discount_pct: 0,
              boosted_matches: [],
            },
            pendingEffects: propsRes.data.pending_effects || [],
            targetablePlayers: propsRes.data.targetable_players || [],
            matches: matchesRes.data || [],
            myBets: betsRes.data || [],
            isAuthenticated: true,
            currentView: get().currentView === 'AUTH' ? 'BANK' : get().currentView,
          });
          return true;
        } catch (err: any) {
          const status = err?.response?.status;
          if (status === 401 || status === 403) {
            if (typeof window !== 'undefined') {
              localStorage.removeItem(LS_TOKEN_KEY);
            }
            lastFetchCompletedAt = 0;
            set({ token: null, isAuthenticated: false, currentView: 'AUTH' });
          }
          if (!isSilent || status === 401 || status === 403) {
            showToast(extractErr(err), 'error');
          }
          return false;
        } finally {
          fetchAllPromise = null;
          if (!isSilent) {
            set({ isLoading: false });
          }
        }
      })();

      return fetchAllPromise;
    },

    syncForegroundData: async () => {
      if (!get().token || !get().isAuthenticated || fetchAllPromise) return;
      if (Date.now() - lastFetchCompletedAt < FOREGROUND_SYNC_COOLDOWN_MS) return;
      await get().fetchAllData({ silent: true });
    },

    bindAccount: async (code: string, username: string, pin: string) => {
      try {
        const res = await api.post('/auth/app-bind', { code, username, pin });
        const newToken = res.data.access_token;
        if (typeof window !== 'undefined') {
          localStorage.setItem(LS_TOKEN_KEY, newToken);
          localStorage.setItem(LS_USERNAME_KEY, res.data.username);
        }
        set({
          token: newToken,
          isAuthenticated: true,
          cachedCallsign: res.data.username,
          currentView: 'BANK',
        });
        await get().fetchAllData();
        showToast(
          `註冊成功！歡迎 ${res.data.username} (VIP ${res.data.new_vip})`,
          'success'
        );
        return res.data;
      } catch (err: any) {
        showToast(extractErr(err), 'error');
        return null;
      }
    },

    loginWithPin: async (pin: string) => {
      try {
        const res = await api.post('/auth/login', { pin });
        const newToken = res.data.access_token;
        if (typeof window !== 'undefined') {
          localStorage.setItem(LS_TOKEN_KEY, newToken);
          localStorage.setItem(LS_USERNAME_KEY, res.data.username);
        }
        set({
          token: newToken,
          isAuthenticated: true,
          cachedCallsign: res.data.username,
          currentView: 'BANK',
        });
        await get().fetchAllData();
        showToast(res.data.message, 'success');
        return res.data;
      } catch (err: any) {
        showToast(extractErr(err), 'error');
        return null;
      }
    },

    claimDaily: async () => {
      try {
        const res = await api.post('/economy/daily');
        await get().fetchAllData();
        showToast(
          `簽到成功 (${res.data.rng_result.toUpperCase()} ${res.data.multiplier}x)！入帳 $${(
            res.data.daily_reward + res.data.interest_earned
          ).toLocaleString()}`,
          'success'
        );
        return res.data;
      } catch (err: any) {
        showToast(extractErr(err), 'error');
        await get().fetchAllData({ silent: true });
        return null;
      }
    },

    claimDailySupply: async (rewardChoice: 'draw_prop' | 'prop_point') => {
      try {
        const res = await api.post('/economy/daily_supply', { reward_choice: rewardChoice });
        await get().fetchAllData();
        showToast(res.data.message || '每日補給領取成功！', 'success');
        return res.data;
      } catch (err: any) {
        showToast(extractErr(err), 'error');
        await get().fetchAllData({ silent: true });
        return null;
      }
    },

    upgradeVip: async () => {
      const prevUser = get().user;
      if (!prevUser) return;
      set({
        user: {
          ...prevUser,
          bank: prevUser.bank - prevUser.next_upgrade_cost,
          vip: prevUser.vip + 1,
        },
      });
      try {
        const res = await api.post('/economy/upgrade');
        await get().fetchAllData();
        showToast(`升級成功！晉升至 VIP ${res.data.new_vip} (+1 TP & +1 PP)`, 'success');
        return res.data;
      } catch (err: any) {
        set({ user: prevUser });
        showToast(extractErr(err), 'error');
        await get().fetchAllData({ silent: true });
        return null;
      }
    },

    allocateTalent: async (targetStat: string, route: 'aggressive' | 'defensive') => {
      try {
        const res = await api.post('/economy/allocate_talent', {
          target_stat: targetStat,
          route,
        });
        const currUser = get().user;
        if (currUser) {
          set({
            user: {
              ...currUser,
              rng_talents: res.data.new_talents,
              talent_points: res.data.remaining_talent_points,
            },
          });
        }
        showToast(
          `天賦調整完成 (${targetStat.toUpperCase()} ${route === 'aggressive' ? '+1.5%' : '-2.0%'})`,
          'success'
        );
      } catch (err: any) {
        showToast(extractErr(err), 'error');
      }
    },

    placeBet: async (eventId, choice, amount, isAllIn) => {
      const prevUser = get().user;
      if (!prevUser) return;
      set({ user: { ...prevUser, bank: prevUser.bank - amount } });
      try {
        const res = await api.post('/betting/place_bet', {
          event_id: eventId,
          choice,
          amount,
          is_all_in: isAllIn,
        });
        await get().fetchAllData();
        showToast(`下注成功！鎖定賠率 ${res.data.locked_odds}x`, 'success');
      } catch (err: any) {
        set({ user: prevUser });
        showToast(extractErr(err), 'error');
        await get().fetchAllData({ silent: true });
      }
    },

    buyMysteryBox: async () => {
      try {
        const res = await api.post('/betting/mystery_box');
        await get().fetchAllData();
        showToast(
          `盲盒開啟！命中【${res.data.event_title}】${getChoiceLabel(res.data.event_title, res.data.choice)} (${res.data.final_odds}x)`,
          'success'
        );
        return res.data;
      } catch (err: any) {
        showToast(extractErr(err), 'error');
        await get().fetchAllData({ silent: true });
        return null;
      }
    },

    updateUsername: async (newUsername: string) => {
      try {
        const res = await api.post('/props/username', { new_username: newUsername });
        if (typeof window !== 'undefined' && res.data?.username) {
          localStorage.setItem(LS_USERNAME_KEY, res.data.username);
        }
        await get().fetchAllData();
        showToast(res.data.message, 'success');
      } catch (err: any) {
        showToast(extractErr(err), 'error');
      }
    },

    allocatePropProbability: async (incProp: string, decProp: string) => {
      try {
        const res = await api.post('/props/allocate_probability', {
          increase_prop: incProp,
          decrease_prop: decProp,
        });
        set({
          propProbabilities: res.data.probabilities,
          user: get().user
            ? { ...get().user!, prop_points: res.data.remaining_prop_points }
            : null,
        });
        showToast(res.data.message, 'success');
      } catch (err: any) {
        showToast(extractErr(err), 'error');
      }
    },

    resetPropProbabilities: async () => {
      try {
        const res = await api.post('/props/reset_probabilities');
        await get().fetchAllData();
        showToast(res.data.message, 'info');
      } catch (err: any) {
        showToast(extractErr(err), 'error');
      }
    },

    useProp: async (payload) => {
      try {
        const res = await api.post('/props/use', payload);
        if (res.data?.result?.effect === 'P10_SPY') {
          set({
            spyResultModal: {
              target_username: res.data.result.target_username,
              target_vip: res.data.result.target_vip,
              target_active_bets: res.data.result.target_active_bets || [],
            },
          });
        }
        await get().fetchAllData();
        showToast(res.data.message || '道具發動成功！', 'success');
        return res.data;
      } catch (err: any) {
        showToast(extractErr(err), 'error');
        await get().fetchAllData({ silent: true });
        return null;
      }
    },

    adminExecute: async (action: string, payload?: Record<string, any>) => {
      try {
        const res = await api.post('/internal/admin_action', { action, payload });
        await get().fetchAllData();
        showToast(res.data.message || '管理指令執行成功！', 'success');
        return res.data;
      } catch (err: any) {
        showToast(extractErr(err), 'error');
        return null;
      }
    },
  };
});