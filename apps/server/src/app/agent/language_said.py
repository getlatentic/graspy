"""The words a learner said when they asked for a language. The model decides what a message means:
whether it is for the learner, whether it refuses the language, whether the language is a subject.
It quotes the words that ask, and this checks only that they are the learner's own, in this
message, and name the language."""

from __future__ import annotations

import re
from collections.abc import Iterable

from ..config.languages import unaccented


def quoted_from(said: str, message: str) -> bool:
    """Whether the words are in the message, whatever the case, accents or spacing."""
    words = unaccented(said)
    return bool(words) and words in unaccented(message)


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
