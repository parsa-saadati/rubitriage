"""Provision limited service accounts in the dedicated RubiTriage database."""

import os
from pathlib import Path

from psycopg2 import sql

from . import db


def provision():
    grants = {
        "rubi_api": {
            "SELECT": "schema_migrations, product_documents, operators, operator_sessions, tickets, ticket_events, model_calls, index_runs, issue_exports, login_attempts, image_requests, followup_events, ticket_messages, portal_activity",
            "INSERT": "operators, operator_sessions, login_attempts, image_requests, tickets, jobs, ticket_events, issue_exports, followup_events, ticket_messages, portal_activity",
            "UPDATE": "operators, tickets, issue_exports",
            "DELETE": "operator_sessions, login_attempts, image_requests",
        },
        "rubi_worker": {
            "SELECT": "jobs, tickets, issue_exports, model_calls, document_chunks",
            "INSERT": "ticket_events, model_calls, ticket_messages",
            "UPDATE": "jobs, tickets, issue_exports, model_calls",
            "DELETE": "jobs",
        },
    }
    with db.connection() as cur:
        for role, privileges in grants.items():
            secret = Path(os.environ[role.upper() + "_PASSWORD_FILE"]).read_text().strip()
            if len(secret) < 32:
                raise ValueError("Service account secret is too short.")
            cur.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,))
            command = "ALTER" if cur.fetchone() else "CREATE"
            cur.execute(
                sql.SQL(
                    command
                    + " ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD %s"
                ).format(sql.Identifier(role)),
                (secret,),
            )
            cur.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(role)))
            for privilege, tables in privileges.items():
                cur.execute(
                    sql.SQL("GRANT " + privilege + " ON " + tables + " TO {}").format(
                        sql.Identifier(role)
                    )
                )


if __name__ == "__main__":
    provision()
