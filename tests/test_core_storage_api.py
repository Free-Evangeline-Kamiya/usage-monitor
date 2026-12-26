import json
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path

from usage_monitor.auth import create_token
from usage_monitor.db import Database
from usage_monitor.models import Metric
from usage_monitor.server import create_server

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "examples/snapshot.json").read_text())
METRIC = SAMPLE["accounts"][0]["metrics"][0]
ACCOUNTS = "/api/v1/admin/accounts"
TOKENS = "/api/v1/admin/tokens"
PUSH = "/api/v1/ingest/push"
SNAPSHOT = "/api/v1/snapshot"
HISTORY = "/api/v1/history"


class CoreTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "test.db"
        self.db = Database(self.path)
        self.addCleanup(self.db.conn.close)
        self.db.initialize()

    def test_example_round_trip(self):
        for a in SAMPLE["accounts"]:
            self.db.save_account(a)
            self.db.ingest(a["id"], a["metrics"])
        self.assertEqual(self.db.get_snapshot(), SAMPLE)

    def test_zero_and_missing(self):
        self.db.save_account(dict(id="a", name="A"))
        self.db.ingest("a", [dict(METRIC, value="0"), dict(METRIC, id="b", value=None, observed_at=None)])
        metrics = self.db.get_snapshot()["accounts"][0]["metrics"]
        self.assertEqual([m["value"] for m in metrics], ["0", None])

    def test_stale(self):
        self.db.save_account(dict(id="a", name="A"))
        self.db.ingest("a", [METRIC])
        self.db.ingest("a", [dict(METRIC, observed_at="2026-12-01T09:59:59Z", value="1")])
        self.assertEqual(self.db.get_snapshot()["accounts"][0]["metrics"], [METRIC])
        self.assertEqual(len(self.db.get_history()), 2)

    def test_validation(self):
        for change in [dict(value=v) for v in (True, 0, "NaN", "Inf", "1e2")] + [
                dict(kind="other"), dict(observed_at="2026-01-01T10:00:00"),
                dict(resets_at="2026-01-01T10:00:00+09:00")]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                Metric(**dict(METRIC, **change))

    def start_server(self):
        self.admin = create_token(self.db.conn, "admin", "admin")["token"]
        self.read = create_token(self.db.conn, "reader", "read")["token"]
        self.push = create_token(self.db.conn, "sender", "push", "one")["token"]
        self.server = create_server(self.path, port=0)
        thread = threading.Thread(target=self.server.serve_forever, args=(0.01,))
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, token=None, data=None, status=200):
        conn = HTTPConnection(*self.server.server_address, timeout=3)
        headers = {"Authorization": "Bearer " + token} if token else {}
        try:
            conn.request(method, path, json.dumps(data) if data is not None else None, headers)
            response = conn.getresponse()
            self.assertEqual(response.status, status)
            return json.loads(response.read())
        finally:
            conn.close()

    def test_health_and_auth(self):
        self.start_server()
        self.assertEqual(self.request("GET", "/health"), {"status": "ok"})
        self.request("GET", SNAPSHOT, status=401)
        self.request("GET", HISTORY, "invalid", status=401)

    def test_roles(self):
        self.start_server()
        self.request("GET", SNAPSHOT, self.read)
        self.request("POST", PUSH, self.read, status=403)
        self.request("GET", ACCOUNTS, self.read, status=403)
        self.request("GET", HISTORY, self.push, status=403)
        self.request("GET", TOKENS, self.push, status=403)

    def test_accounts(self):
        self.start_server()
        for key in "ab":
            self.request("POST", ACCOUNTS, self.admin, dict(id=key, name=key), 201)
        self.request("PUT", ACCOUNTS + "/b", self.admin, dict(name="new"))
        self.request("PUT", ACCOUNTS + "/reorder", self.admin, dict(ids=["b", "a"]))
        rows = self.request("GET", SNAPSHOT, self.admin)["accounts"]
        self.assertEqual([a["name"] for a in rows], ["new", "a"])
        self.request("DELETE", ACCOUNTS + "/b", self.admin)
        self.assertEqual([a["id"] for a in self.request("GET", ACCOUNTS, self.admin)], ["a"])

    def test_push_snapshot_history(self):
        self.start_server()
        for key in ("one", "two"):
            self.db.save_account(dict(id=key, name=key, push_source_id=key))
        payload = dict(account_id="one", metrics=[METRIC])
        self.request("POST", PUSH, self.push, payload)
        self.request("POST", PUSH, self.push, dict(payload, account_id="two"), 403)
        self.request("POST", PUSH, self.push, dict(payload, source_id="two"), 403)
        rows = self.request("GET", SNAPSHOT, self.read)["accounts"]
        self.assertEqual([a["metrics"] for a in rows], [[METRIC], []])
        self.request("POST", PUSH, self.admin, dict(payload, account_id="two"))
        history = self.request("GET", HISTORY + "?account_id=one&metric_id=short&limit=1", self.read)
        self.assertEqual([r["account_id"] for r in history], ["one"])

    def test_tokens(self):
        self.start_server()
        result = self.request("POST", TOKENS, self.admin, dict(name="test", role="read"), 201)
        self.request("GET", SNAPSHOT, result["token"])
        for row in self.request("GET", TOKENS, self.admin):
            self.assertNotIn("token", row)
            self.assertNotIn("token_hash", row)
        self.request("DELETE", TOKENS + "/" + str(result["id"]), self.admin)
        self.request("GET", SNAPSHOT, result["token"], status=401)
