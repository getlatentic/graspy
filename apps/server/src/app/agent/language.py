"""The tutor's tool for the language a learner asks to learn in. The app keeps it on their plan, and
the lessons and courses made for them after it are written in it. Only a learner's own typed words
set it: the form's answer and the model's guess do not."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from ..config.languages import LessonLanguage, lesson_language_named, unaccented
from .context import LearnerContext
from .details import one_line
from .refusal import refusal
from .reply import Outcome, SetLanguage

NOT_WRITTEN = (
    "Lessons cannot be written in that language, so they stay in {current}. Tell the learner so "
    "plainly in one short line, and never offer another language"
)
NOT_ASKED = (
    "The learner has not asked for that language in their own words. Ask which language they "
    "want their lessons in, without suggesting one"
)
SOMEONE_ELSE = (
    "The message that names that language is about someone else, and lessons follow the "
    "learner's own language. If it is for them, ask them to say so in their own words"
)
ALREADY_IN = {
    "note": "Their lessons are already in that language: nothing more is needed."
}
SAVED = (
    "The app is saving {name} as the language of their lessons from now on. Say so in {name}, "
    "in your short reply, and carry on with what they came to learn."
)
AFTER_COURSE = (
    "A course or subject was already offered in this turn in the old language. Tell the learner "
    "their language is not changed yet, and ask them to say it again in their next message"
)

# Whoever else a message may be about: a relation or friend of the learner, or him, her or them.
SOMEONE = re.compile(
    r"\b(?:my|our)\s+(?:(?:little|younger|older|big|baby)\s+)?"
    r"(?:cousin|brother|sister|son|daughter|child|children|kid|kids|friend|friends|nephew|niece|"
    r"pupil|pupils|student|students|classmate|classmates|mother|mum|mom|father|dad|wife|husband|"
    r"grandson|granddaughter|grandchild|grandchildren|neighbour|neighbor|boy|girl|baby)\b"
    r"|\b(?:teach|tutor|help|for)\s+(?:him|her|them)\b"
)


def names(language: LessonLanguage, message: str) -> bool:
    """Whether the message holds the language, in any of its spellings, as whole words."""
    text = unaccented(message)
    return any(
        re.search(rf"(?<!\w){re.escape(unaccented(s))}(?!\w)", text)
        for s in language.spellings()
    )


def is_about_someone_else(message: str) -> bool:
    return SOMEONE.search(unaccented(message)) is not None


def asked_for(language: LessonLanguage, messages: Iterable[str]) -> str | None:
    """Why the learner's words do not ask for the language for themselves, or None when a message
    of theirs does."""
    holding = [m for m in messages if names(language, m)]
    if not holding:
        return NOT_ASKED
    if all(is_about_someone_else(m) for m in holding):
        return SOMEONE_ELSE
    return None


@dataclass
class LanguageNow:
    """The language the learner asked for in this turn, which the tools that write in the
    learner's language read, since the app has not kept it yet."""

    asked: str | None = None

    def of(self, context: LearnerContext) -> LearnerContext:
        if self.asked is None:
            return context
        return context.model_copy(update={"language": self.asked})


def set_language_tool(
    context: LearnerContext, now: LanguageNow, typed: tuple[str, ...] = ()
) -> Callable[..., dict | Outcome]:
    def set_language(language: str | None = None) -> dict | Outcome:
        """Save the language the learner asked their lessons in, such as "I want to learn in
        Yoruba", or back in English. Call it before anything else that is written for them,
        in the same turn. Use it only for the language the learner asked for themselves, never
        for a guess, for someone else, or for the language they happen to write in. Then say in
        one short line, in that language, that their lessons are in it.

        Args:
            language: The language by its English name, e.g. "Yoruba" or "English".
        """
        named = lesson_language_named(one_line(language))
        if named is None:
            return refusal(NOT_WRITTEN.format(current=context.lesson_language()))
        if why := asked_for(named, typed):
            return refusal(why)
        kept = lesson_language_named(context.lesson_language())
        if kept == named and now.asked is None:
            return ALREADY_IN
        now.asked = named.name
        return Outcome(
            told={"done": SAVED.format(name=named.name)},
            actions=(SetLanguage(language=named.name, language_code=named.code),),
        )

    return set_language
