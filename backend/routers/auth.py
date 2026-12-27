# backend/routers/auth.py
import re
import uuid
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from datetime import datetime, timezone
from backend.utils.dependencies import issue_agent_token, supabase, UAT_MOCK_UUID, UAT_MASTER_PIN
from backend.utils.ledger import record_transaction, TREASURY_UUID
from backend.routers.props import DEFAULT_ACTIVE_BUFFS, DEFAULT_PROP_PROBS

router = APIRouter(prefix="/auth", tags=["Auth & Genesis"])

DEFAULT_TALENTS = {
    "normal": 50.0,
    "lucky": 25.0,
    "unlucky": 15.0,
    "jackpot": 1.0,
    "redraw": 9.0,
}

class BindRequest(BaseModel):
    code: str
    username: str
    pin: str

class PinLoginRequest(BaseModel):
    pin: str

def is_username_taken(clean_name: str, exclude_app_uuid: str | None = None) -> bool:
    escaped = re.sub(r"([%_\\])", r"\\\1", clean_name)
    dup_resp = (
        supabase.table("Users")
        .select("app_uuid, username")
        .ilike("username", escaped)
        .execute()
    )
    rows = getattr(dup_resp, "data", []) if dup_resp else []
    target_lower = clean_name.lower()
    for row in rows:
        if exclude_app_uuid and row.get("app_uuid") == exclude_app_uuid:
            continue
        existing = str(row.get("username") or "").strip().lower()
        if existing == target_lower:
            return True
    return False


def _is_pin_taken(pin_str: str) -> bool:
    if pin_str == UAT_MASTER_PIN:
        return True
    u_resp = (
        supabase.table("Users")
        .select("app_uuid, active_buffs")
        .neq("user_id", TREASURY_UUID)
        .not_.is_("app_uuid", "null")
        .execute()
    )
    rows = getattr(u_resp, "data", []) if u_resp else []
    for r in rows:
        buffs = r.get("active_buffs") or {}
        if str(buffs.get("auth_pin") or "") == pin_str:
            return True
    return False

def _ensure_mastermind_account_exists() -> dict:
    """確保國庫、System_State 與 Mastermind 管理員測試帳號存在於資料庫中"""
    # 1. 確保國庫存在
    tr_resp = supabase.table("Users").select("app_uuid").eq("app_uuid", TREASURY_UUID).maybe_single().execute()
    if not tr_resp or not getattr(tr_resp, "data", None):
        supabase.table("Users").insert({
            "user_id": TREASURY_UUID,
            "app_uuid": TREASURY_UUID,
            "username": "TREASURY",
            "daily_lvl": 99,
            "bank": 0,
        }).execute()

    # 2. 確保 System_State id=1 存在
    st_resp = supabase.table("System_State").select("id").eq("id", 1).maybe_single().execute()
    if not st_resp or not getattr(st_resp, "data", None):
        supabase.table("System_State").insert({
            "id": 1,
            "fever_count": 1,
            "blood_moon_expires_at": None,
            "force_blood_moon_next_day": False,
        }).execute()

    # 3. 檢查或建立 Mastermind UAT 帳號
    u_resp = supabase.table("Users").select("*").eq("app_uuid", UAT_MOCK_UUID).maybe_single().execute()
    u_data = getattr(u_resp, "data", None) if u_resp else None

    if not u_data:
        master_buffs = {
            **DEFAULT_ACTIVE_BUFFS,
            "auth_pin": UAT_MASTER_PIN,
            "is_admin": True,
        }
        new_row = {
            "user_id": f"ADMIN_{UAT_MOCK_UUID[:12]}",
            "app_uuid": UAT_MOCK_UUID,
            "username": "Mastermind",
            "glory_points": 0,
            "daily_lvl": 8,
            "bank": 500000,
            "current_streak": 7,
            "debt": 0,
            "daily_mystery_count": 0,
            "talent_points": 10,
            "prop_points": 10,
            "rng_talents": DEFAULT_TALENTS,
            "prop_probabilities": DEFAULT_PROP_PROBS,
            "inventory": [],
            "active_buffs": master_buffs,
        }
        supabase.table("Users").insert(new_row).execute()
        return new_row
    else:
        buffs = {**DEFAULT_ACTIVE_BUFFS, **(u_data.get("active_buffs") or {})}
        if buffs.get("auth_pin") != UAT_MASTER_PIN or not buffs.get("is_admin"):
            buffs["auth_pin"] = UAT_MASTER_PIN
            buffs["is_admin"] = True
            supabase.table("Users").update({"active_buffs": buffs}).eq("app_uuid", UAT_MOCK_UUID).execute()
        return u_data

@router.post("/app-bind")
async def bind_app_account(req: BindRequest):
    clean_code = req.code.strip()
    clean_username = req.username.strip()
    clean_pin = req.pin.strip()

    if len(clean_username) < 2 or len(clean_username) > 20:
        raise HTTPException(status_code=400, detail="名稱長度必須介於 2 ~ 20 個字元之間。")
    if clean_username.upper() in (TREASURY_UUID, "MASTERMIND"):
        raise HTTPException(status_code=400, detail="禁止使用系統保留名稱。")
    if not re.match(r"^\d{4}$", clean_pin):
        raise HTTPException(status_code=400, detail="個人 PIN 碼必須為嚴格的 4 位純數字 (0000 ~ 9999)。")

    if is_username_taken(clean_username):
        raise HTTPException(status_code=400, detail="此名稱已被其他玩家使用，請換一個名字！")

    if _is_pin_taken(clean_pin):
        raise HTTPException(status_code=400, detail="此 4 位數 PIN 碼已被其他玩家（或系統保留）使用，請換一組 4 位數字！")

    new_app_uuid = str(uuid.uuid4())
    initial_buffs = {
        **DEFAULT_ACTIVE_BUFFS,
        "auth_pin": clean_pin,
    }

    if clean_code == "0000":
        rookie_discord_id = f"ROOKIE_{new_app_uuid[:8].upper()}"
        new_vip = 1
        bonus = 0
        initial_points = 0

        supabase.table("Users").insert({
            "user_id": rookie_discord_id,
            "app_uuid": new_app_uuid,
            "username": clean_username,
            "glory_points": 0,
            "daily_lvl": new_vip,
            "bank": 0,
            "current_streak": 0,
            "debt": 0,
            "daily_mystery_count": 0,
            "talent_points": initial_points,
            "prop_points": initial_points,
            "rng_talents": DEFAULT_TALENTS,
            "prop_probabilities": DEFAULT_PROP_PROBS,
            "inventory": [],
            "active_buffs": initial_buffs,
        }).execute()

        return {
            "message": "歡迎加入 CasinOYS！請先每日簽到領取第一桶金。",
            "access_token": issue_agent_token(new_app_uuid),
            "app_uuid": new_app_uuid,
            "username": clean_username,
            "world_cup_rank": "ROOKIE (0000)",
            "new_vip": new_vip,
            "genesis_bonus": bonus,
            "talent_points": initial_points,
            "prop_points": initial_points,
            "new_bank": 0,
        }

    verify_resp = (
        supabase.table("AppVerification")
        .select("*")
        .eq("code", clean_code)
        .maybe_single()
        .execute()
    )
    verify_data = getattr(verify_resp, "data", None) if verify_resp else None

    if not verify_data:
        raise HTTPException(
            status_code=400,
            detail="4 位數代號錯誤或已被使用！(全新玩家請填 0000)",
        )

    expires_at_str = verify_data.get("expires_at")
    if expires_at_str:
        expires_at = datetime.fromisoformat(str(expires_at_str).replace("Z", "+00:00"))
        if datetime.now(timezone.utc) > expires_at:
            supabase.table("AppVerification").delete().eq("code", clean_code).execute()
            raise HTTPException(status_code=400, detail="4 位數代號已過期，請聯繫管理員重新取得。")

    discord_id = verify_data["user_id"]

    discord_user_resp = (
        supabase.table("Users")
        .select("app_uuid, glory_points")
        .eq("user_id", discord_id)
        .maybe_single()
        .execute()
    )
    discord_user = getattr(discord_user_resp, "data", None) if discord_user_resp else None

    if not discord_user:
        raise HTTPException(status_code=404, detail="找不到對應的 Discord 舊帳號資料。")
    if discord_user.get("app_uuid"):
        raise HTTPException(status_code=400, detail="此 Discord 帳號的創世資金已被領取，禁止重複套利。")

    all_users_resp = (
        supabase.table("Users")
        .select("user_id, app_uuid, glory_points, active_buffs")
        .neq("user_id", TREASURY_UUID)
        .order("glory_points", desc=True)
        .execute()
    )
    users_list = [
        u for u in (getattr(all_users_resp, "data", []) if all_users_resp else [])
        if u.get("app_uuid") != UAT_MOCK_UUID
        and not bool((u.get("active_buffs") or {}).get("is_admin"))
        and not str(u.get("user_id") or "").startswith(("ADMIN_", "ROOKIE_"))
    ]

    users_list.sort(key=lambda u: (-int(u.get("glory_points") or 0), str(u.get("user_id") or "")))

    target_user_data = next((u for u in users_list if u["user_id"] == discord_id), None)
    if not target_user_data:
        raise HTTPException(status_code=404, detail="無法計算 Glory Points 排名。")

    rank = users_list.index(target_user_data) + 1
    user_glory = int(target_user_data.get("glory_points") or 0)

    if user_glory <= 0:
        new_vip, bonus = 2, 5000
    elif rank == 1:
        new_vip, bonus = 5, 50000
    elif rank == 2:
        new_vip, bonus = 4, 30000
    elif rank == 3:
        new_vip, bonus = 4, 0
    elif rank == 4:
        new_vip, bonus = 3, 10000
    elif rank == 5:
        new_vip, bonus = 3, 0
    else:
        new_vip, bonus = 2, 5000

    initial_points = max(0, new_vip - 1)

    bind_upd = (
        supabase.table("Users")
        .update({
            "app_uuid": new_app_uuid,
            "username": clean_username,
            "daily_lvl": new_vip,
            "bank": 0,
            "current_streak": 0,
            "debt": 0,
            "daily_mystery_count": 0,
            "talent_points": initial_points,
            "prop_points": initial_points,
            "rng_talents": DEFAULT_TALENTS,
            "prop_probabilities": DEFAULT_PROP_PROBS,
            "inventory": [],
            "active_buffs": initial_buffs,
        })
        .eq("user_id", discord_id)
        .is_("app_uuid", "null")
        .execute()
    )
    if not getattr(bind_upd, "data", None):
        raise HTTPException(status_code=400, detail="此 Discord 帳號的創世資金已被領取，禁止重複套利。")

    new_bank_val = 0
    if bonus > 0:
        ledger_res = record_transaction(
            app_uuid=new_app_uuid,
            tx_type="genesis_airdrop",
            amount=bonus,
            target_uuid="SYSTEM_GENESIS",
        )
        if not ledger_res["success"]:
            raise HTTPException(status_code=500, detail="創世帳本寫入失敗，請聯繫系統管理員。")
        new_bank_val = ledger_res["new_bank"]

    supabase.table("AppVerification").delete().eq("code", clean_code).execute()

    return {
        "message": "Genesis airdrop claimed successfully.",
        "access_token": issue_agent_token(new_app_uuid),
        "app_uuid": new_app_uuid,
        "username": clean_username,
        "world_cup_rank": rank,
        "new_vip": new_vip,
        "genesis_bonus": bonus,
        "talent_points": initial_points,
        "prop_points": initial_points,
        "new_bank": new_bank_val,
    }

@router.post("/login")
async def login_existing_agent(req: PinLoginRequest):
    clean_pin = req.pin.strip()
    if not re.match(r"^\d{4}$", clean_pin):
        raise HTTPException(status_code=400, detail="請輸入 4 位純數字 PIN 碼。")

    # 若輸入的是 Mastermind 專屬 PIN 碼 (預設 9999)，自動確保管理員帳號存在並直接簽發最高權限 Token
    if clean_pin == UAT_MASTER_PIN:
        master_user = _ensure_mastermind_account_exists()
        uname = master_user.get("username") or "Mastermind"
        return {
            "message": f"⚡ 歡迎回來，最高指揮官 [{uname}]！已解鎖全系統管理與沙盒權限。",
            "access_token": issue_agent_token(UAT_MOCK_UUID),
            "app_uuid": UAT_MOCK_UUID,
            "username": uname,
            "is_admin": True,
        }

    u_resp = (
        supabase.table("Users")
        .select("app_uuid, username, active_buffs")
        .neq("user_id", TREASURY_UUID)
        .not_.is_("app_uuid", "null")
        .execute()
    )
    rows = getattr(u_resp, "data", []) if u_resp else []

    matched_user = None
    for r in rows:
        buffs = r.get("active_buffs") or {}
        if str(buffs.get("auth_pin") or "") == clean_pin:
            matched_user = r
            break

    if not matched_user:
        raise HTTPException(
            status_code=401,
            detail="找不到對應此 4 位數 PIN 碼的帳號！若你是首次遊玩，請切換至「START UP」。",
        )

    app_uuid = matched_user["app_uuid"]
    uname = matched_user.get("username") or f"Agent-{str(app_uuid)[:4]}"
    matched_buffs = matched_user.get("active_buffs") or {}
    is_admin_flag = (app_uuid == UAT_MOCK_UUID) or bool(matched_buffs.get("is_admin"))
    return {
        "message": f"歡迎回來，{uname}！",
        "access_token": issue_agent_token(app_uuid),
        "app_uuid": app_uuid,
        "username": uname,
        "is_admin": is_admin_flag,
    }