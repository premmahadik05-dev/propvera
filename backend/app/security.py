"""Password hashing (PBKDF2-SHA256, stdlib), password policy, and signed session tokens."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt

from . import config

_ITERATIONS = 390_000
COMMON_BASES = {"password", "passw0rd", "qwerty", "qwertyuiop", "letmein", "iloveyou", "administrator", "admin",
                "welcome", "changeme", "abc", "monkey", "dragon", "football", "baseball", "master", "login",
                "princess", "sunshine", "trustno", "propvera", "maintenance", "property"}


def _is_common(password: str) -> bool:
    base = "".join(ch for ch in password.lower() if ch.isalpha())
    stripped_digits = password.lower().strip("0123456789!@#$%^&*._- ")
    return base in COMMON_BASES or stripped_digits in COMMON_BASES or password.lower() in ("1234567890", "0123456789")


def password_problem(password: str, email: str = "") -> str | None:
    """Return a human-readable problem with the password, or None if acceptable."""
    if len(password) < 10:
        return "Password must be at least 10 characters"
    if len(password) > 200:
        return "Password is too long"
    if _is_common(password):
        return "That password is too common"
    if email and password.lower() == email.lower():
        return "Password must not be your email address"
    if password.isdigit() or password.isalpha():
        return "Use a mix of letters and numbers or symbols"
    return None


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITERATIONS)
    return f"pbkdf2_sha256${_ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


_DUMMY = hash_password("not-a-real-password")


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt_b64, digest_b64 = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt_b64), int(iters))
        return hmac.compare_digest(digest, base64.b64decode(digest_b64))
    except (ValueError, TypeError):
        return False


def burn_password_check(password: str) -> None:
    """Constant-ish work for unknown emails so response time does not reveal which emails exist."""
    verify_password(password, _DUMMY)


def create_token(user_id: int, org_id: int, token_version: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "org": org_id, "tv": token_version, "iat": now,
               "exp": now + timedelta(hours=config.SESSION_HOURS)}
    return jwt.encode(payload, config.JWT_SECRET, algorithm="HS256")


def decode_token(token: str) -> dict:
    return jwt.decode(token, config.JWT_SECRET, algorithms=["HS256"], options={"require": ["exp", "sub", "org", "tv"]})


def new_secret_token() -> tuple[str, str]:
    """(token to show once, sha256 to store)."""
    raw = secrets.token_urlsafe(32)
    return raw, hashlib.sha256(raw.encode()).hexdigest()


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


# ---- resident realm: signed with a different key and a type claim, so a staff token can never be accepted as a resident token or the reverse
def _resident_key() -> str:
    return config.JWT_SECRET + "|resident-realm"


def create_resident_token(resident_id: int, org_id: int, token_version: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": str(resident_id), "org": org_id, "tv": token_version, "typ": "resident", "iat": now,
               "exp": now + timedelta(hours=config.SESSION_HOURS)}
    return jwt.encode(payload, _resident_key(), algorithm="HS256")


def decode_resident_token(token: str) -> dict:
    p = jwt.decode(token, _resident_key(), algorithms=["HS256"], options={"require": ["exp", "sub", "org", "tv", "typ"]})
    if p.get("typ") != "resident":
        raise jwt.InvalidTokenError("wrong realm")
    return p
