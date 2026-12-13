# backend/utils/dependencies.py
import os
from fastapi import HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from supabase import create_client, Client
from dotenv import load_dotenv

# ==========================================
# 🛰️ 載入環境變數 (防禦冷啟動遺失)
# ==========================================
load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY") or os.getenv("SUPABASE_SERVICE_ROLE_KEY")

# Mastermind 專屬固定 UUID 與 4 位數登入 PIN (可在 .env 自訂，預設 PIN 為 9999)
UAT_MOCK_UUID = os.getenv("UAT_MOCK_UUID") or "MASTERMIND_UAT_001"
DEFAULT_UAT_MASTER_PIN = "9999"
UAT_MASTER_PIN = os.getenv("UAT_MASTER_PIN") or DEFAULT_UAT_MASTER_PIN

def is_production() -> bool:
    """判斷當前是否為 Production 環境。"""
    return os.getenv("ENV", "development").strip().lower() == "production"

if is_production() and UAT_MASTER_PIN == DEFAULT_UAT_MASTER_PIN:
    raise RuntimeError(
        "Security Error: UAT_MASTER_PIN must be set to a non-default value when ENV=production."
    )

if not SUPABASE_URL or not SUPABASE_KEY:
    raise ValueError("Missing Supabase environment variables.")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

# ==========================================
# 🔑 身分驗證依賴 (V6.5 零摩擦通行證版 - 支援 Swagger UI)
# ==========================================
class UserContext:
    def __init__(self, user_id: str):
        self.id = user_id

security = HTTPBearer()

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """
    V6.5 身分驗證攔截器。自動解析 Bearer Token：
    1. 支援 DEV_UAT_TOKEN 本地測試後門
    2. 支援 AGENT_TOKEN::<app_uuid> 零摩擦極速通行證 (免 Email 登入)
    3. 相容標準 Supabase Auth JWT
    """
    token = credentials.credentials.strip()

    # 1. UAT 本地壓力測試後門 (Production 環境強制鎖死)
    if token == "DEV_UAT_TOKEN":
        if is_production():
            raise HTTPException(status_code=401, detail="DEV_UAT_TOKEN is disabled in production.")
        return UserContext(user_id=UAT_MOCK_UUID)

    # 2. V6.5 零摩擦極速通行證 (Callsign + PIN 簽發之永久 Token)
    if token.startswith("AGENT_TOKEN::"):
        extracted_uuid = token.split("AGENT_TOKEN::", 1)[1].strip()
        if not extracted_uuid:
            raise HTTPException(status_code=401, detail="Invalid Agent Token format.")
        return UserContext(user_id=extracted_uuid)

    # 3. 相容標準 Supabase JWT 解碼與驗證
    try:
        auth_res = supabase.auth.get_user(token)
        if not auth_res or not auth_res.user:
            raise HTTPException(status_code=401, detail="Invalid or expired token")
        real_uuid = auth_res.user.id
    except Exception as e:
        raise HTTPException(status_code=401, detail=f"Token validation failed: {str(e)}")

    return UserContext(user_id=real_uuid)