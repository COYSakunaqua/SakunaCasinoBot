# backend/routers/internal.py
import asyncio
import os
import random
import re
import time
import unicodedata
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional, Union, Dict, Any

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from backend.utils.dependencies import (
    get_current_user,
    inspect_env_config,
    is_production,
    supabase,
    UAT_MOCK_UUID,
)
from backend.utils.ledger import (
    TREASURY_UUID,
    calculate_tax_rate,
    get_entity_lock,
    is_blood_moon_active,
    record_transaction,
)
from backend.routers.props import (
    DEFAULT_ACTIVE_BUFFS,
    DEFAULT_PROP_PROBS,
    MAX_INVENTORY_SIZE,
    PROP_DEFINITIONS,
    cleanup_expired_p10_items,
    compute_cycle_settled_betting_net,
    get_user_occupied_slots_count,
    get_weekly_reset_anchor_utc,
    process_matured_vaults,
    roll_one_prop,
)

# V6 規範：路由內部絕對不帶 /api 前綴
router = APIRouter(prefix="/internal", tags=["Internal Tasks & Oracles"])

HKT = timezone(timedelta(hours=8))
DEFAULT_CRON_SECRET = "CasinoYS-Secure-Cron-2026"
CRON_SECRET = os.getenv("CRON_SECRET") or DEFAULT_CRON_SECRET
if is_production() and CRON_SECRET == DEFAULT_CRON_SECRET:
    raise RuntimeError(
        "Security Error: CRON_SECRET must be set to a non-default value when ENV=production."
    )

ODDS_API_KEY = os.getenv("ODDS_API_KEY", "")
API_FOOTBALL_KEY = os.getenv("API_FOOTBALL_KEY", "")
ALERT_WEBHOOK_URL = os.getenv("ALERT_WEBHOOK_URL", "").strip()

SPORT_TO_LEAGUE_TAG = {
    "soccer_epl": "EPL",
    "soccer_uefa_champs_league": "UCL",
    "soccer_uefa_europa_league": "UEL",
    "soccer_fa_cup": "FA_CUP",
    "soccer_efl_cup": "EFL_CUP",
    "soccer_spain_la_liga": "LA_LIGA",
    "soccer_germany_bundesliga": "BUNDESLIGA",
    "soccer_italy_serie_a": "SERIE_A",
}

TARGET_SPORTS = list(SPORT_TO_LEAGUE_TAG.keys())
LEAGUE_TAG_TO_SPORT = {tag: sport for sport, tag in SPORT_TO_LEAGUE_TAG.items()}

DEFAULT_TALENTS = {
    "normal": 50.0,
    "lucky": 25.0,
    "unlucky": 15.0,
    "jackpot": 1.0,
    "redraw": 9.0,
}

BETTING_ONLY_INCOME_TYPES = {"bet_win"}
BETTING_ONLY_OUTCOME_TYPES = {"bet_place", "mystery_box", "revert_win"}

class RevertRequest(BaseModel):
    event_id: Union[int, str]

class AdminActionRequest(BaseModel):
    action: str
    payload: Optional[Dict[str, Any]] = None

GENERIC_CLUB_TOKENS = {
    "fc", "cf", "sc", "afc", "ac", "as", "ss", "ssc", "rc", "rcd", "cd",
    "ud", "sd", "fk", "sk", "sv", "vfl", "vfb", "tsg", "fsv", "bsc", "bc",
    "1", "04", "05", "1899",
}

TEAM_CANONICAL_ALIASES = {
    "manchester city": "manchester_city",
    "man city": "manchester_city",
    "manchester united": "manchester_united",
    "man utd": "manchester_united",
    "man united": "manchester_united",
    "inter milan": "inter_milan",
    "internazionale": "inter_milan",
    "inter": "inter_milan",
    "ac milan": "ac_milan",
    "milan": "ac_milan",
    "real madrid": "real_madrid",
    "atletico madrid": "atletico_madrid",
    "atletico de madrid": "atletico_madrid",
    "club atletico de madrid": "atletico_madrid",
    "sheffield united": "sheffield_united",
    "sheffield wednesday": "sheffield_wednesday",
    "bristol city": "bristol_city",
    "bristol rovers": "bristol_rovers",
    "wolverhampton wanderers": "wolverhampton",
    "wolverhampton": "wolverhampton",
    "wolves": "wolverhampton",
    "tottenham hotspur": "tottenham",
    "tottenham": "tottenham",
    "spurs": "tottenham",
    "brighton and hove albion": "brighton",
    "brighton hove albion": "brighton",
    "brighton": "brighton",
    "west ham united": "west_ham",
    "west ham": "west_ham",
    "newcastle united": "newcastle",
    "newcastle": "newcastle",
    "nottingham forest": "nottingham_forest",
    "nottm forest": "nottingham_forest",
    "leicester city": "leicester",
    "leicester": "leicester",
    "ipswich town": "ipswich",
    "ipswich": "ipswich",
    "leeds united": "leeds",
    "leeds": "leeds",
    "athletic bilbao": "athletic_bilbao",
    "athletic club": "athletic_bilbao",
    "real sociedad": "real_sociedad",
    "real betis": "real_betis",
    "betis": "real_betis",
    "celta vigo": "celta_vigo",
    "celta de vigo": "celta_vigo",
    "celta": "celta_vigo",
    "deportivo alaves": "alaves",
    "alaves": "alaves",
    "bayern munich": "bayern_munich",
    "bayern munchen": "bayern_munich",
    "borussia monchengladbach": "monchengladbach",
    "monchengladbach": "monchengladbach",
    "b monchengladbach": "monchengladbach",
    "borussia m gladbach": "monchengladbach",
    "m gladbach": "monchengladbach",
    "mgladbach": "monchengladbach",
    "borussia dortmund": "dortmund",
    "dortmund": "dortmund",
    "bayer leverkusen": "leverkusen",
    "leverkusen": "leverkusen",
    "rb leipzig": "rb_leipzig",
    "rasenballsport leipzig": "rb_leipzig",
    "leipzig": "rb_leipzig",
    "eintracht frankfurt": "eintracht_frankfurt",
    "frankfurt": "eintracht_frankfurt",
    "koln": "fc_koln",
    "cologne": "fc_koln",
    "mainz": "mainz",
    "hoffenheim": "hoffenheim",
    "stuttgart": "stuttgart",
    "wolfsburg": "wolfsburg",
    "bochum": "bochum",
    "union berlin": "union_berlin",
    "hertha": "hertha_berlin",
    "hertha berlin": "hertha_berlin",
    "st pauli": "st_pauli",
    "werder bremen": "werder_bremen",
    "hellas verona": "verona",
    "verona": "verona",
    "as roma": "as_roma",
    "roma": "as_roma",
    "lazio": "lazio",
    "napoli": "napoli",
    "atalanta": "atalanta",
    "paris saint germain": "paris_saint_germain",
    "paris sg": "paris_saint_germain",
    "psg": "paris_saint_germain",
    "sporting lisbon": "sporting_cp",
    "sporting cp": "sporting_cp",
    "psv eindhoven": "psv",
    "psv": "psv",
    "olympiacos": "olympiacos",
    "olympiakos": "olympiacos",
    "olympiacos piraeus": "olympiacos",
    "red star belgrade": "crvena_zvezda",
    "crvena zvezda": "crvena_zvezda",
}

def _normalize_team_name(name: str) -> str:
    text = (name or "").strip().lower()
    for src_ch, dst_ch in (("ß", "ss"), ("ø", "o"), ("æ", "ae"), ("ł", "l")):
        text = text.replace(src_ch, dst_ch)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.replace("&", " ")
    text = re.sub(r"[.\-'/]+", " ", text)
    cleaned = re.sub(r"\s+", " ", text).strip()

    if cleaned in TEAM_CANONICAL_ALIASES:
        return TEAM_CANONICAL_ALIASES[cleaned]

    tokens = [tok for tok in cleaned.split() if tok not in GENERIC_CLUB_TOKENS]
    stripped = " ".join(tokens) if tokens else cleaned
    return TEAM_CANONICAL_ALIASES.get(stripped, stripped)

def _single_team_match(n1: str, n2: str) -> bool:
    if not n1 or not n2:
        return False
    if n1 == n2:
        return True
    if "_" in n1 or "_" in n2:
        return n1 == n2
    t1 = {w for w in n1.split() if len(w) >= 2}
    t2 = {w for w in n2.split() if len(w) >= 2}
    if not t1 or not t2:
        return False
    return t1 <= t2 or t2 <= t1

def _teams_match(title: str, home_name: str, away_name: str) -> bool:
    if not title or " vs " not in title:
        return False
    clean_title = re.sub(r"^\[[A-Z0-9_]+\]\s*", "", title.strip())
    if " vs " not in clean_title:
        return False
    ev_home, ev_away = clean_title.split(" vs ", 1)
    nh1, na1 = _normalize_team_name(ev_home), _normalize_team_name(ev_away)
    nh2, na2 = _normalize_team_name(home_name), _normalize_team_name(away_name)
    return _single_team_match(nh1, nh2) and _single_team_match(na1, na2)

def _was_leech_active_before_kickoff(leech: dict, kickoff_ts: Optional[int]) -> bool:
    if kickoff_ts is None:
        return True
    exp_str = leech.get("expires_at")
    if not exp_str:
        return False
    try:
        exp_dt = datetime.fromisoformat(str(exp_str).replace("Z", "+00:00"))
        activated_dt = exp_dt - timedelta(hours=24)
        return int(activated_dt.timestamp()) < kickoff_ts
    except Exception:
        return False


def _is_user_tax_free(active_buffs: dict, now_utc: datetime, kickoff_ts: Optional[int] = None) -> bool:
    if not active_buffs:
        return False
    until_str = active_buffs.get("tax_free_until")
    if not until_str:
        return False
    try:
        until_dt = datetime.fromisoformat(until_str.replace("Z", "+00:00"))
        if now_utc >= until_dt:
            return False
        started_str = active_buffs.get("tax_free_started_at")
        if kickoff_ts is not None and started_str:
            started_dt = datetime.fromisoformat(str(started_str).replace("Z", "+00:00"))
            if int(started_dt.timestamp()) >= kickoff_ts:
                return False
        return True
    except Exception:
        return False

async def settle_single_event_by_choice(
    event_id: int,
    win_choice: str,
    final_score: Optional[str] = None,
) -> int:
    """對單一賽事依據指定勝方 ('A'/'B'/'C') 執行完整結算（含 P01 吸血、富人稅、P09 免稅盾、血月退水）"""
    now_utc = datetime.now(timezone.utc)
    is_fever_time = is_blood_moon_active()

    ev_resp = (
        supabase.table("Events")
        .select("event_id, commence_time")
        .eq("event_id", event_id)
        .maybe_single()
        .execute()
    )
    ev_row = getattr(ev_resp, "data", None) if ev_resp else None
    kickoff_ts = int(ev_row["commence_time"]) if (ev_row and ev_row.get("commence_time") is not None) else None

    leeches_resp = (
        supabase.table("Active_Effects")
        .select("*")
        .eq("effect_type", "P01_LEECH")
        .eq("status", 0)
        .gt("expires_at", now_utc.isoformat())
        .execute()
    )
    active_leeches = getattr(leeches_resp, "data", []) if leeches_resp else []

    event_update: Dict[str, Any] = {
        "status": 2,
        "winning_choice": win_choice,
    }
    if final_score is not None:
        event_update["final_score"] = final_score
    try:
        supabase.table("Events").update(event_update).eq("event_id", event_id).execute()
    except Exception as e:
        if "final_score" in event_update:
            print(f"⚠️ [Oracle Settler] Events.final_score 寫入失敗，降級略過比數欄位: {e}")
            supabase.table("Events").update({
                "status": 2,
                "winning_choice": win_choice,
            }).eq("event_id", event_id).execute()
        else:
            raise

    bets_resp = (
        supabase.table("Bets")
        .select("*")
        .eq("event_id", event_id)
        .eq("status", 0)
        .execute()
    )
    bets_data = getattr(bets_resp, "data", []) if bets_resp else []

    treasury_tax_collected = 0
    settled_count = 0
    for index, bet in enumerate(bets_data):
        if index % 10 == 0:
            await asyncio.sleep(0.05)

        bet_id = bet["bet_id"]
        app_uuid = bet["app_uuid"]
        bet_amount = int(bet["amount"])
        locked_odds = float(bet.get("locked_odds") or 1.0)
        is_win = (bet["choice"] == win_choice)

        target_bet_status = 1 if is_win else -1
        upd = (
            supabase.table("Bets")
            .update({"status": target_bet_status})
            .eq("bet_id", bet_id)
            .eq("status", 0)
            .execute()
        )
        if not getattr(upd, "data", None):
            continue
        settled_count += 1

        user_resp = (
            supabase.table("Users")
            .select("daily_lvl, active_buffs")
            .eq("app_uuid", app_uuid)
            .maybe_single()
            .execute()
        )
        user_data = getattr(user_resp, "data", None) if user_resp else None
        if not user_data:
            continue

        vip_lvl = int(user_data.get("daily_lvl") or 1)
        active_buffs = user_data.get("active_buffs") or DEFAULT_ACTIVE_BUFFS

        if is_win:
            gross_payout = int(bet_amount * locked_odds)
            victim_leeches = [
                l for l in active_leeches
                if l.get("target_uuid") == app_uuid and _was_leech_active_before_kickoff(l, kickoff_ts)
            ]
            total_leeched_from_victim = 0

            for leech in victim_leeches:
                leech_owner = leech["owner_uuid"]
                leech_rate = float(leech.get("rate") or 0.20)
                leech_share = int(gross_payout * leech_rate)
                if leech_share > 0:
                    total_leeched_from_victim += leech_share
                    record_transaction(
                        app_uuid=leech_owner,
                        tx_type="parasite_leech_gain",
                        amount=leech_share,
                        target_uuid=app_uuid,
                        event_id=str(event_id),
                    )

            remaining_payout = max(0, gross_payout - total_leeched_from_victim)
            tax_amount = 0
            is_tax_shielded = _is_user_tax_free(active_buffs, now_utc, kickoff_ts=kickoff_ts)
            if (not is_fever_time) and (not is_tax_shielded) and remaining_payout > 0:
                tax_rate = calculate_tax_rate(vip_lvl)
                tax_amount = int(remaining_payout * tax_rate)
                treasury_tax_collected += tax_amount

            final_payout = remaining_payout - tax_amount
            if final_payout > 0:
                record_transaction(
                    app_uuid=app_uuid,
                    tx_type="bet_win",
                    amount=final_payout,
                    target_uuid="SYSTEM_PAYOUT",
                    event_id=str(event_id),
                )
        else:
            if is_fever_time:
                rebate = int(bet_amount * 0.20)
                if rebate > 0:
                    record_transaction(
                        app_uuid=app_uuid,
                        tx_type="blood_moon_rebate",
                        amount=rebate,
                        target_uuid="SYSTEM_MINT",
                        event_id=str(event_id),
                    )

    if treasury_tax_collected > 0:
        record_transaction(
            app_uuid=TREASURY_UUID,
            tx_type="tax_collection",
            amount=treasury_tax_collected,
            target_uuid="SYSTEM_TAX",
            event_id=str(event_id),
        )

    return settled_count

async def discard_all_expired_p10_spy_glasses():
    try:
        u_resp = supabase.table("Users").select("app_uuid, inventory").not_.is_("app_uuid", "null").execute()
        users = getattr(u_resp, "data", []) if u_resp else []
        for idx, u in enumerate(users):
            if idx % 10 == 0:
                await asyncio.sleep(0.05)
            uid = u.get("app_uuid")
            inv = u.get("inventory") or []
            if uid and inv:
                cleanup_expired_p10_items(uid, inv)
    except Exception as e:
        print(f"⚠️ [P10 Daily Purge Error] 清理到期 P10 異常: {e}")

async def process_weekly_championship_rewards(force_current_week: bool = False):
    try:
        this_monday_anchor_utc = get_weekly_reset_anchor_utc()
        if force_current_week:
            week_tag = f"WK_TEST_{int(time.time())}"
            betting_net_by_user = compute_cycle_settled_betting_net(this_monday_anchor_utc, None)
        else:
            start_utc = this_monday_anchor_utc - timedelta(days=7)
            end_utc = this_monday_anchor_utc
            week_tag = f"WK_{start_utc.strftime('%Y%m%d')}"

            chk_resp = (
                supabase.table("Transactions")
                .select("tx_id")
                .eq("tx_type", "weekly_podium_reward")
                .eq("event_id", week_tag)
                .limit(1)
                .execute()
            )
            if chk_resp and getattr(chk_resp, "data", []):
                return

            betting_net_by_user = compute_cycle_settled_betting_net(start_utc, end_utc)

        if not betting_net_by_user:
            return

        u_resp = (
            supabase.table("Users")
            .select("*")
            .neq("user_id", TREASURY_UUID)
            .not_.is_("app_uuid", "null")
            .execute()
        )
        all_users = getattr(u_resp, "data", []) if u_resp else []

        qualified = []
        for u in all_users:
            uid = u.get("app_uuid")
            if uid == UAT_MOCK_UUID or bool((u.get("active_buffs") or {}).get("is_admin")):
                continue
            b_net = betting_net_by_user.get(uid, 0)
            if b_net > 0:
                uvip = max(1, int(u.get("daily_lvl") or 1))
                w_score = b_net / (uvip ** 2)
                qualified.append({
                    "user": u,
                    "app_uuid": uid,
                    "vip": uvip,
                    "betting_net": b_net,
                    "weighted_score": w_score,
                })

        n_pos = len(qualified)
        if n_pos == 0:
            return

        qualified.sort(
            key=lambda x: (x["weighted_score"], x["betting_net"], int(x["user"].get("bank") or 0)),
            reverse=True,
        )

        top_3 = qualified[:3]

        for rank_idx, entry in enumerate(top_3):
            place = rank_idx + 1
            u_row = entry["user"]
            uid = entry["app_uuid"]
            uvip = entry["vip"]

            inv = cleanup_expired_p10_items(uid, list(u_row.get("inventory") or []))
            active_buffs = dict(u_row.get("active_buffs") or DEFAULT_ACTIVE_BUFFS)
            raw_probs = u_row.get("prop_probabilities") or DEFAULT_PROP_PROBS
            curr_tp = int(u_row.get("talent_points") or 0)
            curr_pp = int(u_row.get("prop_points") or 0)
            occupied_slots = get_user_occupied_slots_count(uid, inv, active_buffs)

            if place == 1:
                base_cash = 10000 * uvip * n_pos
                record_transaction(
                    app_uuid=uid,
                    tx_type="weekly_podium_reward",
                    amount=base_cash,
                    target_uuid="SYSTEM_WEEKLY_CHAMP",
                    event_id=week_tag,
                )

                tr_resp = supabase.table("Users").select("bank").eq("app_uuid", TREASURY_UUID).maybe_single().execute()
                tr_data = getattr(tr_resp, "data", None) if tr_resp else None
                tr_bank = int(tr_data.get("bank") or 0) if tr_data else 0
                treasury_bonus = int(tr_bank * 0.10)
                if treasury_bonus > 0:
                    record_transaction(
                        app_uuid=TREASURY_UUID,
                        tx_type="weekly_champ_dividend_loss",
                        amount=-treasury_bonus,
                        target_uuid=uid,
                        event_id=week_tag,
                    )
                    record_transaction(
                        app_uuid=uid,
                        tx_type="weekly_podium_reward",
                        amount=treasury_bonus,
                        target_uuid=TREASURY_UUID,
                        event_id=week_tag,
                    )

                if occupied_slots >= MAX_INVENTORY_SIZE:
                    curr_pp += 2
                else:
                    new_greater = roll_one_prop(raw_probs, force_tier="greater")
                    inv.append(new_greater)

                curr_tp += 2

            elif place == 2:
                base_cash = 5000 * uvip * n_pos
                record_transaction(
                    app_uuid=uid,
                    tx_type="weekly_podium_reward",
                    amount=base_cash,
                    target_uuid="SYSTEM_WEEKLY_2ND",
                    event_id=week_tag,
                )

                if occupied_slots >= MAX_INVENTORY_SIZE:
                    curr_pp += 1
                else:
                    new_weaker = roll_one_prop(raw_probs, force_tier="weaker")
                    inv.append(new_weaker)

                curr_tp += 1

            elif place == 3:
                base_cash = 2500 * uvip * n_pos
                record_transaction(
                    app_uuid=uid,
                    tx_type="weekly_podium_reward",
                    amount=base_cash,
                    target_uuid="SYSTEM_WEEKLY_3RD",
                    event_id=week_tag,
                )

                if random.random() < 0.5:
                    curr_pp += 1
                else:
                    curr_tp += 1

            supabase.table("Users").update({
                "inventory": inv,
                "talent_points": curr_tp,
                "prop_points": curr_pp,
            }).eq("app_uuid", uid).execute()

            await asyncio.sleep(0.05)

        print(f"🏆 [Weekly Championship] 週期 {week_tag} 前三名獎勵派發完畢 (合格人數 N={n_pos})！")
    except Exception as e:
        print(f"⚠️ [Weekly Championship Error] 週冠結算派獎異常: {e}")

async def fetch_and_open_matches() -> int:
    if not ODDS_API_KEY:
        print("ℹ️ [Oracle Opener] .env 尚未配置 ODDS_API_KEY，跳過自動抓盤。")
        return 0

    inserted_count = 0
    now_ts = int(time.time())
    horizon_ts = now_ts + (48 * 3600)

    existing_resp = (
        supabase.table("Events")
        .select("title, creator_id")
        .order("event_id", desc=True)
        .limit(1000)
        .execute()
    )
    existing_rows = getattr(existing_resp, "data", []) if existing_resp else []
    existing_keys = {r.get("creator_id") for r in existing_rows if r.get("creator_id")}
    existing_titles = {r.get("title") for r in existing_rows if r.get("title")}

    async with httpx.AsyncClient(timeout=15.0) as client:
        for sport in TARGET_SPORTS:
            league_tag = SPORT_TO_LEAGUE_TAG.get(sport, "MATCH")
            url = f"https://api.the-odds-api.com/v4/sports/{sport}/odds"
            params = {
                "apiKey": ODDS_API_KEY,
                "regions": "eu,uk",
                "markets": "h2h",
                "oddsFormat": "decimal",
                "dateFormat": "unix",
            }
            try:
                resp = await client.get(url, params=params)
                if resp.status_code != 200:
                    continue
                matches = resp.json()
            except Exception as e:
                print(f"⚠️ [Oracle Opener] 抓取 {sport} 失敗: {e}")
                continue

            for m in matches:
                ext_id = m.get("id")
                commence_time = int(m.get("commence_time") or 0)
                home_team = m.get("home_team")
                away_team = m.get("away_team")

                if not home_team or not away_team or not commence_time:
                    continue
                if commence_time <= now_ts or commence_time > horizon_ts:
                    continue

                plain_title = f"{home_team} vs {away_team}"
                tagged_title = f"[{league_tag}] {plain_title}"
                if ext_id in existing_keys or tagged_title in existing_titles or plain_title in existing_titles:
                    continue

                bookmakers = m.get("bookmakers") or []
                odds_a = odds_b = odds_c = None
                for bm in bookmakers:
                    markets = bm.get("markets") or []
                    h2h_outcomes = next((mk.get("outcomes") for mk in markets if mk.get("key") == "h2h"), None)
                    if not h2h_outcomes:
                        continue
                    odds_map = {o.get("name"): float(o.get("price") or 0.0) for o in h2h_outcomes}
                    cand_a = odds_map.get(home_team)
                    cand_b = odds_map.get("Draw")
                    cand_c = odds_map.get(away_team)
                    if cand_a and cand_b and cand_c and cand_a > 1.0 and cand_b > 1.0 and cand_c > 1.0:
                        odds_a, odds_b, odds_c = cand_a, cand_b, cand_c
                        break

                if not (odds_a and odds_b and odds_c):
                    continue

                supabase.table("Events").insert({
                    "title": tagged_title,
                    "odds_a": round(odds_a, 2),
                    "odds_b": round(odds_b, 2),
                    "odds_c": round(odds_c, 2),
                    "status": 0,
                    "creator_id": ext_id,
                    "created_at": now_ts,
                    "commence_time": commence_time,
                }).execute()

                existing_keys.add(ext_id)
                existing_titles.add(tagged_title)
                inserted_count += 1

            await asyncio.sleep(0.1)

    return inserted_count

async def resolve_match_outcome(
    event: dict,
    api_football_fixtures: list,
) -> tuple[Optional[str], Optional[str]]:
    title = event.get("title", "")
    ev_ts = event.get("commence_time")
    for fix in api_football_fixtures:
        fix_ts = (fix.get("fixture") or {}).get("timestamp")
        if ev_ts is not None and fix_ts is not None:
            if abs(int(fix_ts) - int(ev_ts)) > 36 * 3600:
                continue

        teams = fix.get("teams") or {}
        home_name = (teams.get("home") or {}).get("name", "")
        away_name = (teams.get("away") or {}).get("name", "")

        if _teams_match(title, home_name, away_name):
            fulltime = (fix.get("score") or {}).get("fulltime") or {}
            ft_home = fulltime.get("home")
            ft_away = fulltime.get("away")
            if ft_home is not None and ft_away is not None:
                score_str = f"{int(ft_home)} - {int(ft_away)}"
                if ft_home > ft_away:
                    return ("A", score_str)
                elif ft_home == ft_away:
                    return ("B", score_str)
                else:
                    return ("C", score_str)
    return (None, None)


async def resolve_match_winner(event: dict, api_football_fixtures: list) -> Optional[str]:
    win_choice, _ = await resolve_match_outcome(event, api_football_fixtures)
    return win_choice

async def fetch_api_football_finished_fixtures() -> list:
    if not API_FOOTBALL_KEY:
        print("⚠️ [Oracle Settler] 未設定 API_FOOTBALL_KEY，跳過 API-Football 查詢。")
        return []

    now_utc = datetime.now(timezone.utc)
    dates_to_check = [
        (now_utc - timedelta(days=2)).strftime("%Y-%m-%d"),
        (now_utc - timedelta(days=1)).strftime("%Y-%m-%d"),
        now_utc.strftime("%Y-%m-%d"),
    ]
    all_fixtures = []
    headers = {"x-apisports-key": API_FOOTBALL_KEY}

    async with httpx.AsyncClient(timeout=30.0) as client:
        for d_str in dates_to_check:
            try:
                resp = await client.get(
                    "https://v3.football.api-sports.io/fixtures",
                    headers=headers,
                    params={"date": d_str},
                )
                if resp.status_code == 200:
                    payload = resp.json()
                    errors = payload.get("errors")
                    if errors:
                        print(f"⚠️ [Oracle Settler] API-Football {d_str} 回傳錯誤: {errors}")
                    data = payload.get("response") or []
                    finished = [
                        f for f in data
                        if ((f.get("fixture") or {}).get("status") or {}).get("short") in ("FT", "AET", "PEN")
                    ]
                    all_fixtures.extend(finished)
                else:
                    print(f"⚠️ [Oracle Settler] API-Football {d_str} HTTP {resp.status_code}")
            except Exception as e:
                print(f"⚠️ [Oracle Settler] API-Football 查詢 {d_str} 失敗: {e}")

    return all_fixtures

async def fetch_odds_api_completed_scores(sport_keys: set[str]) -> list[dict]:
    """備援預言機：查詢 The Odds API 最近 3 天已完賽比分。"""
    if not ODDS_API_KEY or not sport_keys:
        if not ODDS_API_KEY and sport_keys:
            print("⚠️ [Oracle Fallback] 未設定 ODDS_API_KEY，跳過 The Odds API 比分備援。")
        return []

    completed_matches: list[dict] = []
    async with httpx.AsyncClient(timeout=20.0) as client:
        for sport in sorted(sport_keys):
            url = f"https://api.the-odds-api.com/v4/sports/{sport}/scores"
            params = {
                "apiKey": ODDS_API_KEY,
                "daysFrom": 3,
                "dateFormat": "unix",
            }
            try:
                resp = await client.get(url, params=params)
                if resp.status_code != 200:
                    print(f"⚠️ [Oracle Fallback] The Odds API {sport} HTTP {resp.status_code}")
                    continue
                matches = resp.json() or []
                for m in matches:
                    if m.get("completed") is True and m.get("scores"):
                        completed_matches.append(m)
            except Exception as e:
                print(f"⚠️ [Oracle Fallback] The Odds API 查詢 {sport} 失敗: {e}")
            await asyncio.sleep(0.1)

    return completed_matches

def _extract_scores_outcome(match: dict) -> tuple[Optional[str], Optional[str]]:
    home_team = match.get("home_team") or ""
    away_team = match.get("away_team") or ""
    scores = match.get("scores") or []
    score_map: Dict[str, int] = {}
    for entry in scores:
        name = entry.get("name")
        val = entry.get("score")
        if name is None or val is None:
            continue
        try:
            score_map[name] = int(val)
        except (TypeError, ValueError):
            continue

    home_score = score_map.get(home_team)
    away_score = score_map.get(away_team)
    if home_score is None or away_score is None:
        return (None, None)
    score_str = f"{home_score} - {away_score}"
    if home_score > away_score:
        return ("A", score_str)
    if home_score == away_score:
        return ("B", score_str)
    return ("C", score_str)


def _extract_scores_winner(match: dict) -> Optional[str]:
    winner, _ = _extract_scores_outcome(match)
    return winner


def resolve_match_outcome_from_odds_api(
    event: dict,
    odds_scores: list[dict],
) -> tuple[Optional[str], Optional[str]]:
    """從 The Odds API completed scores 解析賽事勝方 ('A'/'B'/'C') 與完賽比數。"""
    creator_id = event.get("creator_id")
    if creator_id:
        for m in odds_scores:
            if m.get("id") == creator_id:
                winner, score_str = _extract_scores_outcome(m)
                if winner:
                    return (winner, score_str)

    title = event.get("title", "")
    ev_ts = event.get("commence_time")
    for m in odds_scores:
        m_ts = m.get("commence_time")
        if ev_ts is not None and m_ts is not None:
            if abs(int(m_ts) - int(ev_ts)) > 36 * 3600:
                continue
        if _teams_match(title, m.get("home_team", ""), m.get("away_team", "")):
            winner, score_str = _extract_scores_outcome(m)
            if winner:
                return (winner, score_str)
    return (None, None)


def resolve_match_winner_from_odds_api(event: dict, odds_scores: list[dict]) -> Optional[str]:
    """從 The Odds API completed scores 解析賽事勝方 ('A'/'B'/'C')。"""
    winner, _ = resolve_match_outcome_from_odds_api(event, odds_scores)
    return winner

async def auto_settle_pending_events() -> dict:
    """自動結算所有已開賽超過 105 分鐘 (6300s) 的待結算賽事（API-Football 為主、The Odds API 為備援）。"""
    now_ts = int(time.time())
    pending_events_resp = supabase.table("Events").select("*").eq("status", 0).execute()
    pending_events = getattr(pending_events_resp, "data", []) if pending_events_resp else []

    settle_candidates = [
        ev for ev in pending_events
        if ev.get("commence_time") and (now_ts - int(ev["commence_time"])) >= 6300
    ]

    if not settle_candidates:
        return {
            "candidates": 0,
            "settled_events": 0,
            "settled_bets": 0,
            "unresolved_event_ids": [],
            "api_football_fixtures": 0,
            "odds_api_fallback_used": False,
        }

    finished_fixtures = await fetch_api_football_finished_fixtures()
    settled_events_count = 0
    total_settled_bets = 0
    unresolved: list[dict] = []

    for event in settle_candidates:
        event_id = int(event["event_id"])
        win_choice, final_score = await resolve_match_outcome(event, finished_fixtures)
        if not win_choice:
            unresolved.append(event)
            continue
        settled_bets = await settle_single_event_by_choice(event_id, win_choice, final_score=final_score)
        settled_events_count += 1
        total_settled_bets += settled_bets
        await asyncio.sleep(0.1)

    remaining_ids: list[int] = []
    odds_api_fallback_used = False
    if unresolved:
        odds_api_fallback_used = True
        needed_sports: set[str] = set()
        for ev in unresolved:
            m = re.match(r"^\[([A-Z0-9_]+)\]", (ev.get("title") or "").strip())
            if m and m.group(1) in LEAGUE_TAG_TO_SPORT:
                needed_sports.add(LEAGUE_TAG_TO_SPORT[m.group(1)])
        if not needed_sports:
            needed_sports = set(TARGET_SPORTS)

        odds_scores = await fetch_odds_api_completed_scores(needed_sports)
        for event in unresolved:
            event_id = int(event["event_id"])
            win_choice, final_score = resolve_match_outcome_from_odds_api(event, odds_scores)
            if not win_choice:
                remaining_ids.append(event_id)
                continue
            settled_bets = await settle_single_event_by_choice(event_id, win_choice, final_score=final_score)
            settled_events_count += 1
            total_settled_bets += settled_bets
            await asyncio.sleep(0.1)

    return {
        "candidates": len(settle_candidates),
        "settled_events": settled_events_count,
        "settled_bets": total_settled_bets,
        "unresolved_event_ids": remaining_ids,
        "api_football_fixtures": len(finished_fixtures),
        "odds_api_fallback_used": odds_api_fallback_used,
    }

async def run_settlement_engine() -> dict:
    async with get_entity_lock("__SETTLEMENT__"):
        try:
            await process_matured_vaults()
            await discard_all_expired_p10_spy_glasses()

            now_utc = datetime.now(timezone.utc)
            now_hkt = datetime.now(HKT)
            now_ts = int(time.time())

            settle_summary = await auto_settle_pending_events()

            opened_count = await fetch_and_open_matches()

            # 先判定血月點火，再發週冠 10% 國庫分紅，避免週一剛好達標卻被抽乾
            state_res = supabase.table("System_State").select("*").eq("id", 1).maybe_single().execute()
            sys_state = getattr(state_res, "data", None) if state_res else None
            fever_count = int(sys_state.get("fever_count") or 1) if sys_state else 1
            force_horn = bool(sys_state.get("force_blood_moon_next_day")) if sys_state else False

            next_day_0700 = (now_hkt + timedelta(days=1)).replace(hour=7, minute=0, second=0, microsecond=0)

            if force_horn:
                supabase.table("System_State").update({
                    "blood_moon_expires_at": next_day_0700.isoformat(),
                    "force_blood_moon_next_day": False,
                    "updated_at": now_utc.isoformat(),
                }).eq("id", 1).execute()
                print("🎺 [Blood Moon Horn] 血月號角生效！強制開啟 24 小時血月狂熱！")

            elif not is_blood_moon_active():
                treasury_res = (
                    supabase.table("Users")
                    .select("bank")
                    .eq("app_uuid", TREASURY_UUID)
                    .maybe_single()
                    .execute()
                )
                treasury_data = getattr(treasury_res, "data", None) if treasury_res else None
                treasury_bank = int(treasury_data.get("bank") or 0) if treasury_data else 0

                active_events_resp = supabase.table("Events").select("event_id, commence_time").eq("status", 0).execute()
                active_events = getattr(active_events_resp, "data", []) if active_events_resp else []
                today_matches_count = sum(
                    1 for e in active_events
                    if e.get("commence_time") is None or int(e["commence_time"]) > now_ts
                )
                fever_threshold = min(500000, 10000 * (fever_count ** 2))

                if (treasury_bank >= fever_threshold) and (today_matches_count >= 5):
                    burn_res = record_transaction(
                        app_uuid=TREASURY_UUID,
                        tx_type="blood_moon_burn",
                        amount=-fever_threshold,
                        target_uuid="SYSTEM_BURN",
                    )
                    if burn_res["success"]:
                        new_fever_count = fever_count + 1
                        supabase.table("System_State").update({
                            "fever_count": new_fever_count,
                            "blood_moon_expires_at": next_day_0700.isoformat(),
                            "updated_at": now_utc.isoformat(),
                        }).eq("id", 1).execute()

            # 週冠結算不再鎖死 weekday == 0；內部已有 week_tag 冪等防重，週二補跑亦可自動補發
            if now_utc >= get_weekly_reset_anchor_utc():
                await process_weekly_championship_rewards()

            return {
                "settlement": settle_summary,
                "new_matches_opened": opened_count,
                "blood_moon_active": is_blood_moon_active(),
                "error": None,
            }

        except Exception as e:
            print(f"🚨 [Settlement Engine Fatal Error] 結算引擎發生異常: {e}")
            return {
                "settlement": None,
                "new_matches_opened": 0,
                "blood_moon_active": is_blood_moon_active(),
                "error": str(e),
            }

async def _execute_revert_by_event_id(target_event_id: int) -> dict:
    event_str = str(target_event_id)
    tx_resp = (
        supabase.table("Transactions")
        .select("*")
        .eq("event_id", event_str)
        .in_("tx_type", [
            "bet_win",
            "blood_moon_rebate",
            "parasite_leech_gain",
            "tax_collection",
            "revert_win",
            "revert_rebate",
            "revert_leech",
            "revert_tax",
        ])
        .execute()
    )
    tx_list = getattr(tx_resp, "data", []) if tx_resp else []

    canonical_map = {
        "bet_win": ("bet_win", "revert_win"),
        "revert_win": ("bet_win", "revert_win"),
        "blood_moon_rebate": ("blood_moon_rebate", "revert_rebate"),
        "revert_rebate": ("blood_moon_rebate", "revert_rebate"),
        "parasite_leech_gain": ("parasite_leech_gain", "revert_leech"),
        "revert_leech": ("parasite_leech_gain", "revert_leech"),
        "tax_collection": ("tax_collection", "revert_tax"),
        "revert_tax": ("tax_collection", "revert_tax"),
    }

    net_by_key = {}
    revert_type_by_base = {}
    for tx in tx_list:
        uid = tx.get("app_uuid")
        ttype = tx.get("tx_type")
        if not uid or ttype not in canonical_map:
            continue
        base_type, revert_type = canonical_map[ttype]
        key = (uid, base_type)
        net_by_key[key] = net_by_key.get(key, 0) + int(tx.get("amount") or 0)
        revert_type_by_base[base_type] = revert_type

    reverted_count = 0
    for index, ((uid, base_type), net_amt) in enumerate(net_by_key.items()):
        if index % 10 == 0:
            await asyncio.sleep(0.05)

        if net_amt <= 0:
            continue

        res = record_transaction(
            app_uuid=uid,
            tx_type=revert_type_by_base[base_type],
            amount=-net_amt,
            target_uuid="SYSTEM_REVERT",
            event_id=event_str,
        )
        if res["success"]:
            reverted_count += 1

    supabase.table("Bets").update({"status": 0}).eq("event_id", target_event_id).execute()
    try:
        supabase.table("Events").update({
            "status": 0,
            "winning_choice": None,
            "final_score": None,
        }).eq("event_id", target_event_id).execute()
    except Exception:
        supabase.table("Events").update({
            "status": 0,
            "winning_choice": None,
        }).eq("event_id", target_event_id).execute()

    return {
        "status": "reverted",
        "event_id": event_str,
        "compensating_transactions_issued": reverted_count,
        "message": f"賽事 #{event_str} 結算已無損沖銷倒帶 ({reverted_count} 筆帳務退回)，所有相關注單已恢復為待結算狀態！",
    }


async def _execute_void_by_event_id(target_event_id: int) -> dict:
    event_str = str(target_event_id)
    ev_resp = (
        supabase.table("Events")
        .select("event_id, status")
        .eq("event_id", target_event_id)
        .maybe_single()
        .execute()
    )
    ev_row = getattr(ev_resp, "data", None) if ev_resp else None
    if not ev_row:
        raise HTTPException(status_code=404, detail=f"找不到賽事 #{event_str}。")

    if int(ev_row.get("status") or 0) == 2:
        await _execute_revert_by_event_id(target_event_id)

    bets_resp = (
        supabase.table("Bets")
        .select("bet_id, app_uuid, amount")
        .eq("event_id", target_event_id)
        .eq("status", 0)
        .execute()
    )
    bets = getattr(bets_resp, "data", []) if bets_resp else []

    refunded_count = 0
    for idx, bet in enumerate(bets):
        if idx % 10 == 0:
            await asyncio.sleep(0.05)
        bet_id = bet["bet_id"]
        upd = (
            supabase.table("Bets")
            .update({"status": -2})
            .eq("bet_id", bet_id)
            .eq("status", 0)
            .execute()
        )
        if not getattr(upd, "data", None):
            continue
        amt = int(bet.get("amount") or 0)
        if amt > 0:
            record_transaction(
                app_uuid=bet["app_uuid"],
                tx_type="bet_void_refund",
                amount=amt,
                target_uuid="SYSTEM_ESCROW",
                event_id=event_str,
            )
        refunded_count += 1

    supabase.table("Events").update({
        "status": -1,
        "winning_choice": "VOID",
    }).eq("event_id", target_event_id).execute()

    return {
        "status": "voided",
        "event_id": event_str,
        "refunded_bets": refunded_count,
        "message": f"🚫 賽事 #{event_str} 已取消並全額退還 {refunded_count} 筆注單本金！",
    }

async def _execute_respec_all_players() -> dict:
    u_resp = (
        supabase.table("Users")
        .select("app_uuid, talent_points, prop_points, active_buffs")
        .neq("user_id", TREASURY_UUID)
        .not_.is_("app_uuid", "null")
        .execute()
    )
    users = getattr(u_resp, "data", []) if u_resp else []

    respec_count = 0
    for idx, u in enumerate(users):
        if idx % 10 == 0:
            await asyncio.sleep(0.05)

        uid = u.get("app_uuid")
        if not uid:
            continue

        buffs = {**DEFAULT_ACTIVE_BUFFS, **(u.get("active_buffs") or {})}
        spent_tp = int(buffs.get("spent_talent_points") or 0)
        spent_pp = int(buffs.get("spent_prop_points") or 0)

        new_tp = int(u.get("talent_points") or 0) + spent_tp
        new_pp = int(u.get("prop_points") or 0) + spent_pp

        buffs["spent_talent_points"] = 0
        buffs["spent_prop_points"] = 0

        supabase.table("Users").update({
            "talent_points": new_tp,
            "prop_points": new_pp,
            "rng_talents": DEFAULT_TALENTS,
            "prop_probabilities": DEFAULT_PROP_PROBS,
            "active_buffs": buffs,
        }).eq("app_uuid", uid).execute()

        respec_count += 1

    return {
        "status": "success",
        "players_respecced": respec_count,
        "message": f"已完成全服 {respec_count} 名玩家的雙樹洗點與已消耗點數 (TP/PP) 全額退還！",
    }

async def send_alert_webhook(
    title: str,
    description: str,
    fields: Optional[list[dict]] = None,
    color: int = 0xE74C3C,
) -> bool:
    """發送 Discord Webhook 異常告警通知；未設定或發送失敗時僅記錄警告、不拋出例外。"""
    webhook_url = os.getenv("ALERT_WEBHOOK_URL", "").strip()
    if not webhook_url:
        return False

    embed: Dict[str, Any] = {
        "title": title,
        "description": description,
        "color": color,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    if fields:
        embed["fields"] = fields

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(webhook_url, json={"embeds": [embed]})
            if 200 <= resp.status_code < 300:
                return True
            print(f"⚠️ [Alert Webhook] Discord 回傳非 2xx 狀態碼: HTTP {resp.status_code}")
            return False
    except Exception as e:
        print(f"⚠️ [Alert Webhook] 發送告警失敗: {e}")
        return False


async def run_diagnostics() -> dict:
    """執行 Production 設定格式、Supabase 連線與雙預言機 0-cost 配額健康檢查。"""
    config_report = inspect_env_config()

    # 1. Supabase 讀寫連通性檢查
    t0 = time.perf_counter()
    try:
        sb_resp = (
            supabase.table("System_State")
            .select("id, fever_count, blood_moon_expires_at")
            .eq("id", 1)
            .maybe_single()
            .execute()
        )
        sb_data = getattr(sb_resp, "data", None) if sb_resp else None
        supabase_status = {
            "ok": True,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            "system_state_found": sb_data is not None,
        }
    except Exception as e:
        supabase_status = {
            "ok": False,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            "error": str(e),
        }

    # 2. API-Football 金鑰與每日配額檢查 (0-cost /status 端點)
    api_football_key = (os.getenv("API_FOOTBALL_KEY", "") or API_FOOTBALL_KEY).strip()
    if not api_football_key:
        api_football_status = {
            "ok": True,
            "configured": False,
            "status": "disabled",
            "note": "API_FOOTBALL_KEY not set; using The Odds API as primary settlement oracle.",
        }
    else:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(
                    "https://v3.football.api-sports.io/status",
                    headers={"x-apisports-key": api_football_key},
                )
            if resp.status_code == 200:
                payload = resp.json() or {}
                errors = payload.get("errors")
                resp_obj = payload.get("response") if isinstance(payload.get("response"), dict) else {}
                requests_info = resp_obj.get("requests") if isinstance(resp_obj.get("requests"), dict) else {}
                has_err = bool(errors)
                api_football_status = {
                    "ok": not has_err,
                    "configured": True,
                    "http_status": resp.status_code,
                    "requests_current": requests_info.get("current"),
                    "requests_limit_day": requests_info.get("limit_day"),
                    "errors": errors or None,
                }
            else:
                api_football_status = {
                    "ok": False,
                    "configured": True,
                    "http_status": resp.status_code,
                    "error": f"HTTP {resp.status_code}",
                }
        except Exception as e:
            api_football_status = {"ok": False, "configured": True, "error": str(e)}

    # 3. The Odds API 金鑰與剩餘配額檢查 (0-cost /v4/sports 端點)
    odds_api_key = (os.getenv("ODDS_API_KEY", "") or ODDS_API_KEY).strip()
    if not odds_api_key:
        odds_api_status = {"ok": False, "configured": False, "error": "ODDS_API_KEY not configured"}
    else:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(
                    "https://api.the-odds-api.com/v4/sports",
                    params={"apiKey": odds_api_key},
                )
            if resp.status_code == 200:
                sports_list = resp.json()
                odds_api_status = {
                    "ok": True,
                    "configured": True,
                    "http_status": resp.status_code,
                    "sports_count": len(sports_list) if isinstance(sports_list, list) else None,
                    "requests_remaining": resp.headers.get("x-requests-remaining"),
                    "requests_used": resp.headers.get("x-requests-used"),
                }
            else:
                odds_api_status = {
                    "ok": False,
                    "configured": True,
                    "http_status": resp.status_code,
                    "error": f"HTTP {resp.status_code}",
                }
        except Exception as e:
            odds_api_status = {"ok": False, "configured": True, "error": str(e)}

    overall_ok = (
        bool(config_report.get("ok"))
        and bool(supabase_status.get("ok"))
        and bool(api_football_status.get("ok"))
        and bool(odds_api_status.get("ok"))
    )

    return {
        "status": "ok" if overall_ok else "degraded",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "config": config_report,
        "supabase": supabase_status,
        "api_football": api_football_status,
        "odds_api": odds_api_status,
    }


@router.get("/diagnostics")
async def get_internal_diagnostics(x_cron_secret: str = Header(None)):
    if x_cron_secret != CRON_SECRET:
        raise HTTPException(status_code=401, detail="Unauthorized Diagnostics Request")
    return await run_diagnostics()


@router.post("/daily_settlement")
async def execute_daily_settlement(
    x_cron_secret: str = Header(None),
):
    if x_cron_secret != CRON_SECRET:
        raise HTTPException(status_code=401, detail="Unauthorized Cron Trigger")

    summary = await run_settlement_engine()
    fatal_error = summary.get("error")
    settlement_info = summary.get("settlement") or {}
    unresolved_ids = settlement_info.get("unresolved_event_ids") or []

    alert_sent = False
    if fatal_error or unresolved_ids:
        fields: list[dict] = []
        if fatal_error:
            fields.append({"name": "Error", "value": str(fatal_error)[:1000], "inline": False})
        if unresolved_ids:
            fields.append({
                "name": "Unresolved Event IDs",
                "value": ", ".join(str(eid) for eid in unresolved_ids),
                "inline": False,
            })
        fields.append({
            "name": "Odds API Fallback Used",
            "value": str(bool(settlement_info.get("odds_api_fallback_used"))),
            "inline": True,
        })
        alert_sent = await send_alert_webhook(
            title="🚨 CasinOYS Daily Settlement 異常告警",
            description=(
                "每日結算引擎回報異常或尚有未解析賽事，請立即檢查後端日誌與預言機狀態。"
            ),
            fields=fields,
        )

    return {
        "status": "error" if fatal_error else "success",
        "message": "07:00 HKT Dual-Oracle Settlement, Weekly Podium Engine & Blood Moon completed.",
        "summary": summary,
        "alert_sent": alert_sent,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

@router.post("/fetch_matches")
async def trigger_fetch_matches(x_cron_secret: str = Header(None)):
    if x_cron_secret != CRON_SECRET:
        raise HTTPException(status_code=401, detail="Unauthorized Cron Trigger")

    count = await fetch_and_open_matches()
    return {
        "status": "success",
        "new_matches_opened": count,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

@router.post("/revert")
async def revert_event_settlement(
    req: RevertRequest,
    x_cron_secret: str = Header(None),
):
    if x_cron_secret != CRON_SECRET:
        raise HTTPException(status_code=401, detail="Unauthorized Cron Trigger")

    try:
        target_event_id = int(req.event_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="無效的 event_id 格式。")

    return await _execute_revert_by_event_id(target_event_id)

@router.post("/respec_all")
async def respec_all_players(x_cron_secret: str = Header(None)):
    if x_cron_secret != CRON_SECRET:
        raise HTTPException(status_code=401, detail="Unauthorized Cron Trigger")

    return await _execute_respec_all_players()

@router.post("/admin_action")
async def execute_mastermind_admin_action(
    req: AdminActionRequest,
    user = Depends(get_current_user),
):
    """
    【Mastermind 專屬全能管理與 UAT 沙盒端點】
    僅限以 Mastermind PIN 登入之管理員帳號呼叫，支援退水倒帶、全服洗點、道具發放、球賽注入與手動結算！
    """
    app_uuid = user.id
    u_resp = supabase.table("Users").select("*").eq("app_uuid", app_uuid).maybe_single().execute()
    u_data = getattr(u_resp, "data", None) if u_resp else None
    if not u_data:
        raise HTTPException(status_code=404, detail="User not found")

    buffs = {**DEFAULT_ACTIVE_BUFFS, **(u_data.get("active_buffs") or {})}
    if app_uuid != UAT_MOCK_UUID and not buffs.get("is_admin"):
        raise HTTPException(status_code=403, detail="權限遭拒：僅限 Mastermind 管理員帳號可執行此操作。")

    act = req.action.upper().strip()
    payload = req.payload or {}

    # 1. 退水 / 賽事結算無損倒帶 (Revert / Refund Event)
    if act == "REVERT_EVENT":
        eid = int(payload.get("event_id") or 0)
        if eid <= 0:
            raise HTTPException(status_code=400, detail="請輸入有效的賽事 Event ID。")
        res = await _execute_revert_by_event_id(eid)
        return {"message": res["message"]}

    # 1B. 取消延期賽事並全額退還本金 (Void & Refund Event)
    elif act == "VOID_EVENT":
        eid = int(payload.get("event_id") or 0)
        if eid <= 0:
            raise HTTPException(status_code=400, detail="請輸入有效的賽事 Event ID。")
        res = await _execute_void_by_event_id(eid)
        return {"message": res["message"]}

    # 2. 全服雙樹洗點與退還點數 (Respec & Refund All TP/PP)
    elif act == "RESPEC_ALL":
        res = await _execute_respec_all_players()
        return {"message": res["message"]}

    # 3. 手動強制結算單場賽事 (Force Settle Match with Winner A/B/C)
    elif act == "FORCE_SETTLE_EVENT":
        eid = int(payload.get("event_id") or 0)
        win_choice = str(payload.get("winning_choice") or "A").upper()
        if eid <= 0 or win_choice not in ("A", "B", "C"):
            raise HTTPException(status_code=400, detail="請選擇有效賽事與勝方選項 (A/B/C)。")
        settled_bets = await settle_single_event_by_choice(eid, win_choice)
        return {"message": f"⚡ 已強制結算賽事 #{eid} (勝方: {win_choice})，共處理 {settled_bets} 筆注單！"}

    # 4. 一鍵發放指定道具至背包 (Grant Specific Prop P01~P10)
    elif act == "GRANT_PROP":
        p_code = str(payload.get("prop_code") or "P08").upper()
        p_tier = str(payload.get("tier") or "greater").lower()
        if p_code not in PROP_DEFINITIONS:
            raise HTTPException(status_code=400, detail="無效的道具代碼。")
        inv = list(u_data.get("inventory") or [])
        new_prop = {
            "item_uid": str(uuid.uuid4())[:8],
            "prop_code": p_code,
            "tier": "greater" if p_tier == "greater" else "weaker",
            "charges": 2 if (p_code == "P10" and p_tier == "greater") else 1,
            "spied_targets": [],
            "expires_at_0700": None,
            "obtained_at": datetime.now(timezone.utc).isoformat(),
        }
        inv.append(new_prop)
        supabase.table("Users").update({"inventory": inv}).eq("app_uuid", app_uuid).execute()
        return {"message": f"🎁 已發放 [{p_code}] ({p_tier.upper()}) 至你的背包！"}

    # 5. 一鍵清空 5 格戰術腰帶與所有每日冷卻 (Clear Belt & Cooldowns)
    elif act == "CLEAR_BELT_AND_COOLDOWNS":
        supabase.table("Active_Effects").update({"status": 1}).eq("owner_uuid", app_uuid).eq("status", 0).execute()
        buffs["tax_free_until"] = None
        buffs["tax_free_started_at"] = None
        buffs["p07_ignited_on"] = None
        buffs["last_supply_claim"] = None
        buffs["last_username_change"] = None
        buffs["boosted_matches"] = []
        supabase.table("Users").update({
            "inventory": [],
            "last_claim": None,
            "daily_mystery_count": 0,
            "active_buffs": buffs,
        }).eq("app_uuid", app_uuid).execute()
        return {"message": "🧹 已清空 5 格戰術腰帶並重置今日簽到、補給、盲盒與改名冷卻！"}

    # 6. 調整自身測試數值 (加錢、加點數、改 VIP、改連勝)
    elif act == "TWEAK_SELF":
        add_bank = int(payload.get("add_bank") or 0)
        add_tp = int(payload.get("add_tp") or 0)
        add_pp = int(payload.get("add_pp") or 0)
        set_vip = payload.get("set_vip")
        set_streak = payload.get("set_streak")

        if add_bank != 0:
            record_transaction(
                app_uuid=app_uuid,
                tx_type="admin_sandbox_grant",
                amount=add_bank,
                target_uuid="SYSTEM_SANDBOX",
            )

        updates = {}
        if add_tp != 0:
            updates["talent_points"] = max(0, int(u_data.get("talent_points") or 0) + add_tp)
        if add_pp != 0:
            updates["prop_points"] = max(0, int(u_data.get("prop_points") or 0) + add_pp)
        if set_vip is not None:
            updates["daily_lvl"] = max(1, int(set_vip))
        if set_streak is not None:
            updates["current_streak"] = max(0, int(set_streak))

        if updates:
            supabase.table("Users").update(updates).eq("app_uuid", app_uuid).execute()

        return {"message": "⚡ 測試帳號數值已更新！"}

    # 7. 一鍵生成 5 場跨聯賽模擬測試球賽 (Seed Mock Matches)
    elif act == "SEED_MOCK_MATCHES":
        now_ts = int(time.time())
        mock_matches = [
            ("[EPL] Tottenham Hotspur vs Arsenal", 2.45, 3.50, 2.75),
            ("[UCL] Real Madrid vs Bayern Munich", 1.95, 3.80, 3.60),
            ("[LA_LIGA] Barcelona vs Atletico Madrid", 1.75, 3.70, 4.50),
            ("[SERIE_A] Inter Milan vs AC Milan", 2.10, 3.40, 3.45),
            ("[FA_CUP] Manchester City vs Wrexham", 1.15, 7.50, 14.00),
        ]
        inserted = 0
        for idx, (m_title, oa, ob, oc) in enumerate(mock_matches):
            supabase.table("Events").insert({
                "title": m_title,
                "odds_a": oa,
                "odds_b": ob,
                "odds_c": oc,
                "status": 0,
                "creator_id": f"MOCK_{now_ts}_{idx}",
                "created_at": now_ts,
                "commence_time": now_ts + 7200,
            }).execute()
            inserted += 1
        return {"message": f"⚽ 已成功注入 {inserted} 場跨聯賽模擬測試盤口！"}

    # 8. 一鍵開關血月狂熱 (Toggle Blood Moon)
    elif act == "TOGGLE_BLOOD_MOON":
        currently_active = is_blood_moon_active()
        if currently_active:
            supabase.table("System_State").update({
                "blood_moon_expires_at": None,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }).eq("id", 1).execute()
            return {"message": "🌑 已手動關閉血月狂熱（恢復常規模式）！"}
        else:
            exp = (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()
            supabase.table("System_State").update({
                "blood_moon_expires_at": exp,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }).eq("id", 1).execute()
            return {"message": "🩸 已強制點燃 24 小時血月狂熱（全服免稅、輸單20%退水、All-in暴擊）！"}

    # 9. 一鍵注資國庫 +$200,000 (Fund Treasury)
    elif act == "FUND_TREASURY":
        record_transaction(
            app_uuid=TREASURY_UUID,
            tx_type="admin_treasury_inject",
            amount=200000,
            target_uuid=app_uuid,
        )
        return {"message": "🏦 已向國庫注入 $200,000 測試資金！"}

    # 10. 一鍵觸發真實 API 抓盤 / 自動結算 / 週冠結算測試
    elif act == "FETCH_LIVE_MATCHES":
        cnt = await fetch_and_open_matches()
        return {"message": f"📡 真實預言機抓盤完成，新增 {cnt} 場賽事！"}

    elif act == "SETTLE_LIVE_MATCHES":
        res = await auto_settle_pending_events()
        unresolved_cnt = len(res.get("unresolved_event_ids") or [])
        return {
            "message": (
                f"⚖️ 自動結算完成：已結算 {res['settled_events']}/{res['candidates']} 場賽事"
                f"（處理 {res['settled_bets']} 筆注單），尚餘 {unresolved_cnt} 場未解析。"
            ),
            "summary": res,
        }

    elif act == "TEST_WEEKLY_PODIUM":
        await process_weekly_championship_rewards(force_current_week=True)
        return {"message": "🏆 已根據本週當前純賭球淨利強制執行一次週冠三甲派獎！"}

    raise HTTPException(status_code=400, detail=f"未知的管理指令: {act}")