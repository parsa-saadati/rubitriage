import hashlib
import json
import os
import uuid
from contextlib import contextmanager
from pathlib import Path

import psycopg2
from psycopg2.extras import RealDictCursor


@contextmanager
def connection():
    options = {}
    if not os.getenv("DATABASE_URL") and os.getenv("SNAPTRIAGE_DB_PASSWORD_FILE"):
        options["password"] = Path(os.environ["SNAPTRIAGE_DB_PASSWORD_FILE"]).read_text().strip()
    conn = psycopg2.connect(os.getenv("DATABASE_URL", ""), connect_timeout=5, **options)
    try:
        with conn, conn.cursor(cursor_factory=RealDictCursor) as cursor:
            yield cursor
    finally:
        conn.close()


def migrate():
    with connection() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(31350741)")
        cur.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations(version text PRIMARY KEY, applied_at timestamptz DEFAULT now())"
        )
        cur.execute("SELECT version FROM schema_migrations")
        applied = {row["version"] for row in cur.fetchall()}
        for path in sorted(Path(__file__).parent.glob("[0-9][0-9][0-9]_*.sql")):
            if path.name not in applied:
                cur.execute(path.read_text(encoding="utf-8"))
                cur.execute("INSERT INTO schema_migrations(version) VALUES (%s)", (path.name,))


class SubmissionLimit(Exception):
    pass


class KeyConflict(Exception):
    pass


def submit(
    environment,
    description,
    log_text,
    key,
    image_data=None,
    image_mime=None,
    image_hash=None,
    device_serial=None,
    province_ambassador=None,
    operator=None,
):
    parts = [description, log_text]
    if image_data is not None:
        parts.append(image_hash or hashlib.sha256(image_data).hexdigest())
    if device_serial or province_ambassador:
        parts.append([device_serial, province_ambassador])
    payload = json.dumps(parts, ensure_ascii=False).encode()
    digest = hashlib.sha256(payload).hexdigest()
    actor = operator.username if operator else None
    reporter = actor if operator and operator.role == "ambassador" else None
    if key and reporter:
        key = hashlib.sha256(json.dumps([actor, key]).encode()).hexdigest()
    with connection() as cur:
        if actor:
            cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,2))", (actor,))
        cur.execute(
            """
            INSERT INTO tickets(id,environment,description,log_text,request_key,request_hash,image_data,image_mime,
                                device_serial,province_ambassador,submitted_by,reporter)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (environment,request_key) DO NOTHING RETURNING id,status
        """,
            (
                str(uuid.uuid4()),
                environment,
                description,
                log_text,
                key,
                digest,
                image_data,
                image_mime,
                device_serial,
                province_ambassador,
                actor,
                reporter,
            ),
        )
        row = cur.fetchone()
        if row:
            if actor:
                cur.execute(
                    "SELECT count(*) AS n FROM tickets WHERE submitted_by=%s AND created_at>=now()-interval '1 hour'",
                    (actor,),
                )
                if cur.fetchone()["n"] > int(os.getenv("RUBI_REPORTS_PER_HOUR", "8")):
                    raise SubmissionLimit()
                cur.execute(
                    "INSERT INTO portal_activity(environment,actor,action,target) VALUES (%s,%s,'submitted',%s)",
                    (environment, actor, str(row["id"])),
                )
            stage = "image" if image_data and not log_text else "log"
            cur.execute("INSERT INTO jobs(ticket_id,stage) VALUES (%s,%s)", (row["id"], stage))
            cur.execute(
                "INSERT INTO ticket_events(ticket_id,stage,attempt,event) VALUES (%s,%s,0,'queued')",
                (row["id"], stage),
            )
        else:
            cur.execute(
                """
                SELECT id,status,request_hash FROM tickets
                WHERE environment=%s AND request_key=%s
            """,
                (environment, key),
            )
            row = cur.fetchone()
            if row["request_hash"] != digest:
                raise KeyConflict()
        return {
            "id": row["id"],
            "status": row["status"],
            "url": f"/v1/tickets/{row['id']}",
        }


def fetch(environment, ticket_id, owner=None):
    with connection() as cur:
        cur.execute(
            """
            SELECT id,description,status,created_at,updated_at,outcome,observations,raw_purged_at,(image_data IS NOT NULL) AS has_image,
                   device_serial,province_ambassador,checked_safeguards,followup_state,reporter,revision,workflow FROM tickets
            WHERE id=%s AND environment=%s AND (%s IS NULL OR reporter=%s)
        """,
            (str(ticket_id), environment, owner, owner),
        )
        ticket = cur.fetchone()
        if ticket:
            cur.execute(
                "SELECT id,sender,body,at FROM ticket_messages WHERE ticket_id=%s ORDER BY id",
                (str(ticket_id),),
            )
            ticket["messages"] = cur.fetchall()
            for message in ticket["messages"]:
                if (
                    message["sender"] == "system"
                    and (ticket["outcome"] or {}).get("reply_origin") == "model_template"
                ):
                    message["sender"] = "model"
            if owner:
                return {
                    k: ticket[k]
                    for k in (
                        "id",
                        "description",
                        "device_serial",
                        "province_ambassador",
                        "created_at",
                        "status",
                        "workflow",
                        "revision",
                        "messages",
                        "has_image",
                    )
                }
            cur.execute(
                "SELECT stage,attempt,event,at,reason,next_run FROM ticket_events WHERE ticket_id=%s ORDER BY seq",
                (str(ticket_id),),
            )
            ticket["history"] = cur.fetchall()
            cur.execute(
                "SELECT id,state,note,at FROM followup_events WHERE ticket_id=%s ORDER BY id",
                (str(ticket_id),),
            )
            ticket["followups"] = cur.fetchall()
        return ticket


def list_tickets(
    environment,
    status,
    severity,
    route_category,
    limit,
    offset,
    device_serial=None,
    owner=None,
    workflow=None,
):
    with connection() as cur:
        cur.execute(
            """
            SELECT id,description,status,created_at,updated_at,device_serial,province_ambassador,followup_state,workflow,
                   outcome->>'severity' AS severity,
                   outcome->>'route_category' AS route_category
              FROM tickets
             WHERE environment=%s
               AND (%s IS NULL OR reporter=%s) AND (%s IS NULL OR workflow=%s)
               AND (%s IS NULL OR status=%s)
               AND (%s IS NULL OR outcome->>'severity'=%s)
               AND (%s IS NULL OR outcome->>'route_category'=%s)
               AND (%s IS NULL OR upper(device_serial)=upper(%s))
             ORDER BY created_at DESC,id DESC LIMIT %s OFFSET %s
        """,
            (
                environment,
                owner,
                owner,
                workflow,
                workflow,
                status,
                status,
                severity,
                severity,
                route_category,
                route_category,
                device_serial,
                device_serial,
                limit + 1,
                offset,
            ),
        )
        rows = cur.fetchall()
        if owner:
            for row in rows:
                for field in ("severity", "route_category", "followup_state"):
                    row.pop(field)
    return {
        "items": rows[:limit],
        "next_offset": offset + limit if len(rows) > limit else None,
    }


def status_counts(environment):
    with connection() as cur:
        cur.execute(
            "SELECT status,count(*) AS n FROM tickets WHERE environment=%s GROUP BY status",
            (environment,),
        )
        counts = {row["status"]: row["n"] for row in cur.fetchall()}
    return {"ticket_count": sum(counts.values()), "by_status": counts}


if __name__ == "__main__":
    migrate()
