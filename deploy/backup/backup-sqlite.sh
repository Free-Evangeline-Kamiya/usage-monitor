#!/usr/bin/env bash
set -euo pipefail
umask 077
[[ $# == 3 ]] || { echo "Usage: $0 DB KEY BACKUP_DIR" >&2; exit 2; }
db=$1 key=$2 dir=$3
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
trap 'exit 1' HUP INT TERM

python3 - "$db" "$tmp/snapshot.db" <<'PY'
from pathlib import Path
import sqlite3
import sys

source = sqlite3.connect(Path(sys.argv[1]).resolve().as_uri() + "?mode=ro", uri=True)
target = sqlite3.connect(sys.argv[2])
source.backup(target)
target.close()
source.close()
PY
output="$dir/usage-$(date -u +%Y%m%dT%H%M%S%NZ).db.enc"
openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -pass "file:$key" \
    -in "$tmp/snapshot.db" -out "$tmp/backup.enc"
mv -- "$tmp/backup.enc" "$output"
printf '%s\n' "$output"
