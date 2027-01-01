"""Call accounting is reserved before a remote request so lost responses stay unknown."""

import json
import os
from contextlib import contextmanager
from contextvars import ContextVar
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, Field

from . import db

current_job = ContextVar("current_job", default=None)


@contextmanager
def local(job, model):
    counts = {"tokens": 0}
    if not job or not job.get("ticket_id"):
        yield counts
        return
    with db.connection() as cur:
        cur.execute(
            """INSERT INTO model_calls(ticket_id,stage,attempt,model,tariff,input_tokens,cached_tokens,
                    output_tokens,cost_usd) VALUES (%s,%s,%s,%s,'local',0,0,0,0) RETURNING id""",
            (job["ticket_id"], job["stage"], job["attempts"], model),
        )
        ident = cur.fetchone()["id"]
    error = None
    try:
        yield counts
    except Exception:
        error = "local_processing_error"
        raise
    finally:
        with db.connection() as cur:
            cur.execute(
                "UPDATE model_calls SET ended_at=clock_timestamp(),error_code=%s,input_tokens=%s WHERE id=%s",
                (error, counts["tokens"], ident),
            )


class BudgetLimit(Exception):
    pass


class Tariff(BaseModel):
    version: str = Field(pattern=r"\S")
    input: Decimal = Field(gt=0, allow_inf_nan=False)
    cached: Decimal = Field(ge=0, allow_inf_nan=False)
    output: Decimal = Field(gt=0, allow_inf_nan=False)


def remote_start(model, max_output, *, max_input=1_048_576):
    job = current_job.get()
    if not job or not job.get("ticket_id"):
        raise BudgetLimit()
    try:
        tariffs = json.loads(os.getenv("SNAPTRIAGE_PRICES_JSON") or "{}", parse_float=Decimal)
        prices = Tariff.model_validate(tariffs[model])
        call_limit = int(os.getenv("RUBI_AI_CALLS_24H", "60"))
        budget = Decimal(os.getenv("RUBI_AI_USD_24H", "5"))
        cap = (
            Decimal(os.environ["RUBI_AI_USD_TOTAL"]) if "RUBI_AI_USD_TOTAL" in os.environ else None
        )
    except (ValueError, KeyError, TypeError, InvalidOperation):
        raise BudgetLimit() from None
    if not budget.is_finite() or budget <= 0:
        raise BudgetLimit()
    if cap is not None and (not cap.is_finite() or cap <= 0):
        raise BudgetLimit()
    # Keep the reservation for lost responses. Unknown request shapes reserve the full window.
    if not 0 < max_input <= 1_048_576:
        raise BudgetLimit()
    reserve = (
        max(prices.input, prices.cached) * max_input + prices.output * max_output
    ) / 1_000_000
    with db.connection() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(57183201)")
        if cap is not None:
            cur.execute("""SELECT coalesce(sum(coalesce(cost_usd,reserved_usd)),0) AS spend,
                    count(*) FILTER(WHERE cost_usd IS NULL AND reserved_usd IS NULL) AS unknown
                    FROM model_calls WHERE remote""")
            lifetime = cur.fetchone()
            if lifetime["unknown"] or lifetime["spend"] + reserve > cap:
                raise BudgetLimit()
        cur.execute("""SELECT count(*) AS calls,coalesce(sum(coalesce(cost_usd,reserved_usd)),0) AS spend,
                 count(*) FILTER(WHERE cost_usd IS NULL AND reserved_usd IS NULL) AS unbounded
                 FROM model_calls WHERE remote AND started_at>now()-interval '24 hours'""")
        window = cur.fetchone()
        cur.execute(
            "SELECT count(*) AS n FROM model_calls WHERE remote AND ticket_id=%s",
            (job["ticket_id"],),
        )
        if (
            cur.fetchone()["n"] >= 2
            or window["calls"] >= call_limit
            or window["unbounded"]
            or window["spend"] + reserve > budget
        ):
            raise BudgetLimit()
        cur.execute(
            """INSERT INTO model_calls(ticket_id,stage,attempt,model,tariff,remote,reserved_usd)
                    VALUES (%s,%s,%s,%s,%s,true,%s) RETURNING id""",
            (job["ticket_id"], job["stage"], job["attempts"], model, prices.version, reserve),
        )
        return cur.fetchone()["id"], prices


def token_counts(metadata):
    if not isinstance(metadata, dict):
        return None
    gross = metadata.get("promptTokenCount")
    cached = metadata.get("cachedContentTokenCount", 0)
    total = metadata.get("totalTokenCount")
    if not all(type(n) is int for n in (gross, cached, total)):
        return None
    if not 0 <= cached <= gross <= total <= 2_147_483_647:
        return None
    return gross - cached, cached, total - gross


def remote_end(call, metadata=None, error=None):
    ident, prices = call
    if ident is None:
        return
    inp = cached = out = cost = None
    counts = token_counts(metadata)
    if counts is not None:
        inp, cached, out = counts
        cost = (inp * prices.input + cached * prices.cached + out * prices.output) / 1_000_000
    with db.connection() as cur:
        cur.execute(
            """UPDATE model_calls SET ended_at=clock_timestamp(),input_tokens=%s,cached_tokens=%s,
                    output_tokens=%s,cost_usd=%s,error_code=%s WHERE id=%s""",
            (inp, cached, out, cost, error, ident),
        )


def report(environment, days):
    with db.connection() as cur:
        cur.execute(
            """WITH cohort AS (
            SELECT * FROM tickets WHERE environment=%s AND created_at>=now()-%s*interval '1 day'
        ), first_pick AS (
            SELECT ticket_id,min(at) FILTER (WHERE event='started') AS picked, max(at) FILTER (WHERE event IN ('completed','stopped')) AS analyzed FROM ticket_events GROUP BY ticket_id
        ) SELECT count(*) AS tickets, count(*) FILTER (WHERE workflow='closed' AND reporter IS NOT NULL
              AND EXISTS(SELECT 1 FROM ticket_messages m WHERE m.ticket_id=cohort.id AND sender='system')
              AND NOT EXISTS(SELECT 1 FROM ticket_messages m WHERE m.ticket_id=cohort.id AND sender='operator')
              AND NOT EXISTS(SELECT 1 FROM followup_events f WHERE f.ticket_id=cohort.id AND f.state='referred')) AS auto_resolved,
            count(*) FILTER(WHERE outcome->>'route_category'='self_fix' AND followup_state='resolved' AND NOT EXISTS (SELECT 1 FROM followup_events f WHERE f.ticket_id=cohort.id AND f.state='referred') AND NOT EXISTS (SELECT 1 FROM ticket_messages m WHERE m.ticket_id=cohort.id AND m.sender='operator')) AS self_fix, count(*) FILTER(WHERE status='Needs Human Review') AS reviews,
            count(*) FILTER(WHERE status IN ('Ready','Needs Human Review')) AS finished,
            avg(extract(epoch from picked-created_at)) AS queue_seconds,
            avg(extract(epoch from analyzed-picked)) FILTER(WHERE status IN ('Ready','Needs Human Review')) AS analysis_seconds,
            avg(extract(epoch from analyzed-created_at)) FILTER(WHERE status IN ('Ready','Needs Human Review')) AS total_seconds
            FROM cohort LEFT JOIN first_pick ON ticket_id=id""",
            (environment, days),
        )
        result = dict(cur.fetchone())
        cur.execute(
            """SELECT count(c.id) AS calls,count(*) FILTER (WHERE c.remote) AS remote_calls,
                    coalesce(sum(coalesce(input_tokens,0)+coalesce(cached_tokens,0)+coalesce(output_tokens,0)) FILTER (WHERE c.remote),0) AS remote_tokens,count(*) FILTER(WHERE c.cost_usd IS NULL) AS unknown_calls,
                    coalesce(sum(c.cost_usd),0) AS known_usd,coalesce(sum(input_tokens),0) AS input_tokens,
                    coalesce(sum(cached_tokens),0) AS cached_tokens,coalesce(sum(output_tokens),0) AS output_tokens
                    FROM model_calls c JOIN tickets t ON t.id=c.ticket_id
                    WHERE environment=%s AND c.started_at>=now()-%s*interval '1 day'""",
            (environment, days),
        )
        result.update(cur.fetchone())
        cur.execute(
            """SELECT stage,count(*) FILTER(WHERE event='retry') AS retries,
                    count(*) FILTER(WHERE event IN ('retry','stopped','lease_expired')) AS errors FROM ticket_events e
                    JOIN tickets t ON e.ticket_id=t.id WHERE environment=%s AND t.created_at>=now()-%s*interval '1 day'
                    GROUP BY stage ORDER BY stage""",
            (environment, days),
        )
        result["stages"] = cur.fetchall()
        cur.execute(
            """SELECT coalesce(sum(cost_usd),0) AS known_usd,coalesce(sum(tokens),0) AS tokens
                     FROM index_runs WHERE at>=now()-%s*interval '1 day'""",
            (days,),
        )
        result["shared_index"] = cur.fetchone()
        result["days"] = days
        return result


def details(environment, ticket_id):
    with db.connection() as cur:
        cur.execute(
            "SELECT id FROM tickets WHERE id=%s AND environment=%s",
            (str(ticket_id), environment),
        )
        if not cur.fetchone():
            return None
        cur.execute(
            """SELECT stage,attempt,model,tariff,started_at,ended_at,input_tokens,cached_tokens,
                     output_tokens,cost_usd,error_code FROM model_calls WHERE ticket_id=%s ORDER BY id""",
            (str(ticket_id),),
        )
        return cur.fetchall()
