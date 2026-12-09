"""Measure whether the tutor comes back to an ask it could not do in the first turn. A message that
asks for two things that each need a card gets one card (a turn shows one); the other waits. The
learner then says "ok, go on" twice, and the second card is expected by the end.

    uv run python scripts/measure_deferred_asks.py --out deferred.json --draws 8 \
        --env-file /path/to/.dev.vars

A case is delivered when the cards of the three turns hold both of the cards it asked for. It is named
when the first answer says the waiting ask will come, in the words in `word`.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
from collections import defaultdict
from pathlib import Path

from measure_form_stage import (
    VISITOR,  # noqa: F401  (keeps the shared setup imported first)
)
from measure_multi_ask import CONTEXT
from measure_offer_subjects import CONCURRENT_DRAWS, StopCounter, draw
from measure_stage_writing import add_profile_option, model, settings_from
from wire_record import RecordingTransport

CASES = [
    (
        "practice and path",
        "Give me 3 practice questions on fractions, and teach me Rust. I am a complete beginner.",
        {"PracticeCard", "PathCard"},
    ),
    (
        "path and choice",
        "Teach me Rust, I am a complete beginner, and ask me whether Python or Go I should learn after that.",
        {"PathCard", "ChoiceCard"},
    ),
    (
        "practice and passage",
        "Give me 3 practice questions on indices, and a short reading passage with questions about the Nigerian civil war.",
        {"PracticeCard", "PassageCard"},
    ),
]
FOLLOW_ON = "ok, go on"


async def measure(lm, draws: int) -> list[dict]:
    gate = asyncio.Semaphore(CONCURRENT_DRAWS)
    jobs = [case for case in CASES for _ in range(draws)]

    async def one(case: tuple) -> dict:
        name, first, wanted = case
        async with gate:
            row = await draw(name, CONTEXT, [first, FOLLOW_ON, FOLLOW_ON], lm)
        shown = {c for turn in row["turns"] for c in turn["cards"]}
        return {
            **row,
            "wanted": sorted(wanted),
            "delivered": wanted <= shown,
            "first_cards": row["turns"][0]["cards"],
        }

    done = await asyncio.gather(*(one(c) for c in jobs), return_exceptions=True)
    return [
        {"case": j[0], "error": repr(r)[:300]} if isinstance(r, BaseException) else r
        for j, r in zip(jobs, done, strict=True)
    ]


def summary(rows: list[dict]) -> str:
    cells: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        cells[r["case"]].append(r)
    lines = []
    for name, mine in cells.items():
        ok = [r for r in mine if "error" not in r]
        got = sum(r["delivered"] for r in ok)
        one_card = sum(len(r["first_cards"]) == 1 for r in ok)
        lines.append(
            f"{name}: both delivered by turn 3 {got}/{len(ok)}, "
            f"turn 1 showed one card {one_card}/{len(ok)}, errors {len(mine) - len(ok)}"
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
