"""Measure what the tutor does for a learner who came with a goal of their own, through the real
tutor, with the model and settings in the env file and DSPy's cache off.

    uv run python scripts/measure_goal_led_form.py --out goal-led.json --draws 8 \
        --env-file /path/to/.env

Cases (what must happen):
- goal_form: a goal named with the class not kept: the form, asking no course (goal_stated).
- student_form: "I'm a university student", nothing to learn named: the form, asking the course.
- goal_answer: the form's answer after a goal: the question of how much they know (a choice card),
  no path yet.
- known_answer: the form's answer after a goal whose words say how much they know: a path, planned
  with those words as `known`, and no question.
- subject_answer: the form's answer after a school subject: no question of how much they know.
- known_tap: the tapped answer to that question: a path, planned with it as `known`.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
import traceback
from collections import Counter
from pathlib import Path

import dspy
from measure_form_stage import KNOWN_TOOLS, VISITOR, calls_of, visitor_caller
from measure_stage_writing import add_profile_option, model, settings_from
from wire_record import CALLS, RecordingTransport, read_calls

from app.agent.about_you import learner_with
from app.agent.app_tools import AppCall
from app.agent.cards import ChoiceCard, DetailsCard, PathCard
from app.agent.context import LearnerContext
from app.agent.details_answer import ANSWER_DETAILS
from app.agent.memory import InMemoryConversationStore
from app.agent.reply import SetDetails
from app.agent.tutor import Tutor, TutorReply
from app.agent.workshop import GenerationBudget
from app.domains.path.service import LearningPathService, Revision

CONCURRENT_DRAWS = 6
GOAL = "I want to learn Rust so I can build a small database"
KNOWN_GOAL = (
    "I wanted to re-learn RUST, I used it a long time ago. I want to build a mini "
    "postgres clone"
)
# A form answer: the button's words, and the view's call that carries the answer.
Answer = tuple[str, list[AppCall]]


def form_answer(class_name: str) -> Answer:
    arguments = {"country": "NG", "className": class_name, "course": ""}
    return ("Continue", calls_of(ANSWER_DETAILS, arguments))


GRADUATE = form_answer("Graduate")
# (case, the messages of the conversation; the last is the one measured)
CASES: list[tuple[str, list[str | Answer]]] = [
    ("goal_form", [GOAL]),
    ("student_form", ["Hi, I'm a university student"]),
    ("goal_answer", [GOAL, GRADUATE]),
    ("known_answer", [KNOWN_GOAL, GRADUATE]),
    ("subject_answer", ["Help me with mathematics", form_answer("JSS 2")]),
    ("known_tap", [GOAL, GRADUATE, "Used to know it, rusty"]),
]


class RecordingPlanner(LearningPathService):
    """The real planner, keeping what each path was asked to start from."""

    def __init__(self) -> None:
        super().__init__()
        self.known: list[str] = []

    async def plan_path(
        self,
        country: str,
        language: str,
        grade_level: str,
        goal: str,
        revision: Revision | None = None,
        known: str = "",
    ) -> dict:
        self.known.append(known)
        return await super().plan_path(
            country, language, grade_level, goal, revision, known
        )


def _after(context: LearnerContext, reply: TutorReply) -> LearnerContext:
    """The learner as the app sends them on the next turn, once it kept what the reply saved."""
    for action in reply.actions:
        if isinstance(action, SetDetails) and action.country_code:
            return learner_with(context, action)
    return context


def _asks_course(reply: TutorReply) -> bool | None:
    forms = [c for c in reply.cards if isinstance(c, DetailsCard)]
    return forms[0].tool_result.structured_content.asks_course if forms else None


async def draw(case: str, messages: list[str | Answer], lm) -> dict:
    planner = RecordingPlanner()
    tutor = Tutor(InMemoryConversationStore(), planner)
    seen = VISITOR
    started = time.perf_counter()
    for sent in messages:
        message, calls = sent if isinstance(sent, tuple) else (sent, None)
        planner.known.clear()
        records: list[dict] = []
        CALLS.set(records)
        reply = None
        with dspy.context(lm=lm.copy()):
            async for item in tutor.stream(
                "c",
                message,
                seen,
                calls,
                caller=visitor_caller(),
                budget=GenerationBudget(None, "measure"),
            ):
                if isinstance(item, TutorReply):
                    reply = item
        assert reply is not None, "the turn ended without a reply"
        seen = _after(seen, reply)
    choices = [c for c in reply.cards if isinstance(c, ChoiceCard)]
    return {
        "case": case,
        "message": str(
            messages[-1][0] if isinstance(messages[-1], tuple) else messages[-1]
        ),
        "cards": [type(card).__name__ for card in reply.cards],
        "asks_course": _asks_course(reply),
        "choice": choices[0].tool_input if choices else None,
        "path": any(isinstance(c, PathCard) for c in reply.cards),
        "known": list(planner.known),
        "tools_called": [
            name for call in read_calls(records, KNOWN_TOOLS) for name in call["called"]
        ],
        "actions": [a.type for a in reply.actions],
        "answer": reply.answer,
        "seconds": round(time.perf_counter() - started, 1),
    }


async def measure(lm, draws: int, only: str | None) -> list[dict]:
    gate = asyncio.Semaphore(CONCURRENT_DRAWS)

    async def one(case: tuple) -> dict:
        async with gate:
            return await draw(*case, lm)

    jobs = [case for case in CASES if only in (None, case[0]) for _ in range(draws)]
    done = await asyncio.gather(*(one(c) for c in jobs), return_exceptions=True)
    return [
        {
            "case": job[0],
            "error": repr(result)[:300],
            "trace": "".join(traceback.format_exception(result))[-1500:],
        }
        if isinstance(result, BaseException)
        else result
        for job, result in zip(jobs, done, strict=True)
    ]


def summary(rows: list[dict]) -> str:
    lines = []
    for case in dict.fromkeys(row["case"] for row in rows):
        mine = [row for row in rows if row["case"] == case]
        ok = [row for row in mine if "error" not in row]
        cards = Counter("+".join(r["cards"]) or "none" for r in ok)
        course = Counter(str(r["asks_course"]) for r in ok)
        known = Counter(k for r in ok for k in r["known"])
        lines.append(f"{case}: {len(ok)} draws, {len(mine) - len(ok)} errors")
        lines.append(f"  cards: {dict(cards)}")
        lines.append(f"  form asks the course: {dict(course)}")
        lines.append(f"  paths planned with known: {dict(known)}")
        called = Counter(name for r in ok for name in set(r["tools_called"]))
        lines.append(f"  tools called (draws that called each): {dict(called)}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--draws", type=int, default=8)
    parser.add_argument("--only", choices=[case[0] for case in CASES])
    parser.add_argument("--env-file")
    add_profile_option(parser)
    options = parser.parse_args()
    settings = settings_from(options)
    lm = model(settings, RecordingTransport())
    rows = asyncio.run(measure(lm, options.draws, options.only))
    options.out.write_text(json.dumps(rows, indent=2, default=str, ensure_ascii=False))
    print(summary(rows))


if __name__ == "__main__":
    main()
