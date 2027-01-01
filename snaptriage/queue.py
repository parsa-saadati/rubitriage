"""Lease one stage at a time. All network work happens after claim commits."""

import random
import uuid
from contextlib import contextmanager
from threading import Event, Thread

from psycopg2.extras import Json

from .db import connection
from .model_triage import approved_reply

LEASE_SECONDS = 45
STATES = {
    "log": "Analyzing Log",
    "image": "Analyzing Image",
    "search": "Searching Docs",
    "merge": "Generating Triage",
}


def event(cur, job, kind, reason=None, next_run=None):
    cur.execute(
        """
        INSERT INTO ticket_events(ticket_id,stage,attempt,event,reason,next_run)
        VALUES (%s,%s,%s,%s,%s,%s)
    """,
        (job["ticket_id"], job["stage"], job["attempts"], kind, reason, next_run),
    )


def claim(ticket_id=None):
    with connection() as cur:
        cur.execute(
            """
            SELECT j.*,t.reporter,t.description,t.log_text,t.image_data,t.image_mime,t.observations
            FROM jobs j JOIN tickets t ON t.id=j.ticket_id
            WHERE next_run <= clock_timestamp() AND (owner IS NULL OR lease_until <= clock_timestamp())
              AND (%s::uuid IS NULL OR j.ticket_id=%s::uuid)
            ORDER BY next_run, j.created_at,j.ticket_id LIMIT 1 FOR UPDATE OF j SKIP LOCKED
        """,
            (ticket_id, ticket_id),
        )
        job = cur.fetchone()
        if not job:
            return None
        if job["owner"]:
            event(cur, job, "lease_expired")
        if job["attempts"] == 3:
            human_review(cur, job, "attempts_exhausted")
            return {"finished": True}
        job["owner"] = str(uuid.uuid4())
        job["attempts"] += 1
        cur.execute(
            """
            UPDATE jobs SET owner=%s,attempts=%s,lease_until=clock_timestamp()+%s * interval '1 second'
            WHERE ticket_id=%s
        """,
            (job["owner"], job["attempts"], LEASE_SECONDS, job["ticket_id"]),
        )
        cur.execute(
            "UPDATE tickets SET status=%s,updated_at=clock_timestamp() WHERE id=%s",
            (STATES[job["stage"]], job["ticket_id"]),
        )
        event(cur, job, "started")
        return job


def owns(cur, job):
    cur.execute(
        """
        SELECT 1 FROM jobs WHERE ticket_id=%s AND owner=%s AND lease_until>clock_timestamp() FOR UPDATE
    """,
        (job["ticket_id"], job["owner"]),
    )
    return cur.fetchone() is not None


def renew(job):
    with connection() as cur:
        cur.execute(
            """
            UPDATE jobs SET lease_until=clock_timestamp()+%s * interval '1 second'
            WHERE ticket_id=%s AND owner=%s AND lease_until>clock_timestamp()
        """,
            (LEASE_SECONDS, job["ticket_id"], job["owner"]),
        )
        return cur.rowcount == 1


@contextmanager
def heartbeat(job):
    stopped = Event()

    def extend():
        while not stopped.wait(max(0.1, LEASE_SECONDS / 3)):
            if not renew(job):
                return

    keeper = Thread(target=extend, daemon=True)
    keeper.start()
    try:
        yield
    finally:
        stopped.set()
        keeper.join()


def terminal(cur, job, status, outcome):
    if status == "Needs Human Review":
        question = outcome.get("question")
        question = question or "لطفاً زمان رخداد و پیام روی صفحه را بفرستید."
        outcome = {**outcome, "question": question, "customer_reply_draft": question}
    message = approved_reply(job, status, outcome)
    workflow = "ambassador" if message else "support"
    if message:
        outcome = {
            **outcome,
            "reply_origin": "model_template"
            if outcome.get("decision_source") == "model_template"
            else "system",
        }
        cur.execute(
            "INSERT INTO ticket_messages(ticket_id,sender,body) VALUES (%s,'system',%s)",
            (job["ticket_id"], message),
        )
    cur.execute(
        "UPDATE tickets SET status=%s,outcome=%s,workflow=%s,updated_at=clock_timestamp() WHERE id=%s",
        (status, Json(outcome), workflow, job["ticket_id"]),
    )
    cur.execute("DELETE FROM jobs WHERE ticket_id=%s", (job["ticket_id"],))


def human_review(cur, job, reason):
    event(cur, job, "stopped", reason)
    if job["stage"] == "image" and job["description"].strip():
        advance(
            cur,
            job,
            {
                "state": "unavailable",
                "reason": reason,
                "signal": "none",
                "entity": None,
                "findings": [],
            },
        )
        return
    terminal(
        cur,
        job,
        "Needs Human Review",
        {
            "reason": reason,
            "question": "زمان رخداد، شمارهٔ پیگیری و تصویر یا لاگ همان مرحله را می‌فرستید؟",
        },
    )


def advance(cur, job, result):
    stage = "merge" if job["stage"] == "search" else "search"
    if job["stage"] == "log" and job["image_data"]:
        stage = "image"
    cur.execute(
        "UPDATE tickets SET observations=observations || %s::jsonb WHERE id=%s",
        (Json({job["stage"]: result}), job["ticket_id"]),
    )
    cur.execute(
        """
        UPDATE jobs SET stage=%s,attempts=0,owner=NULL,lease_until=NULL,next_run=clock_timestamp()
        WHERE ticket_id=%s
    """,
        (stage, job["ticket_id"]),
    )


def finish(job, result):
    with connection() as cur:
        if not owns(cur, job):
            return False
        event(cur, job, "completed")
        if job["stage"] == "merge":
            terminal(cur, job, *result)
        else:
            advance(cur, job, result)
        return True


def failure(job, reason, *, retryable, retry_after=0):
    """Return the delay only when this worker scheduled another attempt."""
    with connection() as cur:
        if not owns(cur, job):
            return None
        if not retryable or job["attempts"] >= 3:
            human_review(cur, job, reason)
        else:
            delay = max(2 ** (job["attempts"] - 1) + random.random(), retry_after)
            cur.execute(
                """
                UPDATE jobs SET owner=NULL,lease_until=NULL,next_run=clock_timestamp()+%s * interval '1 second'
                WHERE ticket_id=%s RETURNING next_run
            """,
                (delay, job["ticket_id"]),
            )
            event(cur, job, "retry", reason, cur.fetchone()["next_run"])
            return delay
        return None
