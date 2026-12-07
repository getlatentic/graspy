"""The form that asks a new learner where they go to school: their country and class on one
card, and what the server does with the answer."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from functools import cache

from ..education.catalogue import countries, country_name, of_country
from ..education.route import descriptor
from ..education.stage import FormStage, after_school_descriptor
from .app_written import ANSWER
from .cards import (
    FORM_DESCRIPTION,
    AboutYou,
    Card,
    DetailsCard,
    DetailsResult,
    ResultMeta,
    TextContent,
)
from .context import LearnerContext
from .details import (
    AFTER_SCHOOL,
    DETAILS_KEPT,
    NOTHING_NAMED,
    Named,
    class_named,
    classes_of,
    clean_course,
    kept,
    name_for_form,
    preselected,
    stages_of,
)
from .memory import Exchange
from .refusal import refusal
from .reply import Action, Outcome, SetDetails

# What the model reads of the form it asked: the card is the whole of the question.
FORM_TOLD = (
    "The app shows the learner a short form as a card below your answer, asking their "
    "country and class, starting on the country and class you passed. Write one short "
    "line and nothing else with it: no course, subject or lesson offered, never that anything "
    "is ready, and never the form's questions again. Their answer arrives as their next "
    "message."
)
# The line of a form the model did not ask for.
DEFAULT_LINE = "First, tell me a little about you."
# A learner is shown the form this many times while they leave it unanswered; after that the tutor
# asks in words, once.
MAX_FORMS = 2


@cache
def _class_lists() -> tuple[list[list[str]], list[list[int]], dict[str, int]]:
    """Every catalogue country's classes, and how many of them each stage has. Countries mostly
    share a list, so each distinct list is sent once and a country names the one it has."""
    lists: list[list[str]] = []
    counts: list[list[int]] = []
    placed: dict[tuple[tuple[str, ...], tuple[int, ...]], int] = {}
    list_of: dict[str, int] = {}
    for code in sorted(countries()):
        names = tuple(classes_of(code))
        kinds = stages_of(code)
        sizes = tuple(kinds.count(stage) for stage in FormStage)
        if (names, sizes) not in placed:
            placed[(names, sizes)] = len(lists)
            lists.append(list(names))
            counts.append(list(sizes))
        list_of[code] = placed[(names, sizes)]
    return lists, counts, list_of


def _stage_to_show(
    start: str | None, named: Named, ticked: str | None
) -> FormStage | None:
    """The stage the form narrows to: the stage of the class it ticks, which is the more exact thing
    the learner said, else the stage they named."""
    if start and ticked:
        classes = classes_of(start)
        if ticked not in classes:
            return None
        return stages_of(start)[classes.index(ticked)]
    return named.stage


def form_for(
    context: LearnerContext, named: Named = NOTHING_NAMED, asks_course: bool = True
) -> AboutYou:
    """The form, starting on the country the learner named, for them to confirm, and ticking the
    class they named when a message of theirs holds it and the country is where the form starts.
    It narrows the classes to the stage they named, and asks a learner after school what they study
    only when `asks_course`."""
    lists, counts, list_of = _class_lists()
    start = preselected(context, named.country_code)
    ticked = (
        named.class_name if named.class_said and start == named.country_code else None
    )
    return AboutYou(
        country=start,
        class_name=ticked,
        stage=_stage_to_show(start, named, ticked),
        countries=sorted(list_of),
        names={code: country_name(code) for code in list_of},
        class_lists=lists,
        stages=list(FormStage),
        class_stage_counts=counts,
        class_list_of=list_of,
        after_school=list(AFTER_SCHOOL),
        asks_course=asks_course,
    )


def form_card(
    context: LearnerContext, named: Named = NOTHING_NAMED, asks_course: bool = True
) -> DetailsCard:
    form = form_for(context, named, asks_course)
    return DetailsCard(
        tool_input={},
        tool_result=DetailsResult(
            content=[TextContent(text=form.describe())],
            structured_content=form,
            meta=ResultMeta(view_uuid=uuid.uuid4().hex),
        ),
    )


ASKED_ENOUGH = (
    "The learner has been shown the form already. Ask their country and class in words, once, "
    "and save them with set_details"
)


def ask_about_you_tool(
    context: LearnerContext, typed: tuple[str, ...] = ()
) -> Callable[..., dict | Outcome]:
    def ask_about_you(
        country: str | None = None,
        class_name: str | None = None,
        stage: str | None = None,
        goal_stated: bool | None = None,
    ) -> dict | Outcome:
        """Ask the learner their country and class on one short form shown below
        your answer. Use it when their class is not given and what they want needs
        it, such as a school subject or a course. Pass only what the learner said
        about themselves, never about someone else. The form starts on the country
        and class they said, else on the country their connection suggests, for
        them to confirm with one tap, so never ask their country or class in words,
        and never their age. Their answer arrives as their next message and the
        app saves it.

        Args:
            country: The country they named, by its English name, e.g. "Nigeria", never an abbreviation. Leave out if they did not.
            class_name: The class they named, as they said it, e.g. "JSS 2". Leave out if they did not.
            stage: The stage of school they named, one of early_years, primary, high_school (the years between primary school and university) or university (college). Leave out if they did not, and for "student" alone.
            goal_stated: true when they already said what they want to learn, such as "re-learn Rust and build a database" or "AI"; the form then does not ask a learner past school what they study. Leave out when they named nothing to learn, as in "I'm a student".
        """
        if kept(context):
            return refusal(DETAILS_KEPT)
        if not context.forms_due:
            return refusal(ASKED_ENOUGH)
        named = name_for_form(class_name, country, typed, stage)
        card = form_card(context, named, asks_course=goal_stated is not True)
        return Outcome(told={"done": FORM_TOLD}, card=card)

    return ask_about_you


def answer_in(message: str, context: LearnerContext) -> SetDetails | None:
    """The details the learner's message gives when it is the form's answer. The country is the
    catalogue's, found by its code, whatever name the text carries. A country outside the catalogue
    or a class the country does not have is not an answer, and the message is left to the tutor.
    The course never costs the learner their class: it is cleaned and left out of a school class. A
    level after school is saved without a course when the form did not ask one; when it asked and
    nothing is left of the course, the country is saved without the class, for the tutor to ask
    what they study."""
    found = ANSWER.fullmatch(message.strip())
    if found is None or kept(context):
        return None
    code = found["code"]
    if code not in countries():
        return None
    class_name = class_named(code, found["class"])
    if class_name is None:
        return None
    course = clean_course(found["course"] or "")
    if class_name in AFTER_SCHOOL and found["course"] is not None and not course:
        class_name = ""
    return SetDetails(
        class_name=class_name,
        country=country_name(code),
        course=course if class_name in AFTER_SCHOOL else "",
        country_code=code,
    )


ANSWERED_TOLD = (
    "The learner answered the About you form, and the app is saving it: {saved}. Say in a few "
    "words what you saved, then take up what they came to learn. For a goal that is not a school "
    'subject: when their words already say how much of it they know, as "I used it long ago", '
    "propose_path now with those words as known; else ask how much of it they know first."
)
COURSE_UNREAD = (
    "The learner answered the About you form, and the app is saving their country, {country}, "
    "but could not read what they study: ask it in words, then save it with set_details."
)


def describe_answer(saved: SetDetails) -> str:
    """What the tutor reads of the learner's answer to the form."""
    if not saved.class_name:
        return COURSE_UNREAD.format(country=saved.country)
    parts = (saved.country, saved.class_name, saved.course)
    return ANSWERED_TOLD.format(saved=", ".join(part for part in parts if part))


def learner_with(context: LearnerContext, saved: SetDetails) -> LearnerContext:
    """The learner as their answer makes them for the rest of the turn, as the app will keep them:
    the tutor reads their class, and what is written for it is no longer held back."""
    if not saved.class_name:
        return context.model_copy(
            update={"country": saved.country, "country_code": saved.country_code}
        )
    system = of_country(saved.country_code)[0]
    level = next(
        (
            v
            for v in system.levels
            if v.name.en.casefold() == saved.class_name.casefold()
        ),
        None,
    )
    grade = (
        descriptor(system, level)
        if level
        else after_school_descriptor(saved.class_name, saved.course)
    )
    return context.model_copy(
        update={
            "country": saved.country,
            "country_code": saved.country_code,
            "grade_level": grade,
        }
    )


def surviving(saved: list[Action]) -> list[Action]:
    """What of a learner's answer a turn ended by the safety check still keeps: their class and
    country, never what they wrote for a course. A level after school has no class without its
    course, so the form is asked again."""
    return [a for a in saved if not (isinstance(a, SetDetails) and a.course)]


def lacks_class(
    context: LearnerContext, cards: list[Card], actions: list[Action]
) -> bool:
    """Whether a turn ends with the learner's class unknown and nothing for them to answer. What the
    app can keep is what counts as answered: a saved country, which only a form's answer or a
    valid `set_details` carries."""
    if not context.needs_class() or cards:
        return False
    return not any(isinstance(a, SetDetails) and a.country_code for a in actions)


def forms_shown(earlier: list[Exchange]) -> int:
    """How many forms the learner has been shown and left unanswered. Each exchange carries the
    running count (`forms`), which survives the oldest being folded away; the cards still held are
    counted too, for a conversation kept before the count."""
    held = sum(e.get("card", "").startswith(FORM_DESCRIPTION) for e in earlier)
    return max(held, earlier[-1].get("forms", 0) if earlier else 0)


def form_due(earlier: list[Exchange]) -> bool:
    """Whether the form is owed after these earlier exchanges (not the turn's own run before it was
    retried). It is owed until the class is saved, but never twice in a row and no more than
    MAX_FORMS times in all, after which the tutor asks in words. Never left to the model, so a
    learner is not left with a reply and nothing to tap."""
    just_asked = bool(earlier) and earlier[-1].get("card", "").startswith(
        FORM_DESCRIPTION
    )
    return not just_asked and forms_shown(earlier) < MAX_FORMS
