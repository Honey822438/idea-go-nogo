import hashlib
import hmac
import os
from datetime import UTC, datetime, timedelta

import jwt

SCRYPT = {"n": 2**14, "r": 8, "p": 1}


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **SCRYPT)
    return f"{salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$")
    candidate = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), **SCRYPT)
    return hmac.compare_digest(candidate.hex(), digest)


def make_token(user_id: str, secret: str, hours: int) -> str:
    expires = datetime.now(UTC) + timedelta(hours=hours)
    return jwt.encode({"sub": user_id, "exp": expires}, secret, algorithm="HS256")


def read_token(token: str, secret: str) -> str | None:
    try:
        return str(jwt.decode(token, secret, algorithms=["HS256"])["sub"])
    except (jwt.PyJWTError, KeyError):
        return None
