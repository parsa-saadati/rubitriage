"""Single-instance Render demo. The normal API and worker entry points stay independent."""

import base64
import json
import logging
import os
import secrets
import sys
from threading import Event, Thread
from urllib.parse import urlsplit

from . import auth, db

ACCOUNTS = {
    "demo.admin": "lead",
    "demo.support": "operator",
    "demo.ambassador": "ambassador",
}


def verifiers(passwords):
    """Keep passwords on the provisioning machine. Export only salted scrypt records."""
    if set(passwords) != ACCOUNTS.keys() or len(set(passwords.values())) != len(ACCOUNTS):
        raise ValueError("Expected three different demo passwords")
    records = []
    for username in ACCOUNTS:
        password = passwords[username]
        if not 24 <= len(password) <= 256:
            raise ValueError("Generate fresh demo credentials")
        salt = secrets.token_bytes(16)
        records.append(salt + auth._password_hash(password, salt))
    return base64.b64encode(b"".join(records)).decode("ascii")


def bootstrap(encoded):
    records = base64.b64decode(encoded, validate=True)
    if len(records) != 80 * len(ACCOUNTS):
        raise ValueError("Invalid RUBI_DEMO_VERIFIERS")
    with db.connection() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(31350743)")
        cur.execute("SELECT username, environment, role FROM operators")
        existing = cur.fetchall()
        if any(row["environment"] != "render-demo" for row in existing):
            raise RuntimeError("Demo requires an isolated database")
        if existing:
            roles = {row["username"]: row["role"] for row in existing}
            if not ACCOUNTS.items() <= roles.items():
                raise RuntimeError("Unexpected demo accounts")
            return
        for i, (name, role) in enumerate(ACCOUNTS.items()):
            record = records[i * 80 : (i + 1) * 80]
            cur.execute(
                """INSERT INTO operators(username,environment,role,salt,password_hash,hash_n)
                   VALUES (%s,'render-demo',%s,%s,%s,%s)""",
                (name, role, record[:16], record[16:], auth.SCRYPT_N),
            )


def run_worker(stop):
    from .worker import process_one

    while not stop.is_set():
        try:
            if not process_one():
                stop.wait(1)
        except Exception as exc:
            logging.error("Demo worker unavailable (%s)", type(exc).__name__)
            stop.wait(5)


def check_database():
    # Render can suffix the requested name. Match the exact name from the Blueprint.
    expected = os.getenv("RUBI_DEMO_DATABASE", "rubitriage_demo")
    target = urlsplit(os.environ["DATABASE_URL"])
    if not (
        target.scheme in {"postgres", "postgresql"}
        and target.hostname
        and (expected == "rubitriage_demo" or expected.startswith("rubitriage_demo_"))
        and target.path == "/" + expected
        and not target.query
    ):
        raise RuntimeError("Use the dedicated rubitriage_demo database")


def main():
    check_database()
    if os.getenv("RUBI_LIGHTWEIGHT") != "1":
        raise RuntimeError("Set RUBI_LIGHTWEIGHT=1 before starting the demo")
    for key in ("GEMINI_API_KEY", "GEMINI_API_KEY_FILE", "SNAPTRIAGE_GITHUB_TOKEN"):
        os.environ.pop(key, None)
    os.environ.update(
        DEMO_MODE="true",
        RUBI_RATE_STORE="postgres",
        SNAPTRIAGE_TRIAGE="offline",
        SNAPTRIAGE_VISION="offline",
    )
    import uvicorn

    from . import retrieval
    from .api import app

    db.migrate()
    bootstrap(os.environ.pop("RUBI_DEMO_VERIFIERS"))
    retrieval.seed()
    stop = Event()
    worker = Thread(target=run_worker, args=(stop,), daemon=True)
    worker.start()
    try:
        uvicorn.run(
            app,
            host="0.0.0.0",
            port=int(os.getenv("PORT", "10000")),
            proxy_headers=False,
            access_log=False,
            limit_concurrency=20,
        )
    finally:
        stop.set()
        worker.join(timeout=5)


if __name__ == "__main__":
    if sys.argv[1:] == ["--verifiers"]:
        print(verifiers(json.load(sys.stdin)))
    else:
        main()
