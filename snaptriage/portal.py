"""Role-scoped account management and public ticket conversations."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg2.errors import UniqueViolation
from pydantic import BaseModel, Field, SecretStr

from . import auth, db

router = APIRouter(prefix="/v1")


def activity(cur, user, action, target):
    cur.execute(
        "INSERT INTO portal_activity(environment,actor,action,target) VALUES (%s,%s,%s,%s)",
        (user.environment, user.username, action, str(target)),
    )


class Member(BaseModel):
    username: str = Field(pattern=r"^[a-zA-Z0-9_.-]{2,64}$")
    password: SecretStr = Field(min_length=12, max_length=256)
    role: Literal["ambassador", "operator"]


@router.get("/members")
def members(user=Depends(auth.require_lead)):
    with db.connection() as cur:
        cur.execute(
            "SELECT username,role,active FROM operators WHERE environment=%s ORDER BY active DESC,username",
            (user.environment,),
        )
        return cur.fetchall()


@router.post("/members", status_code=201)
def add_member(body: Member, user=Depends(auth.require_lead)):
    try:
        with db.connection() as cur:
            auth.insert_operator(
                cur, body.username, user.environment, body.role, body.password.get_secret_value()
            )
            activity(cur, user, "created_member", body.username)
    except UniqueViolation:
        raise HTTPException(409, "این نام کاربری در دسترس نیست.") from None
    return {"username": body.username}


class Access(BaseModel):
    active: bool


@router.patch("/members/{username}")
def set_access(username: str, body: Access, user=Depends(auth.require_lead)):
    with db.connection() as cur:
        cur.execute(
            "UPDATE operators SET active=%s WHERE username=%s AND environment=%s AND role <> 'lead' RETURNING username",
            (body.active, username, user.environment),
        )
        if not cur.fetchone():
            raise HTTPException(404, "حساب قابل مدیریت پیدا نشد.")
        if not body.active:
            cur.execute("DELETE FROM operator_sessions WHERE username=%s", (username,))
        activity(cur, user, "enabled_member" if body.active else "disabled_member", username)
    return {"active": body.active}


ACTIVITY_SQL = """WITH events AS (
                SELECT 'a'||a.id AS id,a.actor,a.action,a.target,a.at,t.device_serial,t.workflow,o.role AS actor_role,t.reporter,left(t.description,140) AS title,
                    CASE WHEN a.action IN ('submitted','reply','escalate','resolve') THEN 'ticket' ELSE 'account' END AS kind,t.province_ambassador
                FROM portal_activity a LEFT JOIN tickets t ON a.action IN ('submitted','reply','escalate','resolve')
                    AND t.environment=a.environment AND t.id=CASE WHEN a.action IN ('submitted','reply','escalate','resolve') THEN a.target::uuid END
                LEFT JOIN operators o ON o.username=a.actor AND o.environment=a.environment
                WHERE a.environment=%(env)s
                UNION ALL
                SELECT 'm'||m.id, CASE WHEN t.outcome->>'reply_origin'='model_template' THEN 'Gemini' ELSE 'راهنمای محلی' END,
                    CASE WHEN t.outcome->>'reply_origin'='model_template' THEN 'model_reply' ELSE 'auto_reply' END,
                    t.id::text,m.at,t.device_serial,t.workflow,'system',t.reporter,left(t.description,140),'ticket',t.province_ambassador
                FROM ticket_messages m JOIN tickets t ON t.id=m.ticket_id WHERE m.sender='system' AND t.environment=%(env)s
                UNION ALL
                SELECT 'h'||t.id, CASE WHEN t.outcome->>'decision_source' IN ('model','model_template') THEN 'Gemini' ELSE 'سامانه' END,
                    'handoff',t.id::text,finished.at,t.device_serial,t.workflow,'system',t.reporter,left(t.description,140),'ticket',t.province_ambassador
                FROM tickets t JOIN LATERAL (
                    SELECT at FROM ticket_events WHERE ticket_id=t.id AND event IN ('completed','stopped') ORDER BY seq DESC LIMIT 1
                ) finished ON true
                WHERE t.environment=%(env)s AND t.reporter IS NOT NULL AND t.outcome IS NOT NULL
                  AND NOT EXISTS (SELECT 1 FROM ticket_messages m WHERE m.ticket_id=t.id AND m.sender='system')
            ) """


@router.get("/activity")
def recent_activity(user=Depends(auth.require_lead)):
    with db.connection() as cur:
        cur.execute(
            ACTIVITY_SQL + "SELECT * FROM events ORDER BY at DESC,id DESC LIMIT 50",
            {"env": user.environment},
        )
        return cur.fetchall()


@router.get("/activity/groups")
def activity_groups(
    action: str = Query("", max_length=32),
    workflow: str = Query("", max_length=16),
    q: str = Query("", max_length=160),
    offset: int = Query(0, ge=0),
    until: datetime | None = None,
    user=Depends(auth.require_lead),
):
    with db.connection() as cur:
        cur.execute("SELECT coalesce(%s::timestamptz,now()) AS cutoff", (until,))
        cutoff = cur.fetchone()["cutoff"]
        cur.execute(
            ACTIVITY_SQL
            + """
            , matched AS (
                SELECT DISTINCT ON(kind,target) kind,target,device_serial,reporter,province_ambassador,title,workflow,action,at,id
                FROM events WHERE at<=%(until)s AND (%(action)s='' OR action=%(action)s)
                AND (%(workflow)s='' OR workflow=%(workflow)s)
                AND (%(q)s='' OR strpos(lower(concat_ws(' ',target,device_serial,reporter,province_ambassador,title)),lower(%(q)s))>0)
                ORDER BY kind,target,at DESC,id DESC
            ) SELECT * FROM matched ORDER BY at DESC,kind,target LIMIT 51 OFFSET %(offset)s""",
            dict(
                env=user.environment,
                until=cutoff,
                action=action,
                workflow=workflow,
                q=q.strip(),
                offset=offset,
            ),
        )
        rows = cur.fetchall()
        return {
            "items": rows[:50],
            "until": cutoff,
            "next_offset": offset + 50 if len(rows) > 50 else None,
        }


@router.get("/activity/history")
def activity_history(
    kind: Literal["ticket", "account"],
    target: str = Query(min_length=1, max_length=128),
    user=Depends(auth.require_lead),
):
    with db.connection() as cur:
        cur.execute(
            ACTIVITY_SQL
            + "SELECT * FROM events WHERE kind=%(kind)s AND target=%(target)s ORDER BY at DESC,id DESC",
            dict(env=user.environment, kind=kind, target=target),
        )
        return cur.fetchall()


class Transition(BaseModel):
    action: Literal["reply", "escalate", "resolve"]
    body: str = Field(default="", max_length=2200)
    revision: int = Field(ge=0)


@router.post("/tickets/{ticket_id}/conversation")
def respond(ticket_id: UUID, body: Transition, user=Depends(auth.current_operator)):
    ambassador = user.role == "ambassador"
    if (body.action == "reply") == ambassador:
        raise HTTPException(403, "این اقدام برای نقش شما در دسترس نیست.")
    message = body.body.strip()
    if "\x00" in message or (body.action == "reply" and not message):
        raise HTTPException(422, "متن پاسخ را وارد کنید.")
    with db.connection() as cur:
        cur.execute(
            """SELECT workflow,revision,reporter FROM tickets WHERE id=%s AND environment=%s
            AND (%s IS NULL OR reporter=%s) FOR UPDATE""",
            (
                str(ticket_id),
                user.environment,
                user.username if ambassador else None,
                user.username,
            ),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, "پرونده پیدا نشد.")
        expected = "support" if body.action == "reply" else "ambassador"
        if row["workflow"] != expected or row["revision"] != body.revision:
            raise HTTPException(409, "وضعیت پرونده تغییر کرده است. آخرین پیام‌ها را ببینید.")
        if body.action == "reply" and not row["reporter"]:
            raise HTTPException(409, "این پروندهٔ قدیمی حساب سفیر ندارد.")
        state, followup = {
            "reply": ("ambassador", "open"),
            "resolve": ("closed", "resolved"),
            "escalate": ("support", "referred"),
        }[body.action]
        if not message:
            message = (
                "مشکل حل شد." if body.action == "resolve" else "مشکل ادامه دارد. لطفاً بررسی کنید."
            )
        cur.execute(
            "INSERT INTO ticket_messages(ticket_id,sender,body) VALUES (%s,%s,%s)",
            (str(ticket_id), "ambassador" if ambassador else "operator", message),
        )
        cur.execute(
            "UPDATE tickets SET workflow=%s,followup_state=%s,revision=revision+1,updated_at=now() WHERE id=%s",
            (state, followup, str(ticket_id)),
        )
        if body.action != "reply":
            cur.execute(
                "INSERT INTO followup_events(ticket_id,state,note,operator) VALUES (%s,%s,%s,%s)",
                (str(ticket_id), followup, message, user.username),
            )
        activity(cur, user, body.action, ticket_id)
    return {"workflow": state}
