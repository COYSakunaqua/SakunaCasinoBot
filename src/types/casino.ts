// src/types/casino.ts

export type ViewState = 'AUTH' | 'RANK' | 'BANK' | 'ARENA' | 'TREES';
export type TreeSubTab = 'TALENT' | 'PROP';

export interface RngTalents {
  normal: number;
  lucky: number;
  unlucky: number;
  jackpot: number;
  redraw: number;
}

export interface UserProfile {
  app_uuid: string;
  username: string;
  bank: number;
  vip: number;
  streak: number;
  last_claim: string | null;
  daily_mystery_count: number;
  talent_points: number;
  prop_points: number;
  rng_talents: RngTalents;
  base_upgrade_cost: number;
  upgrade_discount_pct: number;
  next_upgrade_cost: number;
  income: number;
  outcome: number;
  net: number;
  betting_net?: number;
  weighted_score?: number;
  weekly_reset_anchor?: string;
}

export interface LeaderboardEntry {
  rank: number;
  username: string;
  vip: number;
  bank: number;
  weekly_net: number;
  weighted_score?: number;
  qualified_for_reward?: boolean;
  streak: number;
  is_me: boolean;
}

export interface SystemState {
  is_blood_moon: boolean;
  blood_moon_expires_at: string | null;
  force_blood_moon_next_day: boolean;
  treasury_bank: number;
  fever_threshold: number;
  positive_bet_players_count?: number;
}

export interface PropItem {
  item_uid: string;
  prop_code: string;
  tier: 'weaker' | 'greater';
  charges: number;
  spied_targets?: string[];
  expires_at_0700?: string | null;
  obtained_at: string;
  display_name: string;
  effect_description: string;
}

export interface PropLimit {
  min: number;
  max: number;
  base: number;
}

export interface PendingEffect {
  effect_id: number;
  effect_type: 'P01_LEECH' | 'P04_CAPSULE' | 'P05_HEIST';
  owner_uuid: string;
  target_uuid: string;
  rate: number;
  status: number;
  matures_at?: string;
  expires_at?: string;
}

export interface ActiveBuffs {
  tax_free_until: string | null;
  upgrade_discount_pct: number;
  boosted_matches: number[];
  last_username_change?: string | null;
}

export interface MatchEvent {
  event_id: number;
  title: string;
  league?: string;
  clean_title?: string;
  odds_a: number;
  odds_b: number;
  odds_c: number;
  raw_odds_a: number;
  raw_odds_b: number;
  raw_odds_c: number;
  is_p08_boosted: boolean;
  is_lineup_window?: boolean;
  normal_odds_a?: number;
  normal_odds_b?: number;
  normal_odds_c?: number;
  commence_time?: number;
}

export interface ActiveBet {
  id: string;
  event_id: string;
  league?: string;
  event_title?: string;
  choice: 'A' | 'B' | 'C';
  amount: number;
  paid: number;
  locked_odds: number;
  expected_payout: number;
  income: number;
  net: number;
  is_mystery_box: boolean;
  status: 'pending' | 'won' | 'lost' | 'void';
  final_score?: string | null;
}