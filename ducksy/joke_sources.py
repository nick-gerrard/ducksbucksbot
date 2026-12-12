"""Reviewed door for features to fetch jokes from free joke websites.

Features can't make web requests themselves (the safety check blocks `aiohttp`, `requests`, ...),
so this module is the one reviewed place that talks to the joke sites. Every function returns
None instead of raising when a site is down or slow, so a feature only has to handle "no joke".

Sources (both free, no API key):
- https://icanhazdadjoke.com: clean dad jokes, searchable by word.
- https://v2.jokeapi.dev: has jokes flagged NSFW/explicit, which we use for dirty jokes.
"""

import logging
import random
from typing import Any

import aiohttp

log = logging.getLogger(__name__)

DAD_JOKE_URL = "https://icanhazdadjoke.com/search"
JOKEAPI_URL = "https://v2.jokeapi.dev/joke/Any"
# icanhazdadjoke asks API users to send a User-Agent that says who they are.
HEADERS = {
    "Accept": "application/json",
    "User-Agent": "Duck$y Discord bot (https://github.com/nick-gerrard/ducksbucksbot)",
}
TIMEOUT = aiohttp.ClientTimeout(total=5)  # features defer() first, but don't keep people waiting

# Dirty, religious and political jokes are fine; racist and sexist ones are not.
# JokeAPI drops jokes with these flags before sending.
DIRTY_BLACKLIST = "racist,sexist"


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


async def dirty_joke() -> str | None:
    """A random NSFW joke (never racist or sexist), or None if none came back."""
    data = await fetch_json(JOKEAPI_URL, {"blacklistFlags": DIRTY_BLACKLIST, "amount": "10"})
    jokes = data.get("jokes", []) if isinstance(data, dict) else []
    # JokeAPI can't be asked for only-NSFW jokes, so ask for 10 and keep the dirty ones.
    dirty = [j for j in jokes if j["flags"]["nsfw"] or j["flags"]["explicit"]]
    if not dirty:
        return None
    return format_jokeapi(random.choice(dirty))


def format_jokeapi(joke: dict[str, Any]) -> str:
    """JokeAPI jokes are one-liners or setup + punchline; hide the punchline in a spoiler."""
    if joke["type"] == "twopart":
        return f"{joke['setup']}\n||{joke['delivery']}||"
    return joke["joke"]
