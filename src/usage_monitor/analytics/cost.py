from calendar import monthrange
from collections import defaultdict
from datetime import datetime
from decimal import Decimal


def summarize_monthly_costs(accounts, history_entries, year, month, as_of_day):
    """Use monthly_fee/currency and the highest month-to-date cost per source."""
    days = monthrange(year, month)[1]
    if not 1 <= as_of_day <= days:
        raise ValueError("as_of_day outside month")

    sources = {}
    fixed = defaultdict(dict)
    variable = defaultdict(dict)
    for account in accounts:
        source = account.get("billing_source") or account["id"]
        sources[account["id"]] = source
        if account.get("monthly_fee") is not None:
            fees = fixed[account["currency"]]
            fee = Decimal(str(account["monthly_fee"]))
            fees[source] = max(fees.get(source, fee), fee)

    for entry in history_entries:
        if entry["kind"] != "cost" or entry["value"] is None or not entry.get("observed_at"):
            continue
        date = datetime.fromisoformat(entry["observed_at"])
        if (date.year, date.month) != (year, month) or date.day > as_of_day:
            continue
        source = entry.get("billing_source") or sources[entry["account_id"]]
        costs = variable[entry.get("currency") or entry["unit"]]
        cost = Decimal(str(entry["value"]))
        costs[source] = max(costs.get(source, cost), cost)

    result = {}
    for currency in sorted(fixed.keys() | variable.keys()):
        fee = sum(fixed[currency].values(), Decimal(0))
        cost = sum(variable[currency].values(), Decimal(0))
        projected = cost * days / as_of_day
        result[currency] = {
            "fixed": str(fee), "variable": str(cost), "total": str(fee + cost),
            "projected_variable": str(projected), "projected_total": str(fee + projected),
        }
    return result
