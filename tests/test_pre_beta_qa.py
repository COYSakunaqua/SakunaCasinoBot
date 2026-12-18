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
from backend.routers import betting, internal, props
from backend.utils import dependencies, ledger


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

    def eq(self, field: str, value):
        self._filters.append(lambda row: row.get(field) == value)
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
        with patches[0], patches[1], patches[2], patches[3], \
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
        with patches[0], patches[1], patches[2], patches[3], \
             patch.object(internal, "API_FOOTBALL_KEY", "timeout-key"), \
             patch.object(internal, "ODDS_API_KEY", "valid-odds-key"), \
             patch("backend.routers.internal.httpx.AsyncClient", return_value=mock_client), \
             redirect_stdout(buf):
            summary = await internal.auto_settle_pending_events()

        self.assertIn("失敗", buf.getvalue())
        self.assertTrue(summary["odds_api_fallback_used"])
        self.assertEqual(summary["settled_events"], 1)
        self.assertEqual(fake_sb.tables["Events"][0]["winning_choice"], "B")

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
        with patches[0], patches[1], patches[2], patches[3]:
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
        with patches[0], patches[1], patches[2], patches[3], \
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


if __name__ == "__main__":
    unittest.main()
