"""Reviewed door for features to read JSON from Nick-approved websites.

Features can't make web requests directly (the safety check blocks `aiohttp`, `requests`, ...),
so this module is the one reviewed place that fetches JSON from approved public APIs.

Rules enforced here:
- HTTPS only.
- The hostname must exactly match a key in `APPROVED_SITES` (no subdomain matching, no IP
  addresses, no userinfo like `user@host`, and no non-default ports).
- Redirects are not followed (`allow_redirects=False`); any 3xx response returns `None`.
- Response bodies are capped at 1 MB (read in chunks; reading stops and returns `None` past the
  cap).
- Total request timeout is 10 seconds.
- Fixed headers (`Accept: application/json` and Duck$y's `User-Agent`); features cannot pass
  custom headers.
- No cookies are kept between calls.
- Per-site politeness: at most 30 requests per minute per host (sliding window); requests over
  the limit return `None`.
- Never raises: a disallowed URL logs at `ERROR` with the reason and returns `None`; any other
  failure (rate limit, redirect, HTTP error, timeout, oversized body, invalid JSON) logs at
  `WARNING` and returns `None`.
"""

from __future__ import annotations

import collections
import json
import logging
import time
from typing import Any
from urllib.parse import urlsplit

import aiohttp

# Want a new site added? Ask Nick — adding one is a one-line PR Nick reviews.
APPROVED_SITES: dict[str, str] = {
    "icanhazdadjoke.com": "dad jokes",
    "api.open-meteo.com": "weather forecasts, free, no key",
    "geocoding-api.open-meteo.com": "city name -> coordinates for the weather API",
    "opentdb.com": "trivia questions",
    "site.api.espn.com": "live sports scores",
    "datasets-server.huggingface.co": "AITA story archive for /aita (public, no key)",
}

log = logging.getLogger(__name__)

HEADERS = {
    "Accept": "application/json",
    "User-Agent": "Duck$y Discord bot (https://github.com/nick-gerrard/ducksbucksbot)",
}
TIMEOUT = aiohttp.ClientTimeout(total=10)
MAX_BYTES = 1024 * 1024  # 1 MB
CHUNK_SIZE = 64 * 1024
MAX_REQUESTS_PER_MINUTE = 30
RATE_WINDOW_SECONDS = 60.0

_request_times: dict[str, collections.deque[float]] = collections.defaultdict(collections.deque)


def _validate_url(url: str) -> tuple[str | None, str | None]:
    """Return `(host, None)` if `url` is approved, or `(None, reason)` if not."""
    if not isinstance(url, str) or not url:
        return None, "URL must be a non-empty string"
    if any(ch.isspace() or ord(ch) < 32 for ch in url):
        return None, "URL contains whitespace or control characters"

    parsed = urlsplit(url)
    if parsed.scheme != "https":
        return None, f"scheme must be https (got {parsed.scheme!r})"
    if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
        return None, "URL must not include userinfo"
    if "\\" in parsed.netloc:
        return None, "URL host contains invalid characters"

    try:
        port = parsed.port
    except ValueError:
        return None, "URL has an invalid port"
    if port is not None and port != 443:
        return None, f"non-default port {port} is not allowed"

    host = parsed.hostname
    if not host or host not in APPROVED_SITES:
        return None, f"host {host!r} is not in APPROVED_SITES"

    return host, None


def is_approved(url: str) -> bool:
    """Return True if `url` passes all approval rules (pure check, no network)."""
    host, _ = _validate_url(url)
    return host is not None


def _allow_request(host: str) -> bool:
    """Record a request against `host`'s sliding window, or return False if over the limit."""
    now = time.monotonic()
    window = _request_times[host]
    cutoff = now - RATE_WINDOW_SECONDS
    while window and window[0] <= cutoff:
        window.popleft()
    if len(window) >= MAX_REQUESTS_PER_MINUTE:
        return False
    window.append(now)
    return True


async def _fetch_json(url: str, host: str, params: dict[str, str] | None) -> Any | None:
    """Perform the HTTP GET and return parsed JSON, or None on any failure."""
    try:
        async with aiohttp.ClientSession(
            timeout=TIMEOUT,
            headers=HEADERS,
            cookie_jar=aiohttp.DummyCookieJar(),
        ) as session:
            async with session.get(url, params=params, allow_redirects=False) as resp:
                if 300 <= resp.status < 400:
                    log.warning(
                        "web request to %s was redirected (HTTP %s); redirects are not followed",
                        host,
                        resp.status,
                    )
                    return None
                if resp.status >= 400:
                    log.warning("web request to %s failed with HTTP %s", host, resp.status)
                    return None

                chunks: list[bytes] = []
                total = 0
                async for chunk in resp.content.iter_chunked(CHUNK_SIZE):
                    total += len(chunk)
                    if total > MAX_BYTES:
                        log.warning("web response from %s exceeded %d bytes", host, MAX_BYTES)
                        return None
                    chunks.append(chunk)

                return json.loads(b"".join(chunks))
    except (TimeoutError, aiohttp.ClientError, ValueError) as e:
        log.warning("web request to %s failed: %s", host, e)
        return None


async def get_json(url: str, params: dict[str, str | int | float] | None = None) -> Any | None:
    """GET JSON from an approved HTTPS URL, or return None on any error."""
    host, reason = _validate_url(url)
    if host is None:
        log.error("disallowed URL %r: %s", url, reason)
        return None

    if not _allow_request(host):
        log.warning(
            "rate limit reached for %s (%d requests/min)",
            host,
            MAX_REQUESTS_PER_MINUTE,
        )
        return None

    clean_params = {k: str(v) for k, v in params.items()} if params is not None else None
    return await _fetch_json(url, host, clean_params)
