"""Teaching a learner who asks for a topic its first step in the message that answers them, at a
level the tutor names, whether or not their class is known yet.

The tutor's own turn often answers a topic request with the About you form or with what it saved,
and promises the lesson for a later step that never comes (0 of 16 turns taught, measured). So the
server writes the first step when the turn did not."""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from functools import cache

import dspy

from ..education.catalogue import country_name, of_country
from .cards import Card, ChoiceCard, PathCard
from .context import LearnerContext
from .details import preselected
from .labels import DATA_ONLY
from .memory import Exchange
from .reply import Action, AddTopic, ChangeSubjects, Outcome, SetLanguage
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
        desc="One short sentence saying which level it is pitched for and that confirming their "
        "class in the form below fits it to them."
    )


@cache
def _writer() -> dspy.Predict:
    # Built on first use: building draws a random id, which Worker startup refuses.
    return dspy.Predict(FirstStep)


@dataclass(frozen=True)
class Teaching:
    """What the turn adds to the model's answer: its words, what the exchange keeps of it (the
    level and subject it was written for), and the subject to add to the plan."""

    answer: str
    kept: dict[str, str]
    actions: tuple[Action, ...] = ()


ALREADY_TAUGHT = (
    "The first step of what they asked to learn was already taught above, and the app adds its "
    "subject to their plan. Do not teach, practise or offer it again: say only what you saved."
)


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


def _placed(
    context: LearnerContext, subject: str, actions: list[Action], cards: list[Card]
) -> tuple[Action, ...]:
    """The action that adds the topic's school subject to the plan the form has just made, unless the
    turn already changed subjects or the learner has it, or the turn took the goal for a course (a
    question of how much they know, or a path): a course is not a school subject."""
    if not subject or any(isinstance(a, (ChangeSubjects, AddTopic)) for a in actions):
        return ()
    if any(isinstance(card, (ChoiceCard, PathCard)) for card in cards):
        return ()
    made = change_subjects_tool(context)(add=[subject])
    return made.actions if isinstance(made, Outcome) else ()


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
    placed = (
        _placed(context, kept.get("subject", ""), actions, cards)
        if form_answered and not class_unknown
        else ()
    )
    if written is None and not placed:
        return None
    return Teaching(written[0] if written else answer, kept, placed)
