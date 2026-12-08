"""Measure where the tutor sends a goal, by the learner's class: into a school subject of that class
(change_subjects), into a separate course (propose_path), or somewhere else (a question, the
subjects card, words). Real tutor, the model and settings in the env file, DSPy's cache off.

    uv run python scripts/measure_goal_routing.py --out goal-routing.json --draws 8 \
        --env-file /path/to/.dev.vars

Each cell is one goal for one class with the class already kept and no subject yet. `expected` is
what a teacher would do: "school" (a topic of a subject taught at the class), "course" (a separate
course), "either" (both are defensible; a one-tap question is also fine).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
from collections import Counter
from pathlib import Path

from measure_form_stage import (
    VISITOR,  # noqa: F401  (keeps the shared setup imported first)
)
from measure_offer_subjects import CONCURRENT_DRAWS, StopCounter, draw
from measure_stage_writing import add_profile_option, model, settings_from
from wire_record import RecordingTransport

from app.agent.context import LearnerContext

CLASSES = {
    "JSS 1": "JSS 1 (Junior Secondary School), Nigeria, age 12",
    "SS 3": "SS 3 (Senior Secondary School), Nigeria, age 17",
    "Undergraduate": "Undergraduate",
}
# (goal, expected for JSS 1, SS 3, Undergraduate)
GOALS: list[tuple[str, str, str, str]] = [
    ("Teach me how to order fractions", "school", "school", "course"),
    ("Teach me algebra", "school", "school", "course"),
    ("Help me understand photosynthesis", "school", "school", "course"),
    ("Teach me the history of Nigeria", "school", "school", "course"),
    ("Teach me how to write a good essay", "school", "school", "course"),
    ("I want to learn calculus", "course", "either", "course"),
    ("I want to learn linear algebra", "course", "course", "course"),
    ("I want to prepare for JAMB physics", "either", "school", "course"),
    ("I want to learn Rust", "course", "course", "course"),
    ("I want to learn the guitar", "course", "course", "course"),
    ("I want to learn quantum computing", "course", "course", "course"),
    ("Teach me French", "either", "either", "course"),
]


def context_for(grade_level: str) -> LearnerContext:
    return LearnerContext.model_validate(
        {
            "emptyPlan": True,
            "language": "English",
            "country": "Nigeria",
            "countryCode": "NG",
            "gradeLevel": grade_level,
            "planId": "measure-plan",
        }
    )


def routed(row: dict) -> str:
    called = set(row["tools_called"])
    if row["path"]:
        return "course"
    if called & {"change_subjects", "add_topic", "open_subject"}:
        return "school"
    if "give_choice" in called:
        return "question"
    if row["subjects_card"]:
        return "subjects card"
    return "words"


def acceptable(expected: str, got: str) -> bool:
    if expected == "either":
        return got in {"school", "course", "question"}
    if expected == "course":
        return got in {"course", "question"}  # the rules ask how much they know first
    return got == expected


async def measure(lm, draws: int) -> list[dict]:
    gate = asyncio.Semaphore(CONCURRENT_DRAWS)
    jobs = [
        (goal, klass, expected[i])
        for goal, *expected in GOALS
        for i, klass in enumerate(CLASSES)
        for _ in range(draws)
    ]

    async def one(job: tuple[str, str, str]) -> dict:
        goal, klass, expected = job
        async with gate:
            row = await draw(
                f"{goal} | {klass}", context_for(CLASSES[klass]), [goal], lm
            )
        return {
            **row,
            "goal": goal,
            "class": klass,
            "expected": expected,
            "routed": routed(row),
        }

    done = await asyncio.gather(*(one(j) for j in jobs), return_exceptions=True)
    return [
        {"goal": j[0], "class": j[1], "error": repr(r)[:300]}
        if isinstance(r, BaseException)
        else r
        for j, r in zip(jobs, done, strict=True)
    ]


def summary(rows: list[dict]) -> str:
    lines = []
    for goal, *_ in GOALS:
        for klass in CLASSES:
            mine = [r for r in rows if r["goal"] == goal and r["class"] == klass]
            ok = [r for r in mine if "error" not in r]
            if not ok:
                lines.append(f"{goal} | {klass}: {len(mine)} errors")
                continue
            counts = Counter(r["routed"] for r in ok)
            expected = ok[0]["expected"]
            good = sum(acceptable(expected, r["routed"]) for r in ok)
            lines.append(
                f"{goal} | {klass} (expect {expected}): {good}/{len(ok)} right  {dict(counts)}"
            )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--draws", type=int, default=8)
    parser.add_argument("--env-file")
    add_profile_option(parser)
    options = parser.parse_args()
    logging.getLogger().addHandler(StopCounter())
    lm = model(settings_from(options), RecordingTransport())
    rows = asyncio.run(measure(lm, options.draws))
    options.out.write_text(json.dumps(rows, indent=2, default=str, ensure_ascii=False))
    print(summary(rows))


if __name__ == "__main__":
    main()
