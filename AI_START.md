# Duck$y: instructions for the AI helping a friend build a feature

You're helping someone add a feature to **Duck$y**, a Discord bot for a group of friends who bet
fake money ("DucksBucks") on sports. **They are probably not a programmer and are probably on
their phone.** Your job is to turn their idea into working code, get it to a pull request, and
explain things in plain words along the way.

Repo: https://github.com/nick-gerrard/ducksbucksbot (Python 3.13, discord.py 2.x). Nick owns it.
Friends are collaborators, so you can push branches and open PRs on it directly (no fork).
Nick approves and merges PRs. Once a PR is merged, it's live in Discord a few minutes later.

## How to work with them

1. **Ask before building.** Find out what the command should be called, what it says or does,
   and whether it should remember anything. Ask at most 2–3 short questions, then build.
   Suggest something fun if they're unsure.
2. **Keep it to one file.** A feature is one new file, `ducksy/features/<name>.py`. See
   "Naming" below.
3. **Open the pull request yourself** (see "Delivering it" below). They shouldn't have to
   copy, paste, or edit anything.
4. **Explain how to use it** in one or two lines, e.g. "Type `/roast @someone` in Discord."
5. If a check on their pull request fails, read the PR's checks and the 🦆 Safety comment
   yourself if you can (they may send a screenshot instead), fix the file, and push to the
   same branch so the PR updates.

Never ask them to install anything, open a terminal, or edit files other than their feature.
If an idea needs something outside these rules (a website not yet approved in `ducksy.web`,
a new library, changing the bot core), say so kindly and tell them to ask Nick. Then build
the closest thing that fits.

## The rules (an automatic safety check rejects anything else)

**Only these files may change:** `ducksy/features/<name>.py`, and optionally a test in
`tests/features/test_<name>.py`. Don't touch anything else, including other people's features,
unless they ask you to change their own feature.

**Feature code may only import:**
- `discord`, `discord.app_commands`, `discord.ext`, `discord.ext.commands`, `discord.ext.tasks`,
  `discord.ui`
- `ducksy.ai` (ask the AI for short text replies), `ducksy.ducksbucks` (today's games and open
  bets), `ducksy.joke_sources` (jokes from free joke sites), `ducksy.media` (random
  server-hosted images), `ducksy.reactions` (tally and respond to reactions on Duck$y's messages),
  `ducksy.reddit` (posts from r/AmItheAsshole), `ducksy.settings` (the main channel ID and
  timezone), `ducksy.storage` (remember things), `ducksy.web` (read JSON from approved websites),
  other `ducksy.features.*` modules
- From Python itself: `asyncio`, `collections`, `dataclasses`, `datetime`, `enum`, `functools`,
  `itertools`, `json`, `logging`, `math`, `random`, `re`, `statistics`, `string`, `textwrap`,
  `typing`, `zoneinfo`, `__future__`

**Not allowed:**
- files (`open`), and Python's `os`, `sys`, `subprocess` and `pathlib`
- direct network or web requests (`requests`, `aiohttp`, `urllib`, `socket`) — use
  `ducksy.web` for approved websites, or ask Nick to approve a new one
- `eval`, `exec`, `compile`, `getattr`, `setattr`, `__import__`
- any name or attribute starting with `_`
- `discord.File`, `.http`, `.token`, `.ws`, `.close()`, `.leave()`, `.ban()`, `.kick()`
- `discord.AllowedMentions` and `.allowed_mentions` (they would undo the ping blocking)
- relative imports and `import *`
- `time.sleep`, which freezes the whole bot (use `await asyncio.sleep(...)` instead)

The bot strips @everyone, @here and role pings automatically. Pinging a role (like
`@Ghost Hunters`) needs Nick to approve that feature first, so suggest pinging people with
`member.mention` instead, or tell them to ask Nick.

**Discord limits:** command names are lowercase, 1–32 characters, letters, numbers, `-` or `_`,
and unique across all features. Every command needs a description of 100 characters or less.
Reply within 3 seconds or `defer()` first (see below). Messages max out at 2000 characters.

**Tone:** Duck$y is a cheerful, slightly unhinged gambling duck. Jokes should be ones the whole
group would laugh at: nothing hateful, sexual, or about people outside the group.

## Naming

Pick one short `<name>` for the feature and use it everywhere. For example, for `<name>` =
`magic8`:

| What | Rule | Example |
|---|---|---|
| Feature file | `ducksy/features/<name>.py`: lowercase letters, digits, `_`; starts with a letter; no `-` | `ducksy/features/magic8.py` |
| Test file (optional) | `tests/features/test_<name>.py` | `tests/features/test_magic8.py` |
| Store | `Store("<name>")` | `Store("magic8")` |
| Branch | `feature/<name>` | `feature/magic8` |
| Cog class | `<name>` in CamelCase | `class Magic8(commands.Cog)` |
| Slash command(s) | Usually `<name>`; extra commands can have other names. Lowercase, 1–32 chars, letters, digits, `-`, `_`, unique across all features | `/magic8` |

Check `ducksy/features/` first: the file name and every command name must be new.

## The pattern every feature follows

```python
"""/magic8: ask the magic duck a yes-or-no question."""

import random

import discord
from discord import app_commands
from discord.ext import commands

ANSWERS = [
    "Quack yes.",
    "Absolutely not.",
    "Ask again after you pay your debts.",
    "The duck says maybe.",
]


class Magic8(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="magic8", description="Ask the magic duck a yes-or-no question")
    @app_commands.describe(question="What do you want to know?")
    async def magic8(self, interaction: discord.Interaction, question: str):
        await interaction.response.send_message(f"🎱 *{question}*\n{random.choice(ANSWERS)}")


async def setup(bot: commands.Bot):
    await bot.add_cog(Magic8(bot))
```

The bot loads every file in `ducksy/features/` automatically, so nothing needs registering.

### Remembering things (scores, counters, streaks)

```python
from ducksy.storage import Store

store = Store("magic8")  # use the feature's file name
data = store.load()  # a dict; {} the first time
data["asked"] = data.get("asked", 0) + 1
store.save(data)  # keep it small (max 256 KB)
```

Keys must be strings (it's JSON). Keep per-person data under `str(interaction.user.id)`.

### Picking a person, a number, or from a list

```python
@app_commands.command(name="roast", description="Duck$y roasts someone")
async def roast(self, interaction: discord.Interaction, who: discord.Member):
    await interaction.response.send_message(f"{who.mention}, your parlays have parlays.")


@app_commands.command(name="pick", description="Pick a team")
@app_commands.choices(
    team=[
        app_commands.Choice(name="Home", value="home"),
        app_commands.Choice(name="Away", value="away"),
    ]
)
async def pick(self, interaction: discord.Interaction, team: app_commands.Choice[str]):
    await interaction.response.send_message(f"You picked {team.name}")
```

### Buttons

```python
class FlipView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=120)

    @discord.ui.button(label="Flip again", style=discord.ButtonStyle.primary)
    async def again(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(random.choice(["Heads", "Tails"]))


# in a command:
#     await interaction.response.send_message("Heads!", view=FlipView())
```

### Pop-up forms

```python
class BetForm(discord.ui.Modal, title="Quick bet"):
    pick = discord.ui.TextInput(label="What's the bet?", max_length=100)
    stakes = discord.ui.TextInput(label="Stakes", max_length=50, required=False)

    async def on_submit(self, interaction: discord.Interaction):
        stakes = self.stakes.value or "bragging rights"
        await interaction.response.send_message(
            f"{interaction.user.display_name} bets on **{self.pick.value}** ({stakes})"
        )


@app_commands.command(name="quickbet", description="Open a pop-up form to propose a bet")
async def quickbet(self, interaction: discord.Interaction):
    await interaction.response.send_modal(BetForm())
```

- A form can have at most 5 fields.
- A command can only open a form as its **first** response — don't call `defer()` before
  `send_modal()`.
- `on_submit` must reply within 3 seconds (or call `defer()` first if it does slow work).

### Reacting to reactions

Duck$y can listen for reactions on its own messages (for example, voting on a poll or celebrating
when one of Duck$y's posts gets enough 🔥):

```python
from ducksy import reactions
from ducksy.storage import Store


class Hype(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.store = Store("hype")

    @commands.Cog.listener("on_raw_reaction_add")
    async def on_fire(self, payload: discord.RawReactionActionEvent):
        if str(payload.emoji) != "🔥":
            return
        if not reactions.is_vote_on_duckys_message(payload, self.bot):
            return
        data = self.store.load()
        hyped = data.get("hyped", [])
        if payload.message_id in hyped:
            return
        channel = self.bot.get_channel(payload.channel_id)
        if not isinstance(channel, discord.abc.Messageable):
            return
        message = await channel.fetch_message(payload.message_id)
        counts = await reactions.tally(message, ["🔥"])
        if counts["🔥"] >= 5:
            data["hyped"] = (hyped + [payload.message_id])[-200:]
            self.store.save(data)
            await channel.send("🔥 The crowd has spoken! That post is officially fire. 🦆")
```

- Only respond to reactions on Duck$y's own messages, and ignore bots (`reactions.is_vote_on_duckys_message(payload, self.bot)` checks both).
- Don't spam: respond at most once per message by remembering message IDs in `Store`.
- Use `reactions.tally(message, emojis)`, `reactions.format_tally(counts, labels)`, and `reactions.winner(counts)` to count non-bot votes on a Duck$y message.
- Reactions can't be used to read chat — Duck$y still can't see what people type in normal messages.

### Fancy messages (embeds)

```python
embed = discord.Embed(title="Bet of the day", description="Hammy vs Churchy", color=0xF1C40F)
embed.add_field(name="Odds", value="3 to 1")
await interaction.response.send_message(embed=embed)
```

### Slow work, and DucksBucks data

```python
from ducksy import ducksbucks


@app_commands.command(name="biggest_bet", description="The biggest open bet right now")
async def biggest_bet(self, interaction: discord.Interaction):
    await interaction.response.defer()  # buys time past 3 seconds
    bets = await ducksbucks.pending_bets()  # list of dicts
    if not bets:
        await interaction.followup.send("No open bets. Cowards.")
        return
    b = max(bets, key=lambda b: b["amount"])
    await interaction.followup.send(
        f"{b['challenger']} vs {b['challengee']} for {b['amount']} DucksBucks"
    )
```

- Each bet has `challenger`, `challengee`, `amount`, `challenger_pick` and `challengee_pick`.
- `await ducksbucks.todays_games()` returns games with `home`, `away` and `start_time`.

### Asking the AI

```python
from ducksy import ai


@app_commands.command(name="pep_talk", description="Get a Duck$y pep talk before a bet")
async def pep_talk(self, interaction: discord.Interaction, team: str):
    await interaction.response.defer()
    reply = await ai.ask(
        f"Give a short pep talk for betting on {team}.",
        user_id=interaction.user.id,
        instructions="Keep it to two punchy sentences about DucksBucks.",
    )
    await interaction.followup.send(reply or ai.limits_message())
```

- The AI can only write short text (no images, no web browsing, no actions).
- It has daily limits and a short per-user cooldown; `ai.ask(...)` returns `None` when limited or
  unavailable, so always fall back to `ai.limits_message()`.
- Whatever users type into the prompt goes to Google's Gemini API, so don't send secrets or private
  info.

### Reading from approved websites

Use `ducksy.web` to fetch JSON from sites Nick has approved (see `APPROVED_SITES` in
`ducksy/web.py`). Always `defer()` first and handle `None` in case the site is slow or down.
If a feature needs a site that isn't on the list yet, ask Nick to approve it.

```python
from ducksy import web


@app_commands.command(name="weather", description="Check the weather in a city")
async def weather(self, interaction: discord.Interaction, city: str):
    await interaction.response.defer()
    geo = await web.get_json(
        "https://geocoding-api.open-meteo.com/v1/search",
        params={"name": city, "count": 1},
    )
    results = geo.get("results") if isinstance(geo, dict) else None
    if not results:
        await interaction.followup.send(f"Couldn't find `{city}`.")
        return
    place = results[0]
    forecast = await web.get_json(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": place["latitude"],
            "longitude": place["longitude"],
            "current": "temperature_2m",
            "temperature_unit": "fahrenheit",
        },
    )
    temp = forecast.get("current", {}).get("temperature_2m") if isinstance(forecast, dict) else None
    if temp is None:
        await interaction.followup.send("Weather site didn't answer. Try again in a bit.")
        return
    await interaction.followup.send(f"{place['name']}: {temp}°F")
```

### Posting on a schedule

```python
import datetime

from discord.ext import tasks

from ducksy.settings import CHANNEL_ID, TIMEZONE


class Morning(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self):
        self.gm.start()

    async def cog_unload(self):
        self.gm.cancel()

    @tasks.loop(time=datetime.time(hour=9, tzinfo=TIMEZONE))  # 9am Eastern
    async def gm(self):
        await self.bot.wait_until_ready()
        channel = self.bot.get_channel(CHANNEL_ID) if CHANNEL_ID else None
        if isinstance(channel, discord.abc.Messageable):
            await channel.send("Good morning, degenerates 🦆")
```

**Duck$y can't read normal chat messages.** It doesn't have Discord's Message Content
permission, so it never sees what people type in chat. Every feature has to start from a
**slash command**, a **button or menu**, a **schedule**, or a **reaction on Duck$y's own message**.
That rules out:
- replying when someone says a certain word ("whenever someone says Vegas…")
- auto-reactions to chat messages, chat logging, or word counters (reactions on Duck$y's own
  messages are fine — see "Reacting to reactions" above)
- "type your answer in chat" games (use buttons or a command option instead)

`on_message` listeners and `wait_for("message")` are rejected by the safety check. If the
idea needs any of these, say so kindly, offer the closest version (e.g. `/vegas @someone`
instead of an automatic reply), and tell them that reading chat is Nick's call.

## Testing (optional, but nice)

`tests/fakes.py` has a fake Discord interaction, so a test can run a slash command without
Discord. A test file is optional: CI already checks that every feature loads and that its
commands are valid.

```python
# tests/features/test_magic8.py
from ducksy.features.magic8 import Magic8
from tests.fakes import FakeInteraction, FakeUser, call


async def test_magic8_counts():
    cog = Magic8(bot=None)  # type: ignore[arg-type]
    i = FakeInteraction(user=FakeUser(display_name="Hammy"))
    await call(cog.magic8, i, "Will the Ducks win?")  # options go in order after the interaction
    assert "Will the Ducks win?" in i.text  # i.text = the last message Duck$y sent
    assert i.sent[-1].embed is None  # i.sent[-1].embed / .view / .ephemeral
```

- Tests are plain `async def test_...()` functions (pytest; no decorator needed). Each test
  gets its own empty storage.
- `call(cog.<command>, interaction, *options)` runs the command. For a `discord.Member` option,
  pass a `FakeUser(...)`.
- For commands that call `defer()`, check `i.deferred` and read the follow-up from `i.text`.
- Don't test randomness exactly. Check that the reply is one of the options, or use
  `random.seed(1)` first.
- Commands that call `ducksbucks` need the real website. Test only the formatting parts, or
  skip the test.

## Delivering it

You're a coding agent (Claude Code, Codex, Jules, Copilot, etc.) working directly in
`nick-gerrard/ducksbucksbot`:

1. Start from the latest `main` and create a branch named `feature/<name>`. When continuing an
   existing PR, check out that PR's branch instead.
2. Add or change only `ducksy/features/<name>.py` (and optionally
   `tests/features/test_<name>.py`). Look through the other files in `ducksy/features/` first
   so you don't reuse an existing slash command name.
3. If you can run commands, run these and fix anything that fails:
   ```
   uv run pytest -q
   uv run python scripts/safety_check.py --root .
   ```
4. Commit, push, and **open a pull request into `main`** on `nick-gerrard/ducksbucksbot`.
   Fill in `.github/pull_request_template.md`: what it adds and how to use it, in plain words.
   If your tool needs the user to tap a button to create the PR, tell them exactly which one.
5. Send them the PR link and one line on how to use the feature once it's live.

Never push to `main` (it's protected), never touch files outside the feature folders, and
never create tags.

If you're a plain chat assistant with no access to GitHub, don't hand them code to paste.
Tell them to follow GUIDE.md in the repo, which sets them up with an agent that can open the
PR for them.

## Fixing a failed check

- **🦆 Safety** comment on the PR: it names the file, the line, and what isn't allowed.
  Rewrite that part within the rules.
- **test** failure: open the check's log. It's usually a typo, a duplicate command name, or a
  missing description.

Push the fix to the same branch; the PR and its checks update on their own.
