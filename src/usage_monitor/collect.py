import argparse
import json
import os
from contextlib import closing
from pathlib import Path

from .collectors.base import SecretResolver
from .collectors.scheduler import run_once
from .db import Database
from .integration import evaluate_and_notify, init_integration_tables


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--state", required=True)
    parser.add_argument("--secrets-dir", default=os.getenv("USAGE_MONITOR_SECRETS_DIR"))
    parser.add_argument("--webhook-url", default=os.getenv("USAGE_MONITOR_WEBHOOK_URL"))
    args = parser.parse_args()
    services = json.loads(args.config.read_text())
    db = Database(args.db)
    with closing(db.conn):
        db.initialize()
        init_integration_tables(db.conn)
        previous = db.get_snapshot()
        failed = run_once(services, args.state, db.ingest, secret_resolver=SecretResolver(args.secrets_dir))
        evaluate_and_notify(db, previous, args.webhook_url)
        if failed:
            raise SystemExit("Collection failed for " + ", ".join(failed))


if __name__ == "__main__":
    main()
