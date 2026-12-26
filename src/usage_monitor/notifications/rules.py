from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal


@dataclass
class NotificationRule:
    id: str
    account_id: str
    metric_id: str
    rule_type: str
    threshold: Decimal
    cooldown_minutes: int = 0
    enabled: bool = True


def _metrics(snapshot):
    return {
        (account["id"], metric["id"]): metric
        for account in (snapshot or {}).get("accounts", [])
        for metric in account["metrics"]
        if metric["value"] is not None
    }


def evaluate_rules(rules, previous_snapshot, current_snapshot, state, now_iso):
    """Return events and a copy of the last notification times keyed by rule ID."""
    previous = _metrics(previous_snapshot)
    current = _metrics(current_snapshot)
    updated = state.copy()
    now = datetime.fromisoformat(now_iso)
    events = []
    for rule in rules:
        key = (rule.account_id, rule.metric_id)
        if not rule.enabled or key not in current:
            continue
        metric = current[key]
        value = Decimal(metric["value"])
        threshold = Decimal(rule.threshold)
        if rule.rule_type == "quota_recovered":
            if metric["kind"] != "quota" or key not in previous:
                continue
            triggered = Decimal(previous[key]["value"]) < threshold <= value
        elif rule.rule_type == "low_balance":
            triggered = metric["kind"] == "balance" and value <= threshold
        elif rule.rule_type == "low_quota":
            triggered = metric["kind"] == "quota" and value <= threshold
        else:
            continue
        if not triggered:
            continue
        last = updated.get(rule.id)
        if last and now - datetime.fromisoformat(last) < timedelta(minutes=rule.cooldown_minutes):
            continue
        events.append({
            "rule_id": rule.id, "account_id": rule.account_id, "metric_id": rule.metric_id,
            "rule_type": rule.rule_type, "value": str(value), "timestamp": now_iso,
        })
        updated[rule.id] = now_iso
    return events, updated
