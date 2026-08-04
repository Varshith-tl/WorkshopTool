"""Grouping what the room said into themes.

    # ponytail: shared significant words, nothing more. It cannot tell
    # that "chasing PO approvals" and "waiting on sign-off" are the same
    # problem, which is the whole reason the clustering agent exists. The
    # upgrade trigger is that agent; `Theme` is the shape it should return, so
    # everything downstream — the economics, the second website, the proposal —
    # keeps working unchanged.

The one thing this gets right that the agent must also get right: a theme
counts distinct PEOPLE, not contributions. Every figure in the economics is
multiplied by that number, so one person repeating themselves three times must
not become three people with a problem.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

#: Words that appear in half the room's answers and distinguish nothing. Every
#: contribution is about something taking too long — that is the question.
STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "is", "are", "was", "were", "be", "been",
    "to", "of", "in", "on", "at", "for", "with", "by", "from", "into", "our", "we",
    "us", "it", "its", "this", "that", "these", "those", "there", "their", "they",
    "too", "very", "much", "many", "lot", "lots", "long", "takes", "take", "taking",
    "time", "times", "day", "days", "week", "weeks", "hour", "hours", "every",
    "always", "still", "again", "have", "has", "had", "do", "does", "did", "get",
    "gets", "getting", "need", "needs", "when", "then", "than", "not", "no",
}

MIN_SHARED_WORDS = 1
TITLE_LIMIT = 80


@dataclass(frozen=True)
class Contribution:
    id: str
    text: str
    category: str
    #: None when the facilitator wrote it down on the room's behalf. It counts
    #: as a contribution and not as a voice — nobody raised their hand.
    participant_id: str | None


@dataclass
class Theme:
    title: str
    contributions: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    #: Distinct people. What the economics multiply by.
    voices: int = 0
    summary: str = ""


def significant(text: str) -> set[str]:
    """The words that carry the meaning, stemmed just enough to match."""
    words = re.findall(r"[a-z]+", text.lower())
    return {_stem(w) for w in words if len(w) > 2 and w not in STOPWORDS}


def _stem(word: str) -> str:
    """Crude, deliberately. "matching" and "matched" should meet."""
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


def group(contributions: list[Contribution]) -> list[Theme]:
    """Single-pass agglomeration: join the first theme that matches, else start one."""
    buckets: list[dict] = []

    for item in contributions:
        words = significant(item.text)
        # Subject groups; the category does not partition. Two people
        # describing one problem often label it differently — manual_process
        # and repetitive_work are near-synonyms in a room — and letting that
        # split a theme would halve the voices behind it, which is the number
        # every figure in the economics is multiplied by.
        home = next(
            (b for b in buckets if len(b["words"] & words) >= MIN_SHARED_WORDS),
            None,
        )
        if home is None:
            home = {
                "words": set(words),
                "items": [],
                "people": set(),
                "categories": set(),
            }
            buckets.append(home)
        # The theme's vocabulary grows, so a third contribution can join via a
        # word it shares with the second rather than the first.
        home["words"] |= words
        home["items"].append(item)
        if item.participant_id is not None:
            home["people"].add(item.participant_id)
        home["categories"].add(item.category)

    themes = [
        Theme(
            title=_title(b["items"]),
            contributions=[i.id for i in b["items"]],
            categories=sorted(b["categories"]),
            voices=len(b["people"]),
            summary=_summary(b["items"], len(b["people"])),
        )
        for b in buckets
    ]
    # Loudest first: what most of the room raised is what the room should
    # look at first.
    themes.sort(key=lambda t: (-t.voices, -len(t.contributions), t.title))
    return themes


def _title(items: list[Contribution]) -> str:
    """Name it after the contribution that best represents the rest."""
    vocabulary = Counter(w for i in items for w in significant(i.text))
    best = max(items, key=lambda i: sum(vocabulary[w] for w in significant(i.text)))
    text = " ".join(best.text.split())
    return text if len(text) <= TITLE_LIMIT else text[: TITLE_LIMIT - 1].rstrip() + "…"


def _summary(items: list[Contribution], voices: int) -> str:
    people = f"{voices} {'person' if voices == 1 else 'people'}"
    return f"Raised by {people} in {len(items)} contribution{'' if len(items) == 1 else 's'}."
