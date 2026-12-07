"""The lesson as an MCP App: the host opens it with give_lesson, and its view
calls the rest."""

from __future__ import annotations

import json

from pydantic import Field

from ..app_tool import AppTool
from ..caller import Caller
from ..config.languages import cleaned_language
from ..domains.lesson.lesson import Lesson
from ..learner.answers import PracticeAnswer, answered
from ..learner.notes import notes_for
from ..learner.record import LearnerRecord, Learnt, LessonKept, TopicMark, TopicRef
from ..learner.time import now_ms
from ..voice.lesson_store import lesson_day
from ..wire import Wire
from .making import Job, LessonTarget, Making
from .review import due_checks

LESSON_UI = "ui://graspy/lesson"


class LessonAsk(Wire):
    target: LessonTarget
    # Raised to ask again after a failure; the same attempt joins the failure
    # rather than paying again.
    attempt: int = Field(default=0, ge=0, le=100)
    # The id of a lesson already made for this topic, from the card that offered it. A learner who
    # opens it with another session than the one it was made for, as a visitor from the chat does,
    # is given that lesson rather than one made again.
    lesson_id: str | None = Field(default=None, max_length=80)


class LessonView(Wire):
    status: str
    lesson: Lesson | None
    whole: bool
    attempt: int
    target: LessonTarget
    # The record's id for the lesson, once it is kept: a copy on a device
    # names the lesson it holds, so one made anew is copied again.
    lesson_id: str | None = None
    # The slides whose checks the learner did not get right alone and is asked again today, in the order
    # they were first asked.
    review: list[int] = Field(default_factory=list)


def _review(record: LearnerRecord, target: LessonTarget) -> list[int]:
    due = due_checks(record, lesson_day(now_ms()))
    return [
        check.slide
        for check in due
        if (check.plan_id, check.subject_slug, check.topic)
        == (target.plan_id, target.subject_slug, target.topic)
    ]


async def _plan_language(target: LessonTarget, caller: Caller) -> str | None:
    """The plan's own language: the target's, else the stored plan's when it is the target's plan,
    so a client that does not send it is not served a lesson in another language than the plan's."""
    if target.plan_language or not caller.learner:
        return target.plan_language
    stored = await caller.keeping.learners.plan(caller.learner)
    try:
        plan = json.loads(stored) if stored else None
    except ValueError:
        return None
    if not isinstance(plan, dict) or plan.get("planId") != target.plan_id:
        return None
    return cleaned_language(plan.get("languageName")) or cleaned_language(
        plan.get("language")
    )


async def _kept(
    target: LessonTarget, caller: Caller, record: LearnerRecord
) -> tuple[TopicMark, str] | None:
    """The topic's mark and the id of the lesson it keeps in the target's language, if there is one."""
    mark = record.mark(target.ref())
    if mark is None:
        return None
    lesson_id = mark.lesson_in(target.language, await _plan_language(target, caller))
    return (mark, lesson_id) if lesson_id else None


async def _kept_lesson(
    target: LessonTarget, caller: Caller, record: LearnerRecord
) -> tuple[Making, TopicMark] | None:
    found = await _kept(target, caller, record)
    if found is None:
        return None
    mark, lesson_id = found
    lesson = await caller.keeping.lessons.find(lesson_id)
    if lesson is None or not target.is_written_in(lesson):
        return None
    making = Making(
        status="ready",
        lesson=lesson,
        lesson_id=lesson_id,
        whole=True,
        updated_at=now_ms(),
    )
    return making, mark


async def _offered(ask: LessonAsk, caller: Caller) -> Making | None:
    """The lesson the ask names, filed on the learner's record under this topic."""
    lesson_id = ask.lesson_id
    lesson = await caller.keeping.lessons.find(lesson_id) if lesson_id else None
    # Only the lesson made for this very topic: an id alone opens nothing else.
    if lesson_id is None or lesson is None or lesson.target_key != ask.target.key(None):
        return None
    await caller.change(
        LessonKept(
            topic=ask.target.ref(), lesson_id=lesson_id, language=lesson.language
        )
    )
    return Making(
        status="ready",
        lesson=lesson,
        lesson_id=lesson_id,
        whole=True,
        updated_at=now_ms(),
    )


def _told(making: Making) -> str:
    slides = len(making.lesson.slides) if making.lesson else 0
    match making.status:
        case "ready":
            return f"The lesson is ready: {slides} slides."
        case "making":
            return f"The lesson is being made: {slides} slides so far."
    return "The lesson could not be made. Ask for it again."


def _result(
    target: LessonTarget, making: Making, caller: Caller, record: LearnerRecord
) -> dict:
    view = LessonView(
        status=making.status,
        lesson=making.lesson,
        whole=making.whole,
        attempt=making.attempt,
        target=target,
        lesson_id=making.lesson_id,
        review=_review(record, target) if making.status == "ready" else [],
    )
    return {
        "content": [{"type": "text", "text": _told(making)}],
        "structuredContent": view.model_dump(by_alias=True),
        # The view keeps the learner's place in the lesson under this key.
        "_meta": {"viewUUID": target.key(caller.learner)},
    }


def _notes(record: LearnerRecord, target: LessonTarget) -> str:
    notes = notes_for(record, target.plan_id, target.subject_slug)
    if not target.builds_on:
        return notes
    return (
        f"{notes}\nThe learner asked to learn this topic itself. They have not "
        f"studied the topics that lead up to it: {'; '.join(target.builds_on)}. "
        "Recap briefly only what this lesson needs from them, then teach it."
    )


async def _reopened(
    target: LessonTarget, caller: Caller, making: Making, mark: TopicMark
) -> None:
    """The lesson the learner opens again is the one their answers are filed under."""
    if mark.lesson_id != making.lesson_id and making.lesson and making.lesson_id:
        await caller.change(
            LessonKept(
                topic=target.ref(),
                lesson_id=making.lesson_id,
                language=making.lesson.language,
            )
        )


async def give_lesson(ask: LessonAsk, caller: Caller) -> dict:
    target = ask.target
    record = await caller.record()
    kept = await _kept_lesson(target, caller, record)
    if kept:
        await _reopened(target, caller, *kept)
    making = (kept and kept[0]) or await _offered(ask, caller)
    if making is None:
        job = Job(
            learner=caller.learner,
            target=target,
            attempt=ask.attempt,
            notes=_notes(record, target),
        )
        making = await caller.keeping.making.start(target.key(caller.learner), job)
    return _result(target, making, caller, record)


async def lesson_progress(ask: LessonAsk, caller: Caller) -> dict:
    """Reads only: the lesson a learner reopens is filed by give_lesson, never here."""
    target = ask.target
    record = await caller.record()
    kept = await _kept_lesson(target, caller, record)
    making = (kept and kept[0]) or await caller.keeping.making.progress(
        target.key(caller.learner)
    )
    # Nothing under the key: never asked for here, or its maker has gone.
    return _result(target, making or Making(status="failed"), caller, record)


async def finish_lesson(topic: TopicRef, caller: Caller) -> dict:
    await caller.change(Learnt(topic=topic, at=now_ms()))
    return {
        "content": [{"type": "text", "text": f"{topic.topic} is finished."}],
        "structuredContent": {"learnt": True},
    }


LESSON_TOOLS: tuple[AppTool, ...] = (
    AppTool(
        "give_lesson",
        "Open a topic's lesson: the one the learner has, the one being made, "
        "or a new one made for them.",
        LessonAsk,
        give_lesson,
        resource_uri=LESSON_UI,
    ),
    AppTool(
        "lesson_progress",
        "The topic's lesson as far as it has arrived. Never starts one.",
        LessonAsk,
        lesson_progress,
    ),
    AppTool(
        "answer_check",
        "Mark the option the learner chose on a lesson's check, and keep it "
        "on their record.",
        PracticeAnswer,
        lambda answer, caller: answered(answer, caller, "lesson"),
    ),
    AppTool(
        "finish_lesson",
        "Mark the topic finished on the learner's record.",
        TopicRef,
        finish_lesson,
    ),
)
