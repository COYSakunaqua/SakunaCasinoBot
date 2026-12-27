# backend/routers/economy.py
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from pydantic import BaseModel
from typing import Optional
import asyncio
import math
import random
from datetime import datetime, timezone, timedelta

from backend.utils.dependencies import get_current_user, is_production, supabase, UAT_MOCK_UUID
from backend.utils.ledger import get_entity_lock, record_transaction, TREASURY_UUID, is_blood_moon_active
from backend.routers.props import (
    DEFAULT_ACTIVE_BUFFS,
    DEFAULT_PROP_PROBS,
    MAX_INVENTORY_SIZE,
    HKT,
    cleanup_expired_p10_items,
    compute_b_norm,
    compute_cycle_settled_betting_net,
    format_inventory_for_client,
    get_daily_0700_anchor_hkt_str,
    get_user_occupied_slots_count,
    get_weekly_reset_anchor_utc,
    process_matured_vaults,
    roll_one_prop,
)

# V6 規範：路由內部不帶 /api 前綴
router = APIRouter(prefix="/economy", tags=["Economy"])

DEFAULT_TALENTS = {
    "normal": 50.0,
    "lucky": 25.0,
    "unlucky": 15.0,
    "jackpot": 1.0,
    "redraw": 9.0,
}

BETTING_ONLY_INCOME_TYPES = {"bet_win"}
BETTING_ONLY_OUTCOME_TYPES = {"bet_place", "mystery_box", "revert_win"}

class AllocateTalentRequest(BaseModel):
    target_stat: str  # 'normal', 'lucky', 'unlucky', 'jackpot'
    route: str        # 'aggressive' (+1.5% / -1.5%) 或 'defensive' (-2.0% / +2.0%)

class DailySupplyRequest(BaseModel):
    reward_choice: str = "draw_prop"  # 'draw_prop' 或 'prop_point'

def calculate_daily_base_and_interest(
    vip: int,
    streak: int,
    bank: int,
    pending_bets_total: int = 0,
) -> dict:
    """
    方案 C：央行逆週期動態日薪 + 以 B_norm 為錨點之反囤幣封頂活期階梯息。
    """
    safe_vip = max(1, int(vip or 1))
    b_norm = compute_b_norm(safe_vip, streak)

    # 財富比 R = (銀行存款 + 未結算注單本金) / 下一級升級費 (防堵押球偽裝破產)
    upgrade_cost = 12500.0 * (safe_vip ** 2)
    effective_wealth = max(0, int(bank or 0)) + max(0, int(pending_bets_total or 0))
    wealth_ratio = effective_wealth / upgrade_cost

    # 平滑 Sigmoid 逆週期係數 K(R): 破產 R=0 -> ~1.22x, 正常 R=1 -> 1.00x, 囤幣巨鯨 R>=4 -> ~0.62x (底線 0.60x)
    exponent = min(50.0, max(-50.0, 1.25 * (wealth_ratio - 1.0)))
    k_factor = 0.60 + 0.80 / (1.0 + math.exp(exponent))
    daily_base = int(round((b_norm * k_factor) / 100.0) * 100)

    # 配套活期階梯息（錨定 B_norm，超過 20 * B_norm 反囤幣封頂 0%）
    tier_a_limit = 3 * b_norm
    tier_b_limit = 5 * b_norm
    tier_c_limit = 12 * b_norm

    safe_bank = max(0, int(bank or 0))
    tier_a_amt = min(safe_bank, tier_a_limit)
    tier_b_amt = min(max(0, safe_bank - tier_a_limit), tier_b_limit)
    tier_c_amt = min(max(0, safe_bank - tier_a_limit - tier_b_limit), tier_c_limit)

    interest = int(tier_a_amt * 0.05 + tier_b_amt * 0.03 + tier_c_amt * 0.01)

    return {
        "b_norm": b_norm,
        "daily_base": daily_base,
        "counter_cyclical_factor": round(k_factor, 2),
        "wealth_ratio": round(wealth_ratio, 2),
        "interest": interest,
    }

async def trigger_trickle_down(sponsor_uuid: str):
    try:
        tiers = [(1, 10000), (2, 20000), (3, 30000)]
        for vip_lvl, subsidy in tiers:
            res = (
                supabase.table("Users")
                .select("app_uuid, active_buffs")
                .eq("daily_lvl", vip_lvl)
                .neq("user_id", TREASURY_UUID)
                .execute()
            )
            users_list = getattr(res, "data", []) if res else []
            for index, u in enumerate(users_list):
                if index % 10 == 0:
                    await asyncio.sleep(0.05)
                target_app_uuid = u.get("app_uuid")
                u_buffs = u.get("active_buffs") or {}
                if (
                    target_app_uuid
                    and target_app_uuid != TREASURY_UUID
                    and target_app_uuid != UAT_MOCK_UUID
                    and not bool(u_buffs.get("is_admin"))
                ):
                    record_transaction(
                        app_uuid=target_app_uuid,
                        tx_type="trickle_down_subsidy",
                        amount=subsidy,
                        target_uuid=sponsor_uuid,
                    )
    except Exception as e:
        print(f"[Trickle-Down Error] 涓滴效應執行失敗: {e}")

@router.get("/overview")
async def get_economy_overview(user = Depends(get_current_user)):
    await process_matured_vaults()
    app_uuid = user.id

    u_resp = supabase.table("Users").select("*").eq("app_uuid", app_uuid).maybe_single().execute()
    u_data = getattr(u_resp, "data", None) if u_resp else None
    if not u_data:
        raise HTTPException(status_code=404, detail="User not found. 請先完成創世綁定。")

    raw_inv = list(u_data.get("inventory") or [])
    inventory = cleanup_expired_p10_items(app_uuid, raw_inv)

    weekly_anchor_dt = get_weekly_reset_anchor_utc()
    weekly_anchor_iso = weekly_anchor_dt.isoformat()
    tx_resp = (
        supabase.table("Transactions")
        .select("app_uuid, amount, tx_type, created_at")
        .eq("app_uuid", app_uuid)
        .gte("created_at", weekly_anchor_iso)
        .execute()
    )
    my_weekly_tx = getattr(tx_resp, "data", []) if tx_resp else []
    total_income = sum(int(t["amount"]) for t in my_weekly_tx if int(t.get("amount") or 0) > 0)
    total_outcome = sum(abs(int(t["amount"])) for t in my_weekly_tx if int(t.get("amount") or 0) < 0)
    net_profit = total_income - total_outcome

    betting_net_by_user = compute_cycle_settled_betting_net(weekly_anchor_dt, None)

    current_vip = max(1, int(u_data.get("daily_lvl") or 1))
    active_buffs = dict(u_data.get("active_buffs") or DEFAULT_ACTIVE_BUFFS)
    total_discount_pct = int(active_buffs.get("upgrade_discount_pct") or 0)
    for item in inventory:
        if item.get("prop_code") == "P06":
            tier = item.get("tier", "weaker")
            disc = (8 if current_vip <= 10 else 4) if tier == "weaker" else (16 if current_vip <= 10 else 8)
            total_discount_pct += disc

    base_upgrade_cost = 12500 * (current_vip ** 2)
    effective_discount_pct = min(100, max(0, total_discount_pct))
    discounted_upgrade_cost = (base_upgrade_cost * (100 - effective_discount_pct)) // 100

    lb_resp = (
        supabase.table("Users")
        .select("username, daily_lvl, bank, current_streak, app_uuid, active_buffs")
        .neq("user_id", TREASURY_UUID)
        .not_.is_("app_uuid", "null")
        .order("bank", desc=True)
        .execute()
    )
    lb_raw = getattr(lb_resp, "data", []) if lb_resp else []

    positive_bet_players_count = 0
    leaderboard = []
    for row in lb_raw:
        uid = row.get("app_uuid")
        row_buffs = row.get("active_buffs") or {}
        if uid == UAT_MOCK_UUID or bool(row_buffs.get("is_admin")):
            continue
        uvip = max(1, int(row.get("daily_lvl") or 1))
        ubet_net = betting_net_by_user.get(uid, 0)
        if ubet_net > 0:
            positive_bet_players_count += 1
        w_score = round(ubet_net / (uvip ** 2), 2)
        leaderboard.append({
            "rank": len(leaderboard) + 1,
            "username": row.get("username") or f"Agent-{str(uid)[:4]}",
            "vip": uvip,
            "bank": int(row.get("bank") or 0),
            "weekly_net": ubet_net,
            "weighted_score": w_score,
            "qualified_for_reward": ubet_net > 0,
            "streak": int(row.get("current_streak") or 0),
            "is_me": uid == app_uuid,
        })

    tr_resp = supabase.table("Users").select("bank").eq("app_uuid", TREASURY_UUID).maybe_single().execute()
    tr_data = getattr(tr_resp, "data", None) if tr_resp else None
    treasury_bank = int(tr_data.get("bank") or 0) if tr_data else 0

    st_resp = supabase.table("System_State").select("*").eq("id", 1).maybe_single().execute()
    st_data = getattr(st_resp, "data", None) if st_resp else None
    fever_count = int(st_data.get("fever_count") or 1) if st_data else 1
    fever_threshold = min(500000, 10000 * (fever_count ** 2))

    raw_talents = u_data.get("rng_talents") or DEFAULT_TALENTS
    talents = {k: float(raw_talents.get(k, DEFAULT_TALENTS[k])) for k in DEFAULT_TALENTS}
    my_bet_net = betting_net_by_user.get(app_uuid, 0)
    is_admin = (app_uuid == UAT_MOCK_UUID) or bool(active_buffs.get("is_admin"))
    current_reset_day = get_daily_0700_anchor_hkt_str()
    effective_mystery_count = (
        int(u_data.get("daily_mystery_count") or 0)
        if active_buffs.get("mystery_reset_day") == current_reset_day
        else 0
    )

    return {
        "user": {
            "app_uuid": app_uuid,
            "username": u_data.get("username") or f"Player-{app_uuid[:4]}",
            "is_admin": is_admin,
            "bank": int(u_data.get("bank") or 0),
            "vip": current_vip,
            "streak": int(u_data.get("current_streak") or 0),
            "last_claim": u_data.get("last_claim"),
            "last_supply_claim": active_buffs.get("last_supply_claim"),
            "daily_mystery_count": effective_mystery_count,
            "talent_points": int(u_data.get("talent_points") or 0),
            "prop_points": int(u_data.get("prop_points") or 0),
            "rng_talents": talents,
            "base_upgrade_cost": base_upgrade_cost,
            "upgrade_discount_pct": total_discount_pct,
            "next_upgrade_cost": discounted_upgrade_cost,
            "income": total_income,
            "outcome": total_outcome,
            "net": net_profit,
            "betting_net": my_bet_net,
            "weighted_score": round(my_bet_net / (current_vip ** 2), 2),
            "weekly_reset_anchor": weekly_anchor_iso,
        },
        "leaderboard": leaderboard,
        "system": {
            "is_blood_moon": is_blood_moon_active(),
            "blood_moon_expires_at": st_data.get("blood_moon_expires_at") if st_data else None,
            "force_blood_moon_next_day": bool(st_data.get("force_blood_moon_next_day")) if st_data else False,
            "treasury_bank": treasury_bank,
            "fever_threshold": fever_threshold,
            "positive_bet_players_count": positive_bet_players_count,
        },
    }

@router.post("/upgrade")
async def upgrade_vip(user = Depends(get_current_user)):
    await process_matured_vaults()
    app_uuid = user.id

    async with get_entity_lock(app_uuid):
        user_resp = (
            supabase.table("Users")
            .select("bank, daily_lvl, talent_points, prop_points, inventory, active_buffs")
            .eq("app_uuid", app_uuid)
            .maybe_single()
            .execute()
        )
        user_data = getattr(user_resp, "data", None) if user_resp else None

        if not user_data:
            raise HTTPException(status_code=404, detail="User not found")

        current_vip = int(user_data.get("daily_lvl") or 1)
        current_bank = int(user_data.get("bank") or 0)
        current_tp = int(user_data.get("talent_points") or 0)
        current_pp = int(user_data.get("prop_points") or 0)
        inventory = list(user_data.get("inventory") or [])
        active_buffs = dict(user_data.get("active_buffs") or DEFAULT_ACTIVE_BUFFS)

        running_discount_pct = int(active_buffs.get("upgrade_discount_pct") or 0)
        remaining_inventory = []
        for item in inventory:
            if item.get("prop_code") == "P06" and running_discount_pct < 100:
                tier = item.get("tier", "weaker")
                disc = (8 if current_vip <= 10 else 4) if tier == "weaker" else (16 if current_vip <= 10 else 8)
                running_discount_pct += disc
            else:
                remaining_inventory.append(item)

        total_discount_pct = running_discount_pct
        effective_pct = min(100, max(0, total_discount_pct))
        base_cost = 12500 * (current_vip ** 2)
        upgrade_cost = (base_cost * (100 - effective_pct)) // 100

        if current_bank < upgrade_cost:
            raise HTTPException(
                status_code=400,
                detail=f"資金不足，升級至 VIP {current_vip + 1} 需要 ${upgrade_cost:,} (已折抵 {effective_pct}%)。",
            )

        ledger_res = record_transaction(
            app_uuid=app_uuid,
            tx_type="vip_upgrade",
            amount=-upgrade_cost,
            target_uuid="SYSTEM_SINK",
        )
        if not ledger_res["success"]:
            raise HTTPException(status_code=500, detail="升級扣款記帳失敗。")

        new_vip = current_vip + 1
        new_tp = current_tp + 1
        new_pp = current_pp + 1
        active_buffs["upgrade_discount_pct"] = 0

        supabase.table("Users").update({
            "daily_lvl": new_vip,
            "talent_points": new_tp,
            "prop_points": new_pp,
            "inventory": remaining_inventory,
            "active_buffs": active_buffs,
        }).eq("app_uuid", app_uuid).execute()

        return {
            "message": "升級成功",
            "new_vip": new_vip,
            "base_cost": base_cost,
            "discount_applied_pct": effective_pct,
            "final_cost_paid": upgrade_cost,
            "new_bank": ledger_res["new_bank"],
            "talent_points": new_tp,
            "prop_points": new_pp,
        }

@router.post("/allocate_talent")
async def allocate_talent(req: AllocateTalentRequest, user = Depends(get_current_user)):
    app_uuid = user.id

    async with get_entity_lock(app_uuid):
        user_resp = (
            supabase.table("Users")
            .select("talent_points, rng_talents, active_buffs")
            .eq("app_uuid", app_uuid)
            .maybe_single()
            .execute()
        )
        user_data = getattr(user_resp, "data", None) if user_resp else None

        if not user_data or int(user_data.get("talent_points") or 0) < 1:
            raise HTTPException(status_code=400, detail="天賦點數不足。")

        raw_talents = user_data.get("rng_talents") or DEFAULT_TALENTS
        talents = {k: float(raw_talents.get(k, DEFAULT_TALENTS[k])) for k in DEFAULT_TALENTS}

        if req.target_stat not in talents or req.target_stat == "redraw":
            raise HTTPException(status_code=400, detail="無效的目標屬性。")

        if req.route == "aggressive":
            talents[req.target_stat] = round(talents[req.target_stat] + 1.5, 2)
            talents["redraw"] = round(talents["redraw"] - 1.5, 2)
        elif req.route == "defensive":
            talents[req.target_stat] = round(talents[req.target_stat] - 2.0, 2)
            talents["redraw"] = round(talents["redraw"] + 2.0, 2)
        else:
            raise HTTPException(status_code=400, detail="無效的升級路線 (僅限 aggressive 或 defensive)。")

        if talents["jackpot"] < 1.0:
            raise HTTPException(status_code=400, detail="Jackpot 機率不得低於 1%。")
        if talents["jackpot"] > 5.0:
            raise HTTPException(status_code=400, detail="Jackpot 機率已達 5% 上限。")

        for stat_name in ["normal", "lucky", "unlucky", "redraw"]:
            if talents[stat_name] <= 5.0:
                raise HTTPException(
                    status_code=400,
                    detail=f"{stat_name.upper()} 機率必須大於 5%（計算結果為 {talents[stat_name]}%）。",
                )

        if talents["redraw"] > 15.0:
            raise HTTPException(status_code=400, detail="Redraw 機率不得超過 15% 上限。")

        new_tp = int(user_data["talent_points"]) - 1
        active_buffs = dict(user_data.get("active_buffs") or DEFAULT_ACTIVE_BUFFS)
        active_buffs["spent_talent_points"] = int(active_buffs.get("spent_talent_points") or 0) + 1

        supabase.table("Users").update({
            "rng_talents": talents,
            "talent_points": new_tp,
            "active_buffs": active_buffs,
        }).eq("app_uuid", app_uuid).execute()

        return {
            "message": "天賦分配成功",
            "new_talents": talents,
            "remaining_talent_points": new_tp,
        }

@router.post("/daily")
async def daily_claim(
    background_tasks: BackgroundTasks,
    user = Depends(get_current_user),
):
    await process_matured_vaults()
    app_uuid = user.id

    async with get_entity_lock(app_uuid):
        user_resp = supabase.table("Users").select("*").eq("app_uuid", app_uuid).maybe_single().execute()
        user_data = getattr(user_resp, "data", None) if user_resp else None

        if not user_data:
            raise HTTPException(status_code=404, detail="User not found")

        hkt_now = datetime.now(HKT)
        today_str = hkt_now.strftime("%Y-%m-%d")
        last_claim = user_data.get("last_claim")

        if last_claim == today_str:
            raise HTTPException(status_code=400, detail="今日已經領取過每日簽到資金，請明日 00:00 HKT 後再來。")

        active_buffs = dict(user_data.get("active_buffs") or DEFAULT_ACTIVE_BUFFS)
        current_streak = int(user_data.get("current_streak") or 0)
        p07_ignited_today = active_buffs.get("p07_ignited_on") == today_str

        if p07_ignited_today and current_streak >= 7:
            current_streak = max(7, current_streak)
            active_buffs["p07_ignited_on"] = None
        elif last_claim:
            try:
                last_claim_date = datetime.strptime(last_claim, "%Y-%m-%d").date()
                if (hkt_now.date() - last_claim_date).days == 1:
                    current_streak += 1
                else:
                    current_streak = 1
            except ValueError:
                current_streak = 1
        else:
            current_streak = 1

        current_vip = max(1, int(user_data.get("daily_lvl") or 1))
        bank = int(user_data.get("bank") or 0)

        pending_bets_resp = (
            supabase.table("Bets")
            .select("amount")
            .eq("app_uuid", app_uuid)
            .eq("status", 0)
            .execute()
        )
        pending_bets_rows = getattr(pending_bets_resp, "data", []) if pending_bets_resp else []
        pending_bets_total = sum(int(b.get("amount") or 0) for b in pending_bets_rows)

        calc = calculate_daily_base_and_interest(current_vip, current_streak, bank, pending_bets_total)
        base_amount = calc["daily_base"]
        interest = calc["interest"]
        k_factor = calc["counter_cyclical_factor"]

        raw_talents = user_data.get("rng_talents") or DEFAULT_TALENTS
        talents = {k: float(raw_talents.get(k, DEFAULT_TALENTS[k])) for k in DEFAULT_TALENTS}

        multiplier = 1.0
        final_choice = "normal"

        for attempt in range(4):
            if attempt == 3:
                talents["jackpot"] = round(talents["jackpot"] + talents["redraw"], 2)
                talents["redraw"] = 0.0

            keys = list(talents.keys())
            weights = list(talents.values())
            choice = random.choices(keys, weights=weights, k=1)[0]

            if choice != "redraw":
                final_choice = choice
                if choice == "normal":
                    multiplier = random.uniform(0.9, 1.1)
                elif choice == "lucky":
                    multiplier = random.uniform(1.5, 2.0)
                elif choice == "unlucky":
                    multiplier = random.uniform(0.4, 0.7)
                elif choice == "jackpot":
                    multiplier = 20.0
                break

        daily_reward = int(base_amount * multiplier)
        total_payout = daily_reward + interest

        ledger_res = record_transaction(
            app_uuid=app_uuid,
            tx_type="daily_claim",
            amount=total_payout,
            target_uuid="SYSTEM_MINT",
        )
        if not ledger_res["success"]:
            raise HTTPException(status_code=500, detail="每日簽到入帳失敗。")

        upd_payload = {
            "last_claim": today_str,
            "current_streak": current_streak,
        }
        if p07_ignited_today:
            upd_payload["active_buffs"] = active_buffs
        supabase.table("Users").update(upd_payload).eq("app_uuid", app_uuid).execute()

        is_admin_caller = (app_uuid == UAT_MOCK_UUID) or bool((user_data.get("active_buffs") or {}).get("is_admin"))
        should_trickle = (current_vip >= 5) and not (is_production() and is_admin_caller)
        if should_trickle:
            background_tasks.add_task(trigger_trickle_down, app_uuid)

        return {
            "message": "每日資金簽到成功",
            "streak": current_streak,
            "base_amount": base_amount,
            "counter_cyclical_factor": k_factor,
            "rng_result": final_choice,
            "multiplier": round(multiplier, 2),
            "daily_reward": daily_reward,
            "interest_earned": interest,
            "new_bank": ledger_res["new_bank"],
            "trickle_down_triggered": should_trickle,
        }

@router.post("/daily_supply")
async def claim_daily_supply(
    req: DailySupplyRequest,
    user = Depends(get_current_user),
):
    await process_matured_vaults()
    app_uuid = user.id
    choice_mode = (req.reward_choice or "draw_prop").strip().lower()

    async with get_entity_lock(app_uuid):
        user_resp = supabase.table("Users").select("*").eq("app_uuid", app_uuid).maybe_single().execute()
        user_data = getattr(user_resp, "data", None) if user_resp else None
        if not user_data:
            raise HTTPException(status_code=404, detail="User not found")

        hkt_now = datetime.now(HKT)
        today_str = hkt_now.strftime("%Y-%m-%d")

        active_buffs = dict(user_data.get("active_buffs") or DEFAULT_ACTIVE_BUFFS)
        if active_buffs.get("last_supply_claim") == today_str:
            raise HTTPException(status_code=400, detail="今日已領取過每日補給，請明日 00:00 HKT 後再來。")

        raw_inv = list(user_data.get("inventory") or [])
        inventory = cleanup_expired_p10_items(app_uuid, raw_inv)
        total_used_slots = get_user_occupied_slots_count(app_uuid, inventory, active_buffs)

        prop_points = int(user_data.get("prop_points") or 0)
        current_streak = int(user_data.get("current_streak") or 0)
        raw_prop_probs = user_data.get("prop_probabilities") or DEFAULT_PROP_PROBS
        drawn_prop_display = None

        if choice_mode == "draw_prop":
            if total_used_slots >= MAX_INVENTORY_SIZE:
                raise HTTPException(
                    status_code=400,
                    detail="PROP BELT 已滿 (5/5)！請先使用現有道具騰出空間，或改領 +1 PP。",
                )
            new_item = roll_one_prop(raw_prop_probs)
            inventory.append(new_item)
            drawn_prop_display = format_inventory_for_client([new_item], current_streak)[0]
            tier_label = "強效 GREATER" if new_item.get("tier") == "greater" else "弱效 WEAKER"
            prop_reward_summary = f"獲得道具：{new_item['prop_code']} {drawn_prop_display['display_name']} ({tier_label})"
        elif choice_mode == "prop_point":
            prop_points += 1
            prop_reward_summary = "每日補給完成：獲得 +1 PP"
        else:
            raise HTTPException(status_code=400, detail="無效的補給選項。")

        active_buffs["last_supply_claim"] = today_str

        supabase.table("Users").update({
            "inventory": inventory,
            "prop_points": prop_points,
            "active_buffs": active_buffs,
        }).eq("app_uuid", app_uuid).execute()

    return {
        "message": prop_reward_summary,
        "reward_choice": choice_mode,
        "drawn_prop": drawn_prop_display,
        "prop_points": prop_points,
        "last_supply_claim": today_str,
    }