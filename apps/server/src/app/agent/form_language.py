"""The language field of the About you form: where it starts, the languages it offers, and which
language an answer of the form confirms."""

from __future__ import annotations

from ..config.languages import (
    LESSON_LANGUAGES,
    LessonLanguage,
    known_language_named,
    language_key,
    lesson_language_named,
    lesson_language_or_default,
    same_language,
)
from .cards import LanguageOption
from .context import LearnerContext


def _language_named(name: str) -> LessonLanguage:
    """The language as the app knows it, or as a plan names it when the app has no list for it."""
    return known_language_named(name) or LessonLanguage(language_key(name), name)


def starting_language(context: LearnerContext) -> LessonLanguage:
    """The language the form starts on: the one the app worked out for it (the one they asked for,
    else the one saved, else the device's), else the one lessons are written in now."""
    return _language_named(
        lesson_language_or_default(context.form_language or context.language)
    )


def offered(start: LessonLanguage) -> list[LanguageOption]:
    """The languages lessons can be asked in, and the starting one when it is a language of the
    learner's plan or device that lessons cannot be asked in, so the form can show it."""
    languages = list(LESSON_LANGUAGES)
    if all(language.code != start.code for language in languages):
        languages.append(start)
    return [LanguageOption(code=lang.code, name=lang.name) for lang in languages]


def confirmed_language(code: str, context: LearnerContext) -> LessonLanguage | None:
    """The language an answer's code stands for: one lessons can be asked in, or the one the form
    started on. Anything else is not a choice the form offered."""
    named = lesson_language_named(code)
    if named:
        return named
    start = starting_language(context)
    return start if same_language(code, start.code) else None
