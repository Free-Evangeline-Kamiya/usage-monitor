import unittest
from unittest.mock import patch

from usage_monitor.collectors.providers.gemini_api import GeminiApiCollector
from usage_monitor.collectors.providers.muse_api import MuseApiCollector
from usage_monitor.collectors.providers.xai_api import XaiApiCollector


class ProviderAdapterTests(unittest.TestCase):
    @patch("usage_monitor.collectors.providers.xai_api.fetch_json")
    def test_xai_prepaid(self, fetch):
        total = {"val": "1234"}
        for data in ({"balance": {"total": total}}, {"total": total}):
            fetch.return_value = data
            metric, = XaiApiCollector().collect({"team_id": "team-1"}, None)
            self.assertEqual(fetch.call_args.args[0],
                             "https://management-api.x.ai/v1/billing/teams/team-1/prepaid/balance")
            self.assertEqual((metric.kind, metric.unit, metric.value), ("balance", "USD", "12.34"))

    def test_xai_invalid_team(self):
        for team in ("", "../other", "a/b", "a?b"):
            with self.assertRaises(ValueError):
                XaiApiCollector().collect({"team_id": team}, None)

    def test_gemini_budget(self):
        config = {"budget_usd": "10.10"}
        collector = GeminiApiCollector()
        budget, = collector.collect(config, None)
        self.assertEqual((budget.kind, budget.unit, budget.value), ("budget", "USD", "10.10"))
        budget, cost = collector.collect({**config, "spent_usd": "2.25"}, None)
        self.assertEqual(budget.value, "7.85")
        self.assertEqual((cost.kind, cost.unit, cost.value), ("cost", "USD", "2.25"))

    def test_muse_manual(self):
        config = {"metrics": [{"id": "wallet", "kind": "balance", "value": "9"}]}
        metric, = MuseApiCollector().collect(config, None)
        self.assertEqual((metric.id, metric.value), ("wallet", "9"))

    @patch("usage_monitor.collectors.rest_generic.fetch_json")
    def test_muse_balance(self, fetch):
        fetch.return_value = {"wallet": {"cents": 321}}
        config = {"url": "https://example.com", "balance_path": "wallet.cents", "scale": "0.01"}
        metric, = MuseApiCollector().collect(config, None)
        self.assertEqual((metric.kind, metric.unit, metric.value), ("balance", "USD", "3.21"))
