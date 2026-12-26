#!/usr/bin/env bash
set -euo pipefail
umask 077
[[ $# == 3 ]] || { echo "Usage: $0 BACKUP KEY NEW_DB" >&2; exit 2; }
backup=$1 key=$2 dest=$3
tmp=$(mktemp -d -- "$(dirname -- "$dest")/.restore.XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
trap 'exit 1' HUP INT TERM

openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -pass "file:$key" \
    -in "$backup" -out "$tmp/restore.db"
python3 - "$tmp/restore.db" <<'PY'
import sqlite3
import sys

with open(sys.argv[1], "rb") as f:
    if f.read(16) != b"SQLite format 3\0":
        sys.exit("Invalid SQLite header")
db = sqlite3.connect(sys.argv[1])
if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
    sys.exit("SQLite integrity check failed")
db.close()
PY
ln -T -- "$tmp/restore.db" "$dest"
