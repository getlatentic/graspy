"""The tutor's tool for saving what a learner says about where they go to school, and the
gate that holds back what is written for their class until it is known. A class is chosen from
the country's catalogue, as in onboarding, and the app saves it as its details page does: the
class then picks the plan's curriculum, and the tutor's stage."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..education.catalogue import code_named, country_name, of_country
from .context import LearnerContext
from .course import clean_course
from .refusal import refusal
from .reply import Action, Outcome, SetDetails
from .said_words import country_said, said_together

# After school the class is a level, and its course says what is studied.
AFTER_SCHOOL = ("Undergraduate", "Graduate")

# What the model passes of what the learner said is a name, never a paragraph.
SAID_CHARS = 80


def said(value: str | None) -> str:
    """What the model passed of the learner's words, as one line of at most SAID_CHARS characters.
    The model may send null for what the learner did not say."""
    return " ".join((value or "").split())[:SAID_CHARS]


DETAILS_KEPT = (
    "The learner's details are already kept, and what they say in a message never "
    "changes them. If they want them changed, tell them to open the You page and "
    "change their details there"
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


def set_details_tool(
    context: LearnerContext, messages: tuple[str, ...] = ()
) -> Callable[..., dict | Outcome]:
    def set_details(
        class_name: str | None = None,
        country: str | None = None,
        course: str | None = None,
    ) -> dict | Outcome:
        """Save the learner's class, country and course when they tell you them in
        this conversation, so lessons suit them. It only fills in what is not kept
        yet. Use it only for what the learner said about themselves, in their own
        words, never for a guess or for someone else; leave out what they did not
        say. A class of Undergraduate or Graduate needs the course they study.
        Then say in a few words what you saved.

        Args:
            class_name: Their class as they named it, e.g. "JSS 2", "Grade 5" or "Undergraduate".
            country: Their country by its English name, e.g. "Nigeria", never an abbreviation.
            course: What an undergraduate or graduate studies, e.g. "Accounting".
        """
        if kept(context):
            return refusal(DETAILS_KEPT)
        return saved_outcome(
            resolve_said(class_name, country, course, messages), country_alone=True
        )

    return set_details


def class_named(country_code: str, name: str) -> str | None:
    """The name of the class the country's catalogue has for what the learner said (its name or an
    alias, in any case), or a level after school; None for anything else."""
    wanted = " ".join(name.split()).casefold()
    for after in AFTER_SCHOOL:
        if after.casefold() == wanted:
            return after
    for level in of_country(country_code)[0].levels:
        if wanted in {level.name.en.casefold(), *(a.casefold() for a in level.aliases)}:
            return level.name.en
    return None


DETAILS_SAVED = (
    "The learner's details are saved this turn. Say in a few words what you saved and "
    "carry on with what they came to learn"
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


@dataclass(frozen=True)
class Resolved:
    """What the learner's words name in the catalogue. The country and class are set whenever they
    resolve, whether or not they can be saved, so a form can start on them. `country_said` is
    whether a message of the learner's names that country. `saved` is set when the details can be
    saved, `why` when they cannot; neither when nothing was said."""

    country_code: str | None = None
    class_name: str | None = None
    country_said: bool = False
    saved: SetDetails | None = None
    why: str = ""

    @property
    def has_class(self) -> bool:
        return self.saved is not None and bool(self.saved.class_name)


NOTHING_SAID = Resolved()

NOT_THEIRS = (
    "The learner has not said that about themselves. Call ask_about_you with it, so the "
    "form starts there and they confirm"
)


def _problem(
    code: str | None,
    class_text: str,
    named: str | None,
    studies: str,
    same_message: bool,
) -> str:
    """Why what was said cannot be saved, or nothing when it can."""
    if code is None:
        return (
            "That country is not one the app has. Call ask_about_you, so they choose "
            "it on the form"
        )
    if class_text and named is None:
        return (
            f"That is not a class of {country_name(code)}. Call ask_about_you, so they "
            "choose their class on the form"
        )
    if not same_message:
        return NOT_THEIRS
    if named in AFTER_SCHOOL and not studies:
        return "Ask what they study, in words, and save it as the course."
    return ""


def resolve_said(
    class_name: str | None,
    country: str | None,
    course: str | None,
    messages: tuple[str, ...],
) -> Resolved:
    """The one place a said country, class and course are resolved against the catalogue and held
    against the learner's own messages: a country and class are saved only when one message of
    theirs names the country and holds the class. The country is verified by what the catalogue
    resolves it to, never by what the model wrote, so a code is as good as a name."""
    klass, land, studies = said(class_name), said(country), clean_course(said(course))
    if not (klass or land):
        return NOTHING_SAID
    code = code_named(land) if land else None
    named = class_named(code, klass) if code and klass else None
    named_in_words = code is not None and country_said(code, messages)
    same_message = code is not None and said_together(code, klass, messages)
    why = _problem(code, klass, named, studies, same_message)
    if why:
        return Resolved(code, named, named_in_words, why=why)
    saved = SetDetails(
        class_name=named or "",
        country=country_name(code or ""),
        course=studies if named in AFTER_SCHOOL else "",
        country_code=code or "",
    )
    return Resolved(code, named, named_in_words, saved)


def saved_outcome(resolved: Resolved, country_alone: bool = False) -> dict | Outcome:
    """What a call that saves details returns: the save, with the learner told what was saved, or
    the reason it is not saved. A country alone is saved only when `country_alone`."""
    saved = resolved.saved
    if saved is None or not (saved.class_name or country_alone):
        why = resolved.why or "Say which class or country the learner told you."
        return refusal(why)
    said_back = ", ".join(filter(None, (saved.country, saved.class_name)))
    return Outcome(
        told={
            "done": f"The app is saving {said_back}. Say in a few words what you saved, so "
            "the learner can see it and change it on the You page, and carry on with what "
            "they came to learn."
        },
        actions=(saved,),
    )
