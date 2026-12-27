import asyncio
import math
import time
from datetime import datetime, timezone, timedelta
from backend.utils.dependencies import supabase

# 國庫的絕對座標
TREASURY_UUID = "TREASURY"

_LOCKS: dict[str, asyncio.Lock] = {}


def get_entity_lock(key: str) -> asyncio.Lock:
    lock = _LOCKS.get(key)
    if lock is None:
        lock = asyncio.Lock()
        _LOCKS[key] = lock
    return lock

def calculate_tax_rate(vip_level: int) -> float:
    """
    V5 宏觀經濟模型：平滑凹函數累進稅率
    公式：Tax(%) = -2 + 3 * sqrt(VIP - 4)
    VIP 1~4 絕對免稅 (0%)，VIP 5 起徵 (1%)，VIP 20 強制鎖死上限 (10%)
    """
    if vip_level < 5:
        return 0.0  # VIP 1~4 絕對免稅
    
    # 計算原始稅率 (%)
    raw_rate = -2.0 + 3.0 * math.sqrt(vip_level - 4)
    
    # 物理鎖死：最低不小於 0%，最高不超過 10%
    final_rate = min(max(raw_rate, 0.0), 10.0)
    
    return round(final_rate / 100.0, 4)  # 回傳小數，例如 0.05 代表 5%

def record_transaction(
    app_uuid: str,
    tx_type: str,
    amount: int,
    target_uuid: str = None,
    event_id: str = None,
    allow_negative: bool = False,
) -> dict:
    """
    不可篡改帳本寫入引擎 (Immutable Ledger Engine)
    含樂觀鎖 (CAS) 重試最多 5 次，防止並發覆寫 (Lost Update) 與非預期負餘額。
    回傳 {"success": bool, "new_bank": int} 供 API 直接讀取最新餘額。
    """
    delta = int(amount)
    can_go_negative = (
        allow_negative
        or str(tx_type).startswith("revert_")
        or str(tx_type) == "admin_sandbox_grant"
    )
    try:
        for _attempt in range(5):
            # 1. 獲取交易前餘額快照 (Balance Before)
            user_res = supabase.table("Users").select("bank").eq("app_uuid", app_uuid).maybe_single().execute()
            user_data = getattr(user_res, "data", None) if user_res else None

            if not user_data:
                print(f"[Ledger Error] User {app_uuid} not found.")
                return {"success": False, "new_bank": 0}

            balance_before = int(user_data.get("bank") or 0)
            balance_after = balance_before + delta

            if delta < 0 and balance_after < 0 and not can_go_negative:
                return {"success": False, "new_bank": balance_before}

            # 2. 樂觀鎖更新 User 表真實餘額 (CAS)
            if balance_after != balance_before:
                upd = (
                    supabase.table("Users")
                    .update({"bank": balance_after})
                    .eq("app_uuid", app_uuid)
                    .eq("bank", balance_before)
                    .execute()
                )
                if not getattr(upd, "data", None):
                    continue

            # 3. 寫入 Transactions 帳本 (強制轉型 event_id 為字串防呆)
            tx_data = {
                "app_uuid": str(app_uuid),
                "target_uuid": str(target_uuid) if target_uuid is not None else None,
                "event_id": str(event_id) if event_id is not None else None,
                "tx_type": str(tx_type),
                "amount": delta,
                "balance_before": balance_before,
                "balance_after": balance_after,
            }
            supabase.table("Transactions").insert(tx_data).execute()
            return {"success": True, "new_bank": balance_after}

        print(f"[Ledger Contention Error] User {app_uuid} CAS retry exhausted.")
        return {"success": False, "new_bank": 0}

    except Exception as e:
        print(f"[Ledger Fatal Error] {str(e)}")
        return {"success": False, "new_bank": 0}

def check_and_ignite_blood_moon() -> dict:
    """
    血月狂熱點火引擎 (Blood Moon Ignition - Legacy Helper)
    註：每日 07:00 HKT 主排程已統一由 backend/routers/internal.py 的 run_settlement_engine() 負責執行。
    檢查國庫 M0 是否突破閥值且未開賽盤口 >= 5 場。
    """
    # 1. 取得當前系統狀態與 FeverCount (使用 maybe_single 防禦 500)
    state_res = supabase.table("System_State").select("*").eq("id", 1).maybe_single().execute()
    sys_state = getattr(state_res, "data", None) if state_res else None
    
    if not sys_state:
        supabase.table("System_State").insert({"id": 1, "fever_count": 1, "blood_moon_expires_at": None}).execute()
        fever_count = 1
    else:
        fever_count = sys_state.get("fever_count", 1)
    
    # 2. 獲取國庫當前累積總額 (Treasury M0)
    treasury_res = supabase.table("Users").select("bank").eq("app_uuid", TREASURY_UUID).maybe_single().execute()
    treasury_data = getattr(treasury_res, "data", None) if treasury_res else None
    
    if not treasury_data:
        # 如果國庫還沒建立，自動初始化 (帶齊 user_id 與 app_uuid)
        supabase.table("Users").insert({
            "user_id": TREASURY_UUID,
            "app_uuid": TREASURY_UUID, 
            "bank": 0, 
            "daily_lvl": 99
        }).execute()
        treasury_m0 = 0
    else:
        treasury_m0 = int(treasury_data.get("bank") or 0)

    # 3. 計算點火閥值: min(500000, 10000 * FeverCount^2) 與未開賽盤口數量 (>= 5 場)
    ignition_threshold = min(500000, 10000 * (fever_count ** 2))
    now_ts = int(time.time())
    active_events_resp = supabase.table("Events").select("event_id, commence_time").eq("status", 0).execute()
    active_events = getattr(active_events_resp, "data", []) if active_events_resp else []
    today_matches_count = sum(
        1 for e in active_events
        if e.get("commence_time") is None or int(e["commence_time"]) > now_ts
    )

    # 4. 判定是否引爆 (需當前非血月狀態、未開賽 >= 5 場且國庫達標)
    if not is_blood_moon_active() and today_matches_count >= 5 and treasury_m0 >= ignition_threshold and ignition_threshold > 0:
        # 物理燃燒國庫資金 (Burn 閥值金額)
        record_transaction(
            app_uuid=TREASURY_UUID,
            tx_type="blood_moon_burn",
            amount=-ignition_threshold, 
            target_uuid="SYSTEM_BURN"
        )
        
        # 設定血月狀態 (24 小時後過期)，並讓 FeverCount 難度永久遞增
        expires_at = (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()
        new_fever_count = fever_count + 1
        
        supabase.table("System_State").update({
            "blood_moon_expires_at": expires_at,
            "fever_count": new_fever_count,
            "updated_at": datetime.now(timezone.utc).isoformat()
        }).eq("id", 1).execute()
        
        return {"ignited": True, "burned_amount": ignition_threshold, "new_fever_count": new_fever_count}
        
    return {"ignited": False, "current_m0": treasury_m0, "threshold": ignition_threshold}

def is_blood_moon_active() -> bool:
    """判斷當前是否處於血月 24 小時異象期間"""
    try:
        state_res = supabase.table("System_State").select("blood_moon_expires_at").eq("id", 1).maybe_single().execute()
        state_data = getattr(state_res, "data", None) if state_res else None
        if not state_data:
            return False
            
        expires_at_str = state_data.get("blood_moon_expires_at")
        if not expires_at_str:
            return False
            
        # 相容 ISO 'Z' 結尾格式
        expires_at = datetime.fromisoformat(expires_at_str.replace("Z", "+00:00"))
        return datetime.now(timezone.utc) < expires_at
    except Exception as e:
        print(f"[Blood Moon Check Error] {str(e)}")
        return False