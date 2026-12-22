"""Durable GitHub delivery. Only an explicitly approved, server-generated payload can leave."""

import argparse
import hashlib
import json
import os
import re
import sys
import uuid

import httpx
from fastapi import HTTPException
from psycopg2.extras import Json

from . import db
from .model_triage import demo_mode


def repository():
    if demo_mode():
        return "rubitech/demo"
    name = os.getenv("SNAPTRIAGE_GITHUB_REPO", "").strip()
    return name if re.fullmatch(r"[\w.-]+/[\w.-]+", name, re.ASCII) else None


def preview(environment, ticket_id):
    repo = repository()
    with db.connection() as cur:
        cur.execute(
            "SELECT id,status,outcome,log_text FROM tickets WHERE id=%s AND environment=%s",
            (str(ticket_id), environment),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, "تیکت پیدا نشد.")
        cur.execute(
            """SELECT state,number,url,labels,problem,approved_by,created_at,updated_at FROM issue_exports
                       WHERE ticket_id=%s AND repo=%s""",
            (str(ticket_id), repo),
        )
        delivery = cur.fetchone()
    outcome = row["outcome"] or {}
    route = outcome.get("route_category")
    eligible = bool(
        repo
        and row["status"] == "Ready"
        and route in {"regional_repair", "platform_tech", "asset_recovery"}
    )
    result = {"eligible": eligible, "repo": repo, "delivery": delivery}
    if not eligible:
        return result
    severity = outcome["severity"]
    marker = f"<!-- snaptriage:{ticket_id} -->"
    payload = {
        "title": f"[RubiTriage] {route} · {str(ticket_id)[:8]}",
        "body": f"پروندهٔ داخلی {ticket_id}\nمسیر پیشنهادی {route}\nشدت {severity}\n\n{marker}",
        "labels": ["route:" + route, "severity:" + severity],
    }
    digest = hashlib.sha256(json.dumps([repo, payload], sort_keys=True).encode()).hexdigest()
    return result | {"payload": payload, "digest": digest}


def approve(operator, ticket_id, digest, retry=False):
    info = preview(operator.environment, ticket_id)
    if info["delivery"] and info["delivery"]["state"] == "published":
        return info["delivery"]
    if not info["eligible"] or digest != info.get("digest"):
        raise HTTPException(409, "شرایط انتشار یا پیش‌نمایش تغییر کرده است.")
    repo = info["repo"]
    if (
        not demo_mode()
        and os.getenv("SNAPTRIAGE_GITHUB_MODE", "rest") == "rest"
        and not os.getenv("SNAPTRIAGE_GITHUB_ENABLED", "")
    ):
        raise HTTPException(409, "اتصال ارسال GitHub روی سرویس فعال نشده است.")
    with db.connection() as cur:
        cur.execute(
            """INSERT INTO issue_exports(ticket_id,repo,state,approved_by,payload)
                    VALUES (%s,%s,'queued',%s,%s) ON CONFLICT DO NOTHING""",
            (str(ticket_id), repo, operator.username, Json(info["payload"])),
        )
        if demo_mode():
            cur.execute(
                "UPDATE issue_exports SET state='demo_saved' WHERE ticket_id=%s AND repo=%s",
                (str(ticket_id), repo),
            )
        # Any retry after an uncertain creation needs a separate operator confirmation.
        cur.execute(
            """UPDATE issue_exports SET state=CASE WHEN number IS NOT NULL THEN 'repair'
                    WHEN state='uncertain' AND %s THEN 'queued' WHEN state='failed' THEN 'queued' ELSE state END,
                    updated_at=clock_timestamp() WHERE ticket_id=%s AND repo=%s AND state IN ('partial','failed','uncertain')""",
            (retry, str(ticket_id), repo),
        )
    return preview(operator.environment, ticket_id)["delivery"]


def claim():
    with db.connection() as cur:
        cur.execute(
            """SELECT * FROM issue_exports WHERE repo=%s AND
                    (state IN ('queued','reconcile','repair') OR
                    (state='sending' AND updated_at<now()-interval '2 minutes'))
                    ORDER BY updated_at LIMIT 1 FOR UPDATE SKIP LOCKED""",
            (repository(),),
        )
        row = cur.fetchone()
        if not row:
            return None
        row["action"] = {"queued": "create", "repair": "repair"}.get(row["state"], "lookup")
        row["owner"] = str(uuid.uuid4())
        cur.execute(
            "UPDATE issue_exports SET state='sending',owner=%s,updated_at=now() WHERE ticket_id=%s AND repo=%s",
            (row["owner"], row["ticket_id"], row["repo"]),
        )
        return row


def save(row, state, problem=None, number=None, labels=None):
    url = f"https://github.com/{row['repo']}/issues/{number}" if number else None
    with db.connection() as cur:
        cur.execute(
            """UPDATE issue_exports SET state=%s,problem=%s,number=coalesce(%s,number),
                    url=coalesce(%s,url),labels=coalesce(%s,labels),owner=NULL,updated_at=clock_timestamp()
                    WHERE ticket_id=%s AND repo=%s AND owner=%s""",
            (
                state,
                problem,
                number,
                url,
                labels,
                row["ticket_id"],
                row["repo"],
                row["owner"],
            ),
        )


def accept(row, issue):
    n = issue.get("number")
    if (
        type(n) is not int
        or n < 1
        or issue.get("html_url", "").casefold()
        != f"https://github.com/{row['repo']}/issues/{n}".casefold()
        or f"<!-- snaptriage:{row['ticket_id']} -->" not in (issue.get("body") or "")
        or (row["number"] and row["number"] != n)
        or "pull_request" in issue
    ):
        save(row, "uncertain", "invalid_receipt")
        return
    labels = [v["name"] if isinstance(v, dict) else v for v in issue.get("labels", [])]
    complete = set(row["payload"]["labels"]) <= set(labels)
    save(
        row,
        "published" if complete else "partial",
        None if complete else "labels_missing",
        n,
        labels,
    )


def dispatch(row, client):
    base = f"https://api.github.com/repos/{row['repo']}/issues"
    action = row["action"]
    try:
        if action == "create":
            resp = client.post(base, json=row["payload"])
        elif action == "repair":
            resp = client.post(
                f"{base}/{row['number']}/labels",
                json={"labels": row["payload"]["labels"]},
            )
            resp.raise_for_status()
            resp = client.get(f"{base}/{row['number']}")
        elif row["number"]:
            resp = client.get(f"{base}/{row['number']}")
        else:
            matches = []
            for page in range(1, 11):
                resp = client.get(
                    base,
                    params={
                        "state": "all",
                        "since": row["created_at"].isoformat(),
                        "per_page": 100,
                        "page": page,
                    },
                )
                resp.raise_for_status()
                batch = resp.json()
                matches.extend(
                    i
                    for i in batch
                    if "pull_request" not in i
                    and f"<!-- snaptriage:{row['ticket_id']} -->" in (i.get("body") or "")
                )
                if len(batch) < 100:
                    break
            if len(matches) == 1:
                accept(row, matches[0])
            else:
                save(row, "uncertain", "marker_not_unique_or_missing")
            return
        resp.raise_for_status()
        accept(row, resp.json())
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        if action == "create" and code >= 500:
            save(row, "reconcile", "github_response_uncertain")
        else:
            save(
                row,
                "partial" if row["number"] else ("uncertain" if action == "lookup" else "failed"),
                f"github_{code}",
            )
    except (httpx.RequestError, ValueError, TypeError, KeyError):
        save(
            row,
            "reconcile" if action == "create" else ("partial" if row["number"] else "uncertain"),
            "github_response_uncertain",
        )


def run_one():
    if demo_mode() or os.getenv("SNAPTRIAGE_GITHUB_MODE", "rest") != "rest" or not repository():
        return False
    token = os.getenv("SNAPTRIAGE_GITHUB_TOKEN")
    if not token:
        return False
    row = claim()
    if not row:
        return False
    with httpx.Client(
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
        },
        timeout=15,
        follow_redirects=False,
    ) as client:
        dispatch(row, client)
    return True


def bridge():
    # For an authenticated external connector. A receipt must come from a fresh GitHub read.
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("claim", "receipt", "uncertain"))
    op = parser.parse_args().operation
    if os.getenv("SNAPTRIAGE_GITHUB_MODE") != "connector":
        parser.error("Configure connector transport first.")
    if op == "claim":
        row = claim()
        print(
            json.dumps(
                {
                    k: row[k]
                    for k in (
                        "ticket_id",
                        "owner",
                        "action",
                        "repo",
                        "number",
                        "payload",
                    )
                }
                if row
                else None,
                default=str,
                ensure_ascii=False,
            )
        )
        return
    data = json.load(sys.stdin)
    with db.connection() as cur:
        cur.execute(
            "SELECT * FROM issue_exports WHERE repo=%s AND owner=%s AND state='sending'",
            (repository(), data["owner"]),
        )
        row = cur.fetchone()
    if not row:
        parser.error("Claim is no longer current.")
    if op == "receipt":
        accept(row, data["issue"])
    else:
        save(row, "uncertain", "connector_response_uncertain")


if __name__ == "__main__":
    bridge()
