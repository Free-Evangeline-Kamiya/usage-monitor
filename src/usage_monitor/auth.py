import hashlib
import hmac
import secrets
from datetime import UTC, datetime

from .models import required


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def create_token(conn, name, role, source_id=None):
    required(name)
    if role == "push":
        required(source_id)
    elif role not in ("read", "admin") or source_id is not None:
        raise ValueError("invalid role or source")
    token = secrets.token_urlsafe(32)
    with conn:
        cursor = conn.execute(
            "INSERT INTO api_tokens(name,role,source_id,token_hash,created_at) VALUES(?,?,?,?,?)",
            (name, role, source_id, token_hash(token), datetime.now(UTC).isoformat()))
    return {"id": cursor.lastrowid, "token": token, "role": role, "source_id": source_id, "name": name}


def authenticate(conn, header):
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        return None
    digest = token_hash(token)
    for row in conn.execute("SELECT role,source_id,token_hash FROM api_tokens WHERE revoked_at IS NULL"):
        if hmac.compare_digest(row["token_hash"], digest):
            return row
    return None
