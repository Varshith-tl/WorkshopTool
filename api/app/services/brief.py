"""Is this brief specific enough to research?

    # ponytail: a floor, not a judgement. It counts distinct meaningful words
    # and nothing more, so it cannot tell "order to cash in the depot network"
    # from an equally long sentence about nothing. The upgrade trigger is the
    # Deep Research Agent, which the spec has ask the organizer for
    # clarification rather than guess — at which point this becomes the cheap
    # pre-check that saves a round trip.

The failure it exists to prevent is real and expensive: a focus of "AI"
dispatches happily, costs a full research run, and produces a workshop built on
nothing. Catching that before dispatch is worth a crude rule.

Distinct words, not total, because length is not specificity and a length check
alone is beaten by typing the same word nine times.
"""

from __future__ import annotations

import re

#: Words that carry no subject. Deliberately short — this is a floor, and
#: every word wrongly listed here is an organizer being argued with.
_EMPTY = {
    "a", "an", "and", "the", "of", "in", "on", "at", "for", "with", "by", "to",
    "our", "we", "us", "it", "its", "this", "that", "their", "they", "them",
    "is", "are", "be", "been", "do", "does", "make", "made", "get", "better",
    "good", "more", "less", "some", "any", "all", "how", "what", "where",
    "why", "who", "when", "help", "helps", "want", "need", "needs", "use",
    "using", "stuff", "things", "thing", "about", "into", "from", "can",
}

MIN_CHARACTERS = 25
MIN_DISTINCT_WORDS = 4

TOO_VAGUE = (
    "That is not specific enough to research. Name the process or part of the "
    "business, who it affects, and what you want the workshop to establish — "
    "a sentence, not a heading."
)


def meaningful_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z][a-z'-]+", text.lower()) if w not in _EMPTY}


def is_researchable(text: str) -> bool:
    """Enough of a subject that an agent has somewhere to start."""
    brief = text.strip()
    return len(brief) >= MIN_CHARACTERS and len(meaningful_words(brief)) >= MIN_DISTINCT_WORDS
