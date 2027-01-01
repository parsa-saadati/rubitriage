import hashlib
import math
import os
from io import BytesIO
from uuid import uuid4

from fastapi import HTTPException
from PIL import Image, ImageOps, UnidentifiedImageError
from python_multipart.exceptions import MultipartParseError
from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry
from starlette.formparsers import FormParser, MultiPartException, MultiPartParser

IMAGE_MIB = 4 if os.getenv("VERCEL") == "1" else 5
MAX_IMAGE = IMAGE_MIB * 1024**2
MAX_PIXELS = 16_000_000
MAX_BODY = MAX_IMAGE + 128 * 1024

WINDOW = """
local clock = redis.call('TIME')
local ms = clock[1] * 1000 + math.floor(clock[2] / 1000)
redis.call('ZREMRANGEBYSCORE',KEYS[1],'-inf',ms-60000)
if redis.call('ZCARD',KEYS[1]) >= 5 then
    local oldest = redis.call('ZRANGE',KEYS[1],0,0,'WITHSCORES')
    return tonumber(oldest[2])+60000-ms
end
redis.call('ZADD',KEYS[1],ms,ARGV[1])
redis.call('PEXPIRE',KEYS[1],60000)
return 0
"""


def reserve_image(ip):
    key = "snaptriage:image:" + hashlib.sha256(ip.encode()).hexdigest()
    if os.getenv("RUBI_RATE_STORE") == "postgres":
        from . import db

        with db.connection() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (key,))
            cur.execute(
                "DELETE FROM image_requests WHERE received_at <= clock_timestamp()-interval '1 minute'"
            )
            cur.execute(
                "SELECT count(*) AS n, extract(epoch FROM min(received_at)+interval '1 minute'-clock_timestamp()) AS wait FROM image_requests WHERE peer=%s",
                (key,),
            )
            row = cur.fetchone()
            if row["n"] >= 5:
                raise HTTPException(
                    429,
                    "تا یک دقیقه دیگر دوباره تصویر بفرستید.",
                    headers={"Retry-After": str(max(1, math.ceil(row["wait"])))},
                )
            cur.execute("INSERT INTO image_requests(peer) VALUES (%s)", (key,))
        return
    try:
        with Redis.from_url(
            os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0"),
            socket_connect_timeout=1,
            socket_timeout=1,
            retry=Retry(NoBackoff(), 0),
        ) as client:
            wait = client.eval(WINDOW, 1, key, uuid4().hex)
    except (RedisError, OSError):
        raise HTTPException(503, "کنترل نرخ تصویر در دسترس نیست.") from None
    if wait:
        raise HTTPException(
            429,
            "سقف درخواست تصویر در این دقیقه پر شده است.",
            headers={"Retry-After": str(max(1, math.ceil(wait / 1000)))},
        )


class BodyTooLarge(MultiPartException):
    pass


async def parse_form(request):
    async def bounded():
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > MAX_BODY:
                raise BodyTooLarge("body too large")
            yield chunk

    kind = request.headers.get("content-type", "").partition(";")[0].lower()
    try:
        if kind == "multipart/form-data":
            return await MultiPartParser(
                request.headers,
                bounded(),
                max_files=1,
                max_fields=4,
                max_part_size=MAX_BODY,
            ).parse()
        if kind == "application/x-www-form-urlencoded":
            return await FormParser(request.headers, bounded()).parse()
    except BodyTooLarge:
        raise HTTPException(413, "حجم درخواست بیشتر از سقف مجاز است.") from None
    except (MultiPartException, MultipartParseError, ValueError):
        raise HTTPException(422, "فرم یا ضمیمه معتبر نیست.") from None
    raise HTTPException(415, "ورودی فرم پشتیبانی نمی‌شود.")


def sanitize(data, declared):
    if len(data) > MAX_IMAGE:
        raise HTTPException(413, f"حجم تصویر بیشتر از {IMAGE_MIB} MiB است.")
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        fmt, mime = "PNG", "image/png"
    elif data.startswith(b"\xff\xd8\xff"):
        fmt, mime = "JPEG", "image/jpeg"
    else:
        raise HTTPException(415, "تصویر باید PNG یا JPEG باشد.")
    if declared not in (None, "", "application/octet-stream", mime):
        raise HTTPException(415, "نوع اعلام‌شده با بایت‌های تصویر سازگار نیست.")
    try:
        with Image.open(BytesIO(data)) as src:
            if src.width * src.height > MAX_PIXELS:
                raise HTTPException(413, "تصویر بیش از ۱۶ میلیون پیکسل دارد.")
            if src.format != fmt or getattr(src, "n_frames", 1) != 1:
                raise HTTPException(415, "فقط تصویر تک‌فریم پذیرفته می‌شود.")
            src.verify()
        with Image.open(BytesIO(data)) as src:
            src.load()
            upright = ImageOps.exif_transpose(src)
            mode = "RGBA" if fmt == "PNG" and upright.has_transparency_data else "RGB"
            clean = upright.convert(mode)
            clean.info.clear()
            output = BytesIO()
            clean.save(output, format=fmt)
            if os.getenv("VERCEL") == "1" and output.tell() > MAX_IMAGE:
                raise HTTPException(413, "تصویر پس از پردازش بزرگ است. لطفاً تصویر کوچک‌تری بفرستید.")
            return output.getvalue(), mime
    except Image.DecompressionBombError:
        raise HTTPException(413, "ابعاد تصویر بیش از حد مجاز است.") from None
    except (OSError, ValueError, SyntaxError, UnidentifiedImageError):
        raise HTTPException(422, "تصویر ناقص یا خراب است.") from None
