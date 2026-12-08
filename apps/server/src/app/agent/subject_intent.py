"""What the learner's message and the conversation say about offering the subjects card: whether the
message names something to learn, whether it asks what there is to learn, and whether the card was
already shown. The readings of a message are English only, and cheap: a goal in another language is
not seen here, and the tutor's rules are what hold then."""

from __future__ import annotations

import re

from .cards import SUBJECTS_DESCRIPTION
from .memory import Exchange

# "I want to learn AI", "teach me fractions", "I am studying law": a goal is said. "Learn something"
# and "learn more" name none; "teach me how to order fractions" and "help me understand photosynthesis"
# name one, "show me how this works" none.
_NAMES_A_GOAL = re.compile(
    r"\b(?:learn(?:ing)?|stud(?:y|ying)|teach\s+me|show\s+me|help\s+me\s+understand|help\s+me\s+with\s+(?!(?:my|this|that|these|those|the|a|an|our|some|it)\b)|course\s+(?:in|on))\b"
    r"(?!\s*(?:something|anything|new|more|what|which|how(?!\s+to\b))\b)\W*\w",
    re.IGNORECASE,
)
# "What can I learn?", "which subjects are there", "what do you teach": a question about the list.
_ASKS_WHAT_TO_LEARN = re.compile(
    r"\b(?:what|which)\s+(?:\w+\s+){0,3}(?:learn|study|subjects?|courses?|teach|offer)\b"
    r"|\bwhat\s+(?:is|are)\s+there\b",
    re.IGNORECASE,
)


def asks_what_to_learn(message: str) -> bool:
    return _ASKS_WHAT_TO_LEARN.search(message) is not None


def names_a_goal(message: str) -> bool:
    """Whether the message says what the learner wants to learn, a question about what they can
    learn aside."""
    return not asks_what_to_learn(message) and _NAMES_A_GOAL.search(message) is not None


MAX_GOAL_CHARS = 300


def goal_said_earlier(earlier: list[Exchange]) -> str:
    """What the learner last said they want to learn before this message, or "": a goal said first,
    then the About you form answered, is still the goal when the form's answer arrives."""
    for exchange in reversed(earlier):
        if names_a_goal(exchange["message"]):
            return exchange["message"][:MAX_GOAL_CHARS]
    return ""


def subjects_due(earlier: list[Exchange]) -> bool:
    """Whether the card has not been shown in this conversation: it is offered once, and a learner
    who left it unanswered is not shown it again."""
    return not any(e.get("card", "").startswith(SUBJECTS_DESCRIPTION) for e in earlier)
