import os
import unittest
import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient
from psycopg2 import sql

from snaptriage import auth, db, retrieval
from snaptriage.api import app
from snaptriage.worker import process_one


class ApiDatabaseCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = "snaptest_" + uuid.uuid4().hex
        with db.connection() as cur:
            cur.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(cls.schema)))
        cls.addClassCleanup(cls.drop_schema)
        cls.options = patch.dict(os.environ, PGOPTIONS="-c search_path=" + cls.schema)
        cls.options.start()
        cls.addClassCleanup(cls.options.stop)
        db.migrate()
        db.migrate()
        retrieval.seed()
        cls.client = TestClient(app, client=("test-" + uuid.uuid4().hex, 7000))
        cls.addClassCleanup(cls.client.close)
        cls.headers = {}
        for username, environment, role in (
            ("alice", "local-demo", "operator"),
            ("bob", "other", "lead"),
            ("dana", "local-demo", "lead"),
        ):
            password = uuid.uuid4().hex
            auth.create_operator(username, environment, role, password)
            response = cls.client.post(
                "/v1/auth/login", data={"username": username, "password": password}
            )
            response.raise_for_status()
            cls.headers[username] = {"Authorization": "Bearer " + response.json()["access_token"]}
        cls.client.headers.update(cls.headers["alice"])

    @classmethod
    def drop_schema(cls):
        with db.connection() as cur:
            cur.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(cls.schema)))

    def setUp(self):
        with db.connection() as cur:
            cur.execute(
                "TRUNCATE tickets,jobs,ticket_events,model_calls,issue_exports,image_requests,followup_events,ticket_messages,portal_activity,login_attempts"
            )

    def drain(self):
        for _ in range(20):
            if not process_one():
                return
        self.fail("queue did not drain")

    def post(self, payload, key="one"):
        return self.client.post(
            "/v1/tickets",
            files={k: (None, v) for k, v in payload.items()},
            headers={"Idempotency-Key": key},
        )
