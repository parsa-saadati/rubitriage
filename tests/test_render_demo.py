from uuid import uuid4

import pytest
from psycopg2 import sql

from snaptriage import auth, db, render_demo


def test_demo_provisioning(monkeypatch):
    schema = sql.Identifier("rendertest_" + uuid4().hex)
    with db.connection() as cur:
        cur.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
    try:
        monkeypatch.setenv("PGOPTIONS", "-c search_path=" + schema.string)
        db.migrate()
        passwords = {name: uuid4().hex for name in render_demo.ACCOUNTS}
        with pytest.raises(ValueError):
            render_demo.bootstrap("")
        with pytest.raises(ValueError):
            render_demo.verifiers(dict.fromkeys(passwords, uuid4().hex))
        records = render_demo.verifiers(passwords)
        render_demo.bootstrap(records)
        for name, role in render_demo.ACCOUNTS.items():
            assert auth.login(name, passwords[name], role)
        with db.connection() as cur:
            cur.execute("UPDATE operators SET active=false WHERE role='operator'")
        render_demo.bootstrap(records)
        assert not auth.login("demo.support", passwords["demo.support"])
        with db.connection() as cur:
            cur.execute("UPDATE operators SET environment='other'")
        with pytest.raises(RuntimeError, match="isolated"):
            render_demo.bootstrap(records)
    finally:
        with db.connection() as cur:
            cur.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))
