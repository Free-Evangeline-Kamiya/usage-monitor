import json
import time
from pathlib import Path

from .base import SecretResolver
from .providers import REGISTRY


def run_once(services, state_path, submit, secret_resolver=None, *, now=None):
    """Call submit(account_id, metrics) for each due service. Return failed IDs."""
    now = time.time() if now is None else now
    path = Path(state_path)
    state = json.loads(path.read_text()) if path.exists() else {}
    resolver = secret_resolver or SecretResolver()
    failed = []
    for config in services:
        account = config["id"]
        previous = state.get(account, {})
        if now < previous.get("next_run", 0):
            continue
        interval = config.get("interval_seconds", 300)
        try:
            collector = REGISTRY[config["provider"]]()
            metrics = collector.collect(config, resolver)
            submit(account, [metric.to_dict() for metric in metrics])
        except Exception:
            failed.append(account)
            failures = previous.get("failures", 0) + 1
        else:
            failures = 0
        state[account] = {"failures": failures,
                          "next_run": now + interval * 2 ** min(failures, 6)}
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(state))
    temporary.replace(path)
    return failed
