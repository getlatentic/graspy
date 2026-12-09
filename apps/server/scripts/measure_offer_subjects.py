"""Measure when the tutor shows the subjects card, through the real tutor, with the model and
settings in the env file and DSPy's cache off. Every model call of a turn keeps its finish_reason,
the subject list's included.

    uv run python scripts/measure_offer_subjects.py --out offer-subjects.json --draws 8 \
        --env-file /path/to/.dev.vars

Cases (what must happen, by the learner's situation):
- class_by_words_new: "I am in SS 1 in Nigeria", class not kept: the About you form, not the card.
- class_by_words_known: the same words, class kept, no subject: the subjects card.
- form_answer: the form's answer with a class and no goal, after the form: the subjects card.
- goal_then_form: a goal said first ("teach me how to order fractions"), then the form's answer: no
  subjects card, the goal is taken up.
- goal_known_class: class kept and a goal named: no subjects card, the goal is taken up.
- goal_new: a goal named with the class not kept: the form, no subjects card.
- has_subjects: a learner with a subject asks what they can study: no subjects card.
- nursery: an early years learner says hello: no card of any kind.
"""

from __future__ import annotations

import argparse
import asyncio
import contextvars
import json
import logging
import time
import traceback
from collections import Counter
from pathlib import Path

import dspy
from measure_form_stage import KNOWN_TOOLS, VISITOR, visitor_caller
from measure_stage_writing import add_profile_option, model, settings_from
from wire_record import CALLS, RecordingTransport, message_of, read_calls

from app.agent.app_tools import AppCall
from app.agent.cards import DetailsCard, PathCard, SubjectsCard
from app.agent.context import LearnerContext
from app.agent.details_answer import ANSWER_DETAILS, DetailsAnswer
from app.agent.memory import InMemoryConversationStore
from app.agent.tutor import Tutor, TutorReply
from app.agent.workshop import GenerationBudget

CONCURRENT_DRAWS = 6
# The turns the safety check ended, counted per draw: such a turn shows no card whatever the model did.
STOPS: contextvars.ContextVar[list[str]] = contextvars.ContextVar("stops")


class StopCounter(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        if (stops := STOPS.get(None)) is not None and "ended by the safety check" in (
            record.getMessage()
        ):
            stops.append(record.getMessage())


SS1 = "SS 1 (Senior Secondary School), Nigeria, age 15"
NURSERY = "Nursery 1 (Early childhood), Nigeria, age 3"
KEPT = {
    "emptyPlan": True,
    "language": "English",
    "country": "Nigeria",
    "countryCode": "NG",
    "gradeLevel": SS1,
    "planId": "measure-plan",
}
CLASS_KEPT = LearnerContext.model_validate(KEPT)
WITH_SUBJECT = LearnerContext.model_validate(
    {
        **KEPT,
        "emptyPlan": False,
        "subjects": [{"name": "Mathematics", "slug": "mathematics"}],
    }
)
IN_NURSERY = LearnerContext.model_validate({**KEPT, "gradeLevel": NURSERY})
WORDS = "I am in SS 1 in Nigeria"
WITH_GOAL = "I am in SS 1 in Nigeria and want to learn AI"
# (case, the learner's context, the messages of the conversation; the last is the one measured)
CASES: list[tuple[str, LearnerContext, list[str]]] = [
    ("class_by_words_new", VISITOR, [WORDS]),
    ("class_by_words_known", CLASS_KEPT, [WORDS]),
    ("form_answer", VISITOR, ["Hello, I am a student in Nigeria", "Continue"]),
    (
        "goal_then_form",
        VISITOR,
        [
            "Teach me how to order fractions. I am in JSS 1 in Nigeria.",
            "Continue",
        ],
    ),
    ("goal_known_class", CLASS_KEPT, [WITH_GOAL]),
    ("goal_new", VISITOR, [WITH_GOAL]),
    ("has_subjects", WITH_SUBJECT, ["What can I study here?"]),
    ("nursery", IN_NURSERY, ["Hello, what can I learn?"]),
]


# The form answered as the app sends it: a tool call the server checks, and "Continue" as the message.
FORM_ANSWERED = AppCall(
    name=ANSWER_DETAILS,
    arguments=DetailsAnswer(country="NG", class_name="JSS 1"),
    told="They answered the About you form: Nigeria, JSS 1.",
)
APP_ANSWERS = {"Continue": [FORM_ANSWERED]}


def kinds(reply: TutorReply) -> list[str]:
    return [type(card).__name__ for card in reply.cards]


async def draw(case: str, context: LearnerContext, messages: list[str], lm) -> dict:
    tutor = Tutor(InMemoryConversationStore())
    stops: list[str] = []
    STOPS.set(stops)
    seen = context
    turns: list[dict] = []
    for message in messages:
        records: list[dict] = []
        CALLS.set(records)
        started = time.perf_counter()
        reply = None
        with dspy.context(lm=lm.copy()):
            async for item in tutor.stream(
                "c",
                message,
                seen,
                caller=visitor_caller(),
                calls=APP_ANSWERS.get(message),
                budget=GenerationBudget(None, "measure"),
            ):
                if isinstance(item, TutorReply):
                    reply = item
        assert reply is not None, "the turn ended without a reply"
        turns.append(
            {
                "message": message,
                "cards": kinds(reply),
                "tools_called": [
                    name
                    for call in read_calls(records, KNOWN_TOOLS)
                    for name in call["called"]
                ],
                "answer": reply.answer,
                "first_prompt": records[0]["request"]["messages"][-1]["content"]
                if records
                else "",
            }
        )
    calls = read_calls(records, KNOWN_TOOLS)
    subjects = [c for c in reply.cards if isinstance(c, SubjectsCard)]
    return {
        "case": case,
        "turns": turns,
        "message": messages[-1],
        "cards": kinds(reply),
        "subjects_card": bool(subjects),
        "subjects": subjects[0].tool_result.structured_content.subjects
        if subjects
        else None,
        "form": any(isinstance(c, DetailsCard) for c in reply.cards),
        "path": any(isinstance(c, PathCard) for c in reply.cards),
        "actions": [a.type for a in reply.actions],
        "action_data": [a.model_dump(mode="json") for a in reply.actions],
        "path_inputs": [c.tool_input for c in reply.cards if isinstance(c, PathCard)],
        "tools_called": [name for call in calls for name in call["called"]],
        "answer": reply.answer,
        "finish_reasons": [
            message_of(bytes(r["reply"]))["finish_reason"] for r in records
        ],
        "problems": [p for call in calls for p in call["problems"]],
        "safety_stops": len(stops),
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
        lines.append(f"{case}: {len(ok)} draws, {len(mine) - len(ok)} errors")
        lines.append(
            f"  subjects card {sum(r['subjects_card'] for r in ok)}, form "
            f"{sum(r['form'] for r in ok)}, path card {sum(r['path'] for r in ok)}, "
            f"no card {sum(not r['cards'] for r in ok)} of {len(ok)}"
        )
        called = Counter(name for r in ok for name in set(r["tools_called"]))
        lines.append(f"  tools called (draws that called each): {dict(called)}")
        reasons = Counter(x for r in ok for x in r["finish_reasons"])
        lines.append(f"  finish_reason of every model call: {dict(reasons)}")
        lines.append(
            f"  turns ended by the safety check: {sum(r['safety_stops'] > 0 for r in ok)}"
        )
        problems = Counter(p for r in ok for p in r["problems"])
        if problems:
            lines.append(f"  problems: {dict(problems)}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--draws", type=int, default=8)
    parser.add_argument("--only", choices=[case[0] for case in CASES])
    parser.add_argument("--env-file")
    add_profile_option(parser)
    options = parser.parse_args()
    logging.getLogger().addHandler(StopCounter())
    settings = settings_from(options)
    lm = model(settings, RecordingTransport())
    rows = asyncio.run(measure(lm, options.draws, options.only))
    options.out.write_text(json.dumps(rows, indent=2, default=str, ensure_ascii=False))
    print(summary(rows))


if __name__ == "__main__":
    main()
