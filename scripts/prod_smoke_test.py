r"""
CasinOYS V6.5 Production Smoke Test Script
用法:
  .\venv\Scripts\python.exe scripts/prod_smoke_test.py --url https://casinoys-v65-backend.onrender.com --cron-secret <CRON_SECRET>
亦支援從環境變數讀取 BACKEND_URL 與 CRON_SECRET。
"""
import argparse
import json
import os
import sys

import httpx


def run_smoke_test(base_url: str, cron_secret: str, expect_prod: bool = True) -> int:
    base = base_url.strip().rstrip("/")
    if not base:
        print("❌ Missing --url or BACKEND_URL")
        return 1
    if not cron_secret:
        print("❌ Missing --cron-secret or CRON_SECRET")
        return 1

    failures = 0
    with httpx.Client(timeout=30.0) as client:
        # 1. /api/health
        print(f"1) Checking GET {base}/api/health ...")
        try:
            r1 = client.get(f"{base}/api/health")
            if r1.status_code == 200:
                print(f"   ✅ PASS: HTTP 200 -> {r1.json().get('status')}")
            else:
                print(f"   ❌ FAIL: Expected 200, got HTTP {r1.status_code}")
                failures += 1
        except Exception as e:
            print(f"   ❌ FAIL: {e}")
            failures += 1

        # 2. DEV_UAT_TOKEN guard check on auth-protected endpoint
        print(f"2) Checking DEV_UAT_TOKEN guard on GET {base}/api/economy/overview ...")
        try:
            r2 = client.get(
                f"{base}/api/economy/overview",
                headers={"Authorization": "Bearer DEV_UAT_TOKEN"},
            )
            if expect_prod:
                if r2.status_code == 401:
                    print("   ✅ PASS: DEV_UAT_TOKEN rejected with HTTP 401 in production")
                else:
                    print(f"   ❌ FAIL: Expected HTTP 401 in production, got HTTP {r2.status_code}")
                    failures += 1
            else:
                print(f"   ℹ️ INFO (non-prod mode): HTTP {r2.status_code}")
        except Exception as e:
            print(f"   ❌ FAIL: {e}")
            failures += 1

        # 3. Invalid x-cron-secret guard check
        print(f"3) Checking invalid x-cron-secret on GET {base}/api/internal/diagnostics ...")
        try:
            r3 = client.get(
                f"{base}/api/internal/diagnostics",
                headers={"x-cron-secret": "invalid-smoke-test-secret"},
            )
            if r3.status_code == 401:
                print("   ✅ PASS: Invalid x-cron-secret rejected with HTTP 401")
            else:
                print(f"   ❌ FAIL: Expected HTTP 401, got HTTP {r3.status_code}")
                failures += 1
        except Exception as e:
            print(f"   ❌ FAIL: {e}")
            failures += 1

        # 4. Valid diagnostics check
        print(f"4) Checking valid diagnostics on GET {base}/api/internal/diagnostics ...")
        try:
            r4 = client.get(
                f"{base}/api/internal/diagnostics",
                headers={"x-cron-secret": cron_secret},
            )
            if r4.status_code != 200:
                print(f"   ❌ FAIL: Expected HTTP 200, got HTTP {r4.status_code}: {r4.text}")
                failures += 1
            else:
                diag = r4.json()
                print(f"   Overall Status : {diag.get('status')}")
                print(f"   Config OK      : {diag.get('config', {}).get('ok')} (warnings={diag.get('config', {}).get('warnings')})")
                print(f"   Supabase       : {json.dumps(diag.get('supabase'), ensure_ascii=False)}")
                print(f"   API-Football   : {json.dumps(diag.get('api_football'), ensure_ascii=False)}")
                print(f"   The Odds API   : {json.dumps(diag.get('odds_api'), ensure_ascii=False)}")
                if diag.get("status") == "ok":
                    print("   ✅ PASS: All diagnostics checks green")
                else:
                    print("   ❌ FAIL: Diagnostics status is degraded")
                    failures += 1
        except Exception as e:
            print(f"   ❌ FAIL: {e}")
            failures += 1

    print(f"\nSmoke Test Finished: {4 - failures}/4 passed.")
    return 0 if failures == 0 else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="CasinOYS Production Smoke Test")
    parser.add_argument("--url", default=os.getenv("BACKEND_URL", ""), help="Backend base URL")
    parser.add_argument("--cron-secret", default=os.getenv("CRON_SECRET", ""), help="CRON_SECRET header value")
    parser.add_argument(
        "--no-expect-prod",
        action="store_true",
        help="Allow DEV_UAT_TOKEN (for local non-production testing)",
    )
    args = parser.parse_args()
    return run_smoke_test(
        base_url=args.url,
        cron_secret=args.cron_secret,
        expect_prod=not args.no_expect_prod,
    )


if __name__ == "__main__":
    sys.exit(main())
