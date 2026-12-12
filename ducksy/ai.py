"""Reviewed door for features to ask a free-tier LLM (Google Gemini) for short text replies.

Safety rules enforced here (features cannot bypass them):
- Text in, text out only: no tools/function calling, no URL fetching, no images.
- Fixed SYSTEM_PROMPT sets Duck$y's persona and tone rules; feature `instructions` are
  always appended under "Feature instructions:", never replacing SYSTEM_PROMPT.
- Inputs and outputs are length-capped (prompt 1500, instructions 1000, output 1900 chars).
- Off switch: returns None without any network call if GEMINI_API_KEY is missing or
  AI_ENABLED is "0", "false", or "no".
- Rate limits persisted via Store("ai") and reset daily in settings.TIMEZONE:
  25/day per user, 300/day total, 10s per-user cooldown. Requests are counted when sent.
- Gemini safetySettings block medium-and-above for all harm categories; blocked or empty
  responses return None.
- Output cleanup strips whitespace, neutralizes @everyone/@here, and truncates to 1900 chars.
- Privacy: only prompt text (and system/feature instructions) is sent to Google; no
  usernames, user IDs, or guild info leave the bot. Keys and full prompts are never logged.
"""

from __future__ import annotations

import logging
import os
import re
from datetime import datetime
from typing import Any

import aiohttp

from ducksy import settings
from ducksy.storage import Store

log = logging.getLogger(__name__)

# Flash-Lite with minimal thinking answers in about a second. Tested in December 2026: the
# full Flash model took 40-60s on the free tier, often hit 503 "high demand", and spent the
# reply budget thinking, so answers came back cut off. Override with env AI_MODEL.
DEFAULT_MODEL = "gemini-3.5-flash-lite"
API_URL_TEMPLATE = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
TIMEOUT = aiohttp.ClientTimeout(total=15)

MAX_PROMPT_CHARS = 1500
MAX_INSTRUCTIONS_CHARS = 1000
MAX_OUTPUT_CHARS = 1900

DAILY_USER_LIMIT = 25
DAILY_TOTAL_LIMIT = 300
COOLDOWN_SECONDS = 10

OFF_VALUES = frozenset({"0", "false", "no"})

HARM_CATEGORIES = (
    "HARM_CATEGORY_HARASSMENT",
    "HARM_CATEGORY_HATE_SPEECH",
    "HARM_CATEGORY_SEXUALLY_EXPLICIT",
    "HARM_CATEGORY_DANGEROUS_CONTENT",
    "HARM_CATEGORY_CIVIC_INTEGRITY",
)

BLOCKED_FINISH_REASONS = frozenset(
    {"SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII"}
)

SYSTEM_PROMPT = (
    "You are Duck$y, the cheerful, slightly unhinged gambling duck mascot of a Discord server "
    "for friends who bet fake money (DucksBucks) on sports. "
    "Keep every reply short (just a few sentences). "
    "Keep it fun for the whole group: nothing hateful, sexual, or targeting real people outside "
    "the friend group. "
    "Never claim to be a human. "
    "Never output @everyone or @here."
)

_MENTION_RE = re.compile(r"@(everyone|here)", re.IGNORECASE)


def limits_message() -> str:
    """Friendly fallback line features can send when ask() returns None."""
    return "Duck$y's brain is tapped out for now. Try again later. 🦆"


def _now() -> datetime:
    return datetime.now(settings.TIMEZONE)


def _is_enabled() -> tuple[bool, str]:
    enabled = os.environ.get("AI_ENABLED", "").strip().lower()
    if enabled in OFF_VALUES:
        return False, ""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return False, ""
    return True, api_key


def _model_name() -> str:
    return os.environ.get("AI_MODEL", "").strip() or DEFAULT_MODEL


def _build_system_prompt(instructions: str) -> str:
    clean = instructions.strip()[:MAX_INSTRUCTIONS_CHARS]
    if not clean:
        return SYSTEM_PROMPT
    return f"{SYSTEM_PROMPT}\n\nFeature instructions:\n{clean}"


def _clean_output(text: str) -> str:
    cleaned = _MENTION_RE.sub("@\u200b\\1", text.strip())
    return cleaned[:MAX_OUTPUT_CHARS]


def _extract_text(data: dict[str, Any] | None) -> str | None:
    if not isinstance(data, dict):
        return None
    feedback = data.get("promptFeedback")
    if isinstance(feedback, dict) and feedback.get("blockReason"):
        return None
    candidates = data.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        return None
    first = candidates[0]
    if not isinstance(first, dict):
        return None
    if first.get("finishReason") in BLOCKED_FINISH_REASONS:
        return None
    content = first.get("content")
    if not isinstance(content, dict):
        return None
    parts = content.get("parts")
    if not isinstance(parts, list):
        return None
    chunks = [
        part["text"]
        for part in parts
        if isinstance(part, dict) and isinstance(part.get("text"), str) and not part.get("thought")
    ]
    joined = "".join(chunks)
    cleaned = _clean_output(joined)
    return cleaned or None


def _check_and_record_usage(user_id: int) -> bool:
    """Check cooldown and daily limits; if allowed, record this request and return True."""
    now = _now()
    today = now.date().isoformat()
    now_ts = now.timestamp()
    uid = str(user_id)

    store = Store("ai")
    data = store.load()
    if data.get("date") != today:
        raw_last = data.get("last_used")
        prev_last: dict[str, Any] = raw_last if isinstance(raw_last, dict) else {}
        data = {
            "date": today,
            "total": 0,
            "users": {},
            "last_used": {
                k: v
                for k, v in prev_last.items()
                if isinstance(v, (int, float)) and now_ts - v < COOLDOWN_SECONDS
            },
        }

    total = int(data.get("total", 0))
    users: dict[str, int] = data.setdefault("users", {})
    last_used: dict[str, float] = data.setdefault("last_used", {})

    if total >= DAILY_TOTAL_LIMIT:
        log.info("AI daily total limit reached (%d/%d)", total, DAILY_TOTAL_LIMIT)
        return False

    user_count = int(users.get(uid, 0))
    if user_count >= DAILY_USER_LIMIT:
        log.info("AI daily user limit reached (%d/%d)", user_count, DAILY_USER_LIMIT)
        return False

    last_ts = last_used.get(uid)
    if isinstance(last_ts, (int, float)) and now_ts - last_ts < COOLDOWN_SECONDS:
        log.info("AI per-user cooldown active")
        return False

    data["total"] = total + 1
    users[uid] = user_count + 1
    last_used[uid] = now_ts
    store.save(data)
    return True


async def post_json(url: str, payload: dict[str, Any], api_key: str) -> dict[str, Any] | None:
    """POST JSON to Gemini and return the parsed JSON body, or None on any failure."""
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
    }
    try:
        async with aiohttp.ClientSession(timeout=TIMEOUT) as session:
            async with session.post(url, json=payload, headers=headers) as resp:
                resp.raise_for_status()
                body = await resp.json()
                return body if isinstance(body, dict) else None
    except aiohttp.ClientResponseError as e:
        log.warning("Gemini API HTTP error: status=%s", e.status)
        return None
    except (TimeoutError, aiohttp.ClientError, ValueError, TypeError) as e:
        log.warning("Gemini API request failed: %s", type(e).__name__)
        return None


async def ask(prompt: str, *, user_id: int, instructions: str = "") -> str | None:
    """Ask Gemini for a short text reply as Duck$y, or return None if unavailable/limited."""
    enabled, api_key = _is_enabled()
    if not enabled:
        return None

    clean_prompt = prompt.strip()[:MAX_PROMPT_CHARS]
    if not clean_prompt:
        return None

    if not _check_and_record_usage(user_id):
        return None

    payload: dict[str, Any] = {
        "systemInstruction": {"parts": [{"text": _build_system_prompt(instructions)}]},
        "contents": [{"role": "user", "parts": [{"text": clean_prompt}]}],
        "generationConfig": {
            "maxOutputTokens": 300,
            "temperature": 0.9,
            "thinkingConfig": {"thinkingLevel": "minimal"},  # see DEFAULT_MODEL
        },
        "safetySettings": [
            {"category": category, "threshold": "BLOCK_MEDIUM_AND_ABOVE"}
            for category in HARM_CATEGORIES
        ],
    }

    url = API_URL_TEMPLATE.format(model=_model_name())
    response = await post_json(url, payload, api_key)
    return _extract_text(response)
