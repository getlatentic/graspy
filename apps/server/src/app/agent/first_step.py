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

from .context import LearnerContext
from .labels import DATA_ONLY
from .language import LanguageNow
from .memory import Exchange
from .reply import Action, AddTopic, ChangeSubjects, Outcome
from .safety_screen import reason_not_to_send
from .said import Said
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
    country: str = dspy.InputField(desc="Their country, or empty when it is not known.")
    language: str = dspy.InputField(desc="The language to write in.")
    topic: str = dspy.OutputField(desc="The lesson-sized topic, or empty.")
    subject: str = dspy.OutputField(
        desc="The school subject the topic belongs to, as 'Mathematics' or 'Basic Science', or "
        "empty when it is no school subject."
    )
    level: str = dspy.OutputField(
        desc="The class the step is pitched for: theirs when given, else the class a learner "
        "who asks for this usually is, as 'JSS 1' or 'Primary 5'."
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


async def _written(
    request: str, context: LearnerContext, language: LanguageNow
) -> dspy.Prediction | None:
    try:
        async with asyncio.timeout(STEP_SECONDS):
            step = await _writer().acall(
                request=request,
                class_name=context.grade_level or "",
                country=context.country or "",
                language=language.of(context).lesson_language(),
            )
    except Exception:
        logger.exception("The first step could not be written")
        return None
    return step if step.topic.strip() and step.teaching.strip() else None


async def _taught(
    answer: str, turn: Turn, said: Said, form_answered: bool, class_unknown: bool
) -> tuple[str, dict[str, str]] | None:
    """The answer with the first step in it and what to keep of it, or none when it is not owed."""
    request = request_for(turn, form_answered)
    step = await _written(request, turn.context, turn.language) if request else None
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
        "subject": step.subject.strip(),
    }


def _placed(
    context: LearnerContext, subject: str, actions: list[Action]
) -> tuple[Action, ...]:
    """The action that adds the topic's school subject to the plan the form has just made, unless the
    turn already changed subjects or the learner has it."""
    if not subject or any(isinstance(a, (ChangeSubjects, AddTopic)) for a in actions):
        return ()
    made = change_subjects_tool(context)(add=[subject])
    return made.actions if isinstance(made, Outcome) else ()


async def teach_first(
    answer: str,
    turn: Turn,
    said: Said,
    form_answered: bool,
    class_unknown: bool,
    actions: list[Action],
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
    again = before.get("level", "").casefold() != (context.grade_level or "").casefold()
    written = None
    if time_left and not teaches_already(answer) and (class_unknown or again):
        written = await _taught(answer, turn, said, form_answered, class_unknown)
    kept = written[1] if written else before
    placed = (
        _placed(context, kept.get("subject", ""), actions)
        if form_answered and not class_unknown
        else ()
    )
    if written is None and not placed:
        return None
    return Teaching(written[0] if written else answer, kept, placed)
