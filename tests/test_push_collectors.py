import json
import unittest
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from collectors import antigravity_push, codex_push, push_client


NOW = "2026-01-01T00:00:00Z"


class PushCollectorsTest(unittest.TestCase):
    def test_utc(self):
        for value in (1767225600, 1767225600.0, Decimal("1767225600")):
            self.assertEqual(push_client.utc(value), NOW)
        with self.assertRaises(TypeError):
            push_client.utc(True)
        with self.assertRaises(ValueError):
            push_client.utc("2026-01-01T00:00:00")

    def test_legacy(self):
        window = {"remaining_percent": 42, "resets_at": NOW}
        metrics = codex_push.convert({"observed_at": NOW, "five_hour": window, "weekly": window})
        self.assertEqual([(m["id"], m["value"]) for m in metrics], [("short", 42), ("weekly", 42)])
        model, = antigravity_push.convert({"observed_at": NOW, "models": {"m": window}})
        self.assertEqual(model, push_client.quota("m", "m", window, NOW))

    def test_codex(self):
        limits = {"primary": {"used_percent": 10, "resets_at": 1767225600},
                  "secondary": {"used_percent": 20, "resets_in_seconds": 60}}
        short, weekly = codex_push.convert({"timestamp": NOW, "payload": {"rate_limits": limits}})
        self.assertEqual((short["value"], short["resets_at"]), (90, NOW))
        self.assertEqual(weekly["resets_at"], "2026-01-01T00:01:00Z")
        limits["secondary"] = None
        self.assertEqual(codex_push.convert({"observed_at": NOW, "rate_limits": limits}), [short])
        self.assertEqual(len(codex_push.convert(limits)), 1)

    def test_codex_pro_and_plus_windows(self):
        pro_limits = {"primary": {"used_percent": 5, "window_minutes": 10080, "resets_at": 1767225600},
                      "secondary": None}
        weekly_only, = codex_push.convert({"observed_at": NOW, "rate_limits": pro_limits})
        self.assertEqual((weekly_only["id"], weekly_only["label"], weekly_only["value"]),
                         ("weekly", "weekly", 95))
        plus_limits = {"primary": {"used_percent": 12, "window_minutes": 300, "resets_at": 1767225600},
                       "secondary": {"used_percent": 40, "window_minutes": 10080, "resets_at": 1767225600}}
        short, weekly = codex_push.convert({"observed_at": NOW, "rate_limits": plus_limits})
        self.assertEqual((short["id"], short["label"], short["value"]), ("short", "5時間枠", 88))
        self.assertEqual((weekly["id"], weekly["label"], weekly["value"]), ("weekly", "weekly", 60))

    def test_session(self):
        with TemporaryDirectory() as root:
            path = Path(root, "nested", "events.jsonl")
            path.parent.mkdir()
            with self.assertRaises(ValueError):
                codex_push.load_latest_codex_session(root)
            with path.open("w") as stream:
                for primary in ({"used_percent": 1}, {"used_percent": 2}, None):
                    payload = {"text": "private", "rate_limits": {"primary": primary, "plan": "private"}}
                    print(json.dumps({"timestamp": NOW, "payload": payload}), file=stream)
            self.assertEqual(codex_push.load_latest_codex_session(root),
                             {"observed_at": NOW, "rate_limits": {"primary": {"used_percent": 2}}})

    def test_agy(self):
        bucket = {"id": "b", "name": "short", "window": "5h", "remaining_fraction": 0.9544,
                  "reset_time": "1970-01-01T00:00:00Z"}
        data = {"groups": [{"displayName": "Model", "buckets": [bucket]}]}
        for source in (data, {"command": {"name": "usage", "data": data}}):
            metric, = antigravity_push.convert(source)
            self.assertEqual((metric["id"], metric["label"]), ("b", "Model 5h"))
            self.assertEqual(metric["value"], Decimal("95.44"))
            self.assertIsNone(metric["resets_at"])
            self.assertTrue(metric["observed_at"].endswith("Z"))

    def test_agy_live_group_name_and_rounding(self):
        data = {"command": {"name": "usage", "data": {"groups": [
            {"name": "Gemini Models", "buckets": [
                {"id": "gemini-weekly", "name": "Weekly Limit Remaining", "window": "weekly",
                 "remaining_fraction": Decimal("0.5440002083778381"), "reset_time": NOW},
                {"id": "gemini-5h", "name": "Five Hour Limit Remaining", "window": "5h",
                 "remaining_fraction": 1}
            ]}
        ]}}}
        five_h, weekly = antigravity_push.convert(data)
        self.assertEqual((five_h["id"], five_h["label"], five_h["value"], five_h["resets_at"]),
                         ("gemini-5h", "Gemini Models 5h", Decimal("100"), None))
        self.assertEqual((weekly["id"], weekly["label"], weekly["value"], weekly["resets_at"]),
                         ("gemini-weekly", "Gemini Models 1w", Decimal("54.40"), NOW))
