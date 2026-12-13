"""Where the About you form starts, from the class and country the model passed, held against the
catalogue and what the learner typed.

The plan's country is never overridden. Else the model's country wins when the learner's words name
it too: the model passes a country only for the learner's own, and their words confirm it. Else the
learner's home, the country the connection (or the device) suggests, wins when its schools have the
class: a class name many countries use (Grade 7, Year 9) is far likelier to be the learner's own
country's than the model's guess, which never sees the connection. Then the model's country counts
when its schools have the class. Only when the model passed none does the learner's message count
for itself: the one country named in the message that holds the class, when its schools have it.
A country in the learner's words never overrides one the model passed or a home that has the class:
"my friend lives in Canada" or a first name such as Chad is not where they go to school. A class is
ticked only when a learner message holds it, and only in the country the form starts on."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from ..education.catalogue import countries, country_name
from ..education.class_names import countries_with
from ..education.country_names import code_named
from ..education.stage import FormStage
from .context import LearnerContext
from .details import AFTER_SCHOOL, class_named, one_line, preselected, stage_named
from .said_words import class_in, countries_in, country_said, phrase_said

NO_CONTEXT = LearnerContext()


class Named(BaseModel):
    """What the learner's words name in the catalogue, for the form to start on. `class_said` is
    whether a message of theirs holds the class, which is what lets the form tick it. `unplaced`
    says, for the model, what it passed that the catalogue could not place."""

    model_config = ConfigDict(frozen=True)

    country_code: str | None = None
    class_name: str | None = None
    class_said: bool = False
    # Whether the learner's words, the plan or the class itself settle the country: the form then
    # does not ask it.
    country_clear: bool = False
    stage: FormStage | None = None
    unplaced: str = ""


NOTHING_NAMED = Named()

Placed = tuple[str | None, str | None, str]


def needs_country(class_name: str | None, country: str | None) -> bool:
    """Whether the model passed a school class, one some catalogue country has, with no country.
    A level after school ("Undergraduate", "postgraduate") is no country's school class."""
    class_text = one_line(class_name)
    return (
        bool(class_text) and not one_line(country) and bool(countries_with(class_text))
    )


def _plan_country(context: LearnerContext) -> str | None:
    return context.country_code if context.country_code in countries() else None


def _home_class(context: LearnerContext, class_text: str) -> tuple[str, str] | None:
    """The learner's home, the connection's country else the device's, and its class of the name,
    when its schools have one."""
    home = preselected(context)
    named = class_named(home, class_text) if home and class_text else None
    return (home, named) if home and named else None


def _named_with(class_text: str, typed: tuple[str, ...]) -> str | None:
    """The one country named in the learner's messages that hold the class. Messages naming several
    countries name none."""
    if not class_text:
        return None
    named = set().union(*(countries_in(m) for m in typed if class_in(class_text, m)))
    return next(iter(named)) if len(named) == 1 else None


def _class_of(code: str | None, class_text: str) -> tuple[str, str] | None:
    found = class_named(code, class_text) if code else None
    return (code, found) if code and found else None


def asks_country(
    context: LearnerContext,
    class_name: str | None,
    country: str | None,
    typed: tuple[str, ...],
) -> bool:
    """Whether the model is sent back for the country of the class it passed: only when neither the
    plan, the learner's home nor a country named with the class can place it, so the model's choice
    is the one thing left."""
    class_text = one_line(class_name)
    if not needs_country(class_text, country) or _plan_country(context):
        return False
    placed = _home_class(context, class_text) or _class_of(
        _named_with(class_text, typed), class_text
    )
    return placed is None


def _in_country(code: str, class_text: str) -> Placed:
    """The class in a country the form starts on whatever the class is."""
    if not class_text:
        return code, None, ""
    named = class_named(code, class_text)
    if named is None:
        return code, None, f"{class_text} is not a class of {country_name(code)}"
    return code, named, ""


def _guessed(code: str | None, class_text: str, country_text: str) -> Placed:
    """The country the model chose, which counts only when its schools have the class."""
    if code is None:
        if country_text:
            return None, None, f"The app has no country named {country_text}"
        if needs_country(class_text, country_text):
            return None, None, f"{class_text} came with no country"
        return None, None, ""
    if not class_text:
        return code, None, ""
    named = class_named(code, class_text)
    if named is None:
        return None, None, f"{class_text} is not a class of {country_name(code)}"
    return code, named, ""


def _placed(
    class_text: str, country_text: str, typed: tuple[str, ...], context: LearnerContext
) -> Placed:
    """The country and class the form starts on, as the catalogue names them, and what of the
    model's choice it could not place."""
    if plan := _plan_country(context):
        return _in_country(plan, class_text)
    code = code_named(country_text) if country_text else None
    if code and country_said(code, typed):
        return _in_country(code, class_text)
    if home := _home_class(context, class_text):
        overruled = code is not None and code != home[0]
        where = f"{class_text} is a class of {country_name(home[0])}, where they connect from"
        return home[0], home[1], where if overruled else ""
    named_with = _named_with(class_text, typed)
    if not country_text and (words := _class_of(named_with, class_text)):
        return words[0], words[1], ""
    start, named, unplaced = _guessed(code, class_text, country_text)
    if named_with and code is None and country_text:
        unplaced += f"; their message names {country_name(named_with)}"
    return start, named, unplaced


def name_for_form(
    class_name: str | None,
    country: str | None,
    typed: tuple[str, ...],
    stage: str | None = None,
    context: LearnerContext = NO_CONTEXT,
) -> Named:
    """The country, class and stage the form starts on: a class is ticked only when a message of
    the learner's holds it."""
    class_text = one_line(class_name)
    code, named, unplaced = _placed(class_text, one_line(country), typed, context)
    return Named(
        country_code=code,
        class_name=named,
        class_said=named is not None
        and (phrase_said(class_text, typed) or phrase_said(named, typed)),
        country_clear=_country_clear(code, class_text, context, typed),
        stage=stage_named(stage),
        unplaced=unplaced,
    )


def _country_clear(
    code: str | None,
    class_text: str,
    context: LearnerContext,
    typed: tuple[str, ...],
) -> bool:
    """Whether the country the form starts on is settled without asking: the plan's, one named in
    the learner's words, or the only country with a class of that name. A country only the
    connection suggests is not settled."""
    if code is None:
        return False
    only_country = bool(class_text) and countries_with(class_text) == {code}
    return _plan_country(context) == code or country_said(code, typed) or only_country


def said_clearly(named: Named) -> bool:
    """Whether the learner's own words give their country and class clearly enough to save without
    asking: both are settled, and the class is a school class, since a level after school asks what
    they study."""
    return (
        named.country_clear
        and named.class_said
        and named.class_name is not None
        and named.class_name not in AFTER_SCHOOL
        and not named.unplaced
    )
