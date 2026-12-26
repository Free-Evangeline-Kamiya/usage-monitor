"""Push Antigravity model snapshots or agy usage JSON."""

import json
import subprocess
from datetime import UTC, datetime
from decimal import Decimal

if __package__:
    from .push_client import main, quota, utc
else:
    from push_client import main, quota, utc


def convert(data):
    if "models" in data:
        return [quota(model, model, window, data["observed_at"])
                for model, window in data["models"].items()]

    usage = data["command"]["data"] if "command" in data else data
    observed = data.get("observed_at") or usage.get("observed_at") or utc(datetime.now(UTC).isoformat())
    metrics = []
    window_order = {"5h": 0, "weekly": 1}
    for group in usage["groups"]:
        group_name = group.get("displayName") or group.get("name") or group.get("id", "")
        buckets = sorted(group["buckets"], key=lambda b: window_order.get(b.get("window"), 2))
        for bucket in buckets:
            bucket_label = bucket.get("window") or bucket.get("name") or bucket["id"]
            if bucket.get("window") == "weekly":
                bucket_label = "1w"
            label = f"{group_name} {bucket_label}".strip()
            reset = bucket.get("reset_time")
            percent = round(Decimal(str(bucket["remaining_fraction"])) * 100, 2)
            window = {"remaining_percent": percent,
                      "resets_at": None if reset == "1970-01-01T00:00:00Z" else reset}
            metrics.append(quota(bucket["id"], label, window, observed))
    return metrics


def load_agy(_):
    output = subprocess.check_output(["agy", "usage", "--json"], text=True, timeout=15)
    return json.loads(output, parse_float=Decimal)


if __name__ == "__main__":
    main(convert, source="--from-agy", load=load_agy, action="store_true")
