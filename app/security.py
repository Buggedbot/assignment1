"""Password hashing, session helpers, and upload-content validation."""

import hashlib
import hmac
import secrets
import time

from fastapi import Request
from sqlalchemy.orm import Session

PBKDF2_ITERATIONS = 200_000
SALT_BYTES = 16

# Login throttling: after MAX_FAILURES failed attempts for a username,
# further attempts are rejected until LOCKOUT_SECONDS elapse.
MAX_FAILURES = 5
LOCKOUT_SECONDS = 300
_failed_logins: dict[str, list[float]] = {}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(SALT_BYTES)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _algo, iterations, salt_hex, digest_hex = stored.split("$")
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), bytes.fromhex(salt_hex), int(iterations)
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def is_locked_out(username: str) -> bool:
    now = time.monotonic()
    recent = [t for t in _failed_logins.get(username, []) if now - t < LOCKOUT_SECONDS]
    _failed_logins[username] = recent
    return len(recent) >= MAX_FAILURES


def record_failed_login(username: str) -> None:
    _failed_logins.setdefault(username, []).append(time.monotonic())


def clear_failed_logins(username: str) -> None:
    _failed_logins.pop(username, None)


def get_current_user(request: Request, db: Session):
    from app.models import User

    user_id = request.session.get("user_id")
    if user_id is None:
        return None
    return db.get(User, user_id)


# Magic-byte signatures for the accepted container formats. The client's
# Content-Type header alone is spoofable, so the first bytes of the file
# must also match the claimed format.
def sniff_video_signature(head: bytes, content_type: str) -> bool:
    if content_type in ("video/mp4", "video/quicktime"):
        return len(head) >= 12 and head[4:8] == b"ftyp"
    if content_type == "video/webm":
        return head.startswith(b"\x1a\x45\xdf\xa3")
    if content_type == "video/ogg":
        return head.startswith(b"OggS")
    return False
