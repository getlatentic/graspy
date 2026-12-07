"""The language field of the About you form: where it starts, the languages it offers, and which
language an answer of the form confirms. The answer says what the form started on, so whether the
learner changed it is read from the card the learner saw, never worked out again."""

from __future__ import annotations

from dataclasses import dataclass

from ..config.languages import (
    LESSON_LANGUAGES,
    LessonLanguage,
    cleaned_language,
    known_language_named,
    language_key,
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


def _own(context: LearnerContext) -> LessonLanguage | None:
    """The learner's saved language, as their plan holds it."""
    name = cleaned_language(context.plan_language)
    return _language_named(name) if name else None


def offered(start: LessonLanguage, context: LearnerContext) -> list[LanguageOption]:
    """The languages lessons can be asked in, then the starting one and the learner's saved one when
    lessons cannot be asked in them, so the form can show them and the learner can pick the saved one
    back after a mention."""
    languages = list(LESSON_LANGUAGES)
    for extra in (start, _own(context)):
        if extra and all(language.code != extra.code for language in languages):
            languages.append(extra)
    return [LanguageOption(code=lang.code, name=lang.name) for lang in languages]


@dataclass(frozen=True)
class Confirmed:
    language: LessonLanguage
    # Whether it differs from the language the form started on.
    changed: bool


def confirmed_language(
    chosen: LanguageOption, started_on: str | None
) -> Confirmed | None:
    """The language a form's answer confirms, by its code, and whether the learner changed it from
    `started_on`, the code the card started on (absent from a card that offered none). A language
    the app knows is the app's, whatever name came with it. Any other is one the card showed from
    the learner's own plan or device, kept under its own name when its code is the one the app files
    that name under; None for a code and name that disagree."""
    changed = started_on is not None and not same_language(chosen.code, started_on)
    known = known_language_named(chosen.code)
    if known:
        return Confirmed(known, changed)
    name = cleaned_language(chosen.name)
    if name is None or language_key(name) != chosen.code:
        return None
    return Confirmed(LessonLanguage(chosen.code, name), changed)
