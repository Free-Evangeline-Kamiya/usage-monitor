import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.error import HTTPError

from collectors import antigravity_push, codex_push, push_client
from usage_monitor.collectors.base import SecretResolver, fetch_json
from usage_monitor.collectors.providers import REGISTRY
from usage_monitor.collectors.scheduler import run_once

NOW = "2026-12-01T10:00:00Z"
RESET = "2026-12-01T12:00:00Z"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.paths.append(self.path)
        self.server.auth = self.headers.get("Authorization")
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/unexpected")
            self.end_headers()
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"data":{"balance":12.5,"cost":0,"credits":42,"cents":123}}')

    def do_POST(self):
        self.server.body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.do_GET()


class CollectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Handler)
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.server.shutdown)
        cls.configs = json.loads(Path("examples/providers.example.json").read_text())

    def setUp(self):
        self.server.paths = []

    def collect(self, index, **extra):
        config = {**self.configs[index], "url": self.url, **extra}
        collector = REGISTRY[config["provider"]](allow_http_for_tests=True)
        with tempfile.TemporaryDirectory() as directory:
            if "secret_ref" in config:
                (Path(directory) / config["secret_ref"]).write_text("dummy")
            return collector.collect(config, SecretResolver(directory))

    def test_rest(self):
        self.assertEqual(self.collect(0)[0].value, "1.23")
        self.assertEqual(self.server.auth, "Bearer dummy")
        with self.assertRaises(ValueError):
            fetch_json(self.url, {}, 1)

    def test_redirect(self):
        with self.assertRaises(HTTPError):
            self.collect(0, url=self.url + "/redirect")
        with self.assertRaises(HTTPError):
            push_client.push(self.url + "/redirect", "dummy", "demo", [],
                             allow_http_for_tests=True)
        self.assertEqual(self.server.paths, ["/redirect", "/redirect"])

    def test_backoff(self):
        services = [{"id": "bad", "provider": "rest_generic", "url": self.url,
                     "interval_seconds": 10}, self.configs[4]]
        sent = []
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "state.json"
            def run(now):
                return run_once(services, path, lambda key, metrics: sent.append(key), now=now)
            self.assertEqual(run(0), ["bad"])
            self.assertEqual(sent, ["demo-plan"])
            self.assertEqual(run(10), [])
            self.assertEqual(run(20), ["bad"])
            self.assertEqual(json.loads(path.read_text())["bad"], {"failures": 2, "next_run": 60})

    def test_manual(self):
        fee, unknown = REGISTRY["manual"]().collect(self.configs[4], None)
        self.assertEqual((fee.kind, fee.value), ("cost", "20"))
        self.assertIsNone(unknown.value)
        self.assertIsNone(unknown.observed_at)

    def test_gemini(self):
        budget = self.collect(1, url=None)[0]
        self.assertEqual((budget.kind, budget.value), ("budget", "15"))
        self.assertEqual(self.collect(1, metrics=self.configs[0]["metrics"])[0].value, "1.23")

    def test_xai(self):
        self.assertEqual([(m.kind, m.value) for m in self.collect(2)],
                         [("balance", "12.5"), ("cost", "0")])

    def test_muse(self):
        credits = self.collect(3)[0]
        self.assertEqual((credits.kind, credits.value), ("credits", "42"))

    def send(self, metrics):
        push_client.push(self.url, "dummy", "demo", metrics, allow_http_for_tests=True)
        self.assertEqual(self.server.auth, "Bearer dummy")
        self.assertEqual(self.server.body["account_id"], "demo")
        return self.server.body["metrics"]

    def test_codex_push(self):
        short, weekly = self.send(codex_push.convert({
            "observed_at": NOW, "five_hour": {"used_percent": 18, "resets_at": RESET},
            "weekly": {"remaining_percent": 0}}))
        self.assertEqual(short, {"id": "short", "label": "5時間枠", "kind": "quota",
                                 "value": "82", "unit": "%", "observed_at": NOW,
                                 "resets_at": RESET})
        self.assertEqual(weekly["value"], "0")

    def test_antigravity_push(self):
        metrics = antigravity_push.convert({"observed_at": NOW, "models": {
            "model-a": {"remaining_percent": 70, "resets_at": RESET}}})
        metrics[0]["private"] = "omit"
        result = self.send(metrics)[0]
        self.assertNotIn("private", result)
        self.assertEqual((result["id"], result["value"], result["resets_at"]),
                         ("model-a", "70", RESET))
