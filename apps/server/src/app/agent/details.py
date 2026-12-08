"""The tutor's tool for saving what a learner says about where they go to school, and the
gate that holds back what is written for their class until it is known. A class is chosen from
the country's catalogue, as in onboarding, and the app saves it as its details page does: the
class then picks the plan's curriculum, and the tutor's stage."""

from __future__ import annotations

from collections.abc import Callable

from pydantic import BaseModel, ConfigDict

from ..education.catalogue import countries, country_name, of_country
from ..education.country_names import code_named
from ..education.stage import FormStage, form_stage, school_stage
from .context import LearnerContext
from .course import clean_course
from .refusal import refusal
from .reply import Action, Outcome, SetDetails
from .said_words import countries_in, country_said, phrase_said, said_together

# After school the class is a level, and its course says what is studied.
AFTER_SCHOOL = ("Undergraduate", "Graduate")

# What the model passes of what the learner said is a name, never a paragraph.
SAID_CHARS = 80


def one_line(value: str | None) -> str:
    """What the model passed of the learner's words, as one line of at most SAID_CHARS characters.
    The model may send null for what the learner did not say."""
    return " ".join((value or "").split())[:SAID_CHARS]


DETAILS_KEPT = (
    "The learner's details are already kept, and what they say in a message never "
    "changes them. If they want them changed, tell them to open the You page and "
    "change their details there"
)


FORM_FIRST = (
    "Nothing is saved from what they wrote before they have seen the form. Call "
    "ask_about_you with the country and class they said, so it starts there and they "
    "confirm"
)


COUNTRY_BY_NAME = (
    "Ask the learner to say their country's name (Ghana, not Ghanaian), then save it "
    "with set_details"
)


CLASS_FIRST = (
    "The learner's class is not known, and what you offer is written for it. Ask for "
    "it with ask_about_you, and only then {then}"
)


def class_first(
    context: LearnerContext, actions: list[Action], then: str
) -> dict | None:
    """The refusal for a subject or course offered to a learner whose class is not
    known, unless this turn already saves it."""
    if context.needs_class() and not saves_class(actions):
        return refusal(CLASS_FIRST.format(then=then))
    return None


def kept(context: LearnerContext) -> bool:
    """A class and country are asked for only while the learner has neither a class nor
    a subject: the plan of a learner who has them is written for what they said before."""
    return bool(context.grade_level) or not context.empty_plan


def classes_of(country_code: str) -> list[str]:
    """The names of the classes the country's main school system has, then the
    levels after school. Never an age and never "not in school"."""
    system = of_country(country_code)[0]
    return [level.name.en for level in system.levels] + list(AFTER_SCHOOL)


def stages_of(country_code: str) -> list[FormStage]:
    """The stage each of `classes_of(country_code)` belongs to, in the same order, by the same
    rule that places a learner's class in the tutor's stages."""
    system = of_country(country_code)[0]
    voice_only = {stage.id: stage.voice_only for stage in system.stages}
    return [
        form_stage(school_stage(level, voice_only[level.stage]))
        for level in system.levels
    ] + [FormStage.UNIVERSITY] * len(AFTER_SCHOOL)


def stage_named(value: str | None) -> FormStage | None:
    """The stage the model passed, if it is one of the closed set; anything else is None, never an
    error: the form then narrows nothing."""
    wanted = one_line(value).casefold().replace(" ", "_").replace("-", "_")
    return next((stage for stage in FormStage if stage.value == wanted), None)


def set_details_tool(
    context: LearnerContext,
    messages: tuple[str, ...] = (),
    form_shown: bool = False,
) -> Callable[..., dict | Outcome]:
    def set_details(
        class_name: str | None = None,
        country: str | None = None,
        course: str | None = None,
    ) -> dict | Outcome:
        """Save the learner's class, country and course once they have been shown
        the form and told you them in words instead. It only fills in what is
        not kept yet. Use it only for what
        the learner said about themselves, never for a guess or for someone else;
        leave out what they did not say. A class of Undergraduate or Graduate takes
        the course they study when they said it, and is saved alone when they did
        not. Then say in a few words what you saved.

        Args:
            class_name: Their class as they named it, e.g. "JSS 2", "Grade 5" or "Undergraduate".
            country: Their country by its English name, e.g. "Nigeria", never an abbreviation.
            course: What an undergraduate or graduate said they study, e.g. "Accounting". Leave out if they did not.
        """
        if kept(context):
            return refusal(DETAILS_KEPT)
        if not form_shown and context.forms_due:
            return refusal(FORM_FIRST)
        return saved_from_words(
            context,
            one_line(class_name),
            one_line(country),
            one_line(course),
            messages,
        )

    return set_details


def _bare(name: str) -> str:
    """A class name as class names are compared: no spaces, any case ("SS3" is "SS 3")."""
    return "".join(name.split()).casefold()


def class_named(country_code: str, name: str) -> str | None:
    """The name of the class the country's catalogue has for what the learner said (its name or an
    alias, in any case, spaced or not), or a level after school; None for anything else."""
    wanted = _bare(name)
    for after in AFTER_SCHOOL:
        if _bare(after) == wanted:
            return after
    for level in of_country(country_code)[0].levels:
        if wanted in {_bare(level.name.en), *(_bare(a) for a in level.aliases)}:
            return level.name.en
    return None


DETAILS_SAVED = (
    "The learner's details are saved this turn, so nothing more is saved. Say in a few words "
    "what you saved and take up what they came to learn as your rules say"
)


def details_saved(actions: list[Action]) -> bool:
    """Whether the turn already saves the learner's class, and so their details."""
    return any(isinstance(a, SetDetails) and a.class_name for a in actions)


def saves_class(actions: list[Action]) -> bool:
    """Whether the turn's actions save a class the app can keep: one with the country's code,
    which is what the app saves by."""
    return any(
        isinstance(a, SetDetails) and a.class_name and a.country_code for a in actions
    )


def preselected(context: LearnerContext, named: str | None = None) -> str | None:
    """The country a form starts on, or the one the learner's words fall back to: the country the
    plan holds, else the one the learner named in this conversation, else the one Cloudflare placed
    the connection in, else the device's guess, and none for a code the catalogue does not have.
    The plan's country is never overridden."""
    return next(
        (
            code
            for code in (
                context.country_code,
                named,
                context.edge_country,
                context.device_country,
            )
            if code in countries()
        ),
        None,
    )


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


def needs_country(class_name: str | None, country: str | None) -> bool:
    """Whether the model passed a school class with no country. A level after school is every
    country's, so it needs none."""
    class_text = one_line(class_name)
    after_school = {level.casefold() for level in AFTER_SCHOOL}
    return (
        bool(class_text)
        and not one_line(country)
        and class_text.casefold() not in after_school
    )


def _placed(
    class_text: str, country_text: str, typed: tuple[str, ...]
) -> tuple[str | None, str | None, str]:
    """The country and class the model passed, as the catalogue names them, and what it could not
    place. A country the model chose for a class it does not have is dropped, unless the learner's
    own words name it."""
    if not country_text:
        unplaced = needs_country(class_text, country_text)
        return None, None, f"{class_text} came with no country" if unplaced else ""
    code = code_named(country_text)
    if code is None:
        return None, None, f"The app has no country named {country_text}"
    if not class_text:
        return code, None, ""
    named = class_named(code, class_text)
    if named is not None:
        return code, named, ""
    kept_code = code if country_said(code, typed) else None
    return kept_code, None, f"{class_text} is not a class of {country_name(code)}"


def name_for_form(
    class_name: str | None,
    country: str | None,
    typed: tuple[str, ...],
    stage: str | None = None,
) -> Named:
    """The country, class and stage the model passed, resolved against the catalogue and held against
    what the learner typed: a class is ticked only when a message of theirs holds it."""
    class_text = one_line(class_name)
    code, named, unplaced = _placed(class_text, one_line(country), typed)
    return Named(
        country_code=code,
        class_name=named,
        class_said=named is not None
        and (phrase_said(class_text, typed) or phrase_said(named, typed)),
        stage=stage_named(stage),
        unplaced=unplaced,
    )


def next_step(context: LearnerContext) -> str:
    """What the model does after a refusal: the form while it is still due, else words, once."""
    if context.forms_due:
        return "Call ask_about_you with what they said"
    return "Ask them in words, once, then save what they say with set_details"


def _step_after(why: str, context: LearnerContext) -> str:
    """The next step after a refusal: the country's name in words when the country is what failed."""
    if why.startswith(("The learner has not said that country", "They named another")):
        return COUNTRY_BY_NAME
    return next_step(context)


def _country_for(
    context: LearnerContext,
    country_text: str,
    class_text: str,
    messages: tuple[str, ...],
) -> tuple[str | None, str]:
    """The country to save: the one the learner said, which their words must hold, or else the one
    the form started on, unless their words name another. A country the plan holds is replaced only
    by one named in the same message as the class: a country alone may be someone else's. With the
    reason it is none."""
    if not country_text:
        code = preselected(context)
        if code is None:
            return None, "Their country is not known"
        if any(countries_in(m) - {code} for m in messages):
            return None, f"They named another country than {country_name(code)}"
        return code, ""
    code = code_named(country_text)
    if code is None:
        return None, "That country is not one the app has"
    if (
        context.country_code
        and code != context.country_code
        and not (class_text and said_together(code, class_text, messages))
    ):
        return None, f"Their country is kept as {country_name(context.country_code)}"
    if not country_said(code, messages):
        return None, "The learner has not said that country"
    return code, ""


def _class_for(
    code: str, class_text: str, studies: str, messages: tuple[str, ...]
) -> tuple[str | None, str]:
    """The class to save, which the learner's words must hold."""
    if not class_text:
        return None, "Their class is not known" if studies else ""
    named = class_named(code, class_text)
    if named is None:
        return None, f"{class_text} is not a class of {country_name(code)}"
    if not phrase_said(class_text, messages):
        return None, "The learner has not said that class"
    return named, ""


def saved_from_words(
    context: LearnerContext,
    class_name: str,
    country: str,
    course: str,
    messages: tuple[str, ...],
) -> dict | Outcome:
    """What the learner said in words, once the form has been shown and their words answer it, saved
    as the app keeps it. Each of the country, class and course must be in one of their messages; a
    country not named is the one the form started on. A level after school with no course that can
    be read is saved alone. A refusal says what to do next."""
    if not (class_name or country or course):
        return refusal("Say which class, country or course the learner told you")
    code, why = _country_for(context, country, class_name, messages)
    named, class_why = (
        _class_for(code or "", class_name, course, messages) if code else (None, "")
    )
    why = why or class_why
    if not why and course and not phrase_said(course, messages):
        why = "The learner has not said that course"
    if why:
        return refusal(f"{why}. {_step_after(why, context)}")
    studies = clean_course(course)
    saved = SetDetails(
        class_name=named or "",
        country=country_name(code or ""),
        course=studies if named in AFTER_SCHOOL else "",
        country_code=code or "",
    )
    said_back = ", ".join(filter(None, (saved.country, saved.class_name)))
    return Outcome(
        told={
            "done": f"The app is saving {said_back}. Say in a few words what you saved, so "
            "the learner can see it and change it on the You page, and carry on with what "
            "they came to learn."
        },
        actions=(saved,),
    )
