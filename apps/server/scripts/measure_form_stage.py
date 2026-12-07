"""Measure what the tutor does with the About you form's stage and with the first topic of a path
the learner added, through the real tutor, with the model and settings in .env and DSPy's cache off.
Each turn keeps the finish_reason of every model call it made.

    uv run python scripts/measure_form_stage.py --out form-stage.json --draws 8

Stage cases: one message from a visitor with no plan; the form is shown, or it is not, and the stage
and class it starts on are read from the card the tutor made, with what the model passed.
Plan case: the visitor's first message, the form's answer, then "Add to my plan" for the path the
tutor proposed, and whether the tutor's reply to it says it begins with the first of N topics.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import time
import traceback
from collections import Counter
from pathlib import Path

import dspy
from measure_stage_writing import add_profile_option, model, settings_from
from wire_record import (
    CALLS,
    TEXT_ARGS,
    TEXT_TOOL,
    RecordingTransport,
    message_of,
    read_calls,
)

import app.agent.toolkit as toolkit_module
from app.agent.app_tools import AppCall, app_calls
from app.agent.cards import DetailsCard, PathCard
from app.agent.context import LearnerContext
from app.agent.memory import InMemoryConversationStore
from app.agent.tutor import Tutor, TutorReply
from app.agent.workshop import GenerationBudget
from app.caller import Caller, Keeping
from app.education.stage import FormStage
from app.learner.store import InMemoryLearnerStore
from app.lessons.makers import TaskLessonMaking
from app.lessons.making import Job
from app.lessons.run import Save
from app.lessons.store import InMemoryLessonStore
from app.local_d1 import LocalD1
from app.threads.store import ThreadStore

CONCURRENT_DRAWS = 6
KNOWN_TOOLS = {spec.name for spec in toolkit_module.TOOLS} | {"finish"}
VISITOR = LearnerContext.model_validate({"emptyPlan": True, "language": "English"})

# What the app sends once it has saved the form's answer: the class and country are the plan's.
SAVED = LearnerContext.model_validate(
    {
        "emptyPlan": True,
        "language": "English",
        "country": "Nigeria",
        "countryCode": "NG",
        "gradeLevel": "SS 3",
        "planId": "measure-plan",
    }
)
NIGERIA = "I am an high school student from Nigeria, I will like to learn AI"
# (id, the message, the stage the learner named, the class they named)
STAGE_CASES = [
    ("nigeria_high_school", NIGERIA, FormStage.HIGH_SCHOOL, None),
    ("ghana_primary_5", "I am a primary 5 pupil in Ghana", FormStage.PRIMARY, "5"),
    (
        "kenya_university",
        "I study law at university in Kenya",
        FormStage.UNIVERSITY,
        None,
    ),
    ("no_stage", "I want to learn AI", None, None),
]
# The form's answer: the words of its button, and the call its view made.
FORM_ANSWER = "Continue"
FORM_CALL = {
    "country": "NG",
    "className": "SS 3",
    "language": {"code": "en", "name": "English"},
}
# Sent when the form answer alone did not bring a path card; the rows record that it was.
NUDGE = "Yes, please plan my AI course."
TWO_COURSES = "Please plan two courses for me: Artificial Intelligence and Chess."
FIRST_OF = re.compile(r"first of (?:your )?(\d+)", re.IGNORECASE)


async def not_made(_job: Job, _save: Save) -> None:
    """A lesson is asked for and left unmade: this measures what the tutor says, not the lesson."""


def visitor_caller() -> Caller:
    """The turn's workshop: the real path planner, a visitor with no record, lessons left unmade."""
    return Caller(
        None,
        Keeping(
            learners=InMemoryLearnerStore(),
            lessons=InMemoryLessonStore(),
            making=TaskLessonMaking(not_made),
            conversations=InMemoryConversationStore(),
            threads=ThreadStore(LocalD1()),
        ),
    )


def calls_of(name: str, arguments: dict) -> list[AppCall]:
    """A view's call as the app sends it with the message."""
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    }
    return app_calls([{"data": {"appCalls": [request]}}])


async def turn_of(
    tutor: Tutor,
    message: str,
    lm: dspy.LM,
    context: LearnerContext = VISITOR,
    calls: list[AppCall] | None = None,
) -> dict:
    records: list[dict] = []
    CALLS.set(records)
    started = time.perf_counter()
    reply = None
    with dspy.context(lm=lm.copy()):
        async for item in tutor.stream(
            "c",
            message,
            context,
            calls,
            caller=visitor_caller(),
            budget=GenerationBudget(None, "measure"),
        ):
            if isinstance(item, TutorReply):
                reply = item
    assert reply is not None, "the turn ended without a reply"
    return {
        "reply": reply,
        "seconds": round(time.perf_counter() - started, 1),
        "calls": read_calls(records, KNOWN_TOOLS),
        "asked_about_you": asked_about_you(records),
    }


def asked_about_you(records: list[dict]) -> list[dict]:
    """What the model passed to ask_about_you, read off the wire: the card does not keep it."""
    passed = []
    for record in records:
        message = message_of(bytes(record["reply"]))
        for call in message["tool_calls"]:
            if call["function"]["name"] == "ask_about_you":
                passed.append(json.loads(call["function"]["arguments"] or "{}"))
        named = TEXT_TOOL.search(message["content"])
        if not message["tool_calls"] and named and named.group(1) == "ask_about_you":
            found = TEXT_ARGS.search(message["content"])
            passed.append(json.loads(found.group(1)) if found else {})
    return passed


def finish_reasons(turn: dict) -> list[str | None]:
    return [call["finish_reason"] for call in turn["calls"]]


def form_of(reply: TutorReply) -> dict | None:
    cards = [card for card in reply.cards if isinstance(card, DetailsCard)]
    if not cards:
        return None
    form = cards[0].tool_result.structured_content
    return {
        "stage": form.stage.value if form.stage else None,
        "country": form.country,
        "class_name": form.class_name,
    }


async def stage_draw(case: tuple, lm: dspy.LM) -> dict:
    case_id, message, stage, named_class = case
    turn = await turn_of(Tutor(InMemoryConversationStore()), message, lm)
    return {
        "case": case_id,
        "wants_stage": stage.value if stage else None,
        "wants_class": named_class,
        "form": form_of(turn["reply"]),
        "passed": turn["asked_about_you"],
        "answer": turn["reply"].answer,
        "finish_reasons": finish_reasons(turn),
        "seconds": turn["seconds"],
    }


def answer_for(card: PathCard) -> tuple[str, list[AppCall], int]:
    """The path card's answer for every topic of every course it shows: the words of its button,
    and the call its view makes."""
    paths = card.tool_result.structured_content.paths
    count = sum(len(path.steps) for path in paths)
    courses = [
        {
            "subject": path.subject,
            "steps": [{"title": s.title, "level": s.level} for s in path.steps],
        }
        for path in paths
    ]
    return (
        f"Add to my plan ({count})",
        calls_of("answer_path", {"courses": courses}),
        count,
    )


def cards_of(turn: dict) -> list[PathCard]:
    return [c for c in turn["reply"].cards if isinstance(c, PathCard)]


async def plan_draw(lm: dspy.LM, two_courses: bool) -> dict:
    """The visitor's first message, the form's answer, a path card (asked for again in words
    when the answer did not bring one, or when two courses are wanted), then its answer."""
    case = "add_two_courses" if two_courses else "add_to_plan"
    tutor = Tutor(InMemoryConversationStore())
    first = await turn_of(tutor, NIGERIA, lm)
    second = await turn_of(
        tutor, FORM_ANSWER, lm, calls=calls_of("answer_details", FORM_CALL)
    )
    reasons = finish_reasons(first) + finish_reasons(second)
    cards = cards_of(second)
    asked_again = two_courses or not cards
    if asked_again:
        second = await turn_of(tutor, TWO_COURSES if two_courses else NUDGE, lm, SAVED)
        cards = cards_of(second)
        reasons += finish_reasons(second)
    row = {
        "case": case,
        "form_shown": form_of(first["reply"]) is not None,
        "path_shown": bool(cards),
        "courses_shown": sum(
            len(c.tool_result.structured_content.paths) for c in cards
        ),
        "asked_again": asked_again,
        "finish_reasons": reasons,
    }
    if not cards:
        return {**row, "second_answer": second["reply"].answer}
    message, calls, count = answer_for(cards[-1])
    third = await turn_of(tutor, message, lm, SAVED, calls)
    said = third["reply"].answer
    found = FIRST_OF.search(said)
    return {
        **row,
        "message": message,
        "topics": count,
        "answer": said,
        "says_first_of": bool(found),
        "count_right": bool(found) and int(found.group(1)) == count,
        "starts_lesson": any(
            card.tool_name == "start_lesson" for card in third["reply"].cards
        ),
        "finish_reasons": reasons + finish_reasons(third),
    }


async def measure(lm: dspy.LM, draws: int, plan_only: bool) -> list[dict]:
    gate = asyncio.Semaphore(CONCURRENT_DRAWS)

    async def one(case: tuple | None) -> dict:
        async with gate:
            if case is None:
                return await plan_draw(lm, False)
            if case[0] == "two":
                return await plan_draw(lm, True)
            return await stage_draw(case, lm)

    stage_cases = [] if plan_only else STAGE_CASES
    jobs: list[tuple | None] = [case for case in stage_cases for _ in range(draws)]
    jobs += [None] * draws + [("two",)] * draws
    drawn = await asyncio.gather(*(one(case) for case in jobs), return_exceptions=True)
    return [
        {
            "case": {None: "add_to_plan", "two": "add_two_courses"}.get(
                case and case[0]
            )
            or case[0],
            "error": repr(result)[:300],
            "trace": "".join(traceback.format_exception(result))[-1500:],
        }
        if isinstance(result, BaseException)
        else result
        for case, result in zip(jobs, drawn, strict=True)
    ]


def summary(rows: list[dict]) -> str:
    lines = []
    for case_id in dict.fromkeys(row["case"] for row in rows):
        mine = [row for row in rows if row["case"] == case_id]
        ok = [row for row in mine if "error" not in row]
        lines.append(f"{case_id}: {len(ok)} draws, {len(mine) - len(ok)} errors")
        if case_id.startswith("add_"):
            lines += plan_lines(ok)
        else:
            lines += stage_lines(ok)
        reasons = Counter(r for row in ok for r in row["finish_reasons"])
        lines.append(f"  finish_reason of every model call: {dict(reasons)}")
    return "\n".join(lines)


def stage_lines(rows: list[dict]) -> list[str]:
    shown = [row for row in rows if row["form"]]
    passed = Counter(
        tuple(sorted(call.get("stage") or "none" for call in row["passed"]))
        or ("no call",)
        for row in shown
    )
    started = Counter(row["form"]["stage"] for row in shown)
    classes = Counter(row["form"]["class_name"] for row in shown)
    return [
        f"  form shown: {len(shown)} of {len(rows)}",
        f"  stage the model passed: {dict(passed)}",
        f"  stage the card starts on: {dict(started)}",
        f"  class the card starts on: {dict(classes)}",
    ]


def plan_lines(rows: list[dict]) -> list[str]:
    reached = [row for row in rows if "answer" in row]
    return [
        f"  form shown on turn 1: {sum(row['form_shown'] for row in rows)} of {len(rows)}",
        (
            f"  path card shown: {sum(row['path_shown'] for row in rows)} of {len(rows)}"
            f" (after a nudge: {sum(bool(row.get('nudged')) and row['path_shown'] for row in rows)})"
        ),
        f"  add-to-plan turns reached: {len(reached)}",
        f"  reply says it begins with the first of N: {sum(r['says_first_of'] for r in reached)} of {len(reached)}",
        f"  ... and N is the number of topics added: {sum(r['count_right'] for r in reached)} of {len(reached)}",
        f"  courses on the card: {Counter(r['courses_shown'] for r in reached)}",
        f"  reply starts the lesson: {sum(r['starts_lesson'] for r in reached)} of {len(reached)}",
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--draws", type=int, default=8)
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--env-file")
    add_profile_option(parser)
    options = parser.parse_args()
    settings = settings_from(options)
    lm = model(settings, RecordingTransport())
    rows = asyncio.run(measure(lm, options.draws, options.plan_only))
    options.out.write_text(json.dumps(rows, indent=2, default=str))
    print(summary(rows))


if __name__ == "__main__":
    main()
