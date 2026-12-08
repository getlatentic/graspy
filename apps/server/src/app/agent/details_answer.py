"""The About you form's answer: the tool its view calls with what the learner chose, which the
server checks against the catalogue and the learner's context before anything is kept. The view
shows the answer the tool returns; the turn the view's message starts reads the same call again,
checks it the same way, and the app saves what it makes of it."""

from __future__ import annotations

from pydantic import Field

from ..app_tool import AppTool, tool_error
from ..caller import Caller
from ..config.languages import MAX_NAME
from ..education.catalogue import countries, country_name
from ..wire import Wire
from .course import clean_course
from .details import AFTER_SCHOOL, class_named
from .reply import SetDetails

ANSWER_DETAILS = "answer_details"
# What a learner types for a course is cut to 80 characters by the view; this bounds the call.
MAX_COURSE_TYPED = 200

NOT_A_COUNTRY = "That country is not one the app has."
NOT_A_CLASS = "That class is not one of {country}'s."
NO_COURSE = "Say what you study in a few words."


class DetailsAnswer(Wire):
    """What the learner chose on the form, as its view sends it."""

    # The country's ISO code.
    country: str = Field(min_length=2, max_length=2)
    class_name: str = Field(min_length=1, max_length=MAX_NAME)
    # What they study, after school only; none from a form that did not ask it.
    course: str = Field(default="", max_length=MAX_COURSE_TYPED)


class DetailsAnswered(Wire):
    """The answer as the form shows it once answered: the country by its code and the class as the
    catalogue names it."""

    country: str
    class_name: str
    course: str


def details_of(answer: DetailsAnswer) -> SetDetails | str:
    """The details an answer makes, or why it makes none. A level after school with no course is
    the level alone; a course typed with nothing left of it once cleaned is refused, so the learner
    never loses what they study to the cleaning."""
    code = answer.country.upper()
    if code not in countries():
        return NOT_A_COUNTRY
    class_name = class_named(code, answer.class_name)
    if class_name is None:
        return NOT_A_CLASS.format(country=country_name(code))
    course = clean_course(answer.course) if class_name in AFTER_SCHOOL else ""
    if class_name in AFTER_SCHOOL and answer.course.strip() and not course:
        return NO_COURSE
    return SetDetails(
        class_name=class_name,
        country=country_name(code),
        course=course,
        country_code=code,
    )


def shown(saved: SetDetails) -> DetailsAnswered:
    return DetailsAnswered(
        country=saved.country_code,
        class_name=saved.class_name,
        course=saved.course,
    )


def described(saved: SetDetails) -> str:
    """The answer in words, for the tutor and for any host that reads the result."""
    parts = [saved.country, saved.class_name]
    if saved.course:
        parts.append(f"studying {saved.course}")
    return "They answered the About you form: " + ", ".join(parts) + "."


async def answer_details(answer: DetailsAnswer, caller: Caller) -> dict:
    """Nothing is kept here: the app saves the details from the turn the answer starts."""
    saved = details_of(answer)
    if isinstance(saved, str):
        return tool_error(saved)
    return {
        "content": [{"type": "text", "text": described(saved)}],
        "structuredContent": shown(saved).model_dump(by_alias=True, exclude_none=True),
    }


DETAILS_TOOL = AppTool(
    ANSWER_DETAILS,
    "The learner's answer on the About you form: their country, class and course after school, "
    "checked against the catalogue.",
    DetailsAnswer,
    answer_details,
    answers_card=True,
)
