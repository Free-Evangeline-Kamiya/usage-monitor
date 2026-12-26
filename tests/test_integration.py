import json
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import closing
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from usage_monitor import collect
from usage_monitor.auth import create_token
from usage_monitor.db import Database
from usage_monitor.server import create_server
from usage_monitor.web.admin_ui import get_admin_html

RULES = "/api/v1/admin/notification-rules"
SUMMARY = "/api/v1/costs/summary"
METRIC = dict(id="usage", label="Usage", kind="cost", value="10", unit="USD",
              observed_at="2026-04-10T00:00:00Z")


class IntegrationTests(unittest.TestCase):
    def start(self, server):
        thread = threading.Thread(target=server.serve_forever, args=(0.01,))
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "usage.db"
        self.server = create_server(self.path, port=0, allow_local_http=True)
        self.start(self.server)
        self.db = Database(self.path)
        self.addCleanup(self.db.conn.close)
        self.tokens = {role: create_token(self.db.conn, role, role, "source" if role == "push" else None)["token"]
                       for role in ("admin", "read", "push")}

    def api(self, path, data=None, role="admin", status=200, method=None):
        headers = {"Authorization": "Bearer " + self.tokens[role]}
        with closing(HTTPConnection(*self.server.server_address, timeout=3)) as conn:
            conn.request(method or ("POST" if data else "GET"), path,
                         json.dumps(data) if data else None, headers)
            response = conn.getresponse()
            self.assertEqual(response.status, status)
            return json.loads(response.read())

    def account(self):
        self.api("/api/v1/admin/accounts", dict(id="a", name="A", enabled=True,
                 push_source_id="source", monthly_cost="20", billing_currency="USD"), status=201)

    def test_public_admin(self):
        for path in ("/", "/admin"):
            with closing(HTTPConnection(*self.server.server_address, timeout=3)) as conn:
                conn.request("GET", path)
                response = conn.getresponse()
                self.assertEqual(response.status, 200)
                self.assertEqual(response.getheader("Content-Type"), "text/html; charset=utf-8")
                self.assertEqual(response.read().decode(), get_admin_html())

    def test_push_costs(self):
        self.account()
        self.api("/api/v1/ingest/push", dict(account_id="a", metrics=[METRIC]), role="push")
        snapshot = self.api("/api/v1/snapshot", role="read")
        self.assertEqual(snapshot["accounts"][0]["metrics"], [METRIC])
        summary = self.api(SUMMARY + "?year=2026&month=4&as_of_day=10", role="read")
        self.assertEqual(summary["currencies"]["USD"], dict(
            fixed="20", variable="10", total="30", projected_variable="30", projected_total="50"))
        self.api(SUMMARY, role="push", status=403)

    def test_webhook(self):
        events = []

        class Receiver(BaseHTTPRequestHandler):
            def do_POST(self):
                events.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                self.send_response_only(204)
                self.end_headers()

        receiver = HTTPServer(("127.0.0.1", 0), Receiver)
        self.start(receiver)
        self.server.webhook_url = f"http://127.0.0.1:{receiver.server_port}/"
        self.account()
        self.api(RULES, role="read", status=403)
        rule = self.api(RULES, dict(id="low", account_id="a", metric_id="usage",
                                   rule_type="low_balance", threshold="12"), status=201)
        self.assertEqual(self.api(RULES), [rule])
        for value in ("20", "10", "9"):
            metric = dict(METRIC, kind="balance", value=value)
            self.api("/api/v1/ingest/push", dict(account_id="a", metrics=[metric]), role="push")
        self.assertEqual([(e["rule_id"], e["value"]) for e in events], [("low", "10")])
        self.api(RULES + "/low", method="DELETE")
        self.assertEqual(self.api(RULES), [])

    def test_manual_collection(self):
        self.account()
        config = self.path.with_name("providers.json")
        state = self.path.with_name("state.json")
        config.write_text(json.dumps([dict(id="a", provider="manual", metrics=[METRIC])]))
        subprocess.run([sys.executable, "-m", "usage_monitor.collect", "--db", self.path,
                        "--config", config, "--state", state], check=True)
        self.assertEqual(self.db.get_history()[0]["value"], "10")
        self.assertEqual(self.api("/api/v1/snapshot")["accounts"][0]["metrics"], [METRIC])

    def test_collection_with_secrets_dir(self):
        self.account()
        directory = self.path.parent
        (directory / "test-key").write_text("dummy\n")
        config = directory / "providers.json"
        config.write_text(json.dumps([dict(id="a", provider="rest_generic",
            url="https://example.invalid", secret_ref="test-key", metrics=[dict(METRIC, path="usage")])]))
        argv = ["usage_monitor.collect", "--db", str(self.path), "--config", str(config),
                "--state", str(directory / "state.json"), "--secrets-dir", str(directory)]
        with patch.object(sys, "argv", argv), patch(
            "usage_monitor.collectors.rest_generic.fetch_json", return_value={"usage": 10}
        ) as fetch:
            collect.main()
        self.assertEqual(fetch.call_args.args[1]["Authorization"], "Bearer dummy")
