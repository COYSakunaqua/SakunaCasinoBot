# backend/routers/betting.py
import math
import random
import re
import time
from typing import Optional, Union
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from backend.utils.dependencies import get_current_user, supabase
from backend.utils.ledger import get_entity_lock, record_transaction, is_blood_moon_active
from backend.routers.props import DEFAULT_ACTIVE_BUFFS, get_daily_0700_anchor_hkt_str, process_matured_vaults

# V6 規範：路由內部不帶 /api 前綴
router = APIRouter(prefix="/betting", tags=["Betting"])
optional_security = HTTPBearer(auto_error=False)

# --- Pydantic 請求模型 ---
class PlaceBetRequest(BaseModel):
    event_id: Union[int, str]
    choice: str       # 'A', 'B', 'C'
    amount: int
    is_all_in: bool = False

# --- 聯賽標籤解析輔助函數 ---
def extract_league_and_title(raw_title: str) -> tuple[str, str]:
    """
    從賽事 title 提取聯賽標籤 (如 '[EPL] Arsenal vs Tottenham' -> ('EPL', 'Arsenal vs Tottenham'))。
    若舊賽事無前綴，預設歸類為 'MATCH'。
    """
    if not raw_title:
        return ("MATCH", "Unknown Match")
    m = re.match(r"^\[([A-Z0-9_]+)\]\s*(.+)$", raw_title.strip())
    if m:
        return (m.group(1), m.group(2))
    return ("MATCH", raw_title.strip())

# --- 核心賠率計算輔助函數 (配方 A2：壓低無腦強隊、指數拉高冷門弱隊) ---
LINEUP_WINDOW_SECONDS = 4500  # 開賽前 75 分鐘 (1.25 小時) 首發名單公布區間
LINEUP_NET_MULTIPLIER = 0.80  # 進入名單階段後，淨利潤單段式收斂為 80% (-20%)
LINEUP_UPSET_DAMPING = 0.04   # 冷門超額指數紅利收斂係數


def is_in_lineup_window(
    commence_time: Optional[Union[int, float]],
    now_ts: Optional[int] = None,
) -> bool:
    """檢查賽事是否已進入開賽前 1.25 小時 (4500 秒) 首發名單階段（未開賽）。"""
    if commence_time is None:
        return False
    current_ts = int(time.time()) if now_ts is None else int(now_ts)
    remaining = int(commence_time) - current_ts
    return 0 < remaining <= LINEUP_WINDOW_SECONDS


def apply_lineup_adjustment(base_a2: float) -> float:
    """
    開賽前 75 分鐘首發名單階段單段式降賠：
    僅對淨利 (base_a2 - 1.0) 乘以 0.80 與冷門抑制係數，保證賠率下限 >= 1.01。
    """
    if float(base_a2) <= 1.01:
        return 1.01
    net = float(base_a2) - 1.0
    d_upset = 1.0 / (1.0 + LINEUP_UPSET_DAMPING * max(0.0, net - 1.0))
    adjusted = round(1.0 + net * LINEUP_NET_MULTIPLIER * d_upset, 2)
    return max(1.01, adjusted)


def get_standard_odds(
    raw_odds: float,
    is_p08_boosted: bool = False,
    is_lineup_window: bool = False,
) -> float:
    """
    【V6.5 配方 A2 強弱極端化賠率公式】：
    Base = 1.0 + 1.05 * ((raw_odds - 1.0) ^ 1.18)
    - 超強必勝隊 (1.20x -> 1.16x) 微幅壓縮蚊子肉
    - 勢均力敵盤 (2.00x -> 2.05x) 維持加薪
    - 弱隊與大冷門 (6.00x -> 8.01x, 10.0x -> 15.03x) 指數級狂飆！
    若已進入開賽前 75 分鐘首發名單階段 (is_lineup_window=True)，先套用單段式降賠；
    若該場賽事已被玩家使用 P08 強化 (且當前非血月期間)，再直接 x1.5。
    """
    if not raw_odds or float(raw_odds) <= 1.01:
        base = 1.01
    else:
        net_raw = float(raw_odds) - 1.0
        base = round(1.0 + 1.05 * (net_raw ** 1.18), 2)
        base = max(1.01, base)

    if is_lineup_window:
        base = apply_lineup_adjustment(base)

    if is_p08_boosted and not is_blood_moon_active():
        return round(base * 1.5, 2)
    return base


def get_locked_odds(
    raw_odds: float,
    is_fever_time: bool,
    is_all_in: bool,
    is_p08_boosted: bool = False,
    is_lineup_window: bool = False,
) -> float:
    """
    計算最終寫入注單的鎖定賠率：
    - 先依是否處於賽前 75 分鐘名單階段，計算有效基底賠率 (base_eff)
    - 若血月期間且 All-in：淨利潤在有效基底上放大 (1 + (base_eff - 1) * 2.20)，且血月期間 P08 不生效
    - 平時：直接採用 get_standard_odds (含首發名單降賠與 P08 x1.5 判定)
    """
    if not raw_odds or float(raw_odds) <= 1.01:
        return 1.01
    if is_fever_time and is_all_in:
        base_eff = get_standard_odds(
            raw_odds,
            is_p08_boosted=False,
            is_lineup_window=is_lineup_window,
        )
        return round(1.0 + (base_eff - 1.0) * 2.20, 2)
    return get_standard_odds(
        raw_odds,
        is_p08_boosted=is_p08_boosted,
        is_lineup_window=is_lineup_window,
    )

# --- API 端點 ---

@router.get("/matches")
async def get_active_matches(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(optional_security)
):
    """
    獲取大廳可用之盤口賽事 (status = 0)。
    自動帶出 league 分類標籤與配方 A2 賠率 (若玩家有 P08 強化則自動 x1.5)。
    """
    await process_matured_vaults()
    boosted_set = set()

    if credentials:
        try:
            u_ctx = await get_current_user(credentials)
            u_res = supabase.table("Users").select("active_buffs").eq("app_uuid", u_ctx.id).maybe_single().execute()
            u_data = getattr(u_res, "data", None) if u_res else None
            if u_data:
                buffs = u_data.get("active_buffs") or DEFAULT_ACTIVE_BUFFS
                boosted_set = {int(x) for x in (buffs.get("boosted_matches") or [])}
        except Exception:
            pass

    res = supabase.table("Events").select("*").eq("status", 0).order("commence_time", desc=False).execute()
    events = getattr(res, "data", []) if res else []
    is_fever = is_blood_moon_active()
    now_ts = int(time.time())

    formatted_events = []
    for ev in events:
        commence_ts = ev.get("commence_time")
        if commence_ts is not None and int(commence_ts) <= now_ts:
            continue
        ev_copy = dict(ev)
        eid = int(ev["event_id"])
        is_boosted = (eid in boosted_set) and (not is_fever)

        league_code, clean_title = extract_league_and_title(ev.get("title", ""))

        raw_a = float(ev.get("odds_a") or 1.0)
        raw_b = float(ev.get("odds_b") or 1.0)
        raw_c = float(ev.get("odds_c") or 1.0)
        in_lineup_window = is_in_lineup_window(commence_ts, now_ts)

        ev_copy["league"] = league_code
        ev_copy["clean_title"] = clean_title
        ev_copy["raw_odds_a"] = raw_a
        ev_copy["raw_odds_b"] = raw_b
        ev_copy["raw_odds_c"] = raw_c
        ev_copy["is_p08_boosted"] = is_boosted
        ev_copy["is_lineup_window"] = in_lineup_window
        ev_copy["normal_odds_a"] = get_standard_odds(raw_a, is_p08_boosted=is_boosted, is_lineup_window=False)
        ev_copy["normal_odds_b"] = get_standard_odds(raw_b, is_p08_boosted=is_boosted, is_lineup_window=False)
        ev_copy["normal_odds_c"] = get_standard_odds(raw_c, is_p08_boosted=is_boosted, is_lineup_window=False)
        ev_copy["odds_a"] = get_standard_odds(raw_a, is_p08_boosted=is_boosted, is_lineup_window=in_lineup_window)
        ev_copy["odds_b"] = get_standard_odds(raw_b, is_p08_boosted=is_boosted, is_lineup_window=in_lineup_window)
        ev_copy["odds_c"] = get_standard_odds(raw_c, is_p08_boosted=is_boosted, is_lineup_window=in_lineup_window)
        formatted_events.append(ev_copy)

    return formatted_events

@router.get("/my_bets")
async def get_my_bets(user = Depends(get_current_user)):
    """
    獲取玩家全部未結算注單 (status=0) 以及最近 3 天內已完賽/取消的注單，最新注單永遠排在最上方。
    """
    app_uuid = user.id
    res = (
        supabase.table("Bets")
        .select("*")
        .eq("app_uuid", app_uuid)
        .order("bet_id", desc=True)
        .limit(200)
        .execute()
    )
    raw_bets = getattr(res, "data", []) if res else []
    if not raw_bets:
        return []

    # 查詢對應的賽事標題、時間與賽果
    event_ids = list({int(b["event_id"]) for b in raw_bets if b.get("event_id") is not None})
    ev_map = {}
    if event_ids:
        try:
            ev_resp = (
                supabase.table("Events")
                .select("event_id, title, status, winning_choice, final_score, commence_time, created_at")
                .in_("event_id", event_ids)
                .execute()
            )
        except Exception:
            ev_resp = (
                supabase.table("Events")
                .select("event_id, title, status, winning_choice, commence_time, created_at")
                .in_("event_id", event_ids)
                .execute()
            )
        for e in (getattr(ev_resp, "data", []) if ev_resp else []):
            ev_map[int(e["event_id"])] = e

    # 查詢該玩家在這些賽事中的實際派彩或退水交易紀錄 (精確反映扣稅與 P01 吸血後的實拿金額)
    event_id_strs = [str(eid) for eid in event_ids]
    tx_by_event = {}
    if event_id_strs:
        tx_resp = (
            supabase.table("Transactions")
            .select("event_id, tx_type, amount")
            .eq("app_uuid", app_uuid)
            .in_("event_id", event_id_strs)
            .in_("tx_type", ["bet_win", "blood_moon_rebate", "revert_win", "revert_rebate"])
            .execute()
        )
        for t in (getattr(tx_resp, "data", []) if tx_resp else []):
            eid_str = str(t.get("event_id"))
            tx_by_event[eid_str] = tx_by_event.get(eid_str, 0) + int(t.get("amount") or 0)

    won_gross_by_event = {}
    lost_paid_by_event = {}
    for b in raw_bets:
        eid_str = str(int(b["event_id"]))
        paid_b = int(b["amount"])
        odds_b = float(b.get("locked_odds", 1.0))
        status_b = int(b.get("status") or 0)
        if status_b == 1:
            won_gross_by_event[eid_str] = won_gross_by_event.get(eid_str, 0) + int(paid_b * odds_b)
        elif status_b == -1:
            lost_paid_by_event[eid_str] = lost_paid_by_event.get(eid_str, 0) + paid_b

    now_ts = int(time.time())
    three_days_sec = 3 * 86400

    bets = []
    for b in raw_bets:
        eid = int(b["event_id"])
        eid_str = str(eid)
        ev_info = ev_map.get(eid, {})
        b_status_code = int(b.get("status") or 0)

        if b_status_code != 0:
            base_ts = ev_info.get("commence_time") if ev_info.get("commence_time") is not None else ev_info.get("created_at")
            finish_ts = (int(base_ts) + 6300) if base_ts is not None else now_ts
            if (now_ts - finish_ts) > three_days_sec:
                continue

        raw_title = ev_info.get("title") or f"Match #{eid}"
        league_code, clean_title = extract_league_and_title(raw_title)

        paid = int(b["amount"])
        locked_odds = float(b.get("locked_odds", 1.0))
        expected_gross = int(paid * locked_odds)

        if b_status_code == 0:
            status_label = "pending"
            income_val = expected_gross
            net_val = expected_gross - paid
        elif b_status_code == -2:
            status_label = "void"
            income_val = paid
            net_val = 0
        elif b_status_code == 1:
            status_label = "won"
            actual_in = tx_by_event.get(eid_str)
            if actual_in is not None and actual_in >= 0:
                total_gross = won_gross_by_event.get(eid_str, 0)
                income_val = int(round(actual_in * (expected_gross / total_gross))) if total_gross > 0 else actual_in
            else:
                income_val = expected_gross
            net_val = income_val - paid
        else:
            status_label = "lost"
            actual_rebate = max(0, tx_by_event.get(eid_str, 0))
            total_lost_paid = lost_paid_by_event.get(eid_str, 0)
            if actual_rebate > 0 and total_lost_paid > 0:
                income_val = int(round(actual_rebate * (paid / total_lost_paid)))
            else:
                income_val = 0
            net_val = income_val - paid

        bets.append({
            "id": str(b["bet_id"]),
            "event_id": eid_str,
            "league": league_code,
            "event_title": clean_title,
            "choice": b.get("choice"),
            "amount": paid,
            "paid": paid,
            "locked_odds": locked_odds,
            "expected_payout": expected_gross,
            "income": income_val,
            "net": net_val,
            "is_mystery_box": bool(b.get("is_mystery_box", False)),
            "status": status_label,
            "final_score": ev_info.get("final_score"),
        })
    return bets

@router.post("/place_bet")
async def place_bet(req: PlaceBetRequest, user = Depends(get_current_user)):
    """
    標準下注端點：
    - 嚴格防套利 (同一場賽事僅能押注單一方向)
    - 採用配方 A2 強弱極端化賠率；若該場次有 P08 強化 (非血月) 則總賠率 x1.5
    """
    await process_matured_vaults()
    app_uuid = user.id

    if req.amount <= 0:
        raise HTTPException(status_code=400, detail="下注金額必須大於 0。")
    if req.choice not in ["A", "B", "C"]:
        raise HTTPException(status_code=400, detail="無效的下注選項 (僅限 A, B, C)。")

    try:
        target_event_id = int(req.event_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="無效的 event_id 格式。")

    async with get_entity_lock(app_uuid):
        event_resp = (
            supabase.table("Events")
            .select("*")
            .eq("event_id", target_event_id)
            .eq("status", 0)
            .maybe_single()
            .execute()
        )
        event_data = getattr(event_resp, "data", None) if event_resp else None
        if not event_data:
            raise HTTPException(status_code=404, detail="賽事已關閉、不存在或已結算，無法下注。")

        now_ts = int(time.time())
        commence_ts = event_data.get("commence_time")
        if commence_ts is not None and int(commence_ts) <= now_ts:
            raise HTTPException(status_code=403, detail="賽事已開賽鎖盤，無法下注。")
        in_lineup_window = is_in_lineup_window(commence_ts, now_ts)

        # 防套利檢查 (Anti-Arbitrage) 與禁止對盲盒場次手動加注
        existing_bets_resp = (
            supabase.table("Bets")
            .select("choice, is_mystery_box")
            .eq("app_uuid", app_uuid)
            .eq("event_id", target_event_id)
            .execute()
        )
        existing_bets = getattr(existing_bets_resp, "data", []) if existing_bets_resp else []
        if existing_bets:
            if any(bool(b.get("is_mystery_box")) for b in existing_bets):
                raise HTTPException(
                    status_code=403,
                    detail="該場賽事已由盲盒鎖定注單，無法再手動加注。",
                )
            first_choice = existing_bets[0]["choice"]
            if req.choice != first_choice:
                raise HTTPException(
                    status_code=403,
                    detail=f"同場賽事僅能押注單一方向！你已押注選項 {first_choice}。",
                )

        user_resp = supabase.table("Users").select("bank, active_buffs").eq("app_uuid", app_uuid).maybe_single().execute()
        user_data = getattr(user_resp, "data", None) if user_resp else None
        if not user_data:
            raise HTTPException(status_code=404, detail="User not found")

        current_bank = int(user_data.get("bank") or 0)
        if current_bank < req.amount:
            raise HTTPException(status_code=400, detail="銀行存款不足。")
        if req.is_all_in and req.amount != current_bank:
            raise HTTPException(status_code=400, detail="All-in 標記必須一次押注全額存款。")

        effective_is_all_in = req.is_all_in or (current_bank > 0 and req.amount == current_bank)

        active_buffs = user_data.get("active_buffs") or DEFAULT_ACTIVE_BUFFS
        boosted_matches = {int(x) for x in (active_buffs.get("boosted_matches") or [])}
        is_p08_boosted = target_event_id in boosted_matches

        raw_odds = (
            event_data["odds_a"]
            if req.choice == "A"
            else event_data["odds_b"]
            if req.choice == "B"
            else event_data["odds_c"]
        )
        is_fever_time = is_blood_moon_active()
        locked_odds = get_locked_odds(
            raw_odds,
            is_fever_time,
            effective_is_all_in,
            is_p08_boosted=is_p08_boosted,
            is_lineup_window=in_lineup_window,
        )

        ledger_res = record_transaction(
            app_uuid=app_uuid,
            tx_type="bet_place",
            amount=-req.amount,
            target_uuid="SYSTEM_ESCROW",
            event_id=str(target_event_id),
        )
        if not ledger_res["success"]:
            raise HTTPException(status_code=500, detail="下注扣款記帳失敗。")

        supabase.table("Bets").insert({
            "app_uuid": app_uuid,
            "event_id": target_event_id,
            "choice": req.choice,
            "amount": req.amount,
            "locked_odds": locked_odds,
            "status": 0,
            "is_mystery_box": False,
        }).execute()

        expected_income = int(req.amount * locked_odds)
        expected_net = expected_income - req.amount

        return {
            "message": "下注成功",
            "event_id": str(target_event_id),
            "choice": req.choice,
            "amount": req.amount,
            "locked_odds": locked_odds,
            "expected_income": expected_income,
            "expected_net": expected_net,
            "p08_boost_applied": bool(is_p08_boosted and not is_fever_time),
            "lineup_adjustment_applied": in_lineup_window,
            "blood_moon_all_in_boost": bool(is_fever_time and effective_is_all_in),
            "new_bank": ledger_res["new_bank"],
        }

@router.post("/mystery_box")
async def mystery_box(user = Depends(get_current_user)):
    """
    核動力盲盒端點：
    - VIP 1~4 禁購；VIP 5 限購 1 次... 最高每日 5 次
    - 售價：平時 $5,000 * VIP；連勝滿 7 天 $10,000 * VIP
    - 基底賠率直接採用配方 A2 強弱拉伸賠率（排除已下注與已套用 P08 強化之賽事，不可與 P08 併用）
    """
    await process_matured_vaults()
    app_uuid = user.id

    async with get_entity_lock(app_uuid):
        user_resp = (
            supabase.table("Users")
            .select("bank, daily_lvl, current_streak, daily_mystery_count, active_buffs")
            .eq("app_uuid", app_uuid)
            .maybe_single()
            .execute()
        )
        user_data = getattr(user_resp, "data", None) if user_resp else None
        if not user_data:
            raise HTTPException(status_code=404, detail="User not found")

        current_vip = int(user_data.get("daily_lvl") or 1)
        current_bank = int(user_data.get("bank") or 0)
        current_streak = int(user_data.get("current_streak") or 0)
        active_buffs = {**DEFAULT_ACTIVE_BUFFS, **(user_data.get("active_buffs") or {})}
        current_reset_day = get_daily_0700_anchor_hkt_str()
        mystery_count = (
            int(user_data.get("daily_mystery_count") or 0)
            if active_buffs.get("mystery_reset_day") == current_reset_day
            else 0
        )
        boosted_matches = {int(x) for x in (active_buffs.get("boosted_matches") or [])}

        if current_vip < 5:
            raise HTTPException(
                status_code=403,
                detail=f"盲盒僅對 VIP 5 以上開放（目前為 VIP {current_vip}）。",
            )

        max_limit = min(5, current_vip - 4)
        if mystery_count >= max_limit:
            raise HTTPException(
                status_code=403,
                detail=f"今日盲盒次數已達上限（VIP {current_vip} 每日限開 {max_limit} 次）。",
            )

        unit_cost = 10000 if current_streak >= 7 else 5000
        cost = unit_cost * current_vip
        if current_bank < cost:
            raise HTTPException(status_code=400, detail=f"資金不足，購買盲盒需要 ${cost:,}。")

        events_resp = supabase.table("Events").select("*").eq("status", 0).execute()
        events_data = getattr(events_resp, "data", []) if events_resp else []
        if not events_data:
            raise HTTPException(status_code=400, detail="目前沒有待開賽的盤口，無法抽取盲盒。")

        now_ts = int(time.time())
        open_events = [
            e for e in events_data
            if e.get("commence_time") is None or int(e["commence_time"]) > now_ts
        ]
        if not open_events:
            raise HTTPException(status_code=400, detail="目前沒有未開賽的盤口，無法抽取盲盒。")

        bets_resp = supabase.table("Bets").select("event_id").eq("app_uuid", app_uuid).eq("status", 0).execute()
        bet_event_ids = {
            int(b["event_id"])
            for b in (getattr(bets_resp, "data", []) if bets_resp else [])
            if b.get("event_id") is not None
        }

        unbet_events = [e for e in open_events if int(e["event_id"]) not in bet_event_ids]
        if not unbet_events:
            raise HTTPException(
                status_code=403,
                detail="為防止對沖套利，你已經在所有待開賽事中下過注，暫時無空餘賽事可供盲盒狙擊。",
            )

        available_events = [e for e in unbet_events if int(e["event_id"]) not in boosted_matches]
        if not available_events:
            raise HTTPException(
                status_code=403,
                detail="剩餘未下注的待開賽事皆已套用 P08 強化（盲盒不可與 P08 併用），暫無可用賽事可供抽取。",
            )

        event = random.choice(available_events)
        chosen_eid = int(event["event_id"])
        choice = random.choice(["A", "B", "C"])
        raw_odds = event["odds_a"] if choice == "A" else event["odds_b"] if choice == "B" else event["odds_c"]

        is_fever_time = is_blood_moon_active()
        is_p08_boosted = False
        base_odds = get_standard_odds(raw_odds, is_p08_boosted=False)

        r = random.random()
        if is_fever_time:
            multiplier = round(3.0 + 4.0 * (1.0 - math.sqrt(r)), 2)
        else:
            multiplier = round(1.5 + 3.5 * (1.0 - math.sqrt(r)), 2)

        final_odds = round(base_odds * multiplier, 2)

        ledger_res = record_transaction(
            app_uuid=app_uuid,
            tx_type="mystery_box",
            amount=-cost,
            target_uuid="SYSTEM_ESCROW",
            event_id=str(chosen_eid),
        )
        if not ledger_res["success"]:
            raise HTTPException(status_code=500, detail="盲盒扣款記帳失敗。")

        new_mystery_count = mystery_count + 1
        active_buffs["mystery_reset_day"] = current_reset_day
        supabase.table("Users").update({
            "daily_mystery_count": new_mystery_count,
            "active_buffs": active_buffs,
        }).eq("app_uuid", app_uuid).execute()

        supabase.table("Bets").insert({
            "app_uuid": app_uuid,
            "event_id": chosen_eid,
            "choice": choice,
            "amount": cost,
            "locked_odds": final_odds,
            "status": 0,
            "is_mystery_box": True,
        }).execute()

        return {
            "message": "盲盒注單開啟成功！",
            "event_id": str(chosen_eid),
            "event_title": event["title"],
            "choice": choice,
            "cost": cost,
            "p08_boost_applied": is_p08_boosted,
            "base_odds": base_odds,
            "multiplier": multiplier,
            "final_odds": final_odds,
            "new_bank": ledger_res["new_bank"],
            "remaining_chances": max_limit - new_mystery_count,
        }