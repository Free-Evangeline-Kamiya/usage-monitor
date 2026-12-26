import json
import unittest
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from urllib.error import HTTPError

from usage_monitor.analytics.cost import summarize_monthly_costs
from usage_monitor.notifications.rules import NotificationRule, evaluate_rules
from usage_monitor.notifications.webhook import send_webhook


class CostTests(unittest.TestCase):
    def test_forecast(self):
        accounts = [{"id": "a", "currency": "JPY", "monthly_fee": "500"},
                    {"id": "b", "currency": "USD", "monthly_fee": "2.50"}]
        history = [{"account_id": account, "unit": unit, "kind": "cost",
                    "value": value, "observed_at": "2026-04-10T00:00:00Z"}
                   for account, unit, value in [("a", "JPY", "100"), ("b", "USD", "1.25")]]
        self.assertEqual(summarize_monthly_costs(accounts, history, 2026, 4, 10), {
            "JPY": dict(fixed="500", variable="100", total="600",
                        projected_variable="300", projected_total="800"),
            "USD": dict(fixed="2.50", variable="1.25", total="3.75",
                        projected_variable="3.75", projected_total="6.25"),
        })

    def test_only_current_cost_once(self):
        accounts = [dict(id=i, billing_source="shared", monthly_fee="10", currency="USD")
                    for i in ("a", "b")]
        history = [dict(account_id="a", kind=k, unit="USD", value="99", observed_at="2026-04-01")
                   for k in ("budget", "balance", "estimated_balance", "quota")]
        history += [dict(account_id=i, kind="cost", unit="USD", value=v, observed_at=d)
                    for i, v, d in [("a", "4", "2026-04-01"), ("b", "5", "2026-04-02"),
                                    ("a", "90", "2026-03-31"), ("b", "70", "2026-04-11")]]
        self.assertEqual(summarize_monthly_costs(accounts, history, 2026, 4, 10)["USD"]["total"], "15")


def snapshot(kind, value):
    return {"accounts": [{"id": "a", "metrics": [{"id": "m", "kind": kind, "value": value}]}]}


class RuleTests(unittest.TestCase):
    now = "2026-04-10T12:00:00Z"

    def test_recovery(self):
        rule = NotificationRule("r", "a", "m", "quota_recovered", Decimal("50"), 30)
        low, high = snapshot("quota", "49"), snapshot("quota", "50")
        events, state = evaluate_rules([rule], low, high, {}, self.now)
        self.assertEqual(events[0]["rule_id"], "r")
        self.assertFalse(evaluate_rules([rule], high, high, {}, self.now)[0])
        self.assertFalse(evaluate_rules([rule], low, high, state, "2026-04-10T12:10:00Z")[0])

    def test_balance_cooldown(self):
        rule = NotificationRule("b", "a", "m", "low_balance", Decimal("5"), 30)
        current = snapshot("balance", "5")
        initial = {}
        events, state = evaluate_rules([rule], None, current, initial, self.now)
        self.assertEqual(initial, {})
        self.assertEqual(len(events), 1)
        self.assertEqual(state, {"b": self.now})
        self.assertFalse(evaluate_rules([rule], None, current, state, "2026-04-10T12:15:00Z")[0])
        self.assertTrue(evaluate_rules([rule], None, current, state, "2026-04-10T12:31:00Z")[0])

    def test_low_quota(self):
        rule = NotificationRule("q", "a", "m", "low_quota", Decimal("10"))
        self.assertTrue(evaluate_rules([rule], None, snapshot("quota", "0"), {}, self.now)[0])


class WebhookTests(unittest.TestCase):
    def test_http_rejected(self):
        with self.assertRaises(ValueError):
            send_webhook("http://localhost/", {})
        with self.assertRaises(ValueError):
            send_webhook("http://example.com/", {}, allow_local_http=True)

    def test_post_and_redirect(self):
        received = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                received.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                if self.path == "/redirect":
                    self.send_response(302)
                    self.send_header("Location", "/")
                else:
                    self.send_response(204)
                self.end_headers()

        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = Thread(target=server.serve_forever)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}"
                event = {"rule_id": "q"}
                self.assertEqual(send_webhook(url, event, allow_local_http=True), 204)
                self.assertEqual(received, [event])
                with self.assertRaises(HTTPError) as error:
                    send_webhook(url + "/redirect", event, allow_local_http=True)
                self.assertEqual(error.exception.code, 302)
            finally:
                server.shutdown()
                thread.join()
