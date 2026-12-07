"""What the learner chose on a path card: the tool its view calls with the courses and the topics
they kept, and what the tutor is told of it. Nothing is saved by the call: the turn the view's
message starts reads the call again, keeps only what a path card of the conversation offered, and
the app adds that to the learner's own plan."""

from __future__ import annotations

import re

from pydantic import Field

from ..app_tool import AppTool, tool_error
from ..caller import Caller
from ..utils.slug import slugify
from ..wire import Wire
from .cards import PATH_DESCRIPTION, PathStep
from .context import LearnerContext
from .reply import MAX_PATH_GOALS, AddedPath, AddPaths
from .subject_match import candidates
from .title import MAX_GOAL, MAX_LEVEL, MAX_TITLE, clean_title
from .tools import subject_room

ANSWER_PATH = "answer_path"
MAX_STEPS = 12
NOTHING_CHOSEN = "Choose at least one topic."


class ChosenStep(Wire):
    title: str = Field(max_length=MAX_TITLE)
    level: str = Field(default="", max_length=MAX_LEVEL)


class ChosenCourse(Wire):
    subject: str = Field(max_length=MAX_GOAL)
    steps: list[ChosenStep] = Field(min_length=1, max_length=MAX_STEPS)


class PathAnswer(Wire):
    """The courses of a path card the learner kept topics of, each with those topics, in the
    card's order."""

    courses: list[ChosenCourse] = Field(max_length=MAX_PATH_GOALS)


ADDED_TOLD = (
    "The learner chose these topics on the path card, and the app is adding them to their plan "
    "now: {chosen}. Thank them in a few words and call start_lesson straight away: it makes the "
    "lesson, which takes a little while, and a button to open it appears below only when it is "
    "done. Never say it is ready before it returns, and never send them to it: they open it when "
    "they choose. Never ask which to start with. If they named a topic of their own, start that "
    "one and say nothing of the order."
)
START_FIRST = (
    " Otherwise start the first, as the path is in the order to learn it, and say so in your "
    "reply: {line} (write it in their language)"
)
START_LINE = "We'll begin with {topic}, the first of your {count}."


def _distinct(steps: list[PathStep]) -> list[PathStep]:
    seen: set[str] = set()
    kept = []
    for step in steps:
        if step.title.casefold() not in seen:
            seen.add(step.title.casefold())
            kept.append(step)
    return kept


def _slug(name: str, taken: set[str]) -> str:
    """The slug the app gives a new subject of this name: the name's own, then numbered."""
    base = slugify(name)
    slug, number = base, 2
    while slug in taken:
        slug, number = f"{base}-{number}", number + 1
    taken.add(slug)
    return slug


def _cleaned(course: ChosenCourse) -> tuple[str, list[PathStep]]:
    steps = (
        PathStep(
            title=clean_title(step.title, MAX_TITLE),
            level=clean_title(step.level, MAX_LEVEL),
        )
        for step in course.steps
    )
    return clean_title(course.subject, MAX_GOAL), [step for step in steps if step.title]


def _card_of(answer: PathAnswer, shown: list[dict[str, set[str]]]) -> int:
    """The last path card that showed every course of the answer; -1 when none did."""
    names = {course.subject.casefold() for course in answer.courses}
    return next(
        (i for i in reversed(range(len(shown))) if names <= shown[i].keys()), -1
    )


def merged(answers: list[PathAnswer], cards: list[str]) -> PathAnswer | None:
    """One answer of several, as from a message whose turn failed and the one after it. The newest
    answer to a path card replaces that card's earlier answers whole, so what the learner unticked
    since is not added; across cards, a course chosen again is the later choice, in the place it was
    first chosen."""
    shown = [_card_topics(card) for card in cards]
    newest: dict[int, PathAnswer] = {}
    for answer in answers:
        newest[_card_of(answer, shown)] = answer
    latest: dict[str, ChosenCourse] = {}
    for answer in newest.values():
        for course in answer.courses:
            latest[course.subject.casefold()] = course
    courses = list(latest.values())[:MAX_PATH_GOALS]
    return PathAnswer(courses=courses) if courses else None


def chosen_courses(answer: PathAnswer) -> list[tuple[str, list[PathStep]]]:
    """The courses with a topic left once every name is cleaned, each topic once."""
    courses = (_cleaned(course) for course in answer.courses)
    return [(name, _distinct(steps)) for name, steps in courses if name and steps]


def path_answer(answer: PathAnswer, context: LearnerContext) -> AddPaths | None:
    """The courses an answer adds, each with the topics the learner kept. A course the learner has
    and what the plan has no room for are left out; None when nothing is left to add."""
    names = [subject.name for subject in context.held_subjects()]
    taken = {subject.slug for subject in context.held_subjects()}
    room = min(MAX_PATH_GOALS, max(0, subject_room(context)))
    added: list[AddedPath] = []
    for name, steps in chosen_courses(answer):
        if len(added) == room:
            break
        if candidates(name, names):
            continue
        names.append(name)
        added.append(
            AddedPath(subject=name, goal=name, steps=steps, slug=_slug(name, taken))
        )
    return AddPaths(paths=added) if added else None


def described(courses: list[tuple[str, list[PathStep]]]) -> str:
    chosen = "; ".join(
        f"{name} ({', '.join(step.title for step in steps)})" for name, steps in courses
    )
    return f"They chose on the path card: {chosen}."


async def answer_path(answer: PathAnswer, _caller: Caller) -> dict:
    """Nothing is added here: the app adds the topics from the turn the answer starts."""
    courses = chosen_courses(answer)
    if not courses:
        return tool_error(NOTHING_CHOSEN)
    return {"content": [{"type": "text", "text": described(courses)}]}


PATH_TOOL = AppTool(
    ANSWER_PATH,
    "The topics the learner kept on a path card, by course, to add to their plan.",
    PathAnswer,
    answer_path,
    answers_card=True,
)


SHOWN_STEP = re.compile(r"^\d+\. (?P<title>.+) \([^()]*\)$")


def _card_topics(card: str) -> dict[str, set[str]]:
    """The topics of each course a path card showed, as it was described to the tutor (cards.py's
    PathChoice.describe), by course; nothing for any other card."""
    shown: dict[str, set[str]] = {}
    if not card.startswith(PATH_DESCRIPTION):
        return shown
    course = ""
    for line in card.splitlines()[1:]:
        step = SHOWN_STEP.match(line)
        if step and course:
            shown[course].add(step["title"].casefold())
        elif line.endswith(":"):
            course = line[:-1].casefold()
            shown.setdefault(course, set())
    return shown


def _shown_topics(cards: list[str]) -> dict[str, set[str]]:
    """The topics of each course the path cards among these cards showed, by course."""
    shown: dict[str, set[str]] = {}
    for card in cards:
        for course, topics in _card_topics(card).items():
            shown.setdefault(course, set()).update(topics)
    return shown


def confirmed(added: AddPaths | None, cards: list[str]) -> AddPaths | None:
    """What of a learner's answer a path card this conversation showed offered: a course or topic
    no card of the conversation offered is never added."""
    if added is None:
        return None
    shown = _shown_topics(cards)
    kept = []
    for path in added.paths:
        offered = shown.get(path.subject.casefold(), set())
        steps = [s for s in path.steps if s.title.casefold() in offered]
        if steps:
            kept.append(path.model_copy(update={"steps": steps}))
    return AddPaths(paths=kept) if kept else None


def describe_added(added: AddPaths) -> str:
    """What the tutor reads of the learner's choice."""
    chosen = "; ".join(
        f"{path.subject} ({', '.join(step.title for step in path.steps)})"
        for path in added.paths
    )
    steps = [step for path in added.paths for step in path.steps]
    line = START_LINE.format(topic=steps[0].title, count=len(steps)) if steps else ""
    told = ADDED_TOLD.format(chosen=chosen)
    return told + START_FIRST.format(line=line) if line else told
