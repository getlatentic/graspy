"""Where the About you form starts, from the class and country the model passed, held against the
catalogue and what the learner typed.

The plan's country is never overridden. Else a country the learner named in their own words wins:
the model's when they name it, else the only one they name.
Else the learner's home, the country the connection (or the device) suggests, wins when its schools
have the class: a class name many countries use (Grade 7, Year 9) is far likelier to be the
learner's own country's than the model's guess, which never sees the connection. Only then does the
country the model chose for the class count. A class is ticked only when a learner message holds
it, and only in the country the form starts on."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from ..education.catalogue import countries, country_name
from ..education.class_names import countries_with
from ..education.country_names import code_named
from ..education.stage import FormStage
from .context import LearnerContext
from .details import class_named, one_line, preselected, stage_named
from .said_words import countries_in, country_said, phrase_said

NO_CONTEXT = LearnerContext()


class Named(BaseModel):
    """What the learner's words name in the catalogue, for the form to start on. `class_said` is
    whether a message of theirs holds the class, which is what lets the form tick it. `unplaced`
    says, for the model, what it passed that the catalogue could not place."""

    model_config = ConfigDict(frozen=True)

    country_code: str | None = None
    class_name: str | None = None
    class_said: bool = False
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


def _fixed_country(
    context: LearnerContext, country_text: str, typed: tuple[str, ...]
) -> str | None:
    """The country the form starts on whatever the class: the plan's, else one the learner's own
    words name: the model's when they name it, else the only one they name. Words naming several
    countries fix none."""
    if context.country_code in countries():
        return context.country_code
    code = code_named(country_text) if country_text else None
    if code and country_said(code, typed):
        return code
    named = set().union(*(countries_in(message) for message in typed))
    return next(iter(named)) if len(named) == 1 else None


def asks_country(
    context: LearnerContext,
    class_name: str | None,
    country: str | None,
    typed: tuple[str, ...],
) -> bool:
    """Whether the model is sent back for the country of the class it passed: only when neither the
    plan, the learner's words nor their home can place the class, so its guess is the one thing
    left."""
    if not needs_country(class_name, country) or _fixed_country(context, "", typed):
        return False
    home = preselected(context)
    return not (home and class_named(home, one_line(class_name)))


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
    code = code_named(country_text) if country_text else None
    if fixed := _fixed_country(context, country_text, typed):
        start, named, unplaced = _in_country(fixed, class_text)
        overruled = code is not None and code != fixed
        if not unplaced and overruled and fixed != context.country_code:
            unplaced = f"Their own words name {country_name(fixed)}"
        return start, named, unplaced
    home = preselected(context)
    if home and class_text and (named := class_named(home, class_text)):
        overruled = code is not None and code != home
        where = (
            f"{class_text} is a class of {country_name(home)}, where they connect from"
        )
        return home, named, where if overruled else ""
    return _guessed(code, class_text, country_text)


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
        stage=stage_named(stage),
        unplaced=unplaced,
    )
