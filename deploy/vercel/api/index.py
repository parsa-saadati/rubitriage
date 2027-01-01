"""Vercel's Python entry point for the real portal and its authenticated queue."""

import os
from pathlib import Path

os.environ.update(
    DEMO_MODE="false",
    RUBI_INLINE_JOBS="1",
    RUBI_RATE_STORE="postgres",
    RUBI_AI_CALLS_24H="10",
    RUBI_AI_USD_24H="0.30",
    RUBI_AI_USD_TOTAL="0.30",
    RUBI_REPORTS_PER_HOUR="5",
    SNAPTRIAGE_TRIAGE="gemini",
    SNAPTRIAGE_VISION="gemini",
    SNAPTRIAGE_GEMINI_MODEL="gemini-3.1-flash-lite",
    SNAPTRIAGE_PRICES_JSON='{"gemini-3.1-flash-lite":{"version":"standard-text-image","input":0.25,"cached":0.025,"output":1.50}}',
    SNAPTRIAGE_ENCODER=str(Path(__file__).resolve().parents[1] / "encoder"),
    TOKENIZERS_PARALLELISM="false",
)

from snaptriage.api import app  # noqa: E402, F401
