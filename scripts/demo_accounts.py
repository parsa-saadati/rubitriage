"""Seed only the isolated Windows demo with credentials supplied by the local launcher."""

import json
import os
import sys
from urllib.parse import urlparse

from snaptriage import auth, db


def seed_accounts():
    url = urlparse(os.environ["DATABASE_URL"])
    if url.hostname != "127.0.0.1" or url.port != 54842 or os.getenv("DEMO_MODE") != "true":
        raise RuntimeError("Local demo database required.")
    passwords = json.load(sys.stdin)
    with db.connection() as cur:
        for name, role in (
            ("admin", "lead"),
            ("support", "operator"),
            ("ambassador", "ambassador"),
        ):
            cur.execute("SELECT environment FROM operators WHERE username=%s", (name,))
            row = cur.fetchone()
            if row and row["environment"] != "rubitech-demo":
                raise ValueError("A local demo name belongs to an existing account.")
            if not row:
                auth.insert_operator(cur, name, "rubitech-demo", role, passwords[name])


if __name__ == "__main__":
    seed_accounts()
