from calendar import monthrange
from datetime import UTC, datetime
from decimal import Decimal
from http.client import HTTPException

from .analytics.cost import summarize_monthly_costs
from .db import now
from .models import decimal_string, required
from .notifications.rules import NotificationRule, evaluate_rules
from .notifications.webhook import send_webhook


def init_integration_tables(conn):
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS notification_rules(
            id TEXT PRIMARY KEY, account_id TEXT NOT NULL, metric_id TEXT NOT NULL,
            rule_type TEXT NOT NULL, threshold TEXT NOT NULL,
            cooldown_minutes INTEGER NOT NULL DEFAULT 60, enabled INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS notification_state(
            rule_id TEXT PRIMARY KEY, last_notified_at TEXT NOT NULL);
    """)


def list_rules(conn):
    return [dict(row) for row in conn.execute("SELECT * FROM notification_rules ORDER BY rowid")]


def save_rule(conn, data):
    key = required(data.get("id"))
    account = required(data.get("account_id"))
    metric = required(data.get("metric_id"))
    kind = data.get("rule_type")
    threshold = str(data.get("threshold"))
    decimal_string(threshold)
    cooldown = data.get("cooldown_minutes", 60)
    enabled = data.get("enabled", True)
    if kind not in ("quota_recovered", "low_balance", "low_quota"):
        raise ValueError
    if type(cooldown) is not int or cooldown < 0 or enabled not in (0, 1):
        raise ValueError
    with conn:
        conn.execute("""INSERT INTO notification_rules VALUES(?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET account_id=excluded.account_id,
            metric_id=excluded.metric_id, rule_type=excluded.rule_type,
            threshold=excluded.threshold, cooldown_minutes=excluded.cooldown_minutes,
            enabled=excluded.enabled""", (key, account, metric, kind, threshold, cooldown, enabled, now()))
        return dict(conn.execute("SELECT * FROM notification_rules WHERE id=?", (key,)).fetchone())


def delete_rule(conn, rule_id):
    with conn:
        if not conn.execute("DELETE FROM notification_rules WHERE id=?", (rule_id,)).rowcount:
            raise LookupError
        conn.execute("DELETE FROM notification_state WHERE rule_id=?", (rule_id,))


def load_notification_rules(conn):
    return [NotificationRule(r["id"], r["account_id"], r["metric_id"], r["rule_type"],
                             Decimal(r["threshold"]), r["cooldown_minutes"], bool(r["enabled"]))
            for r in list_rules(conn)]


def evaluate_and_notify(db, previous_snapshot, webhook_url=None, now_iso=None, allow_local_http=False):
    conn = db.conn
    state = dict(conn.execute("SELECT rule_id,last_notified_at FROM notification_state"))
    events, updated = evaluate_rules(load_notification_rules(conn), previous_snapshot,
                                     db.get_snapshot(), state, now_iso or now())
    if webhook_url:
        for event in events:
            try:
                send_webhook(webhook_url, event, allow_local_http=allow_local_http)
            except (OSError, HTTPException, ValueError):
                continue
            key = event["rule_id"]
            with conn:
                conn.execute("INSERT OR REPLACE INTO notification_state VALUES(?,?)",
                             (key, updated[key]))
    return events


def build_cost_summary(db, year=None, month=None, as_of_day=None):
    today = datetime.now(UTC).date()
    year = today.year if year is None else year
    month = today.month if month is None else month
    if as_of_day is None:
        as_of_day = today.day if (year, month) == (today.year, today.month) else monthrange(year, month)[1]
    accounts = [dict(id=a["id"], currency=a["billing_currency"] or "UNKNOWN",
                     monthly_fee=a["monthly_cost"], billing_source=a["provider_key"])
                for a in db.accounts()]
    currencies = summarize_monthly_costs(accounts, db.get_history(limit=10000), year, month, as_of_day)
    return dict(year=year, month=month, as_of_day=as_of_day, currencies=currencies)
