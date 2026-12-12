"""Reviewed door for features to fetch posts from Reddit (r/AmItheAsshole).

Features can't make web requests themselves (the safety check blocks `aiohttp`, `requests`, ...),
so this module is the one reviewed place that talks to Reddit. Every function returns None instead
of raising when Reddit is down, slow, or blocking requests, so a feature only has to handle "no
post".

Two modes:
- Unauthenticated (default): GET https://www.reddit.com/r/AmItheAsshole/top.json?t=week&limit=100
  with a descriptive User-Agent. As of December 2026 Reddit answers this with 403 "Blocked" even
  from home connections, so in practice /aita needs the OAuth mode below.
- App-only OAuth: when both `REDDIT_CLIENT_ID` and `REDDIT_CLIENT_SECRET` are set in the
  environment, requests a bearer token from https://www.reddit.com/api/v1/access_token
  (grant_type=client_credentials) and fetches from
  https://oauth.reddit.com/r/AmItheAsshole/top?t=week&limit=100. The token is cached in memory
  until shortly before it expires.
"""

from __future__ import annotations

import logging
import os
import random
import time
from typing import Any

import aiohttp

log = logging.getLogger(__name__)

PUBLIC_AITA_URL = "https://www.reddit.com/r/AmItheAsshole/top.json"
OAUTH_AITA_URL = "https://oauth.reddit.com/r/AmItheAsshole/top"
OAUTH_TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
LISTING_PARAMS = {"t": "week", "limit": "100"}

USER_AGENT = "Duck$y Discord bot (https://github.com/nick-gerrard/ducksbucksbot)"
HEADERS = {
    "Accept": "application/json",
    "User-Agent": USER_AGENT,
}
TIMEOUT = aiohttp.ClientTimeout(total=8)  # features defer() first, but don't keep people waiting

_REMOVED_TEXTS = {"", "[removed]", "[deleted]"}
_SKIP_TITLE_PREFIXES = ("META", "UPDATE")

_oauth_token: str | None = None
_oauth_expires_at: float = 0.0


async def _get_oauth_token(
    session: aiohttp.ClientSession, client_id: str, client_secret: str
) -> str | None:
    """Return a cached app-only OAuth bearer token, or fetch a fresh one."""
    global _oauth_token, _oauth_expires_at

    if _oauth_token and time.monotonic() < _oauth_expires_at:
        return _oauth_token

    try:
        async with session.post(
            OAUTH_TOKEN_URL,
            auth=aiohttp.BasicAuth(client_id, client_secret),
            data={"grant_type": "client_credentials"},
            headers={"User-Agent": USER_AGENT},
        ) as resp:
            resp.raise_for_status()
            payload = await resp.json()
    except (TimeoutError, aiohttp.ClientError, ValueError) as e:
        log.warning("reddit oauth token request failed: %s", e)
        return None

    token = payload.get("access_token") if isinstance(payload, dict) else None
    if not isinstance(token, str) or not token:
        log.warning("reddit oauth token response missing access_token")
        return None

    expires_in = payload.get("expires_in", 3600)
    try:
        ttl = max(0.0, float(expires_in) - 60.0)
    except (TypeError, ValueError):
        ttl = 300.0

    _oauth_token = token
    _oauth_expires_at = time.monotonic() + ttl
    return _oauth_token


async def fetch_listing() -> Any | None:
    """Fetch the r/AmItheAsshole top weekly listing JSON, or None on any failure."""
    global _oauth_token, _oauth_expires_at

    client_id = os.environ.get("REDDIT_CLIENT_ID", "").strip()
    client_secret = os.environ.get("REDDIT_CLIENT_SECRET", "").strip()

    try:
        async with aiohttp.ClientSession(timeout=TIMEOUT) as session:
            if client_id and client_secret:
                token = await _get_oauth_token(session, client_id, client_secret)
                if not token:
                    return None
                url = OAUTH_AITA_URL
                headers = {**HEADERS, "Authorization": f"bearer {token}"}
            else:
                url = PUBLIC_AITA_URL
                headers = HEADERS

            async with session.get(url, params=LISTING_PARAMS, headers=headers) as resp:
                if resp.status == 401 and client_id and client_secret:
                    _oauth_token = None
                    _oauth_expires_at = 0.0
                resp.raise_for_status()
                return await resp.json()
    except (TimeoutError, aiohttp.ClientError, ValueError) as e:
        log.warning("reddit listing fetch failed: %s", e)
        return None


def pick_post(listing_json: Any, exclude: set[str]) -> dict[str, Any] | None:
    """Filter a Reddit listing dict and return a random eligible AITA post, or None."""
    if not isinstance(listing_json, dict):
        return None
    data = listing_json.get("data")
    if not isinstance(data, dict):
        return None
    children = data.get("children")
    if not isinstance(children, list):
        return None

    candidates: list[dict[str, Any]] = []
    for child in children:
        if not isinstance(child, dict):
            continue
        post = child.get("data")
        if not isinstance(post, dict):
            continue

        post_id = post.get("id")
        if not isinstance(post_id, str) or not post_id or post_id in exclude:
            continue
        if post.get("over_18") or post.get("stickied") or not post.get("is_self"):
            continue

        title = post.get("title")
        if not isinstance(title, str) or not title.strip():
            continue
        if title.lstrip().upper().startswith(_SKIP_TITLE_PREFIXES):
            continue

        selftext = post.get("selftext")
        if not isinstance(selftext, str) or selftext.strip().lower() in _REMOVED_TEXTS:
            continue

        permalink = post.get("permalink")
        if not isinstance(permalink, str) or not permalink:
            continue

        flair = post.get("link_flair_text")
        verdict = flair.strip() if isinstance(flair, str) and flair.strip() else None

        candidates.append(
            {
                "id": post_id,
                "title": title.strip(),
                "text": selftext.strip(),
                "url": f"https://www.reddit.com{permalink}",
                "verdict": verdict,
            }
        )

    if not candidates:
        return None
    return random.choice(candidates)


async def random_aita_post(exclude: set[str]) -> dict[str, Any] | None:
    """A random recent r/AmItheAsshole post not in `exclude`, or None if unavailable."""
    listing = await fetch_listing()
    if listing is None:
        return None
    # Once every recent post has been shown, repeats beat a misleading "Reddit is down".
    return pick_post(listing, exclude) or pick_post(listing, set())
