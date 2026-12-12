"""Tests for ducksy.ai, with the Gemini HTTP POST faked out."""

from datetime import datetime, timedelta
from typing import Any

import pytest

from ducksy import ai, settings


def gemini_reply(text: str, *, finish_reason: str = "STOP") -> dict[str, Any]:
    return {
        "candidates": [
            {
                "content": {"parts": [{"text": text}], "role": "model"},
                "finishReason": finish_reason,
            }
        ]
    }


class Clock:
    def __init__(self, start: datetime | None = None):
        self.current = start or datetime(2026, 12, 12, 12, 0, 0, tzinfo=settings.TIMEZONE)

    def now(self) -> datetime:
        return self.current

    def advance(self, **kwargs: Any) -> None:
        self.current += timedelta(**kwargs)


@pytest.fixture
def ai_env(monkeypatch):
    """Enable AI with a dummy key, controllable clock, and fake post_json."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
    monkeypatch.delenv("AI_ENABLED", raising=False)
    monkeypatch.delenv("AI_MODEL", raising=False)

    clock = Clock()
    monkeypatch.setattr(ai, "_now", clock.now)

    calls: list[dict[str, Any]] = []
    next_response: list[Any] = [gemini_reply("Quack! Put it all on the Ducks.")]

    async def fake_post_json(
        url: str, payload: dict[str, Any], api_key: str
    ) -> dict[str, Any] | None:
        calls.append({"url": url, "payload": payload, "api_key": api_key})
        if len(next_response) > 1:
            return next_response.pop(0)
        return next_response[0]

    monkeypatch.setattr(ai, "post_json", fake_post_json)
    return {"clock": clock, "calls": calls, "responses": next_response}


@pytest.mark.parametrize("flag", ["0", "false", "FALSE", "no", " No "])
async def test_off_switch_skips_request(ai_env, monkeypatch, flag):
    monkeypatch.setenv("AI_ENABLED", flag)
    assert await ai.ask("hello", user_id=1) is None
    assert ai_env["calls"] == []


async def test_missing_key_skips_request(ai_env, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert await ai.ask("hello", user_id=1) is None
    assert ai_env["calls"] == []


async def test_system_prompt_first_and_instructions_appended(ai_env):
    reply = await ai.ask("Who wins tonight?", user_id=42, instructions="Speak like a pirate.")
    assert reply == "Quack! Put it all on the Ducks."
    assert len(ai_env["calls"]) == 1

    call = ai_env["calls"][0]
    assert ai.DEFAULT_MODEL in call["url"]
    payload = call["payload"]
    system_text = payload["systemInstruction"]["parts"][0]["text"]
    assert system_text.startswith(ai.SYSTEM_PROMPT)
    assert "Feature instructions:" in system_text
    assert system_text.endswith("Speak like a pirate.")
    assert payload["contents"] == [{"role": "user", "parts": [{"text": "Who wins tonight?"}]}]
    assert "tools" not in payload
    assert "42" not in str(payload)
    assert payload["generationConfig"]["maxOutputTokens"] == 300
    assert payload["generationConfig"]["temperature"] == 0.9
    categories = {s["category"] for s in payload["safetySettings"]}
    assert categories == set(ai.HARM_CATEGORIES)
    assert all(s["threshold"] == "BLOCK_MEDIUM_AND_ABOVE" for s in payload["safetySettings"])


async def test_model_env_override(ai_env, monkeypatch):
    monkeypatch.setenv("AI_MODEL", "gemini-custom-flash")
    assert await ai.ask("hi", user_id=1) is not None
    assert "models/gemini-custom-flash:generateContent" in ai_env["calls"][0]["url"]


async def test_length_caps(ai_env):
    long_prompt = "p" * 2500
    long_instructions = "i" * 2000
    ai_env["responses"][0] = gemini_reply("a" * 2500)

    reply = await ai.ask(long_prompt, user_id=1, instructions=long_instructions)
    assert reply is not None
    assert len(reply) == ai.MAX_OUTPUT_CHARS

    payload = ai_env["calls"][0]["payload"]
    sent_prompt = payload["contents"][0]["parts"][0]["text"]
    assert len(sent_prompt) == ai.MAX_PROMPT_CHARS

    sent_system = payload["systemInstruction"]["parts"][0]["text"]
    _, appended = sent_system.split("Feature instructions:\n", 1)
    assert len(appended) == ai.MAX_INSTRUCTIONS_CHARS


async def test_mentions_neutralized(ai_env):
    ai_env["responses"][0] = gemini_reply("  Hey @everyone and @HERE and @here!  ")
    reply = await ai.ask("say hi", user_id=1)
    assert reply == "Hey @\u200beveryone and @\u200bHERE and @\u200bhere!"
    assert "@everyone" not in reply
    assert "@here" not in reply.lower()


async def test_per_user_cooldown(ai_env):
    clock: Clock = ai_env["clock"]
    assert await ai.ask("first", user_id=1) is not None
    # Immediately again -> blocked by cooldown, no second POST
    assert await ai.ask("second", user_id=1) is None
    assert len(ai_env["calls"]) == 1

    # Different user is not blocked by user 1's cooldown
    assert await ai.ask("other user", user_id=2) is not None
    assert len(ai_env["calls"]) == 2

    # Still under cooldown for user 1
    clock.advance(seconds=ai.COOLDOWN_SECONDS - 1)
    assert await ai.ask("too soon", user_id=1) is None
    assert len(ai_env["calls"]) == 2

    # Cooldown elapsed -> allowed
    clock.advance(seconds=1)
    assert await ai.ask("ok now", user_id=1) is not None
    assert len(ai_env["calls"]) == 3


async def test_daily_user_limit(ai_env):
    clock: Clock = ai_env["clock"]
    for i in range(ai.DAILY_USER_LIMIT):
        assert await ai.ask(f"q{i}", user_id=7) is not None
        clock.advance(seconds=ai.COOLDOWN_SECONDS + 1)

    # 26th request for same user is rejected without calling API
    assert await ai.ask("one too many", user_id=7) is None
    assert len(ai_env["calls"]) == ai.DAILY_USER_LIMIT

    # Another user still has quota
    assert await ai.ask("other user", user_id=8) is not None
    assert len(ai_env["calls"]) == ai.DAILY_USER_LIMIT + 1


async def test_daily_total_limit(ai_env):
    clock: Clock = ai_env["clock"]
    for i in range(ai.DAILY_TOTAL_LIMIT):
        uid = 1000 + (i // ai.DAILY_USER_LIMIT)
        assert await ai.ask(f"q{i}", user_id=uid) is not None
        clock.advance(seconds=ai.COOLDOWN_SECONDS + 1)

    # Fresh user is still blocked once total bot limit is reached
    assert await ai.ask("over total", user_id=99999) is None
    assert len(ai_env["calls"]) == ai.DAILY_TOTAL_LIMIT


async def test_day_rollover_resets_counts(ai_env):
    clock: Clock = ai_env["clock"]
    for i in range(ai.DAILY_USER_LIMIT):
        assert await ai.ask(f"q{i}", user_id=5) is not None
        clock.advance(seconds=ai.COOLDOWN_SECONDS + 1)
    assert await ai.ask("blocked today", user_id=5) is None

    # Advance to next day in settings.TIMEZONE
    clock.advance(days=1)
    assert await ai.ask("fresh tomorrow", user_id=5) is not None
    assert len(ai_env["calls"]) == ai.DAILY_USER_LIMIT + 1


@pytest.mark.parametrize(
    "bad_response",
    [
        {"promptFeedback": {"blockReason": "SAFETY"}},
        {"candidates": [{"finishReason": "SAFETY", "content": {"parts": [{"text": "nope"}]}}]},
        {"candidates": []},
        {"candidates": [{"content": {"parts": [{"text": "   "}]}}]},
        {},
    ],
)
async def test_blocked_or_empty_response_returns_none(ai_env, bad_response):
    ai_env["responses"][0] = bad_response
    assert await ai.ask("test", user_id=1) is None
    assert len(ai_env["calls"]) == 1


async def test_http_error_returns_none_and_still_counts(ai_env):
    ai_env["responses"][0] = None
    assert await ai.ask("test", user_id=1) is None
    assert len(ai_env["calls"]) == 1
    # Counted when sent, so cooldown is active immediately after the failed call
    ai_env["responses"][0] = gemini_reply("would work")
    assert await ai.ask("retry immediately", user_id=1) is None
    assert len(ai_env["calls"]) == 1


def test_limits_message_non_empty():
    msg = ai.limits_message()
    assert isinstance(msg, str) and len(msg) > 0
