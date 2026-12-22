"""Create independent browser-test accounts. Used only on a running demo."""

import json
import secrets
from uuid import uuid4

from snaptriage import auth, db


def main():
    environment = "e2e-" + uuid4().hex
    accounts = {}
    with db.connection() as cur:
        for role in ("ambassador", "operator", "lead"):
            name = role + "-" + environment
            password = secrets.token_urlsafe(24)
            auth.insert_operator(cur, name, environment, role, password)
            accounts[role] = {"username": name, "password": password}
    print(json.dumps(accounts))


if __name__ == "__main__":
    main()
