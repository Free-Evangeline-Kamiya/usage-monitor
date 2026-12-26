import json
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, unquote, urlsplit

from .auth import authenticate, create_token
from .db import Database, now
from .integration import (build_cost_summary, delete_rule, evaluate_and_notify,
                          init_integration_tables, list_rules, save_rule)
from .web.admin_ui import get_admin_html

ADMIN = "/api/v1/admin/"
ACCOUNTS = ADMIN + "accounts"
RULES = ADMIN + "notification-rules"
TOKENS = ADMIN + "tokens"
PUSH = "/api/v1/ingest/push"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def body(self):
        size = int(self.headers.get("Content-Length", "0"))
        if not 0 < size <= 1_000_000:
            raise ValueError
        data = json.loads(self.rfile.read(size))
        if not isinstance(data, dict):
            raise ValueError
        return data

    def handle_api(self):
        db = Database(self.server.db_path)
        with closing(db.conn):
            try:
                status, result = self.dispatch(db)
            except PermissionError:
                status, result = 403, {"error": "forbidden"}
            except LookupError:
                status, result = 404, {"error": "not found"}
            except (ValueError, TypeError, OverflowError, sqlite3.IntegrityError, sqlite3.ProgrammingError):
                status, result = 400, {"error": "invalid request"}
        html = isinstance(result, str)
        payload = (result if html else json.dumps(result)).encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8" if html else "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    do_GET = do_POST = do_PUT = do_DELETE = handle_api

    def dispatch(self, db):
        url = urlsplit(self.path)
        path, method = url.path, self.command
        ok = (200, {"status": "ok"})
        if method == "GET" and path == "/health":
            return ok
        if method == "GET" and path in ("/", "/admin"):
            return 200, get_admin_html()
        conn = db.conn
        user = authenticate(conn, self.headers.get("Authorization", ""))
        if not user:
            return 401, {"error": "unauthorized"}
        role = user["role"]
        if method == "GET" and path in ("/api/v1/snapshot", "/api/v1/history", "/api/v1/costs/summary"):
            if role not in ("read", "admin"):
                raise PermissionError
            if path.endswith("snapshot"):
                return 200, db.get_snapshot()
            query = dict(parse_qsl(url.query))
            if path.endswith("/costs/summary"):
                params = {k: int(query[k]) for k in ("year", "month", "as_of_day") if k in query}
                return 200, build_cost_summary(db, **params)
            return 200, db.get_history(query.get("account_id"), query.get("metric_id"),
                                       int(query.get("limit", 200)))
        if method == "POST" and path == PUSH:
            if role not in ("push", "admin"):
                raise PermissionError
            data = self.body()
            source = user["source_id"] if role == "push" else None
            if role == "push" and (not source or data.get("source_id", source) != source):
                raise PermissionError
            previous = db.get_snapshot()
            db.ingest(data.get("account_id"), data.get("metrics"), source)
            evaluate_and_notify(db, previous, self.server.webhook_url,
                                allow_local_http=self.server.allow_local_http)
            return ok
        if role != "admin":
            raise PermissionError
        if path == RULES:
            if method == "GET":
                return 200, list_rules(conn)
            if method == "POST":
                return 201, save_rule(conn, self.body())
        if method == "DELETE" and path.startswith(RULES + "/"):
            delete_rule(conn, unquote(path[len(RULES) + 1:]))
            return ok
        if path == ACCOUNTS:
            if method == "GET":
                return 200, db.accounts()
            if method == "POST":
                return 201, db.save_account(self.body())
        if method == "PUT" and path == ACCOUNTS + "/reorder":
            db.reorder(self.body().get("ids"))
            return ok
        if path.startswith(ACCOUNTS + "/"):
            key = unquote(path[len(ACCOUNTS) + 1:])
            if method == "PUT":
                return 200, db.save_account(self.body(), key)
            if method == "DELETE":
                with conn:
                    if not conn.execute("DELETE FROM accounts WHERE id=?", (key,)).rowcount:
                        raise LookupError
                return ok
        if path == TOKENS:
            if method == "GET":
                return 200, [dict(r) for r in conn.execute(
                    "SELECT id,name,role,source_id,created_at,revoked_at FROM api_tokens")]
            if method == "POST":
                data = self.body()
                return 201, create_token(conn, data.get("name"), data.get("role"), data.get("source_id"))
        if method == "DELETE" and path.startswith(TOKENS + "/"):
            with conn:
                if not conn.execute("UPDATE api_tokens SET revoked_at=? WHERE id=? AND revoked_at IS NULL",
                                    (now(), path[len(TOKENS) + 1:])).rowcount:
                    raise LookupError
            return ok
        route = self.server.routes.get((method, path))
        if route:
            return route(self, db)
        raise LookupError


def create_server(db_path, host="127.0.0.1", port=8787, register_routes=None,
                  webhook_url=None, allow_local_http=False):
    db = Database(db_path)
    with closing(db.conn):
        db.initialize()
        init_integration_tables(db.conn)
    server = ThreadingHTTPServer((host, port), Handler)
    server.db_path = db_path
    server.webhook_url = webhook_url
    server.allow_local_http = allow_local_http
    server.routes = {}
    if register_routes:
        register_routes(server.routes)
    return server
