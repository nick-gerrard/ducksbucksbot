"""Reviewed door for features to fetch jokes from free joke websites.

Features can't make web requests themselves (the safety check blocks `aiohttp`, `requests`, ...),
so this module is the one reviewed place that talks to the joke sites. Every function returns
None instead of raising when a site is down or slow, so a feature only has to handle "no joke".

Source: https://icanhazdadjoke.com (free, no API key): clean dad jokes, searchable by word.
"""

import logging
import random
from typing import Any

import aiohttp

log = logging.getLogger(__name__)

DAD_JOKE_URL = "https://icanhazdadjoke.com/search"
# icanhazdadjoke asks API users to send a User-Agent that says who they are.
HEADERS = {
    "Accept": "application/json",
    "User-Agent": "Duck$y Discord bot (https://github.com/nick-gerrard/ducksbucksbot)",
}
TIMEOUT = aiohttp.ClientTimeout(total=5)  # features defer() first, but don't keep people waiting


async def fetch_json(url: str, params: dict[str, str]) -> Any | None:
    """GET a URL and return its JSON, or None if the site fails or times out."""
    try:
        async with aiohttp.ClientSession(timeout=TIMEOUT, headers=HEADERS) as session:
            async with session.get(url, params=params) as resp:
                resp.raise_for_status()
                return await resp.json()
    except (TimeoutError, aiohttp.ClientError, ValueError) as e:
        log.warning("joke site %s failed: %s", url, e)
        return None


async def dad_joke(term: str) -> str | None:
    """A random dad joke containing `term`, or None if there are none or the site failed."""
    data = await fetch_json(DAD_JOKE_URL, {"term": term, "limit": "30"})
    jokes = data.get("results", []) if isinstance(data, dict) else []
    if not jokes:
        return None
    return random.choice(jokes)["joke"]
