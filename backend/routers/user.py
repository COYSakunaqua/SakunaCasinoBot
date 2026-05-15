from fastapi import APIRouter, Depends, HTTPException
from backend.utils.dependencies import get_current_user, supabase

router = APIRouter(prefix="/user", tags=["User"])


@router.get("/profile")
async def get_user_profile(user=Depends(get_current_user)):
    """取得已綁定玩家的最新餘額與 VIP 等級（Session 恢復用）。"""
    app_uuid = user.id
    res = (
        supabase.table("Users")
        .select("bank, daily_lvl")
        .eq("app_uuid", app_uuid)
        .maybe_single()
        .execute()
    )
    if not res or not res.data:
        raise HTTPException(
            status_code=404,
            detail="User not found or unlinked.",
        )

    bank = res.data["bank"]
    vip = res.data.get("daily_lvl", 0)
    return {
        "balance": bank,
        "bank": bank,
        "vip_level": vip,
        "vipLevel": vip,
    }
