# backend/utils/dependencies.py
import hashlib
import hmac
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


def inspect_env_config() -> dict:
    """
    檢查關鍵環境變數格式與就緒狀態（絕不回傳明文密鑰）：
    - 偵測頭尾空白 (surrounding whitespace)
    - 偵測貼上時常見之開頭誤植 '=' (leading equals)
    - 偵測預設測試 PIN / Cron Secret 是否未更換
    """
    env_name = os.getenv("ENV", "development").strip()
    required_vars = ["SUPABASE_URL", "UAT_MASTER_PIN", "CRON_SECRET"]
    optional_vars = ["ODDS_API_KEY", "API_FOOTBALL_KEY", "CORS_ORIGINS", "ALERT_WEBHOOK_URL"]
    default_secrets = {
        "UAT_MASTER_PIN": DEFAULT_UAT_MASTER_PIN,
        "CRON_SECRET": "CasinoYS-Secure-Cron-2026",
    }

    variables: dict[str, dict] = {}
    all_warnings: list[str] = []

    def _inspect_single(name: str, is_required: bool, raw_val: str | None) -> dict:
        present = bool(raw_val and raw_val.strip())
        has_ws = bool(raw_val is not None and raw_val != raw_val.strip())
        has_eq = bool(raw_val and raw_val.strip().startswith("="))
        var_warnings: list[str] = []

        if is_required and not present:
            var_warnings.append(f"{name}: missing required value")
        if has_ws:
            var_warnings.append(f"{name}: contains leading/trailing whitespace")
        if has_eq:
            var_warnings.append(f"{name}: starts with '=' (possible paste typo)")
        if present and name in default_secrets and raw_val.strip() == default_secrets[name]:
            var_warnings.append(f"{name}: still using default placeholder value")

        all_warnings.extend(var_warnings)
        return {
            "present": present,
            "required": is_required,
            "has_surrounding_whitespace": has_ws,
            "has_leading_equals": has_eq,
            "warnings": var_warnings,
        }

    for var_name in required_vars:
        variables[var_name] = _inspect_single(var_name, True, os.environ.get(var_name))

    # SUPABASE_KEY 支援 SUPABASE_KEY 或 SUPABASE_SERVICE_ROLE_KEY 擇一設定
    supa_key_name = "SUPABASE_KEY" if os.environ.get("SUPABASE_KEY") is not None else (
        "SUPABASE_SERVICE_ROLE_KEY" if os.environ.get("SUPABASE_SERVICE_ROLE_KEY") is not None else "SUPABASE_KEY"
    )
    variables["SUPABASE_KEY"] = _inspect_single(supa_key_name, True, os.environ.get(supa_key_name))

    for var_name in optional_vars:
        variables[var_name] = _inspect_single(var_name, False, os.environ.get(var_name))

    required_ok = all(
        variables[k]["present"]
        and not variables[k]["has_surrounding_whitespace"]
        and not variables[k]["has_leading_equals"]
        for k in ("SUPABASE_URL", "SUPABASE_KEY", "UAT_MASTER_PIN", "CRON_SECRET")
    )
    no_format_issues = not any(
        v["has_surrounding_whitespace"] or v["has_leading_equals"]
        for v in variables.values()
    )

    return {
        "ok": required_ok and no_format_issues,
        "env": env_name,
        "variables": variables,
        "warnings": all_warnings,
    }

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

def _get_token_secret() -> bytes:
    raw = (
        os.getenv("TOKEN_SECRET")
        or os.getenv("CRON_SECRET")
        or SUPABASE_KEY
        or "casinoys-v65-fallback-secret"
    ).strip()
    return raw.encode("utf-8")


def issue_agent_token(app_uuid: str) -> str:
    clean_uid = str(app_uuid).strip()
    msg = f"AGENT_TOKEN::{clean_uid}".encode("utf-8")
    sig = hmac.new(_get_token_secret(), msg, hashlib.sha256).hexdigest()
    return f"AGENT_TOKEN::{clean_uid}::{sig}"


async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """
    V6.5 身分驗證攔截器。自動解析 Bearer Token：
    1. 支援 DEV_UAT_TOKEN 本地測試後門 (Production 鎖死)
    2. 支援 HMAC-SHA256 簽章版 AGENT_TOKEN::<app_uuid>::<sig>
    3. 相容標準 Supabase Auth JWT
    """
    token = credentials.credentials.strip()

    # 1. UAT 本地壓力測試後門 (Production 環境強制鎖死)
    if token == "DEV_UAT_TOKEN":
        if is_production():
            raise HTTPException(status_code=401, detail="DEV_UAT_TOKEN is disabled in production.")
        return UserContext(user_id=UAT_MOCK_UUID)

    # 2. V6.5 HMAC 簽章通行證
    if token.startswith("AGENT_TOKEN::"):
        parts = token.split("::")
        if len(parts) != 3:
            raise HTTPException(
                status_code=401,
                detail="登入憑證已更新或無效，請重新輸入 4 位數 PIN 登入。",
            )
        _, extracted_uuid, provided_sig = parts
        extracted_uuid = extracted_uuid.strip()
        provided_sig = provided_sig.strip()
        if not extracted_uuid or extracted_uuid.upper() == "TREASURY":
            raise HTTPException(
                status_code=401,
                detail="登入憑證已更新或無效，請重新輸入 4 位數 PIN 登入。",
            )
        msg = f"AGENT_TOKEN::{extracted_uuid}".encode("utf-8")
        expected_sig = hmac.new(_get_token_secret(), msg, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(provided_sig, expected_sig):
            raise HTTPException(
                status_code=401,
                detail="登入憑證已更新或無效，請重新輸入 4 位數 PIN 登入。",
            )
        return UserContext(user_id=extracted_uuid)

    # 3. 相容標準 Supabase JWT 解碼與驗證
    try:
        auth_res = supabase.auth.get_user(token)
        if not auth_res or not auth_res.user:
            raise HTTPException(status_code=401, detail="Invalid or expired token")
        real_uuid = auth_res.user.id
    except Exception as e:
        raise HTTPException(status_code=401, detail=f"Token validation failed: {str(e)}")

    if str(real_uuid).strip().upper() == "TREASURY":
        raise HTTPException(status_code=401, detail="Forbidden system identity.")

    return UserContext(user_id=real_uuid)