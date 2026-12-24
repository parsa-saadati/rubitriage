import argparse
import getpass
import hashlib
import hmac
import os
import secrets
from dataclasses import dataclass
from threading import BoundedSemaphore

from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from psycopg2.errors import UniqueViolation

from .db import connection

bearer = OAuth2PasswordBearer(tokenUrl="/v1/auth/login", auto_error=False)
SESSION_SECONDS = 8 * 3600
SCRYPT_N = 2**17
hash_slots = BoundedSemaphore(1 if os.getenv("RUBI_LIGHTWEIGHT") == "1" else 2)


@dataclass(frozen=True)
class Operator:
    username: str
    environment: str
    role: str


def _password_hash(password, salt, n=SCRYPT_N):
    with hash_slots:
        return hashlib.scrypt(password.encode(), salt=salt, n=n, r=8, p=1, maxmem=160 * 1024**2)


def create_operator(username, environment, role, password):
    with connection() as cur:
        insert_operator(cur, username, environment, role, password)


def insert_operator(cur, username, environment, role, password):
    for name in (username, environment):
        if not name.strip() or name != name.strip() or len(name) > 128 or "\x00" in name:
            raise ValueError("Use a nonempty name up to 128 characters without surrounding spaces.")
    if role not in ("operator", "lead", "ambassador") or not 12 <= len(password) <= 256:
        raise ValueError("Choose a supported role and a password of 12 to 256 characters.")
    salt = secrets.token_bytes(16)
    digest = _password_hash(password, salt)
    cur.execute(
        "INSERT INTO operators(username,environment,role,salt,password_hash) VALUES (%s,%s,%s,%s,%s)",
        (username, environment, role, salt, digest),
    )


class LoginDenied(Exception):
    pass


def login(username, password, role=None, *, explain=False):
    if len(username) > 128 or "\x00" in username or len(password) > 256:
        return None
    with connection() as cur:
        cur.execute(
            "SELECT salt,password_hash,hash_n,role,active FROM operators WHERE username=%s",
            (username,),
        )
        row = cur.fetchone()
    # Unknown usernames take the same password derivation path.
    salt = bytes(row["salt"]) if row else bytes(16)
    candidate = _password_hash(password, salt, row["hash_n"] if row else SCRYPT_N)
    if explain and not row:
        raise LoginDenied("حسابی با این نام کاربری وجود ندارد.")
    if (
        explain
        and row
        and not row["active"]
        and hmac.compare_digest(candidate, bytes(row["password_hash"]))
    ):
        raise LoginDenied(
            "مدیر دسترسی این حساب را غیرفعال کرده است. برای فعال‌سازی با مدیر روبیتک تماس بگیرید."
        )
    if (
        not row
        or not hmac.compare_digest(candidate, bytes(row["password_hash"]))
        or not row["active"]
        or (role and role != row["role"])
    ):
        return None
    token = secrets.token_urlsafe(32)
    with connection() as cur:
        if row["hash_n"] != SCRYPT_N:
            new_salt = secrets.token_bytes(16)
            cur.execute(
                "UPDATE operators SET salt=%s,password_hash=%s,hash_n=%s WHERE username=%s AND hash_n=%s",
                (new_salt, _password_hash(password, new_salt), SCRYPT_N, username, row["hash_n"]),
            )
        cur.execute("DELETE FROM operator_sessions WHERE expires_at <= now()")
        cur.execute(
            """
            INSERT INTO operator_sessions(token_hash,username,expires_at)
            SELECT %s,username,now() + %s * interval '1 second' FROM operators WHERE username=%s AND active FOR SHARE
        """,
            (token_digest(token), SESSION_SECONDS, username),
        )
        return token if cur.rowcount else None


def token_digest(token):
    return hashlib.sha256(token.encode()).digest()


def session_token(request: Request, bearer_token=Depends(bearer)):
    if bearer_token:
        return bearer_token
    token = request.cookies.get("rubi_session")
    if not token:
        raise HTTPException(401, "برای ادامه وارد شوید.")
    if request.method not in ("GET", "HEAD") and request.headers.get("X-Rubi-Request") != "portal":
        raise HTTPException(403, "درخواست معتبر نیست.")
    return token


def current_operator(token: str = Depends(session_token)):
    with connection() as cur:
        cur.execute(
            """
            SELECT o.username,o.environment,o.role FROM operator_sessions s
            JOIN operators o ON o.username=s.username
            WHERE s.token_hash=%s AND s.expires_at > now() AND o.active
        """,
            (token_digest(token),),
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(
            401, "برای ادامه دوباره وارد شوید.", headers={"WWW-Authenticate": "Bearer"}
        )
    return Operator(**row)


def require_staff(operator=Depends(current_operator)):
    if operator.role == "ambassador":
        raise HTTPException(403, "این بخش مخصوص تیم پشتیبانی است.")
    return operator


def throttle_login(peer, username):
    buckets = sorted(["ip:" + peer, "name:" + hashlib.sha256(username.encode()).hexdigest()])
    with connection() as cur:
        for bucket in buckets:
            cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,1))", (bucket,))
        cur.execute("DELETE FROM login_attempts WHERE at < now()-interval '10 minutes'")
        for bucket in buckets:
            cur.execute("SELECT count(*) AS n FROM login_attempts WHERE bucket=%s", (bucket,))
            if cur.fetchone()["n"] >= (60 if bucket.startswith("ip:") else 10):
                raise HTTPException(429, "تلاش‌های ورود زیاد است. ده دقیقه دیگر تلاش کنید.")
        cur.executemany("INSERT INTO login_attempts(bucket) VALUES (%s)", [(b,) for b in buckets])


def require_lead(operator: Operator = Depends(current_operator)):
    if operator.role != "lead":
        raise HTTPException(403, "این بخش مخصوص مدیر کل است.")
    return operator


def revoke(token):
    with connection() as cur:
        cur.execute("DELETE FROM operator_sessions WHERE token_hash=%s", (token_digest(token),))


def main():
    parser = argparse.ArgumentParser(description="Create a RubiTriage account")
    parser.add_argument("username")
    parser.add_argument("environment")
    parser.add_argument("--role", choices=("operator", "lead", "ambassador"), default="operator")
    args = parser.parse_args()
    password = getpass.getpass("New password: ")
    if password != getpass.getpass("Confirm password: "):
        parser.error("Passwords do not match.")
    try:
        create_operator(args.username, args.environment, args.role, password)
    except UniqueViolation:
        parser.error("Username already exists.")
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
