import sqlite3
from datetime import UTC, datetime

from .models import Metric, decimal_string, required, utc


def now():
    return datetime.now(UTC).isoformat()


class Database:
    def __init__(self, path):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")

    def initialize(self):
        self.conn.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS accounts(
            id TEXT PRIMARY KEY NOT NULL, name TEXT NOT NULL, service_type TEXT,
            provider_key TEXT, billing_currency TEXT, monthly_cost TEXT, renewal_day INTEGER,
            display_order INTEGER NOT NULL DEFAULT 0, enabled INTEGER NOT NULL DEFAULT 1,
            push_source_id TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS metrics_latest(
            account_id TEXT REFERENCES accounts(id) ON DELETE CASCADE,
            metric_id TEXT, label TEXT, kind TEXT, value TEXT, unit TEXT,
            observed_at TEXT, resets_at TEXT, updated_at TEXT,
            PRIMARY KEY(account_id,metric_id));
        CREATE TABLE IF NOT EXISTS metrics_history(
            id INTEGER PRIMARY KEY, account_id TEXT REFERENCES accounts(id) ON DELETE CASCADE,
            metric_id TEXT, kind TEXT, value TEXT, unit TEXT, observed_at TEXT,
            resets_at TEXT, recorded_at TEXT);
        CREATE TABLE IF NOT EXISTS api_tokens(
            id INTEGER PRIMARY KEY, name TEXT, role TEXT, source_id TEXT,
            token_hash TEXT UNIQUE NOT NULL, created_at TEXT, revoked_at TEXT);
        """)

    def accounts(self):
        return [dict(r) for r in self.conn.execute("SELECT * FROM accounts ORDER BY display_order,rowid")]

    def save_account(self, data, account_id=None):
        fields = ("name", "service_type", "provider_key", "billing_currency", "monthly_cost",
                  "renewal_day", "display_order", "enabled", "push_source_id")
        if account_id is None:
            required(data.get("id"))
            required(data.get("name"))
        elif data.get("id", account_id) != account_id:
            raise ValueError
        values = {k: data[k] for k in fields if k in data}
        if "name" in values:
            required(values["name"])
        for key in ("service_type", "provider_key", "billing_currency", "push_source_id"):
            if values.get(key) is not None:
                required(values[key])
        decimal_string(values.get("monthly_cost"))
        day = values.get("renewal_day")
        if day is not None and (type(day) is not int or not 1 <= day <= 31):
            raise ValueError
        if type(values.get("display_order", 0)) is not int or values.get("enabled", 1) not in (0, 1):
            raise ValueError
        values["updated_at"] = now()
        with self.conn:
            if account_id is None:
                account_id = data["id"]
                values.update(id=account_id, created_at=values["updated_at"])
                columns = ",".join(values)
                marks = ",".join("?" for _ in values)
                self.conn.execute(f"INSERT INTO accounts({columns}) VALUES({marks})", tuple(values.values()))
            else:
                assignments = ",".join(f"{key}=?" for key in values)
                if not self.conn.execute(f"UPDATE accounts SET {assignments} WHERE id=?",
                                         (*values.values(), account_id)).rowcount:
                    raise LookupError
            return dict(self.conn.execute("SELECT * FROM accounts WHERE id=?", (account_id,)).fetchone())

    def reorder(self, ids):
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            if not isinstance(ids, list) or sorted(ids) != sorted(a["id"] for a in self.accounts()):
                raise ValueError
            self.conn.executemany("UPDATE accounts SET display_order=?,updated_at=? WHERE id=?",
                                  [(i, now(), key) for i, key in enumerate(ids)])

    def ingest(self, account_id, metrics, source_id=None):
        required(account_id)
        if not isinstance(metrics, list):
            raise ValueError
        items = [Metric(**item) for item in metrics]
        if len({m.id for m in items}) != len(items):
            raise ValueError
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            account = self.conn.execute("SELECT push_source_id FROM accounts WHERE id=? AND enabled=1",
                                        (account_id,)).fetchone()
            if source_id is not None and (not account or account[0] != source_id):
                raise PermissionError
            if not account:
                raise LookupError
            for m in items:
                values = (account_id, m.id, m.kind, m.value, m.unit, m.observed_at, m.resets_at, now())
                self.conn.execute("""INSERT INTO metrics_history
                    (account_id,metric_id,kind,value,unit,observed_at,resets_at,recorded_at)
                    VALUES(?,?,?,?,?,?,?,?)""", values)
                old = self.conn.execute("SELECT observed_at FROM metrics_latest WHERE account_id=? AND metric_id=?",
                                        (account_id, m.id)).fetchone()
                if old and old[0] and (not m.observed_at or utc(m.observed_at) < utc(old[0])):
                    continue
                self.conn.execute("""INSERT INTO metrics_latest
                    (account_id,metric_id,kind,value,unit,observed_at,resets_at,updated_at,label)
                    VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(account_id,metric_id) DO UPDATE SET
                    label=excluded.label,kind=excluded.kind,value=excluded.value,unit=excluded.unit,
                    observed_at=excluded.observed_at,resets_at=excluded.resets_at,updated_at=excluded.updated_at""",
                                  (*values, m.label))

    def get_snapshot(self):
        accounts = []
        for row in self.conn.execute("SELECT id,name FROM accounts WHERE enabled=1 ORDER BY display_order,rowid"):
            metrics = []
            for item in self.conn.execute("""SELECT metric_id AS id,label,kind,value,unit,observed_at,resets_at
                    FROM metrics_latest WHERE account_id=? ORDER BY rowid""", (row["id"],)):
                metric = dict(item)
                if metric["resets_at"] is None:
                    del metric["resets_at"]
                metrics.append(metric)
            accounts.append(dict(row, metrics=metrics))
        return {"version": 1, "accounts": accounts}

    def get_history(self, account_id=None, metric_id=None, limit=200):
        if limit < 1:
            raise ValueError
        return [dict(row) for row in self.conn.execute("""SELECT * FROM metrics_history
            WHERE (? IS NULL OR account_id=?) AND (? IS NULL OR metric_id=?)
            ORDER BY id DESC LIMIT ?""", (account_id, account_id, metric_id, metric_id, limit))]
