"""Tests for ducksy.reddit filtering and fallback behavior (no network)."""

from typing import Any

from ducksy import reddit


def make_child(**overrides: Any) -> dict[str, Any]:
    post: dict[str, Any] = {
        "id": "abc123",
        "title": "AITA for eating the last slice of pizza?",
        "selftext": "My roommate left it for three days.",
        "permalink": "/r/AmItheAsshole/comments/abc123/aita_pizza/",
        "link_flair_text": "Not the A-hole",
        "over_18": False,
        "stickied": False,
        "is_self": True,
    }
    post.update(overrides)
    return {"kind": "t3", "data": post}


def make_listing(*children: dict[str, Any]) -> dict[str, Any]:
    return {"kind": "Listing", "data": {"children": list(children)}}


def test_pick_post_filters_ineligible_posts():
    listing = make_listing(
        make_child(id="nsfw", over_18=True),
        make_child(id="sticky", stickied=True),
        make_child(id="link", is_self=False),
        make_child(id="empty", selftext="   "),
        make_child(id="removed", selftext="[removed]"),
        make_child(id="deleted", selftext="[deleted]"),
        make_child(id="meta_upper", title="META: New subreddit rules"),
        make_child(id="meta_lower", title="meta post about voting"),
        make_child(id="update_mixed", title="Update: AITA for eating the pizza"),
        make_child(id="seen", title="AITA for being seen already?"),
        make_child(
            id="good1",
            title="AITA for refusing to split the check?",
            selftext="They ordered four lobsters.",
            permalink="/r/AmItheAsshole/comments/good1/check/",
            link_flair_text="Not the A-hole",
        ),
    )

    picked = reddit.pick_post(listing, exclude={"seen"})
    assert picked == {
        "id": "good1",
        "title": "AITA for refusing to split the check?",
        "text": "They ordered four lobsters.",
        "url": "https://www.reddit.com/r/AmItheAsshole/comments/good1/check/",
        "verdict": "Not the A-hole",
    }


def test_pick_post_handles_missing_verdict_and_empty_results():
    listing = make_listing(make_child(id="no_flair", link_flair_text=None))
    picked = reddit.pick_post(listing, exclude=set())
    assert picked is not None
    assert picked["verdict"] is None

    assert reddit.pick_post(listing, exclude={"no_flair"}) is None
    assert reddit.pick_post({}, exclude=set()) is None
    assert reddit.pick_post(None, exclude=set()) is None


async def test_random_aita_post_returns_none_when_fetch_fails(monkeypatch):
    async def fake_fetch_listing():
        return None

    monkeypatch.setattr(reddit, "fetch_listing", fake_fetch_listing)
    assert await reddit.random_aita_post(set()) is None
