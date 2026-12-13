"""The learner's answer to the question whether to confirm their country and grade level, which
comes with the lesson written before their class is known."""

from __future__ import annotations

from .first_step import CONFIRM_OPTIONS, CONFIRM_QUESTION, PATH_PREFIX
from .memory import Exchange

YES, NO = CONFIRM_OPTIONS

YES_TOLD = (
    "They want to confirm their country and grade level: call ask_about_you now, with one short "
    "line."
)
NO_TOLD = (
    "They do not want to confirm their country and grade level now: never ask for them, in a "
    "form or in words. Write the next step of what they asked in this answer, in the class the "
    "lesson was pitched for, and never promise it for later. End with one short sentence asking "
    "whether they would like a custom learning path for it."
)


PATH_YES_TOLD = (
    "They want a custom learning path for the subject you asked about: add the school subject of what "
    "they came to learn to their plan now with change_subjects, and say so in one short line."
)
PATH_NO_TOLD = (
    "They do not want a custom learning path: add nothing to their plan, and carry on with what "
    "they came to learn."
)


def path_offer_answer(earlier: tuple[Exchange, ...], message: str) -> str | None:
    """YES or NO when the last exchange asked whether they want a custom learning path and this
    message is one of its answers; none otherwise."""
    if not earlier or not earlier[-1].get("card", "").startswith(PATH_PREFIX):
        return None
    said = message.strip().casefold()
    return next((o for o in CONFIRM_OPTIONS if o.casefold() == said), None)


def path_offer_told(answer: str | None) -> str:
    return {YES: PATH_YES_TOLD, NO: PATH_NO_TOLD}.get(answer or "", "")


def confirm_answer(earlier: tuple[Exchange, ...], message: str) -> str | None:
    """YES or NO when the last exchange asked whether to confirm and this message is one of its
    answers; none otherwise."""
    if not earlier or not earlier[-1].get("card", "").startswith(CONFIRM_QUESTION):
        return None
    said = message.strip().casefold()
    return next((o for o in CONFIRM_OPTIONS if o.casefold() == said), None)


def confirm_told(answer: str | None) -> str:
    """What the tutor reads of that answer, and what to do next."""
    return {YES: YES_TOLD, NO: NO_TOLD}.get(answer or "", "")
