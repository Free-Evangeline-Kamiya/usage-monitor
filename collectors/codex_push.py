"""Push Codex quota snapshots or rate limits from CLI session events."""

import json
import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

if __package__:
    from .push_client import main, quota, utc
else:
    from push_client import main, quota, utc


def _window_meta(key, window):
    minutes = window.get("window_minutes")
    if minutes is not None:
        m = int(minutes)
        if m >= 1440:
            return "weekly", "weekly"
        if m <= 360:
            return "short", "5時間枠"
        return f"window_{m}m", f"{m}分枠"
    return ("short", "5時間枠") if key == "primary" else ("weekly", "weekly")


def convert(data):
    if "five_hour" in data:
        return [quota("short", "5時間枠", data["five_hour"], data["observed_at"]),
                quota("weekly", "weekly", data["weekly"], data["observed_at"])]

    observed = data.get("observed_at") or data.get("timestamp") or utc(datetime.now(UTC).isoformat())
    limits = data.get("payload", data).get("rate_limits", data)
    metrics = []
    for key in ("primary", "secondary"):
        window = limits.get(key)
        if window is None:
            continue
        metric_id, label = _window_meta(key, window)
        metric = quota(metric_id, label, window, observed)
        if metric["resets_at"] is not None:
            metric["resets_at"] = utc(metric["resets_at"])
        elif window.get("resets_in_seconds") is not None:
            start = datetime.fromisoformat(utc(metric["observed_at"]))
            reset = start + timedelta(seconds=float(window["resets_in_seconds"]))
            metric["resets_at"] = utc(reset.isoformat())
        metrics.append(metric)
    return metrics


def load_latest_codex_session(sessions_dir):
    paths = Path(sessions_dir).rglob("*.jsonl")
    for path in sorted(paths, key=lambda p: p.stat().st_mtime_ns, reverse=True):
        latest = None
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                try:
                    event = json.loads(line, parse_float=Decimal)
                except json.JSONDecodeError:
                    continue
                payload = event.get("payload") if isinstance(event, dict) else None
                limits = payload.get("rate_limits") if isinstance(payload, dict) else None
                if not isinstance(limits, dict) or not event.get("timestamp"):
                    continue
                windows = {}
                for key in ("primary", "secondary"):
                    window = limits.get(key)
                    if isinstance(window, dict):
                        windows[key] = {k: window[k] for k in (
                            "used_percent", "remaining_percent", "window_minutes",
                            "resets_at", "resets_in_seconds"
                        ) if k in window}
                if windows:
                    latest = {"observed_at": event["timestamp"], "rate_limits": windows}
        if latest:
            return latest
    raise ValueError("No Codex rate limits found")


if __name__ == "__main__":
    home = Path(os.environ.get("CODEX_HOME") or "~/.codex").expanduser()
    main(convert, source="--from-codex-sessions", load=load_latest_codex_session,
         nargs="?", const=home / "sessions", metavar="DIR")
