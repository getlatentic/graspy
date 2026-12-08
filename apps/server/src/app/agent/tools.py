"""The tutor's tools: exact arithmetic, and acting in the learner's app. A
failure is an ``error`` key whose words let the model correct its next step.
Each tool's docstring is what the model reads of it."""

from __future__ import annotations

import difflib
import logging
from collections.abc import Awaitable, Callable

from .context import LearnerContext, SubjectRef
from .labels import DATA_ONLY
from .lesson_request import asks_for_lesson
from .refusal import refusal
from .reply import (
    MAX_PATH_GOALS,
    AddTopic,
    ChangeSubjects,
    OpenSubject,
    OpenTopic,
    Outcome,
    RebuildPlan,
)
from .sandbox import CalculationError, evaluate
from .subject_match import candidates

logger = logging.getLogger(__name__)

# How alike a learner's wording and a topic title must be to count as that
# topic: close enough for a typo, not for a different topic.
TOPIC_MATCH_CUTOFF = 0.8
MAX_TOPIC_TITLE = 80
# The most subjects a learner can study at once, as in the app's own picker.
MAX_CHOSEN_SUBJECTS = 15
# Names one call may ask for, so a long list is not compared one by one.
MAX_ASKED = 20


def subject_room(context: LearnerContext) -> int:
    """How many more subjects the plan can hold. With the list not sent the room is not known: the
    app keeps to the most itself."""
    if not context.subjects:
        return MAX_PATH_GOALS
    return MAX_CHOSEN_SUBJECTS - len(context.held_subjects())


def calculate(expression: str) -> dict:
    """Evaluate an arithmetic expression.

    Args:
        expression: A Python math expression, e.g. "0.15 * 240" or "math.sqrt(144)".
    """
    try:
        return {"result": str(evaluate(expression))}
    except CalculationError as exc:
        logger.debug("calculate rejected %r: %s", expression, exc)
        return refusal(str(exc))


def find_topic(wanted: str, topics: list[str]) -> int | None:
    folded = [title.casefold() for title in topics]
    target = wanted.strip().casefold()
    if target in folded:
        return folded.index(target)
    containing = [
        index
        for index, title in enumerate(folded)
        if target and (target in title or title in target)
    ]
    if len(containing) == 1:
        return containing[0]
    close = difflib.get_close_matches(target, folded, n=1, cutoff=TOPIC_MATCH_CUTOFF)
    return folded.index(close[0]) if close else None


def _opened(context: LearnerContext, index: int, told: dict) -> Outcome:
    topic = context.topics[index]
    return Outcome(
        told={"topic": topic, **told, "done": _button_told("lesson")},
        actions=(
            OpenTopic(
                subject_slug=context.subject_slug or "", topic_index=index, topic=topic
            ),
        ),
    )


def open_topic_tool(
    context: LearnerContext, message: str
) -> Callable[[str], Awaitable[dict | Outcome]]:
    async def open_topic(topic: str) -> dict | Outcome:
        """Offer a topic's lesson in the learner's app, as a button they tap. Only when they name
        the lesson itself: take me to it, open it, start or continue the lesson. Asking to learn
        or be taught a topic, even another of theirs, is not asking for its lesson: "teach me",
        "explain", "how does it work" and "what is" are answered in this conversation, with no
        button.

        Args:
            topic: The topic as the learner named it, e.g. "fractions".
        """
        if not context.topics or not context.subject_slug:
            return refusal(
                "No subject is open, so there is no topic list to open from."
            )
        index = find_topic(topic, context.topics)
        if index is None:
            return refusal(
                f"No topic like {topic!r} in {context.subject}.", topics=context.topics
            )
        if not await asks_for_lesson(message):
            return refusal(
                "The learner asked to learn this, not for its lesson: teach "
                "it here, in this conversation, and offer no lesson."
            )
        return _opened(context, index, {"position": index + 1})

    return open_topic


def _no_subject(name: str, context: LearnerContext) -> dict:
    return refusal(
        f"The learner has no subject like {name!r}. One added or offered in this turn "
        "appears in the next turn. To take up a school subject at their grade, use "
        "change_subjects to add it; for any other course, use propose_path.",
        subjects=[s.name for s in context.held_subjects()],
    )


def _ambiguous(name: str, held: list[str]) -> dict:
    return refusal(
        f"{name!r} could mean more than one of the learner's subjects: ask which.",
        subjects=held,
    )


def _subject_named(name: str, context: LearnerContext) -> SubjectRef | dict:
    """The learner's subject called ``name`` (the open one for no name), or the
    refusal that says why it is none or which of several it could be."""
    subjects = context.held_subjects()
    wanted = name.strip()[:MAX_TOPIC_TITLE]
    if not wanted:
        open_one = next((s for s in subjects if s.slug == context.subject_slug), None)
        return open_one or _no_subject(name, context)
    found = candidates(wanted, [s.name for s in subjects])
    if not found:
        return _no_subject(wanted, context)
    if len(found) > 1:
        return _ambiguous(wanted, [subjects[i].name for i in found])
    return subjects[found[0]]


def add_topic_tool(context: LearnerContext) -> Callable[..., dict | Outcome]:
    def add_topic(topic: str, subject: str = "") -> dict | Outcome:
        """Add one lesson-sized topic to a subject the learner has and open its lesson. Use it
        when they want to learn something small that is not in that subject's topic list.
        A whole course is not a topic: it is a subject of its own, made with propose_path
        even while another subject is open.

        Args:
            topic: A short title for the new topic in the learner's language, e.g. "Photosynthesis".
            subject: Which of the learner's subjects it belongs to. Leave empty for the open subject.
        """
        title = " ".join(topic.split())[:MAX_TOPIC_TITLE]
        if not title:
            return refusal("The new topic needs a title.")
        target = _subject_named(subject, context)
        if isinstance(target, dict):
            return target
        if target.slug == context.subject_slug and context.topics:
            existing = find_topic(title, context.topics)
            if existing is not None:
                # Wanting to learn a topic is no request for its lesson.
                return {
                    "topic": context.topics[existing],
                    "note": "It is already in their topic list, so nothing was added. "
                    "Teach it here, in this conversation; offer its lesson only if "
                    "they ask for the lesson.",
                    "data_note": DATA_ONLY,
                }
        return Outcome(
            told={"added": title, "subject": target.name, "done": _added_told(title)},
            actions=(
                AddTopic(subject_slug=target.slug, subject=target.name, topic=title),
            ),
        )

    return add_topic


def _added_told(title: str) -> str:
    """Told nothing, the model opens the new topic, which reaches the list
    only after this turn, fails, and adds it again."""
    return f"The app is adding {title} to their plan. {_button_told('lesson')} Do not open it yourself."


def _button_told(what: str) -> str:
    """The app never leaves the conversation for the learner; they open the
    lesson or subject when they choose."""
    return f"The app shows the learner a button below to open the {what}; tell them it is there."


def change_subjects_tool(context: LearnerContext) -> Callable[..., dict | Outcome]:
    def change_subjects(
        add: list[str] | None = None, remove: list[str] | None = None
    ) -> dict | Outcome:
        """Add subjects to the learner's plan or remove subjects from it. Use it only
        when the learner asks by name to take up a subject or to stop studying one.
        Switching to a subject is not dropping another: use open_subject for that.
        Call it without asking whether they are sure: removing a subject clears
        its progress, so the app asks the learner to confirm that itself.

        Args:
            add: New subjects to study, named in the learner's language, e.g. ["Physics"].
            remove: Subjects of theirs to drop, as the learner named them.
        """
        if not (context.subjects or context.empty_plan):
            return refusal(
                "The learner's subjects were not sent, so none can be changed."
            )
        names = [s.name for s in context.held_subjects()]
        dropped = _subjects_named((remove or [])[:MAX_ASKED], names)
        if isinstance(dropped, dict):
            return dropped
        asked = _new_subjects((add or [])[:MAX_ASKED], names)
        if isinstance(asked, dict):
            return asked
        added, held = asked
        problem = _change_problem(names, added, dropped)
        if problem:
            return problem
        return Outcome(
            told={"done": _change_told(added, dropped), **_held_told(held)},
            actions=(ChangeSubjects(add=added, remove=dropped),),
        )

    return change_subjects


def _subjects_named(wanted: list[str], names: list[str]) -> list[str] | dict:
    """Each once, or the refusal for the first that is none of theirs or could be
    more than one: a wrong removal cannot be undone."""
    found: list[str] = []
    for name in wanted:
        title = name.strip()[:MAX_TOPIC_TITLE]
        held = candidates(title, names)
        if not held:
            return refusal(
                f"The learner has no subject like {title!r}.", subjects=names
            )
        if len(held) > 1:
            return _ambiguous(title, [names[i] for i in held])
        found.append(names[held[0]])
    return list(dict.fromkeys(found))


def _new_subjects(
    wanted: list[str], names: list[str]
) -> tuple[list[str], list[str]] | dict:
    """The names that are no subject of theirs and none of the others asked for,
    and the ones skipped as held; a name that could be more than one of theirs is
    put to the learner."""
    held = list(names)
    new: list[str] = []
    skipped: list[str] = []
    for item in wanted:
        title = " ".join(item.split())[:MAX_TOPIC_TITLE]
        if not title:
            continue
        same = candidates(title, held)
        if len(same) > 1:
            return _ambiguous(title, [held[i] for i in same])
        if same:
            skipped.append(held[same[0]])
        else:
            new.append(title)
            held.append(title)
    return new, list(dict.fromkeys(skipped))


def _held_told(skipped: list[str]) -> dict:
    if not skipped:
        return {}
    return {
        "already_held": f"Not added, the learner already has them: {', '.join(skipped)}."
    }


def _change_problem(
    names: list[str], added: list[str], dropped: list[str]
) -> dict | None:
    if not added and not dropped:
        return refusal(
            "Nothing to change: the new subjects are already in the plan.",
            subjects=names,
        )
    if len(names) - len(dropped) + len(added) > MAX_CHOSEN_SUBJECTS:
        return refusal(
            f"A plan holds at most {MAX_CHOSEN_SUBJECTS} subjects.", subjects=names
        )
    if len(names) == len(dropped) and not added:
        return refusal("A plan needs at least one subject.")
    return None


def _change_told(added: list[str], dropped: list[str]) -> str:
    """The change happens in the app after this turn: nothing added can be
    opened yet, and nothing is dropped until the learner confirms."""
    parts = []
    if added:
        parts.append(
            f"The app is adding {', '.join(added)} to the learner's subjects now; tell them so. "
            "It cannot be opened in this turn."
        )
    if dropped:
        parts.append(
            f"The app is asking the learner to confirm removing {', '.join(dropped)}; "
            "tell them to confirm below. This does not end the turn: do whatever else "
            "they asked in the same message."
        )
    return " ".join(parts)


def rebuild_plan_tool(context: LearnerContext) -> Callable[[], dict | Outcome]:
    def rebuild_plan() -> dict | Outcome:
        """Make new topic lists for all of the learner's subjects. Use it only when the
        learner asks to start their plan again or rebuild it. Call it without asking
        whether they are sure: it clears their progress, so the app asks them to
        confirm itself.
        """
        if not context.subjects:
            return refusal(
                "The learner's subjects were not sent, so the plan cannot be rebuilt."
            )
        return Outcome(told={"needs_confirmation": True}, actions=(RebuildPlan(),))

    return rebuild_plan


def open_subject_tool(context: LearnerContext) -> Callable[[str], dict | Outcome]:
    def open_subject(subject: str) -> dict | Outcome:
        """Offer one of the learner's subjects in their app, as a button they tap. Use it when
        the learner asks to switch to, go to or open a subject. It changes nothing in
        their plan.

        Args:
            subject: The subject as the learner named it, e.g. "maths".
        """
        if not subject.strip():
            return _no_subject(subject, context)
        target = _subject_named(subject, context)
        if isinstance(target, dict):
            return target
        return Outcome(
            told={"subject": target.name, "done": _button_told("subject")},
            actions=(OpenSubject(subject_slug=target.slug, subject=target.name),),
        )

    return open_subject
