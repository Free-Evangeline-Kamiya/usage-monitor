import argparse
import os
from contextlib import closing

from .auth import create_token
from .db import Database
from .integration import init_integration_tables
from .server import create_server


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="usage.db")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init-db")
    token = commands.add_parser("create-token")
    token.add_argument("--name", required=True)
    token.add_argument("--role", required=True, choices=("admin", "read", "push"))
    token.add_argument("--source-id")
    serve = commands.add_parser("serve")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8787)
    serve.add_argument("--webhook-url", default=os.getenv("USAGE_MONITOR_WEBHOOK_URL"))
    args = parser.parse_args()
    if args.command == "serve":
        with create_server(args.db, args.host, args.port, webhook_url=args.webhook_url) as server:
            server.serve_forever()
        return
    db = Database(args.db)
    with closing(db.conn):
        db.initialize()
        init_integration_tables(db.conn)
        if args.command == "create-token":
            try:
                print(create_token(db.conn, args.name, args.role, args.source_id)["token"])
            except ValueError as exc:
                parser.error(str(exc))


if __name__ == "__main__":
    main()
