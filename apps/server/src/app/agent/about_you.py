"""The form that asks a new learner where they go to school: their country and class on one
card, and what the server does with the answer."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from functools import cache

from ..education.catalogue import countries, country_name, of_country
from ..education.route import descriptor
from ..education.stage import FormStage, after_school_descriptor
from .app_tools import AppCall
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
    classes_of,
    kept,
    one_line,
    preselected,
    stages_of,
)
from .details_answer import DetailsAnswer, described, details_of
from .form_start import NOTHING_NAMED, Named, asks_country, name_for_form, said_clearly
from .memory import Exchange
from .refusal import refusal
from .reply import Action, Outcome, SetDetails

# What the model reads of the form it asked: the card is the whole of the question.
FORM_TOLD = (
    "The app shows the learner a short form as a card below your answer, asking {asks}, starting "
    "on the country and class you passed. Write one short line that names only what it asks, and "
    "nothing else with it: no course, subject or lesson offered, never that anything is ready, and "
    "never the form's questions again. The app gives you their answer with their next message."
)
# What the model reads when the form does not start on what it passed.
UNPLACED_TOLD = (
    "{unplaced}, so the form starts on {country} with {ticked}, for the learner to confirm or "
    "change."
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
    """The form, starting on the country `named` places, for them to confirm, and ticking the
    class they named when a message of theirs holds it and the country is where the form starts.
    It narrows the classes to the stage they named."""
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
        asks_country=not (named.country_clear and start == named.country_code),
        asks_class=ticked is None,
    )


def form_told(form: AboutYou) -> str:
    """What the model reads of the form it asked, naming only the questions the form asks."""
    asked = [
        word
        for word, wanted in (
            ("country", form.asks_country),
            ("class", form.asks_class),
        )
        if wanted
    ]
    return FORM_TOLD.format(asks=" and ".join(asked) or "nothing more")


def told_of(form: AboutYou, named: Named) -> dict:
    """What the model reads of the form it asked for, and of what it passed that the catalogue
    could not place."""
    if not named.unplaced:
        return {"done": form_told(form)}
    country = country_name(form.country) if form.country else "no country"
    ticked = f"{form.class_name} ticked" if form.class_name else "no class ticked"
    unplaced = UNPLACED_TOLD.format(
        unplaced=named.unplaced, country=country, ticked=ticked
    )
    return {"done": form_told(form), "not_placed": unplaced}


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

COUNTRY_OF_CLASS = (
    "{class_name} came with no country, and the form starts on its country. Call ask_about_you "
    "again with the country whose schools use the class name {class_name}, by its English name, "
    "the likelier one if several do: the learner confirms or changes it"
)


def ask_about_you_tool(
    context: LearnerContext, typed: tuple[str, ...] = ()
) -> Callable[..., dict | Outcome]:
    country_asked = False

    def ask_about_you(
        class_name: str | None = None,
        country: str | None = None,
        stage: str | None = None,
        goal_stated: bool | None = None,
    ) -> dict | Outcome:
        """Ask the learner their country and class on one short form shown below
        your answer. Use it when their class is not given and what they want needs
        it, such as a school subject or a course. Pass what the learner said about
        themselves, never about someone else, and for a class named with no country,
        the country that class name belongs to. The form starts on the country
        and class you pass, else on the country their connection suggests, for
        them to confirm with one tap, so never ask their country or class in words,
        and never their age. When their words already name their country and class clearly,
        the app saves them and shows no form. The app gives you their answer with their next
        message and saves it.

        Args:
            class_name: The class they named, as they said it, e.g. "JSS 2", also one whose level they ask for, as in "explain it at Grade 5 level". Leave out if they did not.
            country: Their country by its English name, e.g. "Nigeria", never an abbreviation: the one they named, else the one their class name comes from, which you always pass with a class (for "I'm in SHS 2": class_name "SHS 2", country "Ghana"); for a class name of several countries, the likelier one. Leave out only if they named neither.
            stage: The stage of school they named, one of early_years, primary, high_school (the years between primary school and university) or university (college). Leave out if they did not, and for "student" alone.
            goal_stated: true when they already said what they want to learn, such as "re-learn Rust and build a database" or "AI"; the form then does not ask a learner past school what they study. Leave out when they named nothing to learn, as in "I'm a student".
        """
        if kept(context):
            return refusal(DETAILS_KEPT)
        if not context.forms_due:
            return refusal(ASKED_ENOUGH)
        nonlocal country_asked
        if asks_country(context, class_name, country, typed) and not country_asked:
            country_asked = True
            return refusal(COUNTRY_OF_CLASS.format(class_name=one_line(class_name)))
        named = name_for_form(class_name, country, typed, stage, context)
        if said_clearly(named):
            return saved_clearly(named)
        card = form_card(context, named, asks_course=goal_stated is not True)
        told = told_of(card.tool_result.structured_content, named)
        return Outcome(told=told, card=card)

    return ask_about_you


SAVED_CLEARLY = (
    "Their words name their country and class clearly, so the app is saving {saved} and shows no "
    "form. Carry on with what they came to learn."
)


def saved_clearly(named: Named) -> Outcome:
    """The details a learner's own words make with nothing left to ask, saved as the form's answer
    would be."""
    saved = SetDetails(
        class_name=named.class_name or "",
        country=country_name(named.country_code or ""),
        course="",
        country_code=named.country_code or "",
    )
    return Outcome(
        told={
            "done": SAVED_CLEARLY.format(saved=f"{saved.country}, {saved.class_name}")
        },
        actions=(saved,),
    )


def details_in(calls: list[AppCall], context: LearnerContext) -> SetDetails | None:
    """The details the learner's last answer on the form makes, read again from the view's call with
    the turn's own context and checked as the tool checked it: none for a learner whose details are
    kept, whose plan was written for what they said before."""
    answers = [c.arguments for c in calls if isinstance(c.arguments, DetailsAnswer)]
    if not answers or kept(context):
        return None
    saved = details_of(answers[-1])
    return None if isinstance(saved, str) else saved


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


ANSWERED_TOLD = (
    "{answer} The app is saving it. Take up what they came to learn, but add nothing to their "
    "plan and ask no question about a custom learning path: the app asks it. For a school subject, end your answer with no question and no choice for them to tap, not even whether they want to practise. For a goal that is not a "
    "school subject: when their words already say how much of it they know, as "
    '"I used it long ago", propose_path now with those words as known; '
    "else ask how much of it they know first."
)


def describe_answer(saved: SetDetails) -> str:
    """What the tutor reads of the learner's answer to the form, and what it does next."""
    return ANSWERED_TOLD.format(answer=described(saved))


def surviving(saved: list[Action]) -> list[Action]:
    """What of a learner's answer a turn ended by the safety check still keeps: their class and
    country, never what they wrote for a course, so the form is asked again."""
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


def form_refused(
    calls: list[AppCall], context: LearnerContext, saved: SetDetails | None
) -> bool:
    """Whether the learner answered a form and the turn saved nothing of it, for a learner whose
    details are not kept: the form they answered is not answered, and they are given it again."""
    answered = any(isinstance(call.arguments, DetailsAnswer) for call in calls)
    return answered and saved is None and not kept(context)


def form_due(earlier: list[Exchange], refused: bool = False) -> bool:
    """Whether the form is owed after these earlier exchanges (not the turn's own run before it was
    retried). It is owed until the class is saved, but never twice in a row, unless the turn refused
    the answer to the last (`refused`), and no more than MAX_FORMS times in all, after which the
    tutor asks in words. Never left to the model, so a learner is not left with a reply and nothing
    to tap."""
    just_asked = bool(earlier) and earlier[-1].get("card", "").startswith(
        FORM_DESCRIPTION
    )
    return (refused or not just_asked) and forms_shown(earlier) < MAX_FORMS
