"""The words a learner said when they asked for a language. The model decides what a message means:
whether it is for the learner, whether it refuses the language, whether the language is a subject.
It quotes the words that ask, and this checks only that they are the learner's own, in this
message, and name the language."""

from __future__ import annotations

import re
from collections.abc import Iterable

from ..config.languages import unaccented

_SAME = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u02bc": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2010": "-",
        "\u2011": "-",
        "\u2012": "-",
        "\u2013": "-",
        "\u2014": "-",
    }
)
_TRAILING = re.compile(r"[\s.\u2026]+$")


def _folded(text: str) -> str:
    return unaccented(_TRAILING.sub("", text.translate(_SAME)))


def quoted_from(said: str, message: str) -> bool:
    """Whether the words are in the message, whatever the case, accents, spacing, curly or straight
    quotes, dashes, or an ellipsis the model put after them."""
    words = _folded(said)
    return bool(words) and words in _folded(message)


def names(spellings: Iterable[str], text: str) -> bool:
    """Whether the text holds the language, in any of its spellings, as whole words."""
    spelled = "|".join(
        re.escape(s)
        for s in sorted({unaccented(s) for s in spellings}, key=len, reverse=True)
    )
    return (
        bool(spelled)
        and re.search(rf"(?<!\w)(?:{spelled})(?!\w)", unaccented(text)) is not None
    )
