"""Helpers for tallying and responding to reactions on Duck$y's own messages."""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence

import discord
from discord.ext import commands

log = logging.getLogger(__name__)

MAX_USERS_PER_EMOJI = 500


def is_vote_on_duckys_message(
    payload: discord.RawReactionActionEvent,
    bot: commands.Bot,
) -> bool:
    """Return True only when a non-bot user reacted to a message Duck$y sent.

    Features should only respond to reactions on Duck$y's own messages. Discord only sets
    `payload.message_author_id` on `on_raw_reaction_add`, so `None` returns False.
    """
    if bot.user is None:
        return False
    if payload.message_author_id is None or payload.message_author_id != bot.user.id:
        return False
    if payload.user_id == bot.user.id:
        return False
    return not (payload.member is not None and payload.member.bot)


async def tally(message: discord.Message, emojis: Sequence[str]) -> dict[str, int]:
    """Count non-bot reactors for each emoji in `emojis` order.

    Fetches at most `MAX_USERS_PER_EMOJI` users per emoji. Missing emojis count as 0.
    If Discord returns an HTTP error while fetching users, logs a warning and falls back
    to `reaction.count` (minus 1 when Duck$y itself reacted).
    """
    counts = {emoji: 0 for emoji in emojis}
    by_emoji = {str(reaction.emoji): reaction for reaction in message.reactions}

    for emoji in emojis:
        reaction = by_emoji.get(emoji)
        if reaction is None:
            continue
        try:
            non_bot_count = 0
            async for user in reaction.users(limit=MAX_USERS_PER_EMOJI):
                if not user.bot:
                    non_bot_count += 1
            counts[emoji] = non_bot_count
        except discord.HTTPException as err:
            log.warning("reactions: failed to fetch users for %s: %s", emoji, err)
            counts[emoji] = max(0, reaction.count - 1) if reaction.me else reaction.count

    return counts


def format_tally(counts: Mapping[str, int], labels: Mapping[str, str]) -> str:
    """Format a tally dict as e.g. '🟢 NTA 3 · 🔴 YTA 1 · 🟡 ESH 0 · 🔵 NAH 0'."""
    parts = []
    for emoji, count in counts.items():
        label = labels.get(emoji)
        parts.append(f"{emoji} {label} {count}" if label else f"{emoji} {count}")
    return " · ".join(parts)


def winner(counts: Mapping[str, int]) -> str | None:
    """Return the single highest-scoring key, or None on no votes or a tie for first."""
    top = max(counts.values(), default=0)
    if top <= 0:
        return None
    leaders = [emoji for emoji, count in counts.items() if count == top]
    return leaders[0] if len(leaders) == 1 else None
