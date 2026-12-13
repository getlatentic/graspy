"""Teaching a learner who asks for a topic its first step in the message that answers them, at a
level the tutor names, whether or not their class is known yet.

The tutor's own turn often answers a topic request with the About you form or with what it saved,
and promises the lesson for a later step that never comes (0 of 16 turns taught, measured). So the
server writes the first step when the turn did not."""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass, replace
from functools import cache

import dspy

from ..education.catalogue import country_name, of_country
from .about_you import learner_with
from .cards import Card, ChoiceCard, DetailsCard, PathCard
from .choice import shown_card
from .context import LearnerContext
from .details import preselected
from .labels import DATA_ONLY
from .memory import Exchange
from .reply import Action, AddTopic, ChangeSubjects, Outcome, SetDetails, SetLanguage
from .safety_screen import reason_not_to_send
from .said import Said
from .said_words import countries_in
from .subject_intent import names_a_goal
from .toolkit import Turn
from .tools import change_subjects_tool

logger = logging.getLogger(__name__)

MIN_TAUGHT_WORDS = 60
# The extra call ends well inside the turn's own limit, which still has to write the reply.
STEP_SECONDS = 25
PROMISE = re.compile(
    r"\b(in|for) the next (step|turn|message)\b|\bwill be added\b"
    r"|\bI[\u2019']ll (now )?(add|start|get|begin)\b|\bwe[\u2019']ll (add|start|begin)\b",
    re.IGNORECASE,
)
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


class FirstStep(dspy.Signature):
    """The first step of teaching one lesson-sized topic a learner asked for, written to be read
    now. Leave topic empty when the request is not one lesson-sized topic: a whole course or
    subject, a question about the app, a greeting."""

    request: str = dspy.InputField(desc=f"What the learner asked to learn. {DATA_ONLY}")
    class_name: str = dspy.InputField(
        desc="Their class, or empty when it is not known."
    )
    country: str = dspy.InputField(
        desc="Their country, or where the connection is from, or empty. Draw the example from it."
    )
    classes: str = dspy.InputField(
        desc="The class names of that country's schools, in order, or empty."
    )
    language: str = dspy.InputField(
        desc="The language to write teaching and fit_note in."
    )
    topic: str = dspy.OutputField(desc="The lesson-sized topic, or empty.")
    in_school_syllabus: bool = dspy.OutputField(
        desc="True only when the topic is in the syllabus of a subject their class is taught at "
        "school, as order of fractions, photosynthesis or quadratic equations are. False for "
        "anything else: AI, programming, a language, a skill, a hobby, a university subject."
    )
    subject: str = dspy.OutputField(
        desc="The school subject whose syllabus holds the topic, as 'Mathematics' or 'Biology', "
        "or empty when in_school_syllabus is false."
    )
    level: str = dspy.OutputField(
        desc="The class the step is pitched for: theirs when given or named in the request, else "
        "the one of `classes` a learner who asks for this usually is, spelled as in `classes`."
    )
    teaching: str = dspy.OutputField(
        desc="The first step in plain words, with one worked example from their country, at "
        "most 150 words, in markdown. Nothing about what comes later."
    )
    fit_note: str = dspy.OutputField(
        desc="One short sentence saying which level it is pitched for and that they can confirm "
        "their class to fit it to them."
    )


@cache
def _writer() -> dspy.Predict:
    # Built on first use: building draws a random id, which Worker startup refuses.
    return dspy.Predict(FirstStep)


@dataclass(frozen=True)
class Teaching:
    """What the turn adds to the model's answer: its words, what the exchange keeps of it (the
    level and subject it was written for), and the school subject whose custom learning path the
    learner is asked whether they want (empty when it is not known), or none when they are not
    asked; nothing is added to their plan until they say yes."""

    answer: str
    kept: dict[str, str]
    offer: str | None = None


# The question that stands where the form would be: a lesson is not interrupted by a form, and the
# learner's answer goes to the tutor, which shows the form when they want it.
CONFIRM_QUESTION = (
    "To give you a more personalised experience, would you like to confirm your country and "
    "grade level?"
)
CONFIRM_OPTIONS = ["Yes", "No"]
PATH_QUESTION = "Would you like a custom {subject} learning path for your class?"
PATH_QUESTION_OF_NO_SUBJECT = "Would you like a custom learning path for this?"
PATH_PREFIX = "Would you like a custom "

ALREADY_TAUGHT = (
    "The first step of what they asked to learn was already taught above, and the app adds its "
    "subject to their plan. Do not teach, practise or offer it again."
)


def offering_path(subject: str) -> Card:
    """The question whether they want a custom learning path for the subject, asked once their class
    is saved, in place of adding the subject to their plan."""
    question = (
        PATH_QUESTION.format(subject=subject)
        if subject
        else PATH_QUESTION_OF_NO_SUBJECT
    )
    return shown_card(question, CONFIRM_OPTIONS).card


def with_path_offer(cards: list[Card], subject: str | None) -> list[Card]:
    """The turn's cards with the learning path question in place of whatever the model ended its
    step with, such as practice, since the learner answers that question next; a path the model
    proposed or a question it asked stays, and no subject means no question."""
    if subject is None or any(
        isinstance(card, (ChoiceCard, PathCard)) for card in cards
    ):
        return cards
    return [offering_path(subject)]


def confirming(cards: list[Card]) -> list[Card]:
    """The cards of a turn that has taught the topic, with the form replaced by the question
    whether they want to confirm their country and grade level: the lesson is read first."""
    asked = shown_card(CONFIRM_QUESTION, CONFIRM_OPTIONS).card
    return [asked if isinstance(card, DetailsCard) else card for card in cards]


def saved_in_turn(actions: list[Action]) -> SetDetails | None:
    """The class and country the learner's own words saved in this turn, which the app can keep."""
    return next(
        (
            a
            for a in actions
            if isinstance(a, SetDetails) and a.class_name and a.country_code
        ),
        None,
    )


def turn_after_saving(turn: Turn, saved: SetDetails) -> Turn:
    """The turn as it is once the learner's words have saved their class: the class is theirs, and
    what they asked for in this message is the topic the first step teaches."""
    context = learner_with(turn.context, saved).model_copy(
        update={"goal_said_earlier": turn.message}
    )
    return replace(turn, context=context)


def taught_in(earlier: tuple[Exchange, ...]) -> dict[str, str]:
    """The level and subject the last exchange's first step was written for, or nothing."""
    return dict(earlier[-1].get("taught", {})) if earlier else {}


def fits(level: str, grade: str) -> bool:
    """Whether the level a step was written at is the class the learner saved, which reads as
    'JSS 1 (Junior Secondary School), Nigeria, age 12'."""
    wrote, saved = (
        " ".join(level.casefold().split()),
        " ".join(grade.casefold().split()),
    )
    if not wrote:
        return False
    return saved == wrote or (
        saved.startswith(wrote) and not saved[len(wrote)].isalnum()
    )


def teaches_already(answer: str) -> bool:
    return len(answer.split()) >= MIN_TAUGHT_WORDS and not PROMISE.search(answer)


def _moot(sentence: str) -> bool:
    return bool(PROMISE.search(sentence)) or sentence.rstrip().endswith("?")


def without_promises(answer: str) -> str:
    """The answer less the sentences that promise a later step and the questions of what to learn,
    which the first step makes untrue or moot."""
    kept = []
    for line in answer.splitlines():
        left = " ".join(s for s in SENTENCE_END.split(line) if not _moot(s))
        if left.strip() or not line.strip():
            kept.append(left)
    return "\n".join(kept).strip()


def request_for(turn: Turn, form_answered: bool) -> str:
    """What to teach: the goal said before the form's answer, else this message when it names one."""
    if form_answered:
        return turn.context.goal_said_earlier
    return turn.message if names_a_goal(turn.message) else ""


def _country_code(context: LearnerContext, request: str) -> str | None:
    """The country the first step is for: the one the form starts on, or the one the learner named."""
    named = countries_in(request)
    return preselected(context, named.pop() if len(named) == 1 else None)


def _class_names(code: str | None, kept: str | None) -> str:
    """The country's class names, with the learner's own when it is of another of its systems."""
    names = [level.name.en for level in of_country(code)[0].levels] if code else []
    if kept and kept not in names:
        names.append(kept)
    return ", ".join(names)


async def _written(request: str, context: LearnerContext) -> dspy.Prediction | None:
    try:
        async with asyncio.timeout(STEP_SECONDS):
            code = _country_code(context, request)
            step = await _writer().acall(
                request=request,
                class_name=context.grade_level or "",
                country=country_name(code) if code else "",
                classes=_class_names(code, context.grade_level),
                language=context.lesson_language(),
            )
    except Exception:
        logger.exception("The first step could not be written")
        return None
    return step if step.topic.strip() and step.teaching.strip() else None


async def _taught(
    answer: str,
    turn: Turn,
    said: Said,
    form_answered: bool,
    class_unknown: bool,
    written_for: LearnerContext,
) -> tuple[str, dict[str, str]] | None:
    """The answer with the first step in it and what to keep of it, or none when it is not owed."""
    request = request_for(turn, form_answered)
    step = await _written(request, written_for) if request else None
    if step is None:
        return None
    text = step.teaching.strip()
    if class_unknown:
        text = f"{text}\n\n{step.fit_note.strip()}"
    if await reason_not_to_send(text, said):
        return None
    kept = "" if class_unknown else without_promises(answer)
    return f"{kept}\n\n{text}".strip(), {
        "level": step.level.strip(),
        "subject": step.subject.strip() if step.in_school_syllabus else "",
    }


def _offered(
    context: LearnerContext, subject: str, actions: list[Action], cards: list[Card]
) -> str | None:
    """The school subject of the topic to ask a custom learning path for, once the form has just
    made the learner's plan; empty when the step does not name it. None when the turn already
    changed subjects, asked a question or proposed a path (a course is not a school subject), or
    the learner has the subject."""
    if any(isinstance(a, (ChangeSubjects, AddTopic)) for a in actions):
        return None
    if any(isinstance(card, (ChoiceCard, PathCard)) for card in cards):
        return None
    if not subject:
        return ""
    made = change_subjects_tool(context)(add=[subject])
    return subject if isinstance(made, Outcome) and made.actions else None


def held_back_subject(actions: list[Action]) -> str:
    """The school subject the model added to the plan in the turn that answered the form, taken out
    of the turn's actions: the learner is asked first whether they want a custom learning path for it."""
    held = ""
    for action in list(actions):
        if isinstance(action, ChangeSubjects) and action.add:
            held = held or action.add[0]
            actions.remove(action)
        elif isinstance(action, AddTopic):
            held = held or action.subject
            actions.remove(action)
    return held


def _asking_for_language(
    context: LearnerContext, actions: list[Action]
) -> LearnerContext:
    """The learner as this turn's set_language leaves them: the step is written in the language
    they asked for, which the app has not kept yet."""
    asked = next(
        (a.language for a in reversed(actions) if isinstance(a, SetLanguage)), None
    )
    return context if asked is None else context.model_copy(update={"language": asked})


def first_step_due(
    answer: str,
    turn: Turn,
    form_answered: bool,
    class_unknown: bool,
    before: dict[str, str],
    stopped: bool,
) -> bool:
    """Whether the turn will write a first step, which takes a while and the learner waits for."""
    if stopped or not (form_answered or class_unknown):
        return False
    if class_unknown and before:
        return False
    return not teaches_already(answer) and bool(request_for(turn, form_answered))


async def teach_first(
    answer: str,
    turn: Turn,
    said: Said,
    form_answered: bool,
    class_unknown: bool,
    actions: list[Action],
    cards: list[Card],
    before: dict[str, str],
    stopped: bool = False,
) -> Teaching | None:
    """The topic's first step in the answer to a learner who asked to be taught it, in a turn that
    asks for their class or has just saved it, when the answer does not teach it; and, once the
    class is saved, the topic's subject added to their plan."""
    if stopped or not (form_answered or class_unknown):
        return None
    if class_unknown and before:
        return None
    context = turn.context
    time_left = turn.workshop is None or turn.workshop.seconds_left() > STEP_SECONDS
    again = not fits(before.get("level", ""), context.grade_level or "")
    written = None
    if time_left and not teaches_already(answer) and (class_unknown or again):
        written = await _taught(
            answer,
            turn,
            said,
            form_answered,
            class_unknown,
            _asking_for_language(context, actions),
        )
    kept = written[1] if written else before
    offer = (
        _offered(context, kept.get("subject", ""), actions, cards)
        if form_answered and not class_unknown and names_a_goal(request_for(turn, True))
        else None
    )
    if written is None and offer is None:
        return None
    return Teaching(written[0] if written else answer, kept, offer)
