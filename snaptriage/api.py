import hashlib
import html
import logging
import os
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, SecretStr
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import auth, db, github, portal, uploads, usage
from .model_triage import demo_mode
from .rubi_schema import SCENARIOS, RouteCategory, Severity, demo_result


class ApiError(BaseModel):
    code: str
    message: str
    request_id: UUID


app = FastAPI(
    title="RubiTriage",
    version="0.13.0",
    responses={n: {"model": ApiError} for n in (401, 403, 404, 409, 413, 415, 422, 429, 500, 503)},
)


app.include_router(portal.router)


def error(request, status, code, message, headers=None):
    request_id = request.state.request_id
    route = request.scope.get("route")
    logging.getLogger("uvicorn.error").log(
        logging.ERROR if status >= 500 else logging.INFO,
        "request_id=%s method=%s route=%s status=%s code=%s",
        request_id,
        request.method,
        getattr(route, "path", "unmatched"),
        status,
        code,
    )
    return JSONResponse(
        status_code=status,
        content={"code": code, "message": message, "request_id": request_id},
        headers={
            **(headers or {}),
            "X-Request-ID": request_id,
            "Cache-Control": "no-store",
        },
    )


@app.middleware("http")
async def identify_request(request: Request, call_next):
    request.state.request_id = str(uuid4())
    response = await call_next(request)
    response.headers["X-Request-ID"] = request.state.request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path == "/" or (
        response.status_code == 404
        and response.headers.get("content-type", "").startswith("text/html")
    ):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; img-src 'self' blob: data:"
        )
    if request.url.path.startswith("/v1/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(StarletteHTTPException)
async def http_error(request, exc):
    if (
        exc.status_code == 404
        and request.method == "GET"
        and request.url.path.split("/")[1] not in {"v1", "health", "assets", "samples", "docs"}
        and "text/html" in request.headers.get("accept", "")
        and (STATIC / "index.html").is_file()
    ):
        return FileResponse(
            STATIC / "index.html", status_code=404, headers={"Cache-Control": "no-store"}
        )
    codes = {
        400: "bad_request",
        401: "authentication_required",
        403: "forbidden",
        404: "not_found",
        405: "method_not_allowed",
        409: "idempotency_conflict",
        413: "payload_too_large",
        415: "unsupported_media",
        422: "invalid_input",
        429: "rate_limited",
        503: "rate_limiter_unavailable",
    }
    return error(
        request,
        exc.status_code,
        codes.get(exc.status_code, "http_error"),
        exc.detail,
        exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    fields = ", ".join(str(e["loc"][-1]) for e in exc.errors() if e["loc"])
    return error(request, 422, "invalid_input", f"مقدار ورودی را بررسی کنید ({fields}).")


@app.exception_handler(Exception)
async def internal_error(request, exc):
    return error(request, 500, "internal_error", "خطای داخلی سرویس. شناسهٔ پیگیری را نگه دارید.")


@app.get("/health/ready", include_in_schema=False)
def ready():
    with db.connection() as cur:
        cur.execute("SELECT 1 FROM schema_migrations LIMIT 1")
    return {"status": "ready"}


@app.post("/v1/auth/login")
def sign_in(request: Request, form: OAuth2PasswordRequestForm = Depends()):
    auth.throttle_login(request.client.host, form.username)
    token = auth.login(form.username, form.password)
    if not token:
        raise HTTPException(
            401, "نام کاربری یا رمز معتبر نیست.", headers={"WWW-Authenticate": "Bearer"}
        )
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": auth.SESSION_SECONDS,
    }


class BrowserLogin(BaseModel):
    username: str = Field(max_length=128)
    password: SecretStr = Field(max_length=256)
    role: Literal["ambassador", "operator", "lead"] | None = None


@app.post("/v1/auth/session")
def browser_login(body: BrowserLogin, request: Request, response: Response):
    if request.headers.get("X-Rubi-Request") != "portal":
        raise HTTPException(403, "درخواست معتبر نیست.")
    auth.throttle_login(request.client.host, body.username)
    try:
        token = auth.login(body.username, body.password.get_secret_value(), body.role, explain=True)
    except auth.LoginDenied as exc:
        raise HTTPException(401, str(exc)) from None
    if not token:
        raise HTTPException(401, "نام کاربری یا رمز عبور درست نیست.")
    local_demo = demo_mode() and request.url.hostname in ("localhost", "127.0.0.1", "::1")
    response.set_cookie(
        "rubi_session",
        token,
        httponly=True,
        secure=not local_demo,
        samesite="strict",
        max_age=auth.SESSION_SECONDS,
    )
    operator = auth.current_operator(token)
    return {"role": operator.role, "username": operator.username}


@app.post("/v1/auth/logout", status_code=204)
def sign_out(
    token: str = Depends(auth.session_token),
    operator: auth.Operator = Depends(auth.current_operator),
):
    auth.revoke(token)
    response = Response(status_code=204)
    response.delete_cookie("rubi_session")
    return response


@app.post(
    "/v1/tickets",
    status_code=202,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["description"],
                        "properties": {
                            "device_serial": {"type": "string"},
                            "province_ambassador": {"type": "string"},
                            "description": {"type": "string"},
                            "log_text": {"type": "string"},
                            "image": {"type": "string", "format": "binary"},
                        },
                    }
                }
            },
        }
    },
)
async def create_ticket(
    request: Request,
    background: BackgroundTasks,
    idempotency_key: str | None = Header(None, max_length=128),
    operator: auth.Operator = Depends(auth.current_operator),
):
    if idempotency_key is not None and not idempotency_key.strip():
        raise HTTPException(422, "کلید تکرار خالی است.")
    form = await uploads.parse_form(request)
    try:
        allowed = {
            "description",
            "image",
            "log_text",
            "device_serial",
            "province_ambassador",
        }
        if set(form) - allowed or len(form.multi_items()) != len(form):
            raise HTTPException(422, "فیلد ناشناخته یا تکراری است.")
        description, log_text, image = (
            form.get("description", ""),
            form.get("log_text", ""),
            form.get("image"),
        )
        device_serial = form.get("device_serial") or None
        province_ambassador = form.get("province_ambassador") or None
        if (
            not isinstance(description, str)
            or not isinstance(log_text, str)
            or not all(
                value is None or isinstance(value, str)
                for value in (device_serial, province_ambassador)
            )
        ):
            raise HTTPException(422, "شرح و لاگ باید متنی باشند.")
        description = description.strip()
        if not description or "\x00" in description + log_text:
            raise HTTPException(422, "شرح معتبر برای ثبت گزارش لازم است.")
        if len(description.encode()) > 8192 or len(log_text.encode()) > 32768:
            raise HTTPException(413, "شرح تا ۸ KiB و لاگ تا ۳۲ KiB پذیرفته می‌شود.")
        device_serial = device_serial.strip().upper() if device_serial else None
        province_ambassador = province_ambassador.strip() if province_ambassador else None
        if any("\x00" in (v or "") for v in (device_serial, province_ambassador)):
            raise HTTPException(422, "مشخصات دستگاه معتبر نیست.")
        if len(device_serial or "") > 80 or len(province_ambassador or "") > 160:
            raise HTTPException(413, "مشخصات دستگاه بیش از حد مجاز است.")
        clean = mime = digest = None
        if image is not None:
            if not isinstance(image, UploadFile):
                raise HTTPException(422, "ضمیمه باید فایل تصویر باشد.")
            raw = await image.read(uploads.MAX_IMAGE + 1)
            if len(raw) > uploads.MAX_IMAGE:
                raise HTTPException(413, f"حجم تصویر بیشتر از {uploads.IMAGE_MIB} MiB است.")
            await run_in_threadpool(uploads.reserve_image, request.client.host)
            clean, mime = await run_in_threadpool(uploads.sanitize, raw, image.content_type)
            digest = hashlib.sha256(raw).hexdigest()
    finally:
        await form.close()
    try:
        receipt = await run_in_threadpool(
            db.submit,
            operator.environment,
            description,
            log_text if log_text.strip() else "",
            idempotency_key,
            clean,
            mime,
            digest,
            device_serial,
            province_ambassador,
            operator,
        )
        if os.getenv("RUBI_INLINE_JOBS") == "1":
            from .worker import process_ticket

            background.add_task(process_ticket, receipt["id"])
        return receipt
    except db.SubmissionLimit:
        raise HTTPException(
            429, "سقف ثبت گزارش این ساعت پر شده است. پیگیری پرونده‌های قبلی در دسترس است."
        ) from None
    except db.KeyConflict:
        raise HTTPException(409, "این کلید قبلاً برای ورودی دیگری استفاده شده است.") from None


@app.get("/v1/rubi/scenarios")
def rubi_scenarios():
    """Return sample reports only when the demo is enabled."""
    if not demo_mode():
        return {}
    return {name: {**data, "id": name} for name, data in SCENARIOS.items()}


@app.get("/v1/rubi/demo/{scenario}")
def rubi_demo(scenario: str, operator=Depends(auth.require_staff)):
    """Return a pre-validated result when the demo has no model or database available."""
    if not demo_mode() or scenario not in SCENARIOS:
        raise HTTPException(404, "سناریوی روبیتک پیدا نشد.")
    return {
        "scenario": scenario,
        "ticket": SCENARIOS[scenario],
        "result": demo_result(scenario).model_dump(),
    }


@app.get("/v1/tickets")
def list_tickets(
    status: Literal[
        "Queued",
        "Analyzing Log",
        "Analyzing Image",
        "Searching Docs",
        "Generating Triage",
        "Ready",
        "Needs Human Review",
    ]
    | None = None,
    workflow: Literal["processing", "support", "ambassador", "closed"] | None = None,
    severity: Severity | None = None,
    device_serial: str | None = Query(None, max_length=80),
    route_category: RouteCategory | None = None,
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0, le=2**63 - 1),
    operator: auth.Operator = Depends(auth.current_operator),
):
    if operator.role == "ambassador" and (severity or route_category):
        raise HTTPException(403, "این فیلتر مخصوص پشتیبانی است.")
    return db.list_tickets(
        operator.environment,
        status,
        severity,
        route_category,
        limit,
        offset,
        device_serial,
        operator.username if operator.role == "ambassador" else None,
        workflow,
    )


@app.get("/v1/metrics")
def metrics(
    days: int | None = Query(None, ge=1, le=365),
    operator: auth.Operator = Depends(auth.require_lead),
):
    """Current ticket counts in the authenticated technical lead's environment."""
    return (
        usage.report(operator.environment, days) if days else db.status_counts(operator.environment)
    )


@app.get("/v1/tickets/{ticket_id}")
def read_ticket(
    ticket_id: UUID,
    background: BackgroundTasks,
    operator: auth.Operator = Depends(auth.current_operator),
):
    ticket = db.fetch(
        operator.environment,
        ticket_id,
        operator.username if operator.role == "ambassador" else None,
    )
    if ticket is None:
        raise HTTPException(404, "تیکت پیدا نشد.")
    if ticket["workflow"] == "processing" and os.getenv("RUBI_INLINE_JOBS") == "1":
        # Resume interrupted work without making the status response wait on Gemini.
        from .worker import process_ticket

        background.add_task(process_ticket, str(ticket_id))
    return ticket


@app.get("/v1/tickets/{ticket_id}/attachment")
def ticket_attachment(ticket_id: UUID, operator: auth.Operator = Depends(auth.current_operator)):
    with db.connection() as cur:
        owner = operator.username if operator.role == "ambassador" else None
        cur.execute(
            """SELECT image_data,image_mime FROM tickets WHERE id=%s AND environment=%s
                        AND (%s IS NULL OR reporter=%s) AND image_data IS NOT NULL""",
            (str(ticket_id), operator.environment, owner, owner),
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(404, "پیوست پیدا نشد.")
    return Response(
        bytes(row["image_data"]),
        media_type=row["image_mime"],
        headers={"Cache-Control": "private, no-store"},
    )


@app.get("/docs/{slug}", response_class=HTMLResponse, include_in_schema=False)
def product_doc(slug: str, operator=Depends(auth.require_staff)):
    with db.connection() as cur:
        cur.execute(
            "SELECT title,body,url FROM product_documents WHERE split_part(url,'#',1)=%s",
            ("/docs/" + slug,),
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(404, "سند پیدا نشد.")
    title = html.escape(row["title"])
    anchor = html.escape(row["url"].split("#")[-1])
    return (
        f'<html lang="fa" dir="rtl"><meta charset="UTF-8"><title>{title}</title><main style="max-width:52rem;margin:3rem auto;font:18px/2 sans-serif"><h1 id="{anchor}">{title}</h1>'
        + "".join(
            "<p>" + html.escape(p) + "</p>"
            for p in row["body"].split("\n\n")
            if not p.startswith("#")
        )
        + "</main></html>"
    )


@app.get("/v1/me")
def me(operator: auth.Operator = Depends(auth.current_operator)):
    return operator


@app.get("/v1/tickets/{ticket_id}/usage")
def ticket_usage(ticket_id: UUID, operator: auth.Operator = Depends(auth.require_lead)):
    data = usage.details(operator.environment, ticket_id)
    if data is None:
        raise HTTPException(404, "تیکت پیدا نشد.")
    return data


class PublishApproval(BaseModel):
    digest: str
    confirm_retry: bool = False


@app.get("/v1/tickets/{ticket_id}/github-issue")
def issue_preview(ticket_id: UUID, operator: auth.Operator = Depends(auth.require_staff)):
    return github.preview(operator.environment, ticket_id)


@app.post("/v1/tickets/{ticket_id}/github-issue", status_code=202)
def issue_publish(
    ticket_id: UUID,
    body: PublishApproval,
    response: Response,
    operator: auth.Operator = Depends(auth.require_staff),
):
    result = github.approve(operator, ticket_id, body.digest, body.confirm_retry)
    if result["state"] == "published":
        response.status_code = 200
    return result


@app.get("/v1/config")
def config():
    return {"demo": demo_mode()}


@app.get("/v1/guides")
def guides(operator: auth.Operator = Depends(auth.require_staff)):
    with db.connection() as cur:
        cur.execute("SELECT id,title,url,body FROM product_documents ORDER BY id")
        return cur.fetchall()


class Followup(BaseModel):
    state: Literal["open", "referred", "resolved"]
    note: str
    last_event: int = 0


@app.post("/v1/tickets/{ticket_id}/followups")
def followup(
    ticket_id: UUID, body: Followup, operator: auth.Operator = Depends(auth.require_staff)
):
    note = body.note.strip()
    if not note or len(note) > 600 or "\x00" in note:
        raise HTTPException(422, "شرح پیگیری را در یک تا ۶۰۰ نویسه بنویسید.")
    with db.connection() as cur:
        cur.execute(
            "SELECT status,reporter FROM tickets WHERE id=%s AND environment=%s FOR UPDATE",
            (str(ticket_id), operator.environment),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, "پرونده پیدا نشد.")
        if row["reporter"]:
            raise HTTPException(409, "برای این پرونده از گفت‌وگو با سفیر استفاده کنید.")
        if row["status"] not in ("Ready", "Needs Human Review"):
            raise HTTPException(409, "بررسی اولیه هنوز تمام نشده است.")
        cur.execute(
            "SELECT id,state,note,operator FROM followup_events WHERE ticket_id=%s ORDER BY id DESC LIMIT 1",
            (str(ticket_id),),
        )
        latest = cur.fetchone()
        if (latest["id"] if latest else 0) != body.last_event:
            if latest and (latest["state"], latest["note"], latest["operator"]) == (
                body.state,
                note,
                operator.username,
            ):
                return {"id": latest["id"]}
            raise HTTPException(409, "پیگیری تازه‌ای ثبت شده است. صفحه را بازخوانی کنید.")
        cur.execute(
            "INSERT INTO followup_events(ticket_id,state,note,operator) VALUES (%s,%s,%s,%s) RETURNING id",
            (str(ticket_id), body.state, note, operator.username),
        )
        event = cur.fetchone()
        cur.execute(
            "UPDATE tickets SET followup_state=%s WHERE id=%s", (body.state, str(ticket_id))
        )
        cur.execute(
            "UPDATE tickets SET workflow=%s, updated_at=now() WHERE id=%s",
            ("closed" if body.state == "resolved" else "support", str(ticket_id)),
        )
        return event


class CheckChange(BaseModel):
    item: str
    checked: bool


@app.put("/v1/tickets/{ticket_id}/safeguards")
def update_check(
    ticket_id: UUID,
    body: CheckChange,
    operator: auth.Operator = Depends(auth.require_staff),
):
    with db.connection() as cur:
        cur.execute(
            "SELECT outcome,checked_safeguards FROM tickets WHERE id=%s AND environment=%s FOR UPDATE",
            (str(ticket_id), operator.environment),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, "گزارش پیدا نشد.")
        if body.item not in (row["outcome"] or {}).get("required_safeguards", []):
            raise HTTPException(422, "مورد انتخاب‌شده در چک‌لیست این گزارش نیست.")
        checked = set(row["checked_safeguards"])
        if body.checked:
            checked.add(body.item)
        else:
            checked.discard(body.item)
        cur.execute(
            "UPDATE tickets SET checked_safeguards=%s WHERE id=%s",
            (sorted(checked), str(ticket_id)),
        )
        return {"checked_safeguards": sorted(checked)}


STATIC = Path(__file__).with_name("static")
if not STATIC.is_dir():
    STATIC = Path(__file__).resolve().parents[1] / "web/dist"
if demo_mode() and (STATIC / "samples").is_dir():
    app.mount("/samples", StaticFiles(directory=STATIC / "samples"), name="samples")
if (STATIC / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")


@app.get("/", include_in_schema=False)
def workbench():
    if not (STATIC / "index.html").exists():
        raise HTTPException(503, "رابط اپراتور را با npm run build در پوشهٔ web بسازید.")
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})
