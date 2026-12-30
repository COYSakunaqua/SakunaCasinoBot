# backend/routers/props.py
import asyncio
import random
import re
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional, Union

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from backend.utils.dependencies import get_current_user, supabase, UAT_MOCK_UUID
from backend.utils.ledger import TREASURY_UUID, get_entity_lock, is_blood_moon_active, record_transaction

# V6 規範：子路由內部絕對不帶 /api 前綴
router = APIRouter(prefix="/props", tags=["Props & Arsenal"])

MAX_INVENTORY_SIZE = 5
HKT = timezone(timedelta(hours=8))

def compute_b_norm(vip: int, streak: int) -> int:
    """方案 C 正常水位基礎日薪 B_norm（同時作為模組 2 階梯息與 P04 本金封頂的共用基準）。"""
    safe_vip = max(1, int(vip or 1))
    streak_mult = 2.0 if int(streak or 0) >= 7 else 1.0
    b_norm_raw = (10000.0 + 2600.0 * ((safe_vip - 1) ** 1.15)) * streak_mult
    return int(round(b_norm_raw / 100.0) * 100)

# 10 大道具基礎機率、Min/Max 邊界與靜態說明
PROP_DEFINITIONS = {
    "P01": {
        "name": "Leech (吸血卡)",
        "base": 5, "min": 2, "max": 9,
        "weaker_desc": "須於開賽前啟動：奪取指定玩家未來 24h 下注總派彩的 20% (扣稅前吸血，生效期間佔用 1 格槽位)",
        "greater_desc": "須於開賽前啟動：奪取指定玩家未來 24h 下注總派彩的 40% (扣稅前吸血，生效期間佔用 1 格槽位)",
    },
    "P02": {
        "name": "Blood Moon Horn (血月號角)",
        "base": 1, "min": 1, "max": 2,
        "weaker_desc": "預約隔日 07:00 HKT 強制啟動血月狂熱 (無視場次與國庫門檻)",
        "greater_desc": "預約隔日 07:00 HKT 強制啟動血月狂熱 (無視場次與國庫門檻)",
    },
    "P03": {
        "name": "Talent Book (天賦書)",
        "base": 8, "min": 4, "max": 14,
        "weaker_desc": "立即獲得 1 點 RNG 天賦點數",
        "greater_desc": "立即獲得 2 點 RNG 天賦點數",
    },
    "P04": {
        "name": "Time Vault (定存膠囊)",
        "base": 7, "min": 3, "max": 12,
        "weaker_desc": "自選：立即領取當前存款 2% / 24h 後自動結算 4% / 48h 後自動結算 8%（計息本金依 VIP 設上限，倒數期間佔用 1 格槽位）",
        "greater_desc": "自選：立即領取當前存款 2% / 12h 後自動結算 4% / 24h 後自動結算 8%（計息本金依 VIP 設上限，倒數期間佔用 1 格槽位）",
    },
    "P05": {
        "name": "Treasury Heist (劫國庫)",
        "base": 9, "min": 4, "max": 15,
        "weaker_desc": "自選：立即偷取國庫 5% / 24h 後自動偷 10% / 48h 後自動偷 15% (倒數期間佔用 1 格槽位)",
        "greater_desc": "自選：立即偷取國庫 10% / 24h 後自動偷 15% / 48h 後自動偷 20% (倒數期間佔用 1 格槽位)",
    },
    "P06": {
        "name": "VIP Coupon (VIP 折扣券)",
        "base": 6, "min": 3, "max": 11,
        "weaker_desc": "下次升級費減免 8% (VIP<=10) / 4% (VIP>10)，可無限疊加",
        "greater_desc": "下次升級費減免 16% (VIP<=10) / 8% (VIP>10)，可無限疊加",
    },
    "P07": {
        "name": "Streak Spark (連勝點火 / 換道具)",
        "base": 14, "min": 6, "max": 22,
        "weaker_desc": "未滿 7 天連勝時：立即將連勝拉滿至 7 天！｜已滿 7 天連勝：隨機獲得 1 個 Weaker 道具",
        "greater_desc": "未滿 7 天連勝時：立即將連勝拉滿至 7 天！｜已滿 7 天連勝：隨機獲得 1 個 Greater 道具",
    },
    "P08": {
        "name": "1.5x Odds Boost (賠率 1.5x)",
        "base": 6, "min": 3, "max": 11,
        "weaker_desc": "隨機單場未強化賽事之全選項總賠率 x1.5 (不可與盲盒併用，血月禁用)",
        "greater_desc": "自選單場未強化賽事之全選項總賠率 x1.5 (不可與盲盒併用，血月禁用)",
    },
    "P09": {
        "name": "Tax Shield (免稅卡)",
        "base": 20, "min": 8, "max": 28,
        "weaker_desc": "須於開賽前啟動：未來 24 小時內所有贏單派彩 0% 免稅 (生效期間佔用 1 格槽位)",
        "greater_desc": "須於開賽前啟動：未來 48 小時內所有贏單派彩 0% 免稅 (生效期間佔用 1 格槽位)",
    },
    "P10": {
        "name": "Spy Glass (偷窺鏡)",
        "base": 24, "min": 12, "max": 34,
        "weaker_desc": "鎖定 1 名玩家持續即時監看其未結算注單，佔用槽位並於隔日 07:00 HKT 自動銷毀",
        "greater_desc": "鎖定最多 2 名玩家持續即時監看其未結算注單，佔用槽位並於隔日 07:00 HKT 自動銷毀",
    },
}

DEFAULT_PROP_PROBS = {k: v["base"] for k, v in PROP_DEFINITIONS.items()}

DEFAULT_ACTIVE_BUFFS = {
    "tax_free_until": None,
    "tax_free_started_at": None,
    "p07_ignited_on": None,
    "upgrade_discount_pct": 0,
    "boosted_matches": [],
    "last_username_change": None,
    "mystery_reset_day": None,
    "spent_talent_points": 0,
    "spent_prop_points": 0,
}

class UpdateUsernameRequest(BaseModel):
    new_username: str

class AdjustPropProbRequest(BaseModel):
    increase_prop: str
    decrease_prop: str

class UsePropRequest(BaseModel):
    item_uid: str
    target_username: Optional[str] = None
    delay_hours: Optional[int] = 0
    event_id: Optional[Union[int, str]] = None

def get_weekly_reset_anchor_utc() -> datetime:
    """
    計算最近一次『星期一 07:00 HKT』的 UTC 時間戳。
    若現在是星期一但尚未滿 07:00 HKT，則起算點為『上週一 07:00 HKT』。
    """
    now_hkt = datetime.now(HKT)
    days_since_monday = now_hkt.weekday()
    monday_0700 = (now_hkt - timedelta(days=days_since_monday)).replace(
        hour=7, minute=0, second=0, microsecond=0
    )
    if now_hkt < monday_0700:
        monday_0700 -= timedelta(days=7)
    return monday_0700.astimezone(timezone.utc)

BETTING_NET_TX_TYPES = ["bet_win", "bet_place", "mystery_box", "revert_win"]

def compute_cycle_settled_betting_net(
    start_utc: datetime,
    end_utc: Optional[datetime] = None,
) -> dict[str, int]:
    """
    計算指定週期 [start_utc, end_utc) 內「已完賽結算賽事 (Events.status == 2)」之各玩家純賭球淨損益。
    - 未結算賽事 (status == 0) 不計入，避免提前下注尚未開踢之球賽遭誤扣積分。
    - 以賽事完賽基準點 finish_ts = (commence_time or created_at) + 6300 秒 判定所屬週期，
      確保週日深夜完賽、週一 07:00 HKT 排程結算之球賽完整歸屬回剛結束的一週（含本金與派彩），不跨週切割亦不重複計算。
    """
    start_ts = int(start_utc.timestamp())
    end_ts = int(end_utc.timestamp()) if end_utc is not None else None

    ev_resp = (
        supabase.table("Events")
        .select("event_id, commence_time, created_at")
        .eq("status", 2)
        .order("event_id", desc=True)
        .limit(1000)
        .execute()
    )
    settled_rows = getattr(ev_resp, "data", []) if ev_resp else []

    cycle_eids = []
    for ev in settled_rows:
        eid = ev.get("event_id")
        base_ts = ev.get("commence_time") if ev.get("commence_time") is not None else ev.get("created_at")
        if eid is None or base_ts is None:
            continue
        finish_ts = int(base_ts) + 6300
        if finish_ts >= start_ts and (end_ts is None or finish_ts < end_ts):
            cycle_eids.append(str(int(eid)))

    if not cycle_eids:
        return {}

    betting_net_by_user: dict[str, int] = {}
    for i in range(0, len(cycle_eids), 100):
        chunk = cycle_eids[i : i + 100]
        tx_resp = (
            supabase.table("Transactions")
            .select("app_uuid, amount, tx_type")
            .in_("event_id", chunk)
            .in_("tx_type", BETTING_NET_TX_TYPES)
            .limit(5000)
            .execute()
        )
        for t in (getattr(tx_resp, "data", []) if tx_resp else []):
            uid = t.get("app_uuid")
            ttype = t.get("tx_type")
            amt = int(t.get("amount") or 0)
            if not uid:
                continue
            if ttype == "bet_win" and amt > 0:
                betting_net_by_user[uid] = betting_net_by_user.get(uid, 0) + amt
            elif ttype in ("bet_place", "mystery_box", "revert_win") and amt < 0:
                betting_net_by_user[uid] = betting_net_by_user.get(uid, 0) + amt

    return betting_net_by_user

def get_next_0700_hkt_utc_iso() -> str:
    now_hkt = datetime.now(HKT)
    target_0700 = now_hkt.replace(hour=7, minute=0, second=0, microsecond=0)
    if now_hkt >= target_0700:
        target_0700 += timedelta(days=1)
    return target_0700.astimezone(timezone.utc).isoformat()

def get_daily_0700_anchor_hkt_str() -> str:
    """
    計算當前所屬的『每日 07:00 HKT』結算日字串 (YYYY-MM-DD)。
    若現在尚未滿當日 07:00 HKT，則歸屬於前一日。
    """
    now_hkt = datetime.now(HKT)
    anchor_date = now_hkt.date() if now_hkt.hour >= 7 else (now_hkt - timedelta(days=1)).date()
    return anchor_date.strftime("%Y-%m-%d")

def cleanup_expired_p10_items(app_uuid: str, inventory: list) -> list:
    if not inventory:
        return []
    now_utc = datetime.now(timezone.utc)
    mutated = False
    surviving_inv = []

    for item in inventory:
        item_copy = dict(item)
        if item_copy.get("prop_code") == "P10" and item_copy.get("expires_at_0700"):
            try:
                exp_dt = datetime.fromisoformat(item_copy["expires_at_0700"].replace("Z", "+00:00"))
                if now_utc >= exp_dt:
                    mutated = True
                    continue
            except Exception:
                pass
        surviving_inv.append(item_copy)

    if mutated:
        supabase.table("Users").update({"inventory": surviving_inv}).eq("app_uuid", app_uuid).execute()

    return surviving_inv

def get_user_occupied_slots_count(app_uuid: str, inventory: list, active_buffs: dict) -> int:
    now_utc = datetime.now(timezone.utc)
    now_iso = now_utc.isoformat()

    supabase.table("Active_Effects").update({"status": 1}).eq("owner_uuid", app_uuid).eq(
        "effect_type", "P01_LEECH"
    ).eq("status", 0).lte("expires_at", now_iso).execute()

    eff_resp = (
        supabase.table("Active_Effects")
        .select("effect_id, effect_type, expires_at")
        .eq("owner_uuid", app_uuid)
        .eq("status", 0)
        .in_("effect_type", ["P04_CAPSULE", "P05_HEIST", "P01_LEECH"])
        .execute()
    )
    eff_list = getattr(eff_resp, "data", []) if eff_resp else []

    tax_shield_slots = 0
    until_str = (active_buffs or {}).get("tax_free_until")
    if until_str:
        try:
            until_dt = datetime.fromisoformat(until_str.replace("Z", "+00:00"))
            if until_dt > now_utc:
                tax_shield_slots = 1
        except Exception:
            pass

    return len(inventory or []) + len(eff_list) + tax_shield_slots

async def process_matured_vaults():
    try:
        now_iso = datetime.now(timezone.utc).isoformat()

        supabase.table("Active_Effects").update({"status": 1}).eq("status", 0).eq(
            "effect_type", "P01_LEECH"
        ).lte("expires_at", now_iso).execute()

        resp = (
            supabase.table("Active_Effects")
            .select("*")
            .eq("status", 0)
            .in_("effect_type", ["P04_CAPSULE", "P05_HEIST"])
            .lte("matures_at", now_iso)
            .execute()
        )
        matured_list = getattr(resp, "data", []) if resp else []
        if not matured_list:
            return

        for idx, eff in enumerate(matured_list):
            if idx % 10 == 0:
                await asyncio.sleep(0.05)

            eff_id = eff["effect_id"]
            eff_type = eff["effect_type"]
            owner_uuid = eff["owner_uuid"]
            rate = float(eff.get("rate") or 0.0)

            upd = (
                supabase.table("Active_Effects")
                .update({"status": 1})
                .eq("effect_id", eff_id)
                .eq("status", 0)
                .execute()
            )
            if not getattr(upd, "data", None):
                continue

            if eff_type == "P04_CAPSULE":
                u_res = supabase.table("Users").select("bank, daily_lvl, current_streak").eq("app_uuid", owner_uuid).maybe_single().execute()
                u_data = getattr(u_res, "data", None) if u_res else None
                if u_data:
                    curr_bank = max(0, int(u_data.get("bank") or 0))
                    b_norm = compute_b_norm(u_data.get("daily_lvl"), u_data.get("current_streak"))
                    capped_bank = min(curr_bank, 20 * b_norm)
                    payout = int(capped_bank * rate)
                    if payout > 0:
                        record_transaction(
                            app_uuid=owner_uuid,
                            tx_type="prop_time_capsule",
                            amount=payout,
                            target_uuid="SYSTEM_MINT",
                        )

            elif eff_type == "P05_HEIST":
                t_res = supabase.table("Users").select("bank").eq("app_uuid", TREASURY_UUID).maybe_single().execute()
                t_data = getattr(t_res, "data", None) if t_res else None
                if t_data:
                    t_bank = int(t_data.get("bank") or 0)
                    steal_amount = int(t_bank * rate)
                    if steal_amount > 0:
                        record_transaction(
                            app_uuid=TREASURY_UUID,
                            tx_type="treasury_heist_loss",
                            amount=-steal_amount,
                            target_uuid=owner_uuid,
                        )
                        record_transaction(
                            app_uuid=owner_uuid,
                            tx_type="treasury_heist_gain",
                            amount=steal_amount,
                            target_uuid=TREASURY_UUID,
                        )
    except Exception as e:
        print(f"⚠️ [Vault Auto-Settler Error] 自動結算延遲金庫異常: {e}")

def roll_one_prop(prob_map: dict, force_tier: Optional[str] = None, exclude_p07: bool = False) -> dict:
    tier = force_tier if force_tier in ("weaker", "greater") else ("greater" if random.random() < 0.15 else "weaker")

    pool_keys = [k for k in DEFAULT_PROP_PROBS.keys() if not (exclude_p07 and k == "P07")]
    pool_weights = [float(prob_map.get(k, DEFAULT_PROP_PROBS[k])) for k in pool_keys]

    chosen_code = random.choices(pool_keys, weights=pool_weights, k=1)[0]
    charges = 2 if (chosen_code == "P10" and tier == "greater") else 1

    return {
        "item_uid": str(uuid.uuid4())[:8],
        "prop_code": chosen_code,
        "tier": tier,
        "charges": charges,
        "spied_targets": [],
        "spied_target_uuids": [],
        "expires_at_0700": None,
        "obtained_at": datetime.now(timezone.utc).isoformat(),
    }


def _sync_p10_target_usernames(inventory: list) -> list:
    all_uuids = []
    for item in (inventory or []):
        if item.get("prop_code") == "P10":
            for uid in (item.get("spied_target_uuids") or []):
                if uid and uid not in all_uuids:
                    all_uuids.append(uid)
    if not all_uuids:
        return inventory
    u_resp = (
        supabase.table("Users")
        .select("app_uuid, username")
        .in_("app_uuid", all_uuids)
        .execute()
    )
    name_map = {
        r["app_uuid"]: r.get("username")
        for r in (getattr(u_resp, "data", []) if u_resp else [])
        if r.get("app_uuid") and r.get("username")
    }
    synced = []
    for item in inventory:
        item_copy = dict(item)
        if item_copy.get("prop_code") == "P10" and item_copy.get("spied_target_uuids"):
            item_copy["spied_targets"] = [
                name_map.get(uid, (item_copy.get("spied_targets") or [None])[idx] or "Unknown")
                for idx, uid in enumerate(item_copy["spied_target_uuids"])
            ]
        synced.append(item_copy)
    return synced

def format_inventory_for_client(inventory: list, current_streak: int) -> list:
    is_on_streak = (current_streak >= 7)
    formatted = []
    for item in (inventory or []):
        code = item.get("prop_code", "P01")
        tier = item.get("tier", "weaker")
        meta = PROP_DEFINITIONS.get(code, PROP_DEFINITIONS["P01"])

        if code == "P07":
            if not is_on_streak:
                display_name = "🔥 Streak Spark (連勝點火)"
                effect_desc = "未滿 7 天連勝：使用後立即將連勝拉滿至 7 天！"
            else:
                display_name = "📦 Prop Reroll (隨機換道具)"
                effect_desc = f"已滿 7 天連勝：隨機獲得 1 個 {'Greater' if tier == 'greater' else 'Weaker'} 道具"
        else:
            display_name = meta["name"]
            effect_desc = meta["greater_desc"] if tier == "greater" else meta["weaker_desc"]

        formatted.append({
            **item,
            "spied_targets": item.get("spied_targets") or [],
            "expires_at_0700": item.get("expires_at_0700"),
            "display_name": display_name,
            "effect_description": effect_desc,
        })
    return formatted

@router.get("/status")
async def get_props_status(user = Depends(get_current_user)):
    await process_matured_vaults()
    app_uuid = user.id

    u_resp = (
        supabase.table("Users")
        .select("username, current_streak, prop_points, prop_probabilities, inventory, active_buffs")
        .eq("app_uuid", app_uuid)
        .maybe_single()
        .execute()
    )
    u_data = getattr(u_resp, "data", None) if u_resp else None
    if not u_data:
        raise HTTPException(status_code=404, detail="User not found")

    streak = int(u_data.get("current_streak") or 0)
    raw_probs = u_data.get("prop_probabilities") or DEFAULT_PROP_PROBS
    probs = {k: int(raw_probs.get(k, DEFAULT_PROP_PROBS[k])) for k in DEFAULT_PROP_PROBS}
    raw_inventory = u_data.get("inventory") or []
    active_buffs = {**DEFAULT_ACTIVE_BUFFS, **(u_data.get("active_buffs") or {})}

    inventory = cleanup_expired_p10_items(app_uuid, raw_inventory)
    inventory = _sync_p10_target_usernames(inventory)
    occupied_slots = get_user_occupied_slots_count(app_uuid, inventory, active_buffs)

    eff_resp = (
        supabase.table("Active_Effects")
        .select("*")
        .eq("owner_uuid", app_uuid)
        .eq("status", 0)
        .execute()
    )
    active_effects = getattr(eff_resp, "data", []) if eff_resp else []

    all_u_resp = (
        supabase.table("Users")
        .select("app_uuid, username, daily_lvl, active_buffs")
        .neq("user_id", TREASURY_UUID)
        .not_.is_("app_uuid", "null")
        .execute()
    )
    players = [
        {"username": r["username"], "vip": r.get("daily_lvl", 1)}
        for r in (getattr(all_u_resp, "data", []) if all_u_resp else [])
        if r.get("username")
        and r.get("app_uuid") != UAT_MOCK_UUID
        and not bool((r.get("active_buffs") or {}).get("is_admin"))
    ]

    return {
        "username": u_data.get("username"),
        "current_streak": streak,
        "is_on_7day_streak": streak >= 7,
        "prop_points": int(u_data.get("prop_points") or 0),
        "inventory_count": occupied_slots,
        "inventory_max": MAX_INVENTORY_SIZE,
        "inventory": format_inventory_for_client(inventory, streak),
        "probabilities": probs,
        "prop_limits": {
            k: {
                "min": v["min"],
                "max": v["max"],
                "base": v["base"],
                "name": v["name"],
                "weaker_desc": v["weaker_desc"],
                "greater_desc": v["greater_desc"],
            }
            for k, v in PROP_DEFINITIONS.items()
        },
        "active_buffs": active_buffs,
        "pending_effects": active_effects,
        "targetable_players": players,
    }

@router.post("/username")
async def update_username(req: UpdateUsernameRequest, user = Depends(get_current_user)):
    app_uuid = user.id
    clean_name = req.new_username.strip()

    if len(clean_name) < 2 or len(clean_name) > 20:
        raise HTTPException(status_code=400, detail="名稱長度必須介於 2 ~ 20 個字元之間。")
    if clean_name.upper() in (TREASURY_UUID, "MASTERMIND"):
        raise HTTPException(status_code=400, detail="禁止使用系統保留字 TREASURY 或 MASTERMIND。")

    async with get_entity_lock(app_uuid):
        u_resp = supabase.table("Users").select("active_buffs").eq("app_uuid", app_uuid).maybe_single().execute()
        u_data = getattr(u_resp, "data", None) if u_resp else None
        if not u_data:
            raise HTTPException(status_code=404, detail="User not found")

        active_buffs = {**DEFAULT_ACTIVE_BUFFS, **(u_data.get("active_buffs") or {})}
        last_change_str = active_buffs.get("last_username_change")
        weekly_anchor = get_weekly_reset_anchor_utc()

        if last_change_str:
            try:
                last_dt = datetime.fromisoformat(last_change_str.replace("Z", "+00:00"))
                if last_dt >= weekly_anchor:
                    raise HTTPException(
                        status_code=403,
                        detail="每週僅限修改 1 次名稱！額度將於下週一 07:00 HKT 重置。",
                    )
            except ValueError:
                pass

        escaped = re.sub(r"([%_\\])", r"\\\1", clean_name)
        dup_resp = (
            supabase.table("Users")
            .select("app_uuid, username")
            .ilike("username", escaped)
            .neq("app_uuid", app_uuid)
            .execute()
        )
        dup_rows = getattr(dup_resp, "data", []) if dup_resp else []
        if any(str(r.get("username") or "").strip().lower() == clean_name.lower() for r in dup_rows):
            raise HTTPException(status_code=400, detail="此名稱已被其他玩家使用，請換一個。")

        active_buffs["last_username_change"] = datetime.now(timezone.utc).isoformat()
        supabase.table("Users").update({
            "username": clean_name,
            "active_buffs": active_buffs,
        }).eq("app_uuid", app_uuid).execute()

        return {"message": "名稱更新成功（本週額度已使用 1/1）！", "username": clean_name}

@router.post("/allocate_probability")
async def allocate_prop_probability(req: AdjustPropProbRequest, user = Depends(get_current_user)):
    app_uuid = user.id
    inc, dec = req.increase_prop.upper(), req.decrease_prop.upper()

    if inc not in PROP_DEFINITIONS or dec not in PROP_DEFINITIONS:
        raise HTTPException(status_code=400, detail="無效的道具代碼 (僅限 P01 ~ P10)。")
    if inc == dec:
        raise HTTPException(status_code=400, detail="增加與減少的目標不可為同一個道具。")

    async with get_entity_lock(app_uuid):
        u_resp = (
            supabase.table("Users")
            .select("prop_points, prop_probabilities, active_buffs")
            .eq("app_uuid", app_uuid)
            .maybe_single()
            .execute()
        )
        u_data = getattr(u_resp, "data", None) if u_resp else None
        if not u_data or int(u_data.get("prop_points") or 0) < 1:
            raise HTTPException(status_code=400, detail="PP 點數不足。")

        raw_probs = u_data.get("prop_probabilities") or DEFAULT_PROP_PROBS
        probs = {k: int(raw_probs.get(k, DEFAULT_PROP_PROBS[k])) for k in DEFAULT_PROP_PROBS}
        active_buffs = {**DEFAULT_ACTIVE_BUFFS, **(u_data.get("active_buffs") or {})}

        new_inc_val = probs[inc] + 1
        new_dec_val = probs[dec] - 1

        inc_max = PROP_DEFINITIONS[inc]["max"]
        dec_min = PROP_DEFINITIONS[dec]["min"]

        if new_inc_val > inc_max:
            raise HTTPException(
                status_code=400,
                detail=f"{inc} 機率已達上限 {inc_max}%，無法再調高。",
            )
        if new_dec_val < dec_min:
            raise HTTPException(
                status_code=400,
                detail=f"{dec} 機率已達下限 {dec_min}%，無法再調低。",
            )

        probs[inc] = new_inc_val
        probs[dec] = new_dec_val
        new_pp = int(u_data["prop_points"]) - 1
        active_buffs["spent_prop_points"] = int(active_buffs.get("spent_prop_points") or 0) + 1

        supabase.table("Users").update({
            "prop_probabilities": probs,
            "prop_points": new_pp,
            "active_buffs": active_buffs,
        }).eq("app_uuid", app_uuid).execute()

        return {
            "message": f"機率調整成功：{inc} +1% ({new_inc_val}%), {dec} -1% ({new_dec_val}%)",
            "probabilities": probs,
            "remaining_prop_points": new_pp,
            "spent_prop_points": active_buffs["spent_prop_points"],
        }

@router.post("/reset_probabilities")
async def reset_prop_probabilities(user = Depends(get_current_user)):
    app_uuid = user.id
    async with get_entity_lock(app_uuid):
        u_resp = supabase.table("Users").select("active_buffs").eq("app_uuid", app_uuid).maybe_single().execute()
        u_data = getattr(u_resp, "data", None) if u_resp else None
        active_buffs = {**DEFAULT_ACTIVE_BUFFS, **((u_data or {}).get("active_buffs") or {})}
        active_buffs["spent_prop_points"] = 0

        supabase.table("Users").update({
            "prop_probabilities": DEFAULT_PROP_PROBS,
            "active_buffs": active_buffs,
        }).eq("app_uuid", app_uuid).execute()

        return {
            "message": "道具機率已免費重置為初始預設值 (已消耗之點數不予退還)。",
            "probabilities": DEFAULT_PROP_PROBS,
            "spent_prop_points": 0,
        }

@router.post("/use")
async def use_prop_item(req: UsePropRequest, user = Depends(get_current_user)):
    await process_matured_vaults()
    app_uuid = user.id
    now_utc = datetime.now(timezone.utc)

    async with get_entity_lock(app_uuid):
        u_resp = supabase.table("Users").select("*").eq("app_uuid", app_uuid).maybe_single().execute()
        u_data = getattr(u_resp, "data", None) if u_resp else None
        if not u_data:
            raise HTTPException(status_code=404, detail="User not found")

        raw_inventory = list(u_data.get("inventory") or [])
        inventory = cleanup_expired_p10_items(app_uuid, raw_inventory)

        target_idx = next((i for i, item in enumerate(inventory) if item.get("item_uid") == req.item_uid), None)
        if target_idx is None:
            raise HTTPException(status_code=404, detail="背包中找不到該道具，或該道具已於 07:00 HKT 銷毀。")

        item = inventory[target_idx]
        code = item["prop_code"]
        tier = item.get("tier", "weaker")
        streak = int(u_data.get("current_streak") or 0)
        active_buffs = {**DEFAULT_ACTIVE_BUFFS, **(u_data.get("active_buffs") or {})}
        raw_probs = u_data.get("prop_probabilities") or DEFAULT_PROP_PROBS

        result_payload = {}

        if code == "P01":
            if not req.target_username:
                raise HTTPException(status_code=400, detail="使用吸血卡必須指定目標玩家。")
            t_resp = (
                supabase.table("Users")
                .select("app_uuid, username, active_buffs")
                .eq("username", req.target_username.strip())
                .maybe_single()
                .execute()
            )
            t_user = getattr(t_resp, "data", None) if t_resp else None
            if not t_user or not t_user.get("app_uuid"):
                raise HTTPException(status_code=404, detail=f"找不到玩家 {req.target_username}。")
            if t_user["app_uuid"] == app_uuid:
                raise HTTPException(status_code=400, detail="無法對自己使用吸血卡。")
            if t_user["app_uuid"] == TREASURY_UUID:
                raise HTTPException(status_code=400, detail="無法對國庫使用吸血卡。")
            if t_user["app_uuid"] == UAT_MOCK_UUID or bool((t_user.get("active_buffs") or {}).get("is_admin")):
                raise HTTPException(status_code=400, detail="無法對系統管理員使用吸血卡。")

            leech_rate = 0.40 if tier == "greater" else 0.20
            expires_at = (now_utc + timedelta(hours=24)).isoformat()

            supabase.table("Active_Effects").insert({
                "effect_type": "P01_LEECH",
                "owner_uuid": app_uuid,
                "target_uuid": t_user["app_uuid"],
                "rate": leech_rate,
                "status": 0,
                "expires_at": expires_at,
            }).execute()

            inventory.pop(target_idx)
            result_payload = {
                "effect": "P01_LEECH",
                "target": t_user["username"],
                "leech_rate_pct": int(leech_rate * 100),
                "expires_at": expires_at,
            }

        elif code == "P02":
            supabase.table("System_State").update({
                "force_blood_moon_next_day": True,
                "updated_at": now_utc.isoformat(),
            }).eq("id", 1).execute()

            inventory.pop(target_idx)
            result_payload = {
                "effect": "P02_HORN",
                "message": "血月號角已吹響！明日早上 07:00 HKT 將無視一切門檻強制降臨 24 小時血月狂熱！",
            }

        elif code == "P03":
            gain_tp = 2 if tier == "greater" else 1
            new_tp = int(u_data.get("talent_points") or 0) + gain_tp
            supabase.table("Users").update({"talent_points": new_tp}).eq("app_uuid", app_uuid).execute()

            inventory.pop(target_idx)
            result_payload = {"effect": "P03_TOME", "gained_talent_points": gain_tp, "total_talent_points": new_tp}

        elif code == "P04":
            delay = int(req.delay_hours or 0)
            if tier == "weaker":
                rate_map = {0: 0.02, 24: 0.04, 48: 0.08}
            else:
                rate_map = {0: 0.02, 12: 0.04, 24: 0.08}

            if delay not in rate_map:
                raise HTTPException(
                    status_code=400,
                    detail=f"無效的延遲時間選項！{tier} 品質僅支援 {list(rate_map.keys())} 小時。",
                )

            rate = rate_map[delay]
            inventory.pop(target_idx)

            if delay == 0:
                curr_bank = max(0, int(u_data.get("bank") or 0))
                curr_vip = max(1, int(u_data.get("daily_lvl") or 1))
                b_norm = compute_b_norm(curr_vip, streak)
                capped_bank = min(curr_bank, 20 * b_norm)
                payout = int(capped_bank * rate)
                ledger_res = record_transaction(
                    app_uuid=app_uuid,
                    tx_type="prop_time_capsule",
                    amount=payout,
                    target_uuid="SYSTEM_MINT",
                )
                result_payload = {"effect": "P04_IMMEDIATE", "payout": payout, "new_bank": ledger_res["new_bank"]}
            else:
                matures_at = (now_utc + timedelta(hours=delay)).isoformat()
                supabase.table("Active_Effects").insert({
                    "effect_type": "P04_CAPSULE",
                    "owner_uuid": app_uuid,
                    "target_uuid": "SELF",
                    "rate": rate,
                    "status": 0,
                    "matures_at": matures_at,
                }).execute()
                result_payload = {"effect": "P04_SCHEDULED", "rate_pct": int(rate * 100), "matures_at": matures_at}

        elif code == "P05":
            delay = int(req.delay_hours or 0)
            if tier == "weaker":
                rate_map = {0: 0.05, 24: 0.10, 48: 0.15}
            else:
                rate_map = {0: 0.10, 24: 0.15, 48: 0.20}

            if delay not in rate_map:
                raise HTTPException(
                    status_code=400,
                    detail=f"無效的延遲時間選項！劫國庫僅支援 {list(rate_map.keys())} 小時。",
                )

            rate = rate_map[delay]
            inventory.pop(target_idx)

            if delay == 0:
                async with get_entity_lock(TREASURY_UUID):
                    t_res = supabase.table("Users").select("bank").eq("app_uuid", TREASURY_UUID).maybe_single().execute()
                    t_data = getattr(t_res, "data", None) if t_res else None
                    t_bank = max(0, int(t_data.get("bank") or 0)) if t_data else 0
                    steal_amount = int(t_bank * rate)

                    if steal_amount > 0:
                        loss_res = record_transaction(
                            app_uuid=TREASURY_UUID,
                            tx_type="treasury_heist_loss",
                            amount=-steal_amount,
                            target_uuid=app_uuid,
                        )
                        if not loss_res["success"]:
                            steal_amount = 0
                ledger_res = record_transaction(
                    app_uuid=app_uuid,
                    tx_type="treasury_heist_gain",
                    amount=steal_amount,
                    target_uuid=TREASURY_UUID,
                )
                result_payload = {"effect": "P05_IMMEDIATE", "stolen_amount": steal_amount, "new_bank": ledger_res["new_bank"]}
            else:
                matures_at = (now_utc + timedelta(hours=delay)).isoformat()
                supabase.table("Active_Effects").insert({
                    "effect_type": "P05_HEIST",
                    "owner_uuid": app_uuid,
                    "target_uuid": TREASURY_UUID,
                    "rate": rate,
                    "status": 0,
                    "matures_at": matures_at,
                }).execute()
                result_payload = {"effect": "P05_SCHEDULED", "rate_pct": int(rate * 100), "matures_at": matures_at}

        elif code == "P06":
            curr_vip = int(u_data.get("daily_lvl") or 1)
            disc = (8 if curr_vip <= 10 else 4) if tier == "weaker" else (16 if curr_vip <= 10 else 8)
            active_buffs["upgrade_discount_pct"] = int(active_buffs.get("upgrade_discount_pct") or 0) + disc

            inventory.pop(target_idx)
            result_payload = {
                "effect": "P06_COUPON",
                "added_discount_pct": disc,
                "total_accumulated_discount_pct": active_buffs["upgrade_discount_pct"],
            }

        elif code == "P07":
            inventory.pop(target_idx)
            if streak < 7:
                streak = 7
                today_hkt_str = datetime.now(HKT).strftime("%Y-%m-%d")
                active_buffs["p07_ignited_on"] = today_hkt_str
                supabase.table("Users").update({"current_streak": 7}).eq("app_uuid", app_uuid).execute()
                result_payload = {
                    "effect": "P07_STREAK_IGNITED",
                    "new_streak": 7,
                    "message": "連勝點火已發動！簽到連勝已拉滿至 7 天（解鎖雙倍基礎日薪）！",
                }
            else:
                new_prop = roll_one_prop(raw_probs, force_tier=tier, exclude_p07=True)
                inventory.append(new_prop)
                result_payload = {
                    "effect": "P07_RANDOM_PROP",
                    "new_item": format_inventory_for_client([new_prop], streak)[0],
                }

        elif code == "P08":
            if is_blood_moon_active():
                raise HTTPException(status_code=403, detail="BLOOD MOON 期間禁止使用 P08 賠率 1.5x！")

            ev_resp = supabase.table("Events").select("event_id, title, commence_time").eq("status", 0).execute()
            open_events = getattr(ev_resp, "data", []) if ev_resp else []
            boosted_list = [int(x) for x in (active_buffs.get("boosted_matches") or [])]

            now_ts = int(time.time())
            unboosted_events = [
                e for e in open_events
                if int(e["event_id"]) not in boosted_list
                and (e.get("commence_time") is None or int(e["commence_time"]) > now_ts)
            ]
            if not unboosted_events:
                raise HTTPException(
                    status_code=400,
                    detail="目前場上所有待開賽事皆已被你強化過 (或無待開賽事)，暫時無法使用 P08！",
                )

            bets_resp = (
                supabase.table("Bets")
                .select("event_id")
                .eq("app_uuid", app_uuid)
                .eq("status", 0)
                .eq("is_mystery_box", True)
                .execute()
            )
            mystery_locked_eids = {
                int(b["event_id"])
                for b in (getattr(bets_resp, "data", []) if bets_resp else [])
                if b.get("event_id") is not None
            }

            if tier == "weaker":
                weaker_candidates = [
                    e for e in unboosted_events
                    if int(e["event_id"]) not in mystery_locked_eids
                ]
                if not weaker_candidates:
                    raise HTTPException(
                        status_code=400,
                        detail="目前所有未強化之待開賽事皆已被盲盒鎖定，暫時無法使用隨機 P08（道具未消耗）！",
                    )
                chosen_ev = random.choice(weaker_candidates)
            else:
                if req.event_id is None:
                    raise HTTPException(status_code=400, detail="Greater 品質的 P08 必須指定目標賽事的 event_id。")
                try:
                    target_eid = int(req.event_id)
                except (TypeError, ValueError):
                    raise HTTPException(status_code=400, detail="無效的 event_id 格式。")
                if target_eid in mystery_locked_eids:
                    raise HTTPException(
                        status_code=400,
                        detail="該場賽事已由盲盒鎖定無法再加注，無法套用 P08 強化（道具未消耗）！",
                    )
                chosen_ev = next((e for e in unboosted_events if int(e["event_id"]) == target_eid), None)
                if not chosen_ev:
                    raise HTTPException(status_code=400, detail="指定的賽事不存在、已開賽／結算，或已經被 P08 強化過了。")

            boosted_list.append(int(chosen_ev["event_id"]))
            active_buffs["boosted_matches"] = boosted_list
            inventory.pop(target_idx)

            result_payload = {
                "effect": "P08_BOOST",
                "boosted_event_id": str(chosen_ev["event_id"]),
                "boosted_event_title": chosen_ev["title"],
                "multiplier": 1.5,
            }

        elif code == "P09":
            hours = 48 if tier == "greater" else 24
            curr_until_str = active_buffs.get("tax_free_until")
            base_time = now_utc
            is_extending = False
            if curr_until_str:
                try:
                    parsed = datetime.fromisoformat(curr_until_str.replace("Z", "+00:00"))
                    if parsed > now_utc:
                        base_time = parsed
                        is_extending = True
                except ValueError:
                    pass

            if not is_extending or not active_buffs.get("tax_free_started_at"):
                active_buffs["tax_free_started_at"] = now_utc.isoformat()

            new_until = (base_time + timedelta(hours=hours)).isoformat()
            active_buffs["tax_free_until"] = new_until
            inventory.pop(target_idx)

            result_payload = {"effect": "P09_SHIELD", "tax_free_until": new_until}

        elif code == "P10":
            old_names = list(item.get("spied_targets") or [])
            spied_uuids = list(item.get("spied_target_uuids") or [])
            max_targets = 2 if tier == "greater" else 1
            req_target = (req.target_username or "").strip()

            uuid_to_user: dict[str, dict] = {}
            if spied_uuids:
                existing_u_resp = (
                    supabase.table("Users")
                    .select("app_uuid, username, bank, daily_lvl, active_buffs")
                    .in_("app_uuid", spied_uuids)
                    .execute()
                )
                for row in (getattr(existing_u_resp, "data", []) if existing_u_resp else []):
                    if row.get("app_uuid"):
                        uuid_to_user[row["app_uuid"]] = row

            synced_names = [
                (uuid_to_user[uid].get("username") if uid in uuid_to_user else (old_names[idx] if idx < len(old_names) else ""))
                for idx, uid in enumerate(spied_uuids)
            ]

            t_user = None
            # 1) 優先比對已鎖定目標 (支援對方改名後仍用舊名/新名或空值重看)
            if spied_uuids:
                if not req_target:
                    t_user = uuid_to_user.get(spied_uuids[0])
                else:
                    req_lower = req_target.lower()
                    for idx, uid in enumerate(spied_uuids):
                        old_n = old_names[idx].lower() if idx < len(old_names) and old_names[idx] else ""
                        cur_n = (synced_names[idx] or "").lower()
                        if req_lower in (old_n, cur_n):
                            t_user = uuid_to_user.get(uid)
                            break

            # 2) 若為全新鎖定目標
            if not t_user:
                if not req_target:
                    raise HTTPException(status_code=400, detail="使用偷窺鏡必須指定目標玩家。")
                escaped = re.sub(r"([%_\\])", r"\\\1", req_target)
                t_resp = (
                    supabase.table("Users")
                    .select("app_uuid, username, bank, daily_lvl, active_buffs")
                    .ilike("username", escaped)
                    .execute()
                )
                t_rows = getattr(t_resp, "data", []) if t_resp else []
                t_user = next(
                    (r for r in t_rows if str(r.get("username") or "").strip().lower() == req_target.lower()),
                    None,
                )
                if not t_user or not t_user.get("app_uuid"):
                    raise HTTPException(status_code=404, detail=f"找不到玩家 {req_target}。")
                if t_user["app_uuid"] == app_uuid:
                    raise HTTPException(status_code=400, detail="無法對自己使用偷窺鏡。")
                if t_user["app_uuid"] == TREASURY_UUID:
                    raise HTTPException(status_code=400, detail="無法對國庫使用偷窺鏡。")
                if t_user["app_uuid"] == UAT_MOCK_UUID or bool((t_user.get("active_buffs") or {}).get("is_admin")):
                    raise HTTPException(status_code=400, detail="無法對系統管理員使用偷窺鏡。")

            target_uid = t_user["app_uuid"]
            actual_username = t_user["username"]

            if target_uid not in spied_uuids:
                if len(spied_uuids) >= max_targets:
                    raise HTTPException(
                        status_code=400,
                        detail=f"此偷窺鏡已鎖定滿 {max_targets} 名目標 ({', '.join([n for n in synced_names if n])})，在 07:00 HKT 到期前可持續監看。",
                    )
                spied_uuids.append(target_uid)
                synced_names.append(actual_username)
                uuid_to_user[target_uid] = t_user
                if not inventory[target_idx].get("expires_at_0700"):
                    inventory[target_idx]["expires_at_0700"] = get_next_0700_hkt_utc_iso()

            inventory[target_idx]["spied_target_uuids"] = spied_uuids
            inventory[target_idx]["spied_targets"] = synced_names
            inventory[target_idx]["charges"] = max(0, max_targets - len(spied_uuids))

            b_resp = (
                supabase.table("Bets")
                .select("*")
                .eq("app_uuid", target_uid)
                .eq("status", 0)
                .execute()
            )
            t_bets_raw = getattr(b_resp, "data", []) if b_resp else []
            eids = list({int(b["event_id"]) for b in t_bets_raw if b.get("event_id") is not None})
            ev_meta_map = {}
            if eids:
                ev_resp = (
                    supabase.table("Events")
                    .select("event_id, title, status, commence_time")
                    .in_("event_id", eids)
                    .execute()
                )
                for ev in (getattr(ev_resp, "data", []) if ev_resp else []):
                    ev_meta_map[int(ev["event_id"])] = {
                        "title": ev.get("title") or f"EVENT #{ev['event_id']}",
                        "status": ev.get("status"),
                        "commence_time": ev.get("commence_time"),
                    }

            t_bets = []
            for b in t_bets_raw:
                eid_val = int(b["event_id"]) if b.get("event_id") is not None else None
                meta = ev_meta_map.get(eid_val, {}) if eid_val is not None else {}
                t_bets.append({
                    **b,
                    "event_title": meta.get("title") or (f"EVENT #{eid_val}" if eid_val is not None else "UNKNOWN EVENT"),
                    "event_status": meta.get("status"),
                    "commence_time": meta.get("commence_time"),
                })

            result_payload = {
                "effect": "P10_SPY",
                "target_username": actual_username,
                "target_vip": t_user.get("daily_lvl", 1),
                "target_active_bets": t_bets,
                "spied_targets": synced_names,
                "expires_at_0700": inventory[target_idx].get("expires_at_0700"),
                "remaining_new_target_slots": max(0, max_targets - len(spied_uuids)),
            }

        supabase.table("Users").update({
            "inventory": inventory,
            "active_buffs": active_buffs,
        }).eq("app_uuid", app_uuid).execute()

        return {
            "message": "道具執行成功！",
            "result": result_payload,
            "inventory": format_inventory_for_client(inventory, streak),
            "active_buffs": active_buffs,
        }