"""Step 5 Offline Genesis Key Migration & UAT Cleanup Tool for CasinOYS V6.5."""

import argparse
import csv
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from supabase import Client, create_client

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKUPS_DIR = ROOT_DIR / "backups"

TABLES_TO_BACKUP = [
    "Users",
    "AppVerification",
    "Bets",
    "Events",
    "Transactions",
    "System_State",
    "Active_Effects",
]

UAT_USER_IDS_TO_DELETE = [
    "UAT_TEST_DISCORD_001",
    "11d86fdc-35d5-4e26-af3c-dbe0f95b404f",
    "ROOKIE_3C4904A9",
    "ROOKIE_9AF5319E",
    "ROOKIE_47B70A84",
    "ROOKIE_70293F5E",
]

UAT_TX_APP_UUIDS_TO_DELETE = [
    "70293f5e-90f8-473e-be02-acd6aa52afa0",
    "3c4904a9-8d75-4896-8183-465a09a179c1",
    "47b70a84-eb86-4824-a0f0-0e0d4d513ad1",
]

RANK_1_LEGACY_USER_ID = "1041631527420821515"
TREASURY_ID = "TREASURY"


def get_supabase_client() -> tuple[Client, str, str]:
    """Load environment variables and return a configured Supabase client, master PIN, and mock UUID."""
    load_dotenv(ROOT_DIR / ".env")
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_KEY")
    if not url or not key:
        raise RuntimeError("Missing SUPABASE_URL or SUPABASE_KEY in .env")
    master_pin = os.getenv("UAT_MASTER_PIN") or "9999"
    mock_uuid = os.getenv("UAT_MOCK_UUID") or "MASTERMIND_UAT_001"
    return create_client(url, key), master_pin, mock_uuid


def compute_expected_tier(rank: int, glory_points: int) -> tuple[int, int, int]:
    """Mirror backend/routers/auth.py tier math: returns (vip, bonus, tp_pp)."""
    if glory_points <= 0:
        vip, bonus = 2, 5000
    elif rank == 1:
        vip, bonus = 5, 50000
    elif rank == 2:
        vip, bonus = 4, 30000
    elif rank == 3:
        vip, bonus = 4, 0
    elif rank == 4:
        vip, bonus = 3, 10000
    elif rank == 5:
        vip, bonus = 3, 0
    else:
        vip, bonus = 2, 5000
    return vip, bonus, max(0, vip - 1)


def run_backup(sb: Client) -> Path:
    """Export all core tables into a timestamped JSON snapshot in backups/."""
    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_path = BACKUPS_DIR / f"pre_step5_snapshot_{ts}.json"

    snapshot: dict[str, Any] = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "tables": {},
    }
    for tbl in TABLES_TO_BACKUP:
        res = sb.table(tbl).select("*").execute()
        rows = getattr(res, "data", []) or []
        snapshot["tables"][tbl] = rows
        print(f"[Backup] {tbl}: {len(rows)} rows")

    out_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[Backup] Saved snapshot to {out_path}")
    return out_path


def run_cleanup(sb: Client) -> None:
    """Delete approved UAT accounts/transactions, reset Rank 1 app_uuid, and verify TREASURY/System_State."""
    for uid in UAT_USER_IDS_TO_DELETE:
        sb.table("Users").delete().eq("user_id", uid).execute()
    print(f"[Cleanup] Deleted {len(UAT_USER_IDS_TO_DELETE)} UAT/orphan Users rows.")

    for app_uuid in UAT_TX_APP_UUIDS_TO_DELETE:
        sb.table("Transactions").delete().eq("app_uuid", app_uuid).execute()
    print(f"[Cleanup] Deleted UAT Transactions for {len(UAT_TX_APP_UUIDS_TO_DELETE)} test UUIDs.")

    sb.table("Users").update({"app_uuid": None}).eq("user_id", RANK_1_LEGACY_USER_ID).execute()
    print(f"[Cleanup] Reset app_uuid = None for Rank 1 legacy user {RANK_1_LEGACY_USER_ID}.")

    sb.table("Users").update({"bank": 0}).eq("user_id", TREASURY_ID).execute()
    sb.table("System_State").update({
        "fever_count": 1,
        "blood_moon_expires_at": None,
        "force_blood_moon_next_day": False,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }).eq("id", 1).execute()

    users_res = sb.table("Users").select("user_id, app_uuid", count="exact").execute()
    tx_res = sb.table("Transactions").select("id", count="exact").execute()
    print(f"[Cleanup] Post-check Users count={users_res.count}, Transactions count={tx_res.count}")


def _generate_unique_codes(count: int, forbidden: set[str]) -> list[str]:
    """Generate `count` unique cryptographically random 4-digit strings avoiding `forbidden`."""
    codes: list[str] = []
    used = set(forbidden)
    while len(codes) < count:
        candidate = f"{secrets.randbelow(9999) + 1:04d}"
        if candidate not in used:
            used.add(candidate)
            codes.append(candidate)
    return codes


def run_generate_keys(sb: Client, master_pin: str, mock_uuid: str, days: int, dry_run: bool) -> Path | None:
    """Generate 4-digit Burn-on-Use genesis keys for eligible legacy Discord players."""
    resp = (
        sb.table("Users")
        .select("user_id, app_uuid, username, glory_points, active_buffs")
        .neq("user_id", TREASURY_ID)
        .order("glory_points", desc=True)
        .execute()
    )
    all_rows = getattr(resp, "data", []) or []

    ranked_legacy = [
        u for u in all_rows
        if u.get("app_uuid") != mock_uuid
        and not bool((u.get("active_buffs") or {}).get("is_admin"))
        and not str(u.get("user_id") or "").startswith(("ADMIN_", "ROOKIE_"))
    ]
    eligible = [u for u in ranked_legacy if u.get("app_uuid") is None]

    if not eligible:
        print("[Keys] No unbound legacy Discord players found.")
        return None

    forbidden = {"0000", str(master_pin)}
    codes = _generate_unique_codes(len(eligible), forbidden)
    expires_at = (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()

    records_to_insert: list[dict[str, str]] = []
    csv_rows: list[dict[str, Any]] = []

    print("\n=== Generated Genesis Keys ===")
    print(f"{'Rank':<5} {'User ID':<22} {'Legacy Name':<16} {'Glory Points':>15} {'Code':<6} {'VIP':<4} {'Bonus':>9} {'TP/PP':<6}")
    print("-" * 92)

    for idx, user in enumerate(eligible):
        rank = ranked_legacy.index(user) + 1
        glory = int(user.get("glory_points") or 0)
        vip, bonus, tp_pp = compute_expected_tier(rank, glory)
        code = codes[idx]
        uid = str(user["user_id"])
        uname = str(user.get("username") or "")

        records_to_insert.append({
            "code": code,
            "user_id": uid,
            "expires_at": expires_at,
        })
        csv_rows.append({
            "rank": rank,
            "user_id": uid,
            "legacy_username": uname,
            "glory_points": glory,
            "code": code,
            "expires_at": expires_at,
            "expected_vip": vip,
            "expected_bonus": bonus,
            "expected_tp_pp": tp_pp,
        })
        print(f"{rank:<5} {uid:<22} {uname:<16} {glory:>15,} {code:<6} {vip:<4} {bonus:>9,} {tp_pp:<6}")

    if dry_run:
        print("\n[Keys] --dry-run enabled; skipping AppVerification DB write and CSV export.")
        return None

    # Clear stale verification rows (empty-safe filter) before inserting fresh batch
    sb.table("AppVerification").delete().neq("code", "").execute()
    sb.table("AppVerification").insert(records_to_insert).execute()

    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    csv_path = BACKUPS_DIR / f"genesis_keys_{ts}.csv"
    fieldnames = [
        "rank",
        "user_id",
        "legacy_username",
        "glory_points",
        "code",
        "expires_at",
        "expected_vip",
        "expected_bonus",
        "expected_tp_pp",
    ]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(csv_rows)

    print(f"\n[Keys] Inserted {len(records_to_insert)} keys into AppVerification (expires_at={expires_at}).")
    print(f"[Keys] Exported distribution sheet to {csv_path}")
    return csv_path


def main() -> None:
    parser = argparse.ArgumentParser(description="CasinOYS V6.5 Step 5 Genesis Migration Tool")
    parser.add_argument("--backup", action="store_true", help="Export full Supabase snapshot to backups/")
    parser.add_argument("--cleanup", action="store_true", help="Delete UAT accounts/txs & reset Rank 1 app_uuid")
    parser.add_argument("--generate-keys", action="store_true", help="Generate 4-digit Burn-on-Use keys")
    parser.add_argument("--days", type=int, default=30, help="Key validity period in days (default: 30)")
    parser.add_argument("--dry-run", action="store_true", help="Preview key generation without writing DB/CSV")
    args = parser.parse_args()

    if not (args.backup or args.cleanup or args.generate_keys):
        parser.print_help()
        return

    sb, master_pin, mock_uuid = get_supabase_client()

    if args.backup:
        run_backup(sb)
    if args.cleanup:
        run_cleanup(sb)
    if args.generate_keys:
        run_generate_keys(sb, master_pin, mock_uuid, days=args.days, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
