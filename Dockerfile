FROM node:24-alpine AS web
WORKDIR /ui
COPY web/package*.json ./
RUN npm ci
COPY web ./
RUN npm run build

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-fas \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY scripts/fetch_encoder.py /tmp/fetch_encoder.py
ENV SNAPTRIAGE_ENCODER=/opt/encoder
ARG RUBI_LIGHTWEIGHT=0
RUN if [ "$RUBI_LIGHTWEIGHT" != "1" ]; then python /tmp/fetch_encoder.py /opt/encoder; fi
COPY snaptriage snaptriage
COPY knowledge_base knowledge_base
COPY --from=web /ui/dist snaptriage/static
USER 65534:65534
CMD ["python","-m","uvicorn","snaptriage.api:app","--host","0.0.0.0","--port","8000","--no-proxy-headers"]
