"""What a card writes into the learner's message when they tap it: the About you form's answer and
a path card's "Add to my plan". They are the learner's choices, not words they typed."""

from __future__ import annotations

import re
from collections.abc import Iterable

from .path_answer import HEAD

# The message the form sends, in the words the server reads back, whatever the learner's language:
# "Country: Slovakia (SK). Language: Yoruba (yo). Class: Grade 7." and, after school,
# "... Class: Undergraduate. Course: Law." The language is left out by a form that offers none,
# and names the language the form started on, "Language: Hausa (ha, was yo).", when the learner
# changed it. Only the codes are read: the country's name is the catalogue's, the language's the app's.
ANSWER = re.compile(
    r"Country: .+? \((?P<code>[A-Z]{2})\)\. "
    r"(?:Language: .+? \((?P<language>[^(),]{2,80})(?:, was (?P<was>[^()]{2,80}))?\)\. )?"
    r"Class: (?P<class>.+?)(?:\. Course: (?P<course>.+))?\."
)


def is_form_answer(message: str) -> bool:
    return ANSWER.fullmatch(message.strip()) is not None


def is_path_answer(message: str) -> bool:
    return message.strip().startswith(HEAD)


def class_answered(messages: Iterable[str]) -> str | None:
    """The class the form last answered, whatever the country."""
    found = None
    for message in messages:
        match = ANSWER.fullmatch(message.strip())
        found = match["class"] if match else found
    return found
