"""The About you form's answer: the tool its view calls with what the learner chose, which the
server checks against the catalogue before anything is kept. The view shows the answer the tool
returns; the turn the view's message starts reads the same call again, with the learner's context,
and the app saves what it makes of it."""

from __future__ import annotations

from pydantic import Field

from ..app_tool import AppTool, tool_error
from ..caller import Caller
from ..config.languages import LESSON_LANGUAGES, MAX_NAME
from ..education.catalogue import countries, country_name
from ..wire import Wire
from .cards import MAX_LANGUAGE_CODE, LanguageOption
from .course import clean_course
from .details import AFTER_SCHOOL, class_named
from .form_language import confirmed_language
from .reply import SetDetails

ANSWER_DETAILS = "answer_details"
# What a learner types for a course is cut to 80 characters by the view; this bounds the call.
MAX_COURSE_TYPED = 200

NOT_A_COUNTRY = "That country is not one the app has."
NOT_A_CLASS = "That class is not one of {country}'s."
NO_COURSE = "Say what you study in a few words."
NOT_A_LANGUAGE = "Choose a language the form offers."


class DetailsAnswer(Wire):
    """What the learner chose on the form, as its view sends it."""

    # The country's ISO code.
    country: str = Field(min_length=2, max_length=2)
    class_name: str = Field(min_length=1, max_length=MAX_NAME)
    # What they study, after school only.
    course: str = Field(default="", max_length=MAX_COURSE_TYPED)
    # The language option chosen; none from a form that offered none.
    language: LanguageOption | None = None
    # The code of the language the card started on, which says whether the learner changed it.
    started_on: str | None = Field(default=None, max_length=MAX_LANGUAGE_CODE)


class DetailsAnswered(Wire):
    """The answer as the form shows it once answered: the country by its code, the class as the
    catalogue names it, and the language by its code."""

    country: str
    class_name: str
    course: str
    language: str | None = None


def offered_without_context(answer: DetailsAnswer) -> frozenset[str]:
    """The codes a form can offer whoever it was shown to: the languages lessons can be asked in,
    and the one it says it started on. The turn checks against what the learner's own form offered."""
    started = {answer.started_on} if answer.started_on else set()
    return frozenset({language.code for language in LESSON_LANGUAGES} | started)


def details_of(answer: DetailsAnswer, offered: frozenset[str]) -> SetDetails | str:
    """The details an answer makes, or why it makes none. A level after school needs a course, so
    the learner never loses their class to a course with nothing left of it. The language must be
    one of the `offered` codes."""
    code = answer.country.upper()
    if code not in countries():
        return NOT_A_COUNTRY
    class_name = class_named(code, answer.class_name)
    if class_name is None:
        return NOT_A_CLASS.format(country=country_name(code))
    course = clean_course(answer.course) if class_name in AFTER_SCHOOL else ""
    if class_name in AFTER_SCHOOL and not course:
        return NO_COURSE
    chosen = (
        confirmed_language(answer.language, answer.started_on)
        if answer.language and answer.language.code in offered
        else None
    )
    if answer.language and chosen is None:
        return NOT_A_LANGUAGE
    return SetDetails(
        class_name=class_name,
        country=country_name(code),
        course=course,
        country_code=code,
        language=chosen.language.name if chosen else "",
        language_code=chosen.language.code if chosen else "",
        language_changed=chosen.changed if chosen else False,
    )


def shown(saved: SetDetails) -> DetailsAnswered:
    return DetailsAnswered(
        country=saved.country_code,
        class_name=saved.class_name,
        course=saved.course,
        language=saved.language_code or None,
    )


def described(saved: SetDetails) -> str:
    """The answer in words, for the tutor and for any host that reads the result."""
    parts = [saved.country, saved.class_name]
    if saved.course:
        parts.append(f"studying {saved.course}")
    if saved.language:
        changed = (
            " (changed from where the form started)" if saved.language_changed else ""
        )
        parts.append(f"lessons in {saved.language}{changed}")
    return "They answered the About you form: " + ", ".join(parts) + "."


async def answer_details(answer: DetailsAnswer, _caller: Caller) -> dict:
    """Nothing is kept here: the app saves the details from the turn the answer starts."""
    saved = details_of(answer, offered_without_context(answer))
    if isinstance(saved, str):
        return tool_error(saved)
    return {
        "content": [{"type": "text", "text": described(saved)}],
        "structuredContent": shown(saved).model_dump(by_alias=True, exclude_none=True),
    }


DETAILS_TOOL = AppTool(
    ANSWER_DETAILS,
    "The learner's answer on the About you form: their country, class, course after school and "
    "the language of their course, checked against the catalogue.",
    DetailsAnswer,
    answer_details,
    answers_card=True,
)
