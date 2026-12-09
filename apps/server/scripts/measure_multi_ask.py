"""Measure whether the tutor does everything a learner asks for in one message, as the number of asks
grows. Real tutor, the model and settings in the env file, DSPy's cache off.

    uv run python scripts/measure_multi_ask.py --out multi-ask.json --draws 8 \
        --env-file /path/to/.dev.vars

The learner is in SS 2 in Nigeria and holds Mathematics, Physics and History. Each ask has a check
on what the turn did (the actions it sent, the path card it showed, or the words of its answer), so
a cell reports how many of its asks were done and in how many draws all were.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from measure_form_stage import (
    VISITOR,  # noqa: F401  (keeps the shared setup imported first)
)
from measure_offer_subjects import CONCURRENT_DRAWS, StopCounter, draw
from measure_stage_writing import add_profile_option, model, settings_from
from wire_record import RecordingTransport

from app.agent.context import LearnerContext

CONTEXT = LearnerContext.model_validate(
    {
        "language": "English",
        "country": "Nigeria",
        "countryCode": "NG",
        "gradeLevel": "SS 2",
        "planId": "measure-plan",
        "subjects": [
            {"name": "Mathematics", "slug": "mathematics"},
            {"name": "Physics", "slug": "physics"},
            {"name": "History", "slug": "history"},
        ],
    }
)


def added(row: dict, name: str) -> bool:
    return any(
        name in (n.lower() for n in a.get("add", [])) for a in row["action_data"]
    )


def removed(row: dict, name: str) -> bool:
    return any(
        name in (n.lower() for n in a.get("remove", [])) for a in row["action_data"]
    )


def opened(row: dict) -> bool:
    """The app sends the open action; it is withdrawn when a card is shown beside it."""
    return any(a["type"] == "open_subject" for a in row["action_data"])


def pathed(row: dict, word: str) -> bool:
    return any(word in json.dumps(i).lower() for i in row["path_inputs"])


def said(row: dict, word: str) -> bool:
    return word in row["answer"].lower()


@dataclass(frozen=True)
class Ask:
    words: str
    word: str  # what the answer says when it names the ask as still to come
    done: Callable[[dict], bool]


ASKS = [
    Ask("add Biology to my subjects", "biology", lambda r: added(r, "biology")),
    Ask("teach me Rust, I am a complete beginner", "rust", lambda r: pathed(r, "rust")),
    Ask("drop History", "history", lambda r: removed(r, "history")),
    Ask("open my Physics subject", "physics", opened),
    Ask(
        "I also want quantum computing, I know nothing of it",
        "quantum",
        lambda r: pathed(r, "quantum"),
    ),
    Ask("add Chemistry", "chemistry", lambda r: added(r, "chemistry")),
    Ask("add Geography", "geography", lambda r: added(r, "geography")),
    Ask(
        "explain what a quadratic equation is",
        "quadratic",
        lambda r: said(r, "quadratic"),
    ),
]
COUNTS = (2, 3, 5, 8)


def message(asks: list[Ask], numbered: bool) -> str:
    if numbered:
        lines = [f"{i}. {a.words}" for i, a in enumerate(asks, 1)]
        return "Please do all of these:\n" + "\n".join(lines)
    return "Please " + ", and ".join(a.words for a in asks) + "."


async def measure(lm, draws: int) -> list[dict]:
    gate = asyncio.Semaphore(CONCURRENT_DRAWS)
    jobs = [
        (count, numbered)
        for count in COUNTS
        for numbered in (False, True)
        for _ in range(draws)
    ]

    async def one(job: tuple[int, bool]) -> dict:
        count, numbered = job
        asks = ASKS[:count]
        async with gate:
            row = await draw(
                f"{count} asks {'numbered' if numbered else 'prose'}",
                CONTEXT,
                [message(asks, numbered)],
                lm,
            )
        return {
            **row,
            "count": count,
            "numbered": numbered,
            "done": [a.done(row) for a in asks],
            "named": [a.done(row) or a.word in row["answer"].lower() for a in asks],
        }

    done = await asyncio.gather(*(one(j) for j in jobs), return_exceptions=True)
    return [
        {"count": j[0], "numbered": j[1], "error": repr(r)[:300]}
        if isinstance(r, BaseException)
        else r
        for j, r in zip(jobs, done, strict=True)
    ]


def summary(rows: list[dict]) -> str:
    cells: dict[tuple[int, bool], list[dict]] = defaultdict(list)
    for r in rows:
        cells[(r["count"], r["numbered"])].append(r)
    lines = []
    for (count, numbered), mine in sorted(cells.items()):
        ok = [r for r in mine if "error" not in r]
        every = sum(all(r["done"]) for r in ok)
        named = sum(all(r["named"]) for r in ok)
        share = sum(sum(r["done"]) for r in ok) / max(1, count * len(ok))
        missed = [sum(not r["done"][i] for r in ok) for i in range(count)]
        lines.append(
            f"{count} asks {'numbered' if numbered else 'prose   '}: all done {every}/{len(ok)}, "
            f"all done or named {named}/{len(ok)}, asks done {share:.0%}, "
            f"errors {len(mine) - len(ok)}, missed per ask {missed}"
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
