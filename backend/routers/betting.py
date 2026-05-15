import math
import os
import random
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

# 假設您的依賴位於 backend/utils/dependencies.py
from backend.utils.dependencies import get_current_user, supabase

router = APIRouter(prefix="/betting", tags=["Betting"])

class BetRequest(BaseModel):
    match_id: str
    option_id: str
    amount: int
    is_all_in: bool = False

class CashoutRequest(BaseModel):
    bet_id: str

def check_fever_time():
    """
    直連 DB 計算 M0 判斷是否觸發 Blood Moon 狂熱。
    為避免海量負載，此處使用精簡的聚合運算，未來可轉移至 Redis。
    """
    try:
        users = supabase.table("Users").select("bank").execute()
        user_list = getattr(users, 'data', []) if users else []
        current_m0 = sum(u.get("bank", 0) for u in user_list)

        fever_count = 1 # 若有 Settings 表可擴充
        threshold = min(500000, 10000 * (fever_count ** 2))
        
        return current_m0 >= threshold and threshold > 0
    except Exception as e:
        print(f"Fever check error: {e}")
        return False

@router.get("/matches")
async def get_active_matches():
    """獲取大廳可用之盤口賽事"""
    res = supabase.table("Matches").select("*").eq("is_active", True).execute()
    return res.data or []

@router.get("/my_bets")
async def get_my_bets(user = Depends(get_current_user)):
    """獲取玩家當前未結算之期貨訂單 (供衍生品面板使用)"""
    app_uuid = user.id
    res = supabase.table("Bets").select("id, match_id, option_id, amount, odds, status, is_mystery_box").eq("app_uuid", app_uuid).eq("status", 0).execute()
    
    bets = []
    for b in (res.data or []):
        bets.append({
            "id": str(b["id"]),
            "match_id": str(b["match_id"] if "match_id" in b else b.get("event_id")), # 兼容雙軌欄位
            "team_selected": b.get("option_id", b.get("choice")),
            "amount": b["amount"],
            "expected_payout": int(b["amount"] * (b.get("odds") or b.get("locked_odds", 1.0))),
            "status": "pending"
        })
    return bets

@router.get("/history")
async def get_bet_history(user = Depends(get_current_user)):
    """獲取已結算或已套現的歷史訂單 (status != 0)。"""
    app_uuid = user.id
    res = (
        supabase.table("Bets")
        .select("id, match_id, option_id, amount, odds, status, is_mystery_box, created_at")
        .eq("app_uuid", app_uuid)
        .neq("status", 0)
        .order("created_at", desc=True)
        .limit(100)
        .execute()
    )

    bets = []
    for b in (res.data or []):
        db_status = b.get("status", 1)
        frontend_status = "cashed_out" if db_status == 2 else "settled"
        active_odds = b.get("odds", b.get("locked_odds", 1.0))
        bets.append({
            "id": str(b["id"]),
            "match_id": str(b.get("match_id") or b.get("event_id", "")),
            "team_selected": b.get("option_id", b.get("choice", "—")),
            "amount": b["amount"],
            "expected_payout": int(b["amount"] * active_odds),
            "status": frontend_status,
        })
    return bets

@router.post("/place_bet")
async def place_bet(payload: BetRequest, user = Depends(get_current_user)):
    """
    常規盤口下注。
    防禦邊界：防套利過濾、常規 +20% 增益、狂熱日 All-In +60% 增益。
    """
    app_uuid = user.id
    
    user_res = supabase.table("Users").select("bank").eq("app_uuid", app_uuid).maybe_single().execute()
    if not user_res or not user_res.data:
        raise HTTPException(status_code=404, detail="User not found or unlinked.")
    user_db = user_res.data
    
    if payload.amount <= 0 or user_db["bank"] < payload.amount:
        raise HTTPException(status_code=400, detail="Invalid amount or insufficient funds.")
        
    if payload.is_all_in and payload.amount != user_db["bank"]:
        raise HTTPException(status_code=400, detail="All-in flag requires full balance.")

    # 1. 嚴格防套利：單場單注
    existing_bet = supabase.table("Bets").select("id").eq("app_uuid", app_uuid).eq("match_id", payload.match_id).execute()
    if existing_bet.data:
        raise HTTPException(status_code=403, detail="Anti-Arbitrage triggered. Single bet per match allowed.")

    original_odds = 2.0 # 暫定，未來應由賽事資料庫取得
    is_fever_time = check_fever_time() 

    # 3. 賠率增益判定
    boost_multiplier = 1.6 if (is_fever_time and payload.is_all_in) else 1.2
    boosted_odds = round(1 + (original_odds - 1) * boost_multiplier, 2)

    # 4. DB 寫入
    new_bank = user_db["bank"] - payload.amount
    supabase.table("Users").update({"bank": new_bank}).eq("app_uuid", app_uuid).execute()
    
    supabase.table("Bets").insert({
        "app_uuid": app_uuid, 
        "match_id": payload.match_id, 
        "option_id": payload.option_id,
        "amount": payload.amount, 
        "odds": boosted_odds, 
        "status": 0, 
        "is_mystery_box": False
    }).execute()

    return {"message": "Bet placed", "odds": boosted_odds, "new_bank": new_bank}

@router.post("/cashout")
async def cashout(payload: CashoutRequest, user = Depends(get_current_user)):
    """
    衍生品中心：期貨預支，75折貼現。
    """
    app_uuid = user.id
    
    bet_res = supabase.table("Bets").select("*").eq("id", payload.bet_id).eq("app_uuid", app_uuid).eq("status", 0).maybe_single().execute()
    if not bet_res or not bet_res.data:
        raise HTTPException(status_code=404, detail="Active bet not found, already settled, or does not belong to you.")
    
    bet_data = bet_res.data
    
    # 兼容舊版欄位 locked_odds / 新版 odds
    active_odds = bet_data.get("odds", bet_data.get("locked_odds", 1.0))
    expected_payout = bet_data["amount"] * active_odds
    cashout_amount = int(expected_payout * 0.75)
    
    user_res = supabase.table("Users").select("bank").eq("app_uuid", app_uuid).maybe_single().execute()
    if not user_res or not user_res.data:
        raise HTTPException(status_code=404, detail="User not found.")
        
    new_bank = user_res.data["bank"] + cashout_amount
    
    supabase.table("Users").update({"bank": new_bank}).eq("app_uuid", app_uuid).execute()
    supabase.table("Bets").update({"status": 2}).eq("id", payload.bet_id).execute()
    
    return {"message": "Cashed out successfully", "cashed_out_amount": cashout_amount, "new_bank": new_bank}

@router.post("/mystery_box")
async def buy_mystery_box(user = Depends(get_current_user)):
    """
    購買衍生品盲盒。
    包含：VIP 每日物理限購鎖、狂熱核動力倍率。
    """
    app_uuid = user.id
    hkt_tz = ZoneInfo("Asia/Hong Kong")
    now_hkt = datetime.now(hkt_tz)
    start_of_day = now_hkt.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).isoformat()
    
    user_res = supabase.table("Users").select("bank, daily_lvl, is_streak").eq("app_uuid", app_uuid).maybe_single().execute()
    if not user_res or not user_res.data:
        raise HTTPException(status_code=404, detail="User not found.")
        
    user_db = user_res.data
    vip_lvl = user_db.get("daily_lvl", 0)
    is_fever_time = check_fever_time()

    daily_limit = max(2, vip_lvl * 2)

    box_query = supabase.table("Bets")\
        .select("id", count="exact")\
        .eq("app_uuid", app_uuid)\
        .eq("is_mystery_box", True)\
        .gte("created_at", start_of_day)\
        .execute()
        
    today_box_count = box_query.count if box_query.count else 0
    if today_box_count >= daily_limit:
        raise HTTPException(status_code=403, detail=f"Daily Mystery Box limit reached ({daily_limit}).")

    base_amount = 20000 if user_db.get("is_streak") else 10000
    box_price = int((base_amount * vip_lvl) / 4)
    if user_db["bank"] < box_price:
        raise HTTPException(status_code=400, detail="Insufficient funds.")

    r = random.uniform(0, 1)
    if is_fever_time:
        multiplier = round(3.0 + 4.0 * (1 - math.sqrt(r)), 2) 
    else:
        multiplier = round(1.5 + 3.5 * (1 - math.sqrt(r)), 2) 
        
    base_odds = 2.0
    final_odds = round(base_odds * multiplier, 2)

    new_bank = user_db["bank"] - box_price
    supabase.table("Users").update({"bank": new_bank}).eq("app_uuid", app_uuid).execute()
    supabase.table("Bets").insert({
        "app_uuid": app_uuid, 
        "match_id": "sys_mystery", 
        "option_id": "sys_random",
        "amount": box_price, 
        "odds": final_odds, 
        "status": 0, 
        "is_mystery_box": True
    }).execute()

    return {"message": "Box purchased!", "multiplier": multiplier, "final_odds": final_odds, "new_bank": new_bank}