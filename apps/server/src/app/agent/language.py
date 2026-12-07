"""The tutor's tool for the language a learner asks to learn in. The app keeps it on their plan, and
the lessons and courses made for them after it are written in it. Only the learner's own message in
the turn sets it: not an earlier one, a form's answer or the model's guess."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..config.languages import LESSON_LANGUAGES, lesson_language_named, same_language
from .context import LearnerContext
from .details import one_line
from .language_said import asked_for, subject_words
from .refusal import refusal
from .reply import Outcome, SetLanguage

NOT_WRITTEN = (
    "Lessons cannot be written in that language, so they stay in {current}. Tell the learner so "
    "plainly in one short line, and never offer another language"
)
ALREADY_IN = {
    "note": "Their lessons are already in that language: nothing more is needed."
}
SAVED = (
    "The app is saving {name} as the language of their lessons from now on. Say so in {name}, "
    "in your short reply, and carry on with what they came to learn."
)
FIRST_SAY_SO = (
    "The learner asked for their lessons in {name} in this message, and it is not saved yet. Call "
    "set_language first, then start the lesson"
)
AFTER_COURSE = (
    "A course or subject was already offered in this turn in the old language. Tell the learner "
    "their language is not changed yet, and ask them to say it again in their next message"
)


@dataclass
class LanguageNow:
    """The language the learner asked for in this turn, which the tools that write in the
    learner's language read, since the app has not kept it yet."""

    asked: str | None = None

    def waiting_for(self, context: LearnerContext, message: str) -> str | None:
        """The language the learner's message asks for that set_language has not yet saved."""
        if self.asked is not None:
            return None
        current = context.lesson_language()
        return next(
            (
                language.name
                for language in LESSON_LANGUAGES
                if not same_language(language.name, current)
                and asked_for(
                    language, message, subject_words(s.name for s in context.subjects)
                )
                is None
            ),
            None,
        )

    def of(self, context: LearnerContext) -> LearnerContext:
        if self.asked is None:
            return context
        return context.model_copy(update={"language": self.asked})


def set_language_tool(
    context: LearnerContext, now: LanguageNow, message: str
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
        if why := asked_for(
            named, message, subject_words(s.name for s in context.subjects)
        ):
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
