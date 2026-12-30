r"""
CasinOYS V6.5 Pre-Beta QA & Observability Automated Test Suite
涵蓋 P2.5-C (外部依賴故障與降級)、P2.5-D (排程冪等性與時間邊界)、P2.5-A & F (健檢與告警)。
執行方式:
  .\venv\Scripts\python.exe -m unittest discover -s tests -v
"""
import copy
import io
import os
import time
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient

from backend.main import app
from backend.routers import auth, betting, economy, internal, props
from backend.utils import dependencies, ledger
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials


class _FakeNotProxy:
    def __init__(self, query: "_FakeQuery"):
        self._query = query

    def is_(self, field: str, value: str):
        if value == "null":
            self._query._filters.append(lambda row: row.get(field) is not None)
        return self._query


class _FakeQuery:
    def __init__(self, db: "FakeSupabase", table_name: str):
        self._db = db
        self._table_name = table_name
        self._op = "select"
        self._payload = None
        self._filters = []
        self._maybe_single = False
        self._limit = None
        self._order_field = None
        self._order_desc = False

    @property
    def not_(self) -> _FakeNotProxy:
        return _FakeNotProxy(self)

    def select(self, *_args, **_kwargs):
        self._op = "select"
        return self

    def update(self, payload: dict):
        self._op = "update"
        self._payload = copy.deepcopy(payload)
        return self

    def insert(self, payload):
        self._op = "insert"
        self._payload = copy.deepcopy(payload)
        return self

    def delete(self):
        self._op = "delete"
        return self

    def eq(self, field: str, value):
        self._filters.append(lambda row: row.get(field) == value)
        return self

    def ilike(self, field: str, pattern: str):
        import re as _re
        regex_parts = []
        i = 0
        while i < len(pattern):
            ch = pattern[i]
            if ch == "\\" and i + 1 < len(pattern):
                regex_parts.append(_re.escape(pattern[i + 1]))
                i += 2
            elif ch == "%":
                regex_parts.append(".*")
                i += 1
            elif ch == "_":
                regex_parts.append(".")
                i += 1
            else:
                regex_parts.append(_re.escape(ch))
                i += 1
        rx = _re.compile("^" + "".join(regex_parts) + "$", _re.IGNORECASE)
        self._filters.append(lambda row: row.get(field) is not None and bool(rx.match(str(row.get(field)))))
        return self

    def order(self, field: str, desc: bool = False):
        self._order_field = field
        self._order_desc = desc
        return self

    def neq(self, field: str, value):
        self._filters.append(lambda row: row.get(field) != value)
        return self

    def gt(self, field: str, value):
        self._filters.append(lambda row: row.get(field) is not None and row.get(field) > value)
        return self

    def gte(self, field: str, value):
        self._filters.append(lambda row: row.get(field) is not None and row.get(field) >= value)
        return self

    def lt(self, field: str, value):
        self._filters.append(lambda row: row.get(field) is not None and row.get(field) < value)
        return self

    def lte(self, field: str, value):
        self._filters.append(lambda row: row.get(field) is not None and row.get(field) <= value)
        return self

    def in_(self, field: str, values: list):
        allowed = set(values)
        self._filters.append(lambda row: row.get(field) in allowed)
        return self

    def limit(self, count: int):
        self._limit = count
        return self

    def maybe_single(self):
        self._maybe_single = True
        return self

    def execute(self):
        rows = self._db.tables.setdefault(self._table_name, [])

        if self._op == "insert":
            to_insert = self._payload if isinstance(self._payload, list) else [self._payload]
            inserted = []
            for item in to_insert:
                row = copy.deepcopy(item)
                if self._table_name == "Transactions" and "tx_id" not in row:
                    self._db.tx_seq += 1
                    row["tx_id"] = self._db.tx_seq
                rows.append(row)
                inserted.append(copy.deepcopy(row))
            return SimpleNamespace(data=inserted)

        matched = [r for r in rows if all(fn(r) for fn in self._filters)]

        if self._op == "update":
            updated = []
            for r in matched:
                r.update(copy.deepcopy(self._payload))
                updated.append(copy.deepcopy(r))
            return SimpleNamespace(data=updated)

        if self._op == "delete":
            deleted = []
            kept = []
            for r in rows:
                if all(fn(r) for fn in self._filters):
                    deleted.append(copy.deepcopy(r))
                else:
                    kept.append(r)
            self._db.tables[self._table_name] = kept
            return SimpleNamespace(data=deleted)

        if self._order_field is not None:
            matched = sorted(
                matched,
                key=lambda r: (r.get(self._order_field) is None, r.get(self._order_field) or 0),
                reverse=self._order_desc,
            )

        if self._limit is not None:
            matched = matched[: self._limit]

        result = [copy.deepcopy(r) for r in matched]
        if self._maybe_single:
            return SimpleNamespace(data=result[0] if result else None)
        return SimpleNamespace(data=result)


class FakeSupabase:
    def __init__(self, initial_tables: dict | None = None):
        self.tables = copy.deepcopy(initial_tables or {})
        self.tx_seq = 0

    def table(self, name: str) -> _FakeQuery:
        return _FakeQuery(self, name)


class _FakeHttpResponse:
    def __init__(self, status_code: int, json_data=None, headers: dict | None = None):
        self.status_code = status_code
        self._json_data = json_data
        self.headers = headers or {}
        self.text = ""

    def json(self):
        return self._json_data


def _patch_supabase_everywhere(fake_sb: FakeSupabase):
    return [
        patch.object(dependencies, "supabase", fake_sb),
        patch.object(ledger, "supabase", fake_sb),
        patch.object(internal, "supabase", fake_sb),
        patch.object(props, "supabase", fake_sb),
        patch.object(economy, "supabase", fake_sb),
        patch.object(betting, "supabase", fake_sb),
        patch.object(auth, "supabase", fake_sb),
    ]


class TestOracleChaosAndFallback(unittest.IsolatedAsyncioTestCase):
    """P2.5-C：外部預言機故障與降級測試"""

    async def test_api_football_errors_payload_falls_back_to_odds_api(self):
        now_ts = int(time.time())
        fake_sb = FakeSupabase({
            "Events": [
                {
                    "event_id": 101,
                    "title": "[EPL] Arsenal vs Chelsea",
                    "commence_time": now_ts - 7200,
                    "status": 0,
                    "creator_id": "odds_evt_101",
                }
            ],
            "Bets": [
                {
                    "bet_id": 1,
                    "event_id": 101,
                    "app_uuid": "user_1",
                    "choice": "A",
                    "amount": 1000,
                    "locked_odds": 2.0,
                    "status": 0,
                }
            ],
            "Users": [
                {"app_uuid": "user_1", "user_id": "user_1", "bank": 5000, "daily_lvl": 1, "active_buffs": {}},
                {"app_uuid": ledger.TREASURY_UUID, "user_id": ledger.TREASURY_UUID, "bank": 0, "daily_lvl": 99},
            ],
            "Active_Effects": [],
            "System_State": [{"id": 1, "fever_count": 1, "blood_moon_expires_at": None}],
            "Transactions": [],
        })

        async def mock_get(url, headers=None, params=None):
            if "api-sports.io" in url:
                return _FakeHttpResponse(200, {
                    "errors": {"plan": "Free plans do not have access to this date."},
                    "response": [],
                })
            if "the-odds-api.com" in url and "/scores" in url:
                return _FakeHttpResponse(200, [
                    {
                        "id": "odds_evt_101",
                        "home_team": "Arsenal",
                        "away_team": "Chelsea",
                        "commence_time": now_ts - 7200,
                        "completed": True,
                        "scores": [
                            {"name": "Arsenal", "score": "2"},
                            {"name": "Chelsea", "score": "1"},
                        ],
                    }
                ])
            raise AssertionError(f"Unexpected URL: {url}")

        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.get.side_effect = mock_get

        buf = io.StringIO()
        patches = _patch_supabase_everywhere(fake_sb)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], \
             patch.object(internal, "API_FOOTBALL_KEY", "bad-or-free-key"), \
             patch.object(internal, "ODDS_API_KEY", "valid-odds-key"), \
             patch("backend.routers.internal.httpx.AsyncClient", return_value=mock_client), \
             redirect_stdout(buf):
            summary = await internal.auto_settle_pending_events()

        logs = buf.getvalue()
        self.assertIn("回傳錯誤", logs)
        self.assertTrue(summary["odds_api_fallback_used"])
        self.assertEqual(summary["api_football_fixtures"], 0)
        self.assertEqual(summary["settled_events"], 1)
        self.assertEqual(summary["settled_bets"], 1)
        self.assertEqual(summary["unresolved_event_ids"], [])
        self.assertEqual(fake_sb.tables["Events"][0]["status"], 2)
        self.assertEqual(fake_sb.tables["Events"][0]["winning_choice"], "A")
        self.assertEqual(fake_sb.tables["Events"][0]["final_score"], "2 - 1")
        self.assertEqual(fake_sb.tables["Bets"][0]["status"], 1)
        self.assertEqual(fake_sb.tables["Users"][0]["bank"], 7000)

    async def test_api_football_timeout_falls_back_to_odds_api(self):
        now_ts = int(time.time())
        fake_sb = FakeSupabase({
            "Events": [
                {
                    "event_id": 102,
                    "title": "[LA_LIGA] Atlético Madrid vs Real Betis",
                    "commence_time": now_ts - 8000,
                    "status": 0,
                    "creator_id": "different_ext_id",
                }
            ],
            "Bets": [],
            "Users": [],
            "Active_Effects": [],
            "System_State": [{"id": 1, "fever_count": 1, "blood_moon_expires_at": None}],
            "Transactions": [],
        })

        async def mock_get(url, headers=None, params=None):
            if "api-sports.io" in url:
                raise httpx.TimeoutException("API-Football timed out")
            if "the-odds-api.com" in url and "/scores" in url:
                return _FakeHttpResponse(200, [
                    {
                        "id": "odds_evt_alt",
                        "home_team": "Atletico Madrid",
                        "away_team": "Betis",
                        "commence_time": now_ts - 8000,
                        "completed": True,
                        "scores": [
                            {"name": "Atletico Madrid", "score": "1"},
                            {"name": "Betis", "score": "1"},
                        ],
                    }
                ])
            raise AssertionError(f"Unexpected URL: {url}")

        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.get.side_effect = mock_get

        buf = io.StringIO()
        patches = _patch_supabase_everywhere(fake_sb)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], \
             patch.object(internal, "API_FOOTBALL_KEY", "timeout-key"), \
             patch.object(internal, "ODDS_API_KEY", "valid-odds-key"), \
             patch("backend.routers.internal.httpx.AsyncClient", return_value=mock_client), \
             redirect_stdout(buf):
            summary = await internal.auto_settle_pending_events()

        self.assertIn("失敗", buf.getvalue())
        self.assertTrue(summary["odds_api_fallback_used"])
        self.assertEqual(summary["settled_events"], 1)
        self.assertEqual(fake_sb.tables["Events"][0]["winning_choice"], "B")
        self.assertEqual(fake_sb.tables["Events"][0]["final_score"], "1 - 1")

    async def test_both_oracles_miss_returns_unresolved_and_triggers_alert(self):
        mock_summary = {
            "settlement": {
                "candidates": 1,
                "settled_events": 0,
                "settled_bets": 0,
                "unresolved_event_ids": [999],
                "api_football_fixtures": 0,
                "odds_api_fallback_used": True,
            },
            "new_matches_opened": 0,
            "blood_moon_active": False,
            "error": None,
        }
        with patch.object(internal, "run_settlement_engine", AsyncMock(return_value=mock_summary)), \
             patch.object(internal, "send_alert_webhook", AsyncMock(return_value=True)) as mock_alert:
            res = await internal.execute_daily_settlement(x_cron_secret=internal.CRON_SECRET)

        self.assertEqual(res["status"], "success")
        self.assertTrue(res["alert_sent"])
        mock_alert.assert_awaited_once()
        _, kwargs = mock_alert.call_args
        fields_text = str(kwargs.get("fields", []))
        self.assertIn("999", fields_text)

    def test_team_name_normalization_and_matching(self):
        self.assertTrue(internal._teams_match("[UCL] Bayern München vs Paris Saint-Germain", "FC Bayern Munich", "PSG"))
        self.assertTrue(internal._teams_match("[EPL] Wolverhampton Wanderers vs Tottenham Hotspur", "Wolves", "Spurs"))
        self.assertFalse(internal._teams_match("[EPL] Manchester City vs Arsenal", "Manchester United", "Arsenal"))


class TestCronIdempotencyAndEdgeTiming(unittest.IsolatedAsyncioTestCase):
    """P2.5-D：排程冪等性與時間邊界測試"""

    async def test_bet_settlement_cas_is_idempotent(self):
        fake_sb = FakeSupabase({
            "Events": [{"event_id": 201, "title": "[EPL] Liverpool vs Everton", "status": 0}],
            "Bets": [
                {
                    "bet_id": 55,
                    "event_id": 201,
                    "app_uuid": "player_a",
                    "choice": "A",
                    "amount": 1000,
                    "locked_odds": 2.5,
                    "status": 0,
                }
            ],
            "Users": [
                {"app_uuid": "player_a", "user_id": "player_a", "bank": 1000, "daily_lvl": 5, "active_buffs": {}},
                {"app_uuid": ledger.TREASURY_UUID, "user_id": ledger.TREASURY_UUID, "bank": 0, "daily_lvl": 99},
            ],
            "Active_Effects": [],
            "System_State": [{"id": 1, "fever_count": 1, "blood_moon_expires_at": None}],
            "Transactions": [],
        })

        patches = _patch_supabase_everywhere(fake_sb)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6]:
            first_count = await internal.settle_single_event_by_choice(201, "A")
            second_count = await internal.settle_single_event_by_choice(201, "A")

        self.assertEqual(first_count, 1)
        self.assertEqual(second_count, 0)
        bet_win_txs = [t for t in fake_sb.tables["Transactions"] if t["tx_type"] == "bet_win"]
        tax_txs = [t for t in fake_sb.tables["Transactions"] if t["tx_type"] == "tax_collection"]
        self.assertEqual(len(bet_win_txs), 1)
        self.assertEqual(len(tax_txs), 1)
        # VIP 5 -> 1% tax: 2500 * 0.01 = 25 -> payout 2475 -> bank 1000 + 2475 = 3475
        self.assertEqual(fake_sb.tables["Users"][0]["bank"], 3475)
        self.assertEqual(fake_sb.tables["Users"][1]["bank"], 25)

    async def test_weekly_championship_is_idempotent(self):
        fake_sb = FakeSupabase({
            "Users": [
                {
                    "app_uuid": "champ_1",
                    "user_id": "champ_1",
                    "bank": 50000,
                    "daily_lvl": 1,
                    "talent_points": 0,
                    "prop_points": 0,
                    "inventory": [],
                    "active_buffs": {},
                    "prop_probabilities": dict(props.DEFAULT_PROP_PROBS),
                },
                {
                    "app_uuid": ledger.TREASURY_UUID,
                    "user_id": ledger.TREASURY_UUID,
                    "bank": 10000,
                    "daily_lvl": 99,
                },
            ],
            "Active_Effects": [],
            "Transactions": [],
        })

        anchor = datetime(2026, 12, 14, 23, 0, 0, tzinfo=timezone.utc)
        patches = _patch_supabase_everywhere(fake_sb)
        with patches[0], patches[1], patches[2], patches[3], \
             patch.object(internal, "get_weekly_reset_anchor_utc", return_value=anchor), \
             patch.object(internal, "compute_cycle_settled_betting_net", return_value={"champ_1": 12000}):
            await internal.process_weekly_championship_rewards(force_current_week=False)
            tx_count_after_first = len(fake_sb.tables["Transactions"])
            bank_after_first = fake_sb.tables["Users"][0]["bank"]

            await internal.process_weekly_championship_rewards(force_current_week=False)
            tx_count_after_second = len(fake_sb.tables["Transactions"])
            bank_after_second = fake_sb.tables["Users"][0]["bank"]

        self.assertGreater(tx_count_after_first, 0)
        self.assertEqual(tx_count_after_first, tx_count_after_second)
        self.assertEqual(bank_after_first, bank_after_second)

    async def test_blood_moon_trigger_is_idempotent_within_same_day(self):
        future_ts = int(time.time()) + 7200
        fake_sb = FakeSupabase({
            "Users": [
                {
                    "app_uuid": ledger.TREASURY_UUID,
                    "user_id": ledger.TREASURY_UUID,
                    "bank": 20000,
                    "daily_lvl": 99,
                    "daily_mystery_count": 0,
                },
                {
                    "app_uuid": "p1",
                    "user_id": "p1",
                    "bank": 1000,
                    "daily_lvl": 1,
                    "inventory": [],
                    "daily_mystery_count": 2,
                },
            ],
            "Events": [
                {"event_id": i, "title": f"[EPL] TeamA vs TeamB {i}", "status": 0, "commence_time": future_ts}
                for i in range(1, 6)
            ],
            "System_State": [
                {"id": 1, "fever_count": 1, "blood_moon_expires_at": None, "force_blood_moon_next_day": False}
            ],
            "Transactions": [],
        })

        patches = _patch_supabase_everywhere(fake_sb)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], \
             patch.object(internal, "process_matured_vaults", AsyncMock()), \
             patch.object(internal, "fetch_and_open_matches", AsyncMock(return_value=0)):
            res1 = await internal.run_settlement_engine()
            treasury_after_first = fake_sb.tables["Users"][0]["bank"]
            burn_txs_first = [t for t in fake_sb.tables["Transactions"] if t["tx_type"] == "blood_moon_burn"]

            res2 = await internal.run_settlement_engine()
            treasury_after_second = fake_sb.tables["Users"][0]["bank"]
            burn_txs_second = [t for t in fake_sb.tables["Transactions"] if t["tx_type"] == "blood_moon_burn"]

        self.assertTrue(res1["blood_moon_active"])
        self.assertTrue(res2["blood_moon_active"])
        self.assertEqual(len(burn_txs_first), 1)
        self.assertEqual(len(burn_txs_second), 1)
        self.assertEqual(treasury_after_first, 10000)
        self.assertEqual(treasury_after_second, 10000)
        self.assertEqual(fake_sb.tables["System_State"][0]["fever_count"], 2)
        # #4: daily_mystery_count must NOT be wiped unconditionally by run_settlement_engine
        self.assertEqual(fake_sb.tables["Users"][1]["daily_mystery_count"], 2)

    def test_lineup_75m_window_and_odds_boundaries(self):
        kickoff = 1_700_000_000
        self.assertFalse(betting.is_in_lineup_window(kickoff, now_ts=kickoff - 4501))
        self.assertTrue(betting.is_in_lineup_window(kickoff, now_ts=kickoff - 4500))
        self.assertTrue(betting.is_in_lineup_window(kickoff, now_ts=kickoff - 1))
        self.assertFalse(betting.is_in_lineup_window(kickoff, now_ts=kickoff))
        self.assertFalse(betting.is_in_lineup_window(kickoff, now_ts=kickoff + 10))

        # 最低賠率下限鎖定 1.01
        self.assertEqual(betting.apply_lineup_adjustment(1.01), 1.01)
        self.assertGreaterEqual(betting.apply_lineup_adjustment(1.02), 1.01)

        # 名單階段賠率必然低於或等於正常盤前賠率
        normal_odds = betting.get_standard_odds(2.50, is_p08_boosted=False, is_lineup_window=False)
        lineup_odds = betting.get_standard_odds(2.50, is_p08_boosted=False, is_lineup_window=True)
        self.assertLess(lineup_odds, normal_odds)

        # 血月 All-in 以名單階段有效基底做 2.20x 淨利放大，且忽略 P08
        with patch.object(betting, "is_blood_moon_active", return_value=True):
            blood_allin_with_p08 = betting.get_locked_odds(
                2.50, is_fever_time=True, is_all_in=True, is_p08_boosted=True, is_lineup_window=True
            )
            blood_allin_no_p08 = betting.get_locked_odds(
                2.50, is_fever_time=True, is_all_in=True, is_p08_boosted=False, is_lineup_window=True
            )
        self.assertEqual(blood_allin_with_p08, blood_allin_no_p08)
        self.assertEqual(blood_allin_no_p08, round(1.0 + (lineup_odds - 1.0) * 2.20, 2))

    def test_weekly_reset_anchor_utc_hkt_boundary(self):
        # 週一 06:59:59 HKT (UTC 週日 22:59:59) -> 應歸屬上週一 07:00 HKT
        before_cutoff_hkt = datetime(2026, 12, 14, 6, 59, 59, tzinfo=props.HKT)
        with patch("backend.routers.props.datetime") as mock_dt:
            mock_dt.now.return_value = before_cutoff_hkt
            anchor_before = props.get_weekly_reset_anchor_utc()
        self.assertEqual(anchor_before, datetime(2026, 12, 6, 23, 0, 0, tzinfo=timezone.utc))

        # 週一 07:00:00 HKT (UTC 週日 23:00:00) -> 應切換為本週一 07:00 HKT
        at_cutoff_hkt = datetime(2026, 12, 14, 7, 0, 0, tzinfo=props.HKT)
        with patch("backend.routers.props.datetime") as mock_dt:
            mock_dt.now.return_value = at_cutoff_hkt
            anchor_at = props.get_weekly_reset_anchor_utc()
        self.assertEqual(anchor_at, datetime(2026, 12, 13, 23, 0, 0, tzinfo=timezone.utc))


class TestDiagnosticsAndAlerting(unittest.IsolatedAsyncioTestCase):
    """P2.5-A & F：設定格式健檢、線上診斷端點與 Discord 告警測試"""

    def test_inspect_env_config_detects_whitespace_and_leading_equals_without_leaking_secrets(self):
        fake_env = {
            "ENV": "production",
            "SUPABASE_URL": " https://example.supabase.co ",
            "SUPABASE_KEY": "=sb_secret_super_sensitive",
            "UAT_MASTER_PIN": "9999",
            "CRON_SECRET": "custom-cron-secret",
            "ODDS_API_KEY": "secret-odds-key-123",
            "API_FOOTBALL_KEY": "secret-fb-key-456",
        }
        with patch.dict(os.environ, fake_env, clear=True):
            report = dependencies.inspect_env_config()

        self.assertFalse(report["ok"])
        self.assertTrue(report["variables"]["SUPABASE_URL"]["has_surrounding_whitespace"])
        self.assertTrue(report["variables"]["SUPABASE_KEY"]["has_leading_equals"])
        serialized = str(report)
        self.assertNotIn("sb_secret_super_sensitive", serialized)
        self.assertNotIn("secret-odds-key-123", serialized)
        self.assertNotIn("secret-fb-key-456", serialized)

    def test_diagnostics_endpoint_auth_and_output(self):
        client = TestClient(app)

        unauthorized = client.get("/api/internal/diagnostics", headers={"x-cron-secret": "wrong-secret"})
        self.assertEqual(unauthorized.status_code, 401)

        fake_sb = FakeSupabase({
            "System_State": [{"id": 1, "fever_count": 3, "blood_moon_expires_at": None}],
        })
        clean_env = {
            "ENV": "production",
            "SUPABASE_URL": "https://example.supabase.co",
            "SUPABASE_KEY": "valid-supabase-key",
            "UAT_MASTER_PIN": "4321",
            "CRON_SECRET": internal.CRON_SECRET,
            "ODDS_API_KEY": "valid-odds",
            "API_FOOTBALL_KEY": "valid-fb",
        }

        async def mock_get(url, headers=None, params=None):
            if "api-sports.io/status" in url:
                return _FakeHttpResponse(200, {
                    "errors": [],
                    "response": {"requests": {"current": 12, "limit_day": 100}},
                })
            if "the-odds-api.com/v4/sports" in url:
                return _FakeHttpResponse(
                    200,
                    [{"key": "soccer_epl"}],
                    headers={"x-requests-remaining": "480", "x-requests-used": "20"},
                )
            raise AssertionError(f"Unexpected URL: {url}")

        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.get.side_effect = mock_get

        patches = _patch_supabase_everywhere(fake_sb)
        with patches[0], patches[1], patches[2], patches[3], \
             patch.dict(os.environ, clean_env, clear=True), \
             patch("backend.routers.internal.httpx.AsyncClient", return_value=mock_client):
            resp = client.get("/api/internal/diagnostics", headers={"x-cron-secret": internal.CRON_SECRET})

        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["status"], "ok")
        self.assertTrue(body["config"]["ok"])
        self.assertTrue(body["supabase"]["ok"])
        self.assertEqual(body["api_football"]["requests_current"], 12)
        self.assertEqual(body["odds_api"]["requests_remaining"], "480")

    def test_diagnostics_ok_when_api_football_disabled(self):
        client = TestClient(app)
        fake_sb = FakeSupabase({
            "System_State": [{"id": 1, "fever_count": 1, "blood_moon_expires_at": None}],
        })
        env_no_fb = {
            "ENV": "production",
            "SUPABASE_URL": "https://example.supabase.co",
            "SUPABASE_KEY": "valid-supabase-key",
            "UAT_MASTER_PIN": "4321",
            "CRON_SECRET": internal.CRON_SECRET,
            "ODDS_API_KEY": "valid-odds",
        }

        async def mock_get(url, headers=None, params=None):
            if "the-odds-api.com/v4/sports" in url:
                return _FakeHttpResponse(
                    200,
                    [{"key": "soccer_epl"}],
                    headers={"x-requests-remaining": "302", "x-requests-used": "198"},
                )
            raise AssertionError(f"Unexpected URL: {url}")

        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.get.side_effect = mock_get

        patches = _patch_supabase_everywhere(fake_sb)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], \
             patch.dict(os.environ, env_no_fb, clear=True), \
             patch.object(internal, "API_FOOTBALL_KEY", ""), \
             patch("backend.routers.internal.httpx.AsyncClient", return_value=mock_client):
            resp = client.get("/api/internal/diagnostics", headers={"x-cron-secret": internal.CRON_SECRET})

        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["status"], "ok")
        self.assertTrue(body["api_football"]["ok"])
        self.assertFalse(body["api_football"]["configured"])
        self.assertEqual(body["api_football"]["status"], "disabled")

    async def test_daily_settlement_alert_webhook_behavior(self):
        # 1. Clean run -> no alert
        clean_summary = {
            "settlement": {
                "candidates": 0,
                "settled_events": 0,
                "settled_bets": 0,
                "unresolved_event_ids": [],
                "api_football_fixtures": 0,
                "odds_api_fallback_used": False,
            },
            "new_matches_opened": 2,
            "blood_moon_active": False,
            "error": None,
        }
        with patch.object(internal, "run_settlement_engine", AsyncMock(return_value=clean_summary)), \
             patch.object(internal, "send_alert_webhook", AsyncMock(return_value=True)) as mock_alert:
            res_clean = await internal.execute_daily_settlement(x_cron_secret=internal.CRON_SECRET)
        self.assertEqual(res_clean["status"], "success")
        self.assertFalse(res_clean["alert_sent"])
        mock_alert.assert_not_awaited()

        # 2. Fatal error -> sends alert
        err_summary = {
            "settlement": None,
            "new_matches_opened": 0,
            "blood_moon_active": False,
            "error": "Database connection lost",
        }
        with patch.object(internal, "run_settlement_engine", AsyncMock(return_value=err_summary)), \
             patch.object(internal, "send_alert_webhook", AsyncMock(return_value=True)) as mock_alert:
            res_err = await internal.execute_daily_settlement(x_cron_secret=internal.CRON_SECRET)
        self.assertEqual(res_err["status"], "error")
        self.assertTrue(res_err["alert_sent"])
        mock_alert.assert_awaited_once()

        # 3. Direct send_alert_webhook posts Discord embed when ALERT_WEBHOOK_URL is set
        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.post.return_value = _FakeHttpResponse(204)
        with patch.dict(os.environ, {"ALERT_WEBHOOK_URL": "https://discord.com/api/webhooks/test/abc"}), \
             patch("backend.routers.internal.httpx.AsyncClient", return_value=mock_client):
            sent = await internal.send_alert_webhook("Test Alert", "Something broke", [{"name": "E", "value": "1"}])
        self.assertTrue(sent)
        mock_client.post.assert_awaited_once()


class TestLaunchBoundaryFixes(unittest.IsolatedAsyncioTestCase):
    """Comprehensive tests for all pre-launch boundary, security, and concurrency fixes."""

    async def test_hmac_agent_token_and_treasury_blocked(self):
        valid_token = dependencies.issue_agent_token("user_abc")
        ctx = await dependencies.get_current_user(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials=valid_token)
        )
        self.assertEqual(ctx.id, "user_abc")

        # Unsigned legacy token rejected
        with self.assertRaises(HTTPException) as cm1:
            await dependencies.get_current_user(
                HTTPAuthorizationCredentials(scheme="Bearer", credentials="AGENT_TOKEN::MASTERMIND_UAT_001")
            )
        self.assertEqual(cm1.exception.status_code, 401)

        # Tampered signature rejected
        with self.assertRaises(HTTPException) as cm2:
            await dependencies.get_current_user(
                HTTPAuthorizationCredentials(scheme="Bearer", credentials=valid_token[:-2] + "ff")
            )
        self.assertEqual(cm2.exception.status_code, 401)

        # Signed TREASURY token explicitly rejected
        treasury_tok = dependencies.issue_agent_token("TREASURY")
        with self.assertRaises(HTTPException) as cm3:
            await dependencies.get_current_user(
                HTTPAuthorizationCredentials(scheme="Bearer", credentials=treasury_tok)
            )
        self.assertEqual(cm3.exception.status_code, 401)

    async def test_p01_and_p09_require_activation_before_kickoff(self):
        now_utc = datetime.now(timezone.utc)
        kickoff_dt = now_utc - timedelta(hours=2)
        kickoff_ts = int(kickoff_dt.timestamp())

        fake_sb = FakeSupabase({
            "Events": [{"event_id": 501, "title": "[EPL] A vs B", "commence_time": kickoff_ts, "status": 0}],
            "Bets": [
                {"bet_id": 1, "event_id": 501, "app_uuid": "winner", "choice": "A", "amount": 1000, "locked_odds": 2.0, "status": 0},
            ],
            "Users": [
                {
                    "app_uuid": "winner",
                    "user_id": "winner",
                    "bank": 0,
                    "daily_lvl": 10,  # tax rate > 0
                    "active_buffs": {
                        # Activated 1 hour AFTER kickoff -> must NOT shield this match
                        "tax_free_started_at": (kickoff_dt + timedelta(hours=1)).isoformat(),
                        "tax_free_until": (now_utc + timedelta(hours=22)).isoformat(),
                    },
                },
                {"app_uuid": "leecher", "user_id": "leecher", "bank": 0, "daily_lvl": 1, "active_buffs": {}},
                {"app_uuid": ledger.TREASURY_UUID, "user_id": ledger.TREASURY_UUID, "bank": 0, "daily_lvl": 99},
            ],
            "Active_Effects": [
                {
                    "effect_id": 1,
                    "effect_type": "P01_LEECH",
                    "owner_uuid": "leecher",
                    "target_uuid": "winner",
                    "rate": 0.40,
                    "status": 0,
                    # Activated 1 hour AFTER kickoff (expires_at = activated + 24h) -> must NOT apply
                    "expires_at": (kickoff_dt + timedelta(hours=25)).isoformat(),
                }
            ],
            "System_State": [{"id": 1, "fever_count": 1, "blood_moon_expires_at": None}],
            "Transactions": [],
        })

        patches = _patch_supabase_everywhere(fake_sb)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6]:
            await internal.settle_single_event_by_choice(501, "A")

        # Post-kickoff leech skipped, post-kickoff tax shield skipped
        self.assertEqual(fake_sb.tables["Users"][1]["bank"], 0)
        self.assertGreater(fake_sb.tables["Users"][2]["bank"], 0)
        self.assertLess(fake_sb.tables["Users"][0]["bank"], 2000)

        # Now verify pre-kickoff P01 & P09 DO apply
        fake_sb2 = copy.deepcopy(fake_sb)
        fake_sb2.tables["Events"][0]["status"] = 0
        fake_sb2.tables["Bets"][0]["status"] = 0
        fake_sb2.tables["Users"][0]["bank"] = 0
        fake_sb2.tables["Users"][1]["bank"] = 0
        fake_sb2.tables["Users"][2]["bank"] = 0
        fake_sb2.tables["Transactions"] = []
        fake_sb2.tables["Users"][0]["active_buffs"]["tax_free_started_at"] = (kickoff_dt - timedelta(hours=1)).isoformat()
        fake_sb2.tables["Active_Effects"][0]["expires_at"] = (kickoff_dt + timedelta(hours=23)).isoformat()

        patches2 = _patch_supabase_everywhere(fake_sb2)
        with patches2[0], patches2[1], patches2[2], patches2[3], patches2[4], patches2[5], patches2[6]:
            await internal.settle_single_event_by_choice(501, "A")

        self.assertEqual(fake_sb2.tables["Users"][1]["bank"], 800)   # 40% of 2000
        self.assertEqual(fake_sb2.tables["Users"][2]["bank"], 0)     # shielded!
        self.assertEqual(fake_sb2.tables["Users"][0]["bank"], 1200)  # 2000 - 800

    async def test_p07_before_and_after_daily_claim_prevents_reset_and_double_claim(self):
        today_hkt = datetime.now(props.HKT).strftime("%Y-%m-%d")
        old_date = (datetime.now(props.HKT).date() - timedelta(days=5)).strftime("%Y-%m-%d")

        # Case A: P07 used BEFORE daily claim -> keeps streak 7 on claim, then blocks 2nd claim
        fake_sb = FakeSupabase({
            "Users": [
                {
                    "app_uuid": "u1",
                    "user_id": "u1",
                    "bank": 0,
                    "daily_lvl": 1,
                    "current_streak": 1,
                    "last_claim": old_date,
                    "rng_talents": dict(economy.DEFAULT_TALENTS),
                    "prop_probabilities": dict(props.DEFAULT_PROP_PROBS),
                    "inventory": [{"item_uid": "p07a", "prop_code": "P07", "tier": "weaker", "charges": 1}],
                    "active_buffs": dict(props.DEFAULT_ACTIVE_BUFFS),
                }
            ],
            "Bets": [],
            "Active_Effects": [],
            "Transactions": [],
        })
        patches = _patch_supabase_everywhere(fake_sb)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6]:
            ctx = dependencies.UserContext("u1")
            await props.use_prop_item(props.UsePropRequest(item_uid="p07a"), user=ctx)
            self.assertEqual(fake_sb.tables["Users"][0]["current_streak"], 7)
            self.assertEqual(fake_sb.tables["Users"][0]["active_buffs"]["p07_ignited_on"], today_hkt)

            from fastapi import BackgroundTasks
            claim_res = await economy.daily_claim(BackgroundTasks(), user=ctx)
            self.assertEqual(claim_res["streak"], 7)
            self.assertEqual(fake_sb.tables["Users"][0]["last_claim"], today_hkt)

            # Second claim on same day MUST fail with 400
            with self.assertRaises(HTTPException) as cm:
                await economy.daily_claim(BackgroundTasks(), user=ctx)
            self.assertEqual(cm.exception.status_code, 400)

        # Case B: daily claim FIRST, then P07 -> streak becomes 7, still cannot claim again today
        fake_sb2 = FakeSupabase({
            "Users": [
                {
                    "app_uuid": "u2",
                    "user_id": "u2",
                    "bank": 0,
                    "daily_lvl": 1,
                    "current_streak": 1,
                    "last_claim": today_hkt,
                    "rng_talents": dict(economy.DEFAULT_TALENTS),
                    "prop_probabilities": dict(props.DEFAULT_PROP_PROBS),
                    "inventory": [{"item_uid": "p07b", "prop_code": "P07", "tier": "weaker", "charges": 1}],
                    "active_buffs": dict(props.DEFAULT_ACTIVE_BUFFS),
                }
            ],
            "Bets": [],
            "Active_Effects": [],
            "Transactions": [],
        })
        patches2 = _patch_supabase_everywhere(fake_sb2)
        with patches2[0], patches2[1], patches2[2], patches2[3], patches2[4], patches2[5], patches2[6]:
            ctx2 = dependencies.UserContext("u2")
            await props.use_prop_item(props.UsePropRequest(item_uid="p07b"), user=ctx2)
            self.assertEqual(fake_sb2.tables["Users"][0]["current_streak"], 7)
            with self.assertRaises(HTTPException) as cm2:
                from fastapi import BackgroundTasks
                await economy.daily_claim(BackgroundTasks(), user=ctx2)
            self.assertEqual(cm2.exception.status_code, 400)

    async def test_void_event_refunds_stakes_and_my_bets_keeps_pending_plus_3d(self):
        now_ts = int(time.time())
        fake_sb = FakeSupabase({
            "Events": [
                {"event_id": 1, "title": "[EPL] Void Match", "commence_time": now_ts - 8000, "status": 0},
                {"event_id": 2, "title": "[EPL] Old Settled", "commence_time": now_ts - (5 * 86400), "status": 2},
                {"event_id": 3, "title": "[EPL] Recent Settled", "commence_time": now_ts - 86400, "status": 2},
            ],
            "Bets": [
                {"bet_id": 1, "event_id": 1, "app_uuid": "p1", "choice": "A", "amount": 500, "locked_odds": 2.0, "status": 0},
                {"bet_id": 2, "event_id": 2, "app_uuid": "p1", "choice": "A", "amount": 100, "locked_odds": 2.0, "status": -1},
                {"bet_id": 3, "event_id": 3, "app_uuid": "p1", "choice": "A", "amount": 200, "locked_odds": 2.0, "status": 1},
            ],
            "Users": [
                {"app_uuid": "p1", "user_id": "p1", "bank": 1000, "daily_lvl": 1, "active_buffs": {}},
            ],
            "Transactions": [],
        })
        # Add 11 pending bets to confirm limit > 10 works
        for bid in range(4, 15):
            fake_sb.tables["Events"].append({"event_id": bid, "title": f"[EPL] Open {bid}", "commence_time": now_ts + 7200, "status": 0})
            fake_sb.tables["Bets"].append({"bet_id": bid, "event_id": bid, "app_uuid": "p1", "choice": "A", "amount": 50, "locked_odds": 1.8, "status": 0})

        patches = _patch_supabase_everywhere(fake_sb)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6]:
            void_res = await internal._execute_void_by_event_id(1)
            self.assertEqual(void_res["refunded_bets"], 1)
            self.assertEqual(fake_sb.tables["Users"][0]["bank"], 1500)
            self.assertEqual(fake_sb.tables["Events"][0]["status"], -1)
            self.assertEqual(fake_sb.tables["Bets"][0]["status"], -2)

            my_bets = await betting.get_my_bets(user=dependencies.UserContext("p1"))

        ids = [int(b["id"]) for b in my_bets]
        # Newest first
        self.assertEqual(ids, sorted(ids, reverse=True))
        # Old 5-day-ago bet #2 excluded; voided #1, recent #3, and all 11 pending (#4..#14) included
        self.assertNotIn(2, ids)
        self.assertIn(1, ids)
        self.assertIn(3, ids)
        for bid in range(4, 15):
            self.assertIn(bid, ids)
        void_entry = next(b for b in my_bets if int(b["id"]) == 1)
        self.assertEqual(void_entry["status"], "void")
        self.assertEqual(void_entry["net"], 0)

    async def test_p10_survives_rename_and_p06_preserves_surplus_and_case_insensitive_names(self):
        ev_commence = int(time.time()) + 7200
        fake_sb = FakeSupabase({
            "Users": [
                {
                    "app_uuid": "spy_owner",
                    "user_id": "spy_owner",
                    "username": "SpyGuy",
                    "bank": 0,
                    "daily_lvl": 1,
                    "talent_points": 0,
                    "prop_points": 0,
                    "current_streak": 0,
                    "inventory": [
                        {"item_uid": "p10_1", "prop_code": "P10", "tier": "weaker", "charges": 1, "spied_targets": [], "spied_target_uuids": [], "expires_at_0700": None},
                        # 7 Greater P06 coupons = 112% discount; 1 extra must survive!
                        *[{"item_uid": f"c{i}", "prop_code": "P06", "tier": "greater", "charges": 1} for i in range(8)],
                    ],
                    "active_buffs": dict(props.DEFAULT_ACTIVE_BUFFS),
                    "prop_probabilities": dict(props.DEFAULT_PROP_PROBS),
                },
                {
                    "app_uuid": "target_1",
                    "user_id": "target_1",
                    "username": "Arsenal",
                    "bank": 5000,
                    "daily_lvl": 2,
                    "inventory": [],
                    "active_buffs": dict(props.DEFAULT_ACTIVE_BUFFS),
                },
            ],
            "Bets": [{"bet_id": 99, "event_id": 77, "app_uuid": "target_1", "choice": "A", "amount": 500, "locked_odds": 2.0, "status": 0}],
            "Events": [{"event_id": 77, "title": "[EPL] Arsenal vs Spurs", "status": 0, "commence_time": ev_commence}],
            "Active_Effects": [],
            "Transactions": [],
        })

        patches = _patch_supabase_everywhere(fake_sb)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6]:
            # Case-insensitive duplicate username blocked
            self.assertTrue(auth.is_username_taken("arsenal"))
            with self.assertRaises(HTTPException):
                await props.update_username(props.UpdateUsernameRequest(new_username="ARSENAL"), user=dependencies.UserContext("spy_owner"))

            # Lock P10 on "Arsenal", then target renames to "Gunners"
            r1 = await props.use_prop_item(props.UsePropRequest(item_uid="p10_1", target_username="Arsenal"), user=dependencies.UserContext("spy_owner"))
            self.assertEqual(r1["result"]["target_username"], "Arsenal")
            await props.update_username(props.UpdateUsernameRequest(new_username="Gunners"), user=dependencies.UserContext("target_1"))

            # Re-watch P10 using OLD name still resolves to "Gunners" without 404
            r2 = await props.use_prop_item(props.UsePropRequest(item_uid="p10_1", target_username="Arsenal"), user=dependencies.UserContext("spy_owner"))
            self.assertEqual(r2["result"]["target_username"], "Gunners")
            self.assertEqual(len(r2["result"]["target_active_bets"]), 1)
            spied_bet = r2["result"]["target_active_bets"][0]
            self.assertEqual(spied_bet["event_title"], "[EPL] Arsenal vs Spurs")
            self.assertEqual(spied_bet["event_status"], 0)
            self.assertEqual(spied_bet["commence_time"], ev_commence)

            # P06 upgrade consumes 7 coupons (112% -> capped 100%, $0 cost) and keeps the 8th coupon!
            up_res = await economy.upgrade_vip(user=dependencies.UserContext("spy_owner"))
            self.assertEqual(up_res["final_cost_paid"], 0)
            self.assertEqual(up_res["discount_applied_pct"], 100)
            remaining_p06 = [i for i in fake_sb.tables["Users"][0]["inventory"] if i["prop_code"] == "P06"]
            self.assertEqual(len(remaining_p06), 1)

    async def test_bookmaker_fallback_loop_and_blood_moon_before_weekly_dividend(self):
        future_ts = int(time.time()) + 7200
        fake_sb = FakeSupabase({
            "Events": [],
            "Users": [
                {"app_uuid": ledger.TREASURY_UUID, "user_id": ledger.TREASURY_UUID, "bank": 10000, "daily_lvl": 99},
                {
                    "app_uuid": "p1",
                    "user_id": "p1",
                    "bank": 0,
                    "daily_lvl": 1,
                    "talent_points": 0,
                    "prop_points": 0,
                    "inventory": [],
                    "active_buffs": {},
                    "prop_probabilities": dict(props.DEFAULT_PROP_PROBS),
                },
            ],
            "System_State": [{"id": 1, "fever_count": 1, "blood_moon_expires_at": None, "force_blood_moon_next_day": False}],
            "Active_Effects": [],
            "Transactions": [],
        })

        async def mock_get(url, params=None):
            if "soccer_epl/odds" in url:
                return _FakeHttpResponse(200, [
                    {
                        "id": "bm_fallback_1",
                        "commence_time": future_ts,
                        "home_team": "Arsenal",
                        "away_team": "Chelsea",
                        "bookmakers": [
                            # Incomplete bookmaker (missing Draw)
                            {"markets": [{"key": "h2h", "outcomes": [{"name": "Arsenal", "price": 1.8}, {"name": "Chelsea", "price": 4.2}]}]},
                            # Complete bookmaker
                            {"markets": [{"key": "h2h", "outcomes": [{"name": "Arsenal", "price": 1.85}, {"name": "Draw", "price": 3.6}, {"name": "Chelsea", "price": 4.1}]}]},
                        ],
                    }
                ])
            return _FakeHttpResponse(200, [])

        mock_client = AsyncMock()
        mock_client.__aenter__.return_value = mock_client
        mock_client.get.side_effect = mock_get

        patches = _patch_supabase_everywhere(fake_sb)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], \
             patch.object(internal, "ODDS_API_KEY", "test-key"), \
             patch("backend.routers.internal.httpx.AsyncClient", return_value=mock_client):
            opened = await internal.fetch_and_open_matches()
        self.assertEqual(opened, 1)
        self.assertEqual(fake_sb.tables["Events"][0]["odds_b"], 3.6)

        # Ensure Treasury exactly hits Blood Moon threshold (10,000) and weekly payout runs AFTER ignition
        for i in range(2, 7):
            fake_sb.tables["Events"].append({"event_id": i, "title": f"[EPL] T{i} vs T{i+1}", "status": 0, "commence_time": future_ts})

        tuesday_utc = datetime(2026, 12, 15, 0, 0, 0, tzinfo=timezone.utc)
        anchor_mon = datetime(2026, 12, 13, 23, 0, 0, tzinfo=timezone.utc)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], \
             patch.object(internal, "process_matured_vaults", AsyncMock()), \
             patch.object(internal, "fetch_and_open_matches", AsyncMock(return_value=0)), \
             patch.object(internal, "get_weekly_reset_anchor_utc", return_value=anchor_mon), \
             patch.object(internal, "compute_cycle_settled_betting_net", return_value={"p1": 5000}), \
             patch("backend.routers.internal.datetime") as mock_dt, \
             patch("backend.utils.ledger.datetime") as mock_ledger_dt:
            mock_dt.now.return_value = tuesday_utc
            mock_dt.fromisoformat.side_effect = datetime.fromisoformat
            mock_ledger_dt.now.return_value = tuesday_utc
            mock_ledger_dt.fromisoformat.side_effect = datetime.fromisoformat
            summary = await internal.run_settlement_engine()

        # Blood Moon ignited on Tuesday catch-up AND weekly reward paid out!
        self.assertTrue(summary["blood_moon_active"])
        tx_types = [t["tx_type"] for t in fake_sb.tables["Transactions"]]
        self.assertIn("blood_moon_burn", tx_types)
        self.assertIn("weekly_podium_reward", tx_types)

    async def test_blood_moon_manual_full_bank_bet_triggers_all_in_crit(self):
        future_ts = int(time.time()) + 7200
        future_iso = (datetime.now(timezone.utc) + timedelta(hours=12)).isoformat()
        fake_sb = FakeSupabase({
            "Events": [
                {
                    "event_id": 701,
                    "title": "[EPL] Arsenal vs Liverpool",
                    "commence_time": future_ts,
                    "odds_a": 2.50,
                    "odds_b": 3.20,
                    "odds_c": 2.90,
                    "status": 0,
                }
            ],
            "Bets": [],
            "Users": [
                {"app_uuid": "bm_full", "user_id": "bm_full", "bank": 1000, "daily_lvl": 1, "active_buffs": {}},
                {"app_uuid": "bm_part", "user_id": "bm_part", "bank": 1000, "daily_lvl": 1, "active_buffs": {}},
            ],
            "Active_Effects": [],
            "System_State": [{"id": 1, "fever_count": 2, "blood_moon_expires_at": future_iso}],
            "Transactions": [],
        })

        base_odds = betting.get_standard_odds(2.50, is_p08_boosted=False, is_lineup_window=False)
        crit_odds = round(1.0 + (base_odds - 1.0) * 2.20, 2)

        patches = _patch_supabase_everywhere(fake_sb)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6]:
            # Manual full-bank bet (is_all_in=False) still triggers Blood Moon 2.2x All-in crit
            res_full = await betting.place_bet(
                betting.PlaceBetRequest(event_id=701, choice="A", amount=1000, is_all_in=False),
                user=dependencies.UserContext("bm_full"),
            )
            self.assertTrue(res_full["blood_moon_all_in_boost"])
            self.assertEqual(res_full["locked_odds"], crit_odds)

            # Partial bet (amount < bank, is_all_in=False) uses standard odds
            res_part = await betting.place_bet(
                betting.PlaceBetRequest(event_id=701, choice="A", amount=500, is_all_in=False),
                user=dependencies.UserContext("bm_part"),
            )
            self.assertFalse(res_part["blood_moon_all_in_boost"])
            self.assertEqual(res_part["locked_odds"], base_odds)

            # Explicit is_all_in=True with amount < remaining bank still raises 400
            with self.assertRaises(HTTPException) as cm:
                await betting.place_bet(
                    betting.PlaceBetRequest(event_id=701, choice="A", amount=100, is_all_in=True),
                    user=dependencies.UserContext("bm_part"),
                )
            self.assertEqual(cm.exception.status_code, 400)

    async def test_p08_excludes_mystery_locked_and_allows_manual_bets(self):
        future_ts = int(time.time()) + 7200
        fake_sb = FakeSupabase({
            "Events": [
                {"event_id": 801, "title": "[EPL] Manual Bet Match", "commence_time": future_ts, "status": 0},
                {"event_id": 802, "title": "[EPL] Mystery Locked Match", "commence_time": future_ts, "status": 0},
            ],
            "Bets": [
                {"bet_id": 1, "event_id": 801, "app_uuid": "u_p08", "choice": "A", "amount": 200, "locked_odds": 2.0, "status": 0, "is_mystery_box": False},
                {"bet_id": 2, "event_id": 802, "app_uuid": "u_p08", "choice": "B", "amount": 500, "locked_odds": 3.5, "status": 0, "is_mystery_box": True},
            ],
            "Users": [
                {
                    "app_uuid": "u_p08",
                    "user_id": "u_p08",
                    "username": "P08Tester",
                    "bank": 5000,
                    "daily_lvl": 5,
                    "current_streak": 0,
                    "inventory": [
                        {"item_uid": "w1", "prop_code": "P08", "tier": "weaker", "charges": 1},
                        {"item_uid": "w2", "prop_code": "P08", "tier": "weaker", "charges": 1},
                        {"item_uid": "g1", "prop_code": "P08", "tier": "greater", "charges": 1},
                    ],
                    "active_buffs": dict(props.DEFAULT_ACTIVE_BUFFS),
                    "prop_probabilities": dict(props.DEFAULT_PROP_PROBS),
                }
            ],
            "Active_Effects": [],
            "System_State": [{"id": 1, "fever_count": 1, "blood_moon_expires_at": None}],
            "Transactions": [],
        })

        ctx = dependencies.UserContext("u_p08")
        patches = _patch_supabase_everywhere(fake_sb)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6]:
            # Greater P08 targeting mystery-locked 802 -> 400 and item NOT consumed
            with self.assertRaises(HTTPException) as cm_g_lock:
                await props.use_prop_item(props.UsePropRequest(item_uid="g1", event_id=802), user=ctx)
            self.assertEqual(cm_g_lock.exception.status_code, 400)
            remaining_uids = [i["item_uid"] for i in fake_sb.tables["Users"][0]["inventory"]]
            self.assertIn("g1", remaining_uids)

            # Weaker P08 #1 must pick 801 (manual-bet match remains eligible; mystery-locked 802 is excluded)
            r_w1 = await props.use_prop_item(props.UsePropRequest(item_uid="w1"), user=ctx)
            self.assertEqual(r_w1["result"]["boosted_event_id"], "801")

            # Weaker P08 #2 now only has mystery-locked 802 -> 400 and item NOT consumed
            with self.assertRaises(HTTPException) as cm_w2:
                await props.use_prop_item(props.UsePropRequest(item_uid="w2"), user=ctx)
            self.assertEqual(cm_w2.exception.status_code, 400)
            remaining_uids = [i["item_uid"] for i in fake_sb.tables["Users"][0]["inventory"]]
            self.assertIn("w2", remaining_uids)

            # Add manual-bet E803 and verify Greater P08 allows boosting it and consumes g1
            fake_sb.tables["Events"].append({"event_id": 803, "title": "[EPL] Another Manual Bet", "commence_time": future_ts, "status": 0})
            fake_sb.tables["Bets"].append({"bet_id": 3, "event_id": 803, "app_uuid": "u_p08", "choice": "C", "amount": 300, "locked_odds": 2.8, "status": 0, "is_mystery_box": False})
            r_g1 = await props.use_prop_item(props.UsePropRequest(item_uid="g1", event_id=803), user=ctx)
            self.assertEqual(r_g1["result"]["boosted_event_id"], "803")
            boosted = fake_sb.tables["Users"][0]["active_buffs"]["boosted_matches"]
            self.assertIn(801, boosted)
            self.assertIn(803, boosted)
            remaining_uids = [i["item_uid"] for i in fake_sb.tables["Users"][0]["inventory"]]
            self.assertNotIn("g1", remaining_uids)
            self.assertIn("w2", remaining_uids)

    async def test_mystery_box_excludes_p08_boosted_matches(self):
        future_ts = int(time.time()) + 7200
        fake_sb = FakeSupabase({
            "Events": [
                {"event_id": 901, "title": "[EPL] Boosted Match", "commence_time": future_ts, "odds_a": 2.0, "odds_b": 3.2, "odds_c": 3.5, "status": 0},
                {"event_id": 902, "title": "[EPL] Clean Match", "commence_time": future_ts, "odds_a": 2.2, "odds_b": 3.1, "odds_c": 3.3, "status": 0},
            ],
            "Bets": [],
            "Users": [
                {
                    "app_uuid": "u_mb",
                    "user_id": "u_mb",
                    "bank": 100000,
                    "daily_lvl": 5,
                    "current_streak": 0,
                    "daily_mystery_count": 0,
                    "active_buffs": {**props.DEFAULT_ACTIVE_BUFFS, "boosted_matches": [901]},
                }
            ],
            "Active_Effects": [],
            "System_State": [{"id": 1, "fever_count": 1, "blood_moon_expires_at": None}],
            "Transactions": [],
        })

        ctx = dependencies.UserContext("u_mb")
        patches = _patch_supabase_everywhere(fake_sb)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6]:
            # Must skip P08-boosted 901 and pick 902 with unboosted base_odds
            res = await betting.mystery_box(user=ctx)
            self.assertEqual(res["event_id"], "902")
            self.assertFalse(res["p08_boost_applied"])
            raw_choice_odds = {"A": 2.2, "B": 3.1, "C": 3.3}[res["choice"]]
            expected_base = betting.get_standard_odds(raw_choice_odds, is_p08_boosted=False)
            self.assertEqual(res["base_odds"], expected_base)
            bank_after_first = fake_sb.tables["Users"][0]["bank"]

            # Second attempt fails because only P08-boosted 901 remains unbet; bank untouched
            fake_sb.tables["Users"][0]["daily_lvl"] = 6  # allow 2nd daily mystery box quota
            with self.assertRaises(HTTPException) as cm:
                await betting.mystery_box(user=ctx)
            self.assertEqual(cm.exception.status_code, 403)
            self.assertIn("P08", cm.exception.detail)
            self.assertEqual(fake_sb.tables["Users"][0]["bank"], bank_after_first)

    async def test_final_score_saved_on_settlement_exposed_in_my_bets_and_cleared_on_revert(self):
        now_ts = int(time.time())
        fake_sb = FakeSupabase({
            "Events": [
                {
                    "event_id": 950,
                    "title": "[EPL] Arsenal vs Wolves",
                    "commence_time": now_ts - 7200,
                    "status": 0,
                    "creator_id": "odds_evt_950",
                }
            ],
            "Bets": [
                {
                    "bet_id": 9501,
                    "event_id": 950,
                    "app_uuid": "u_score",
                    "choice": "A",
                    "amount": 1000,
                    "locked_odds": 1.8,
                    "status": 0,
                }
            ],
            "Users": [
                {"app_uuid": "u_score", "user_id": "u_score", "bank": 2000, "daily_lvl": 1, "active_buffs": {}},
                {"app_uuid": ledger.TREASURY_UUID, "user_id": ledger.TREASURY_UUID, "bank": 0, "daily_lvl": 99},
            ],
            "Active_Effects": [],
            "System_State": [{"id": 1, "fever_count": 1, "blood_moon_expires_at": None}],
            "Transactions": [],
        })

        api_fixtures = [
            {
                "fixture": {"timestamp": now_ts - 7200, "status": {"short": "FT"}},
                "teams": {"home": {"name": "Arsenal"}, "away": {"name": "Wolves"}},
                "score": {"fulltime": {"home": 3, "away": 0}},
            }
        ]

        patches = _patch_supabase_everywhere(fake_sb)
        with patches[0], patches[1], patches[2], patches[3], patches[4], patches[5], patches[6], \
             patch.object(internal, "fetch_api_football_finished_fixtures", AsyncMock(return_value=api_fixtures)):
            summary = await internal.auto_settle_pending_events()
            self.assertEqual(summary["settled_events"], 1)
            self.assertEqual(fake_sb.tables["Events"][0]["final_score"], "3 - 0")

            my_bets = await betting.get_my_bets(user=dependencies.UserContext("u_score"))
            self.assertEqual(len(my_bets), 1)
            self.assertEqual(my_bets[0]["final_score"], "3 - 0")

            await internal._execute_revert_by_event_id(950)
            self.assertIsNone(fake_sb.tables["Events"][0]["final_score"])


if __name__ == "__main__":
    unittest.main()
