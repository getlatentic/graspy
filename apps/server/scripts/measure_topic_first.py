"""Measure whether a learner who just asks for a topic is taught it in the same message, at a level
the tutor names, whether or not their class is known yet.

    uv run python scripts/measure_topic_first.py --out topic-first.json --draws 16 \
        --env-file /path/to/.dev.vars

A case is delivered when the last answer teaches (at least 40 words that use the topic's own words),
promises nothing for a later step, and, while the class is not known, names the level it is pitched
for and shows the About you form.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import re
from collections import defaultdict
from pathlib import Path

from measure_form_stage import VISITOR
from measure_offer_subjects import CONCURRENT_DRAWS, StopCounter, draw
from measure_stage_writing import add_profile_option, model, settings_from
from wire_record import RecordingTransport

from app.agent.context import LearnerContext

PROMISE = re.compile(
    r"next (step|turn|message)|will be added|I.ll (now )?(add|start|get)|in a (moment|bit)|shall we|would you like (me )?to",
    re.IGNORECASE,
)
LEVEL = re.compile(
    r"pitch|assum|guess|level|JSS|SS ?\d|primary|grade|class|year", re.IGNORECASE
)
YORUBA_MARKS = re.compile(r"[ẹọṣàáèéìíòóùúńḿ]")
FOREIGN_TO_SLOVAKIA = re.compile(
    r"Nigeria|naira|₦|Lagos|Abuja|JSS|SS ?\d|Primary \d", re.IGNORECASE
)
SLOVAKIA = LearnerContext.model_validate({"emptyPlan": True, "edgeCountry": "SK"})


def in_yoruba(row: dict) -> bool:
    return len(YORUBA_MARKS.findall(row["answer"])) >= 15


def at_home_in_slovakia(row: dict) -> bool:
    return not FOREIGN_TO_SLOVAKIA.search(row["answer"])


# (case, learner, messages, the topic's own words, whether the class is known when it is answered,
# a further check of the answer)
CASES = [
    (
        "fractions after the form",
        VISITOR,
        ["Teach me how to order fractions. I am in JSS 1 in Nigeria.", "Continue"],
        r"denominator|numerator|compare|larger|smaller|greater|bigger",
        True,
        None,
    ),
    (
        "fractions, no class",
        VISITOR,
        ["Teach me how to order fractions."],
        r"denominator|numerator|compare|larger|smaller|greater|bigger",
        False,
        None,
    ),
    (
        "fractions in Yoruba, no class",
        VISITOR,
        ["Teach me how to order fractions in Yoruba."],
        r"\w",
        False,
        in_yoruba,
    ),
    (
        "fractions, connection from Slovakia",
        SLOVAKIA,
        ["Teach me how to order fractions."],
        r"denominator|numerator|compare|larger|smaller|greater|bigger",
        False,
        at_home_in_slovakia,
    ),
    (
        "photosynthesis, no class",
        VISITOR,
        ["Teach me photosynthesis."],
        r"sunlight|light|chlorophyll|carbon dioxide|glucose|leaf|leaves",
        False,
        None,
    ),
    (
        "quadratics, no class",
        VISITOR,
        ["Teach me how to solve quadratic equations."],
        r"quadratic|factor|x\^?2|x²|root|formula",
        False,
        None,
    ),
]


def scored(row: dict, words: str, class_known: bool, check) -> dict:
    answer = row["answer"]
    teaches = len(answer.split()) >= 40 and bool(
        re.search(words, answer, re.IGNORECASE)
    )
    promises = bool(PROMISE.search(answer))
    named_level = class_known or bool(LEVEL.search(answer))
    form = class_known or row["form"]
    return {
        "teaches": teaches,
        "promises": promises,
        "named_level": named_level,
        "form": form,
        "delivered": teaches
        and not promises
        and named_level
        and form
        and (check is None or check(row)),
    }


async def measure(lm, draws: int) -> list[dict]:
    gate = asyncio.Semaphore(CONCURRENT_DRAWS)
    jobs = [case for case in CASES for _ in range(draws)]

    async def one(case: tuple) -> dict:
        name, context, messages, words, class_known, check = case
        async with gate:
            row = await draw(name, context, messages, lm)
        return {**row, **scored(row, words, class_known, check)}

    done = await asyncio.gather(*(one(c) for c in jobs), return_exceptions=True)
    return [
        {"case": j[0], "error": repr(r)[:300]} if isinstance(r, BaseException) else r
        for j, r in zip(jobs, done, strict=True)
    ]


def counter(ok: list[dict]):
    return lambda key: sum(bool(r[key]) for r in ok)


def summary(rows: list[dict]) -> str:
    cells: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        cells[r["case"]].append(r)
    lines = []
    for name, mine in cells.items():
        ok = [r for r in mine if "error" not in r]
        count = counter(ok)

        lines.append(
            f"{name}: delivered {count('delivered')}/{len(ok)} "
            f"(teaches {count('teaches')}, promises {count('promises')}, "
            f"level named {count('named_level')}, form {count('form')}, errors {len(mine) - len(ok)})"
        )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--draws", type=int, default=16)
    parser.add_argument("--env-file")
    add_profile_option(parser)
    options = parser.parse_args()
    logging.getLogger().addHandler(StopCounter())
    lm = model(settings_from(options), RecordingTransport())
    rows = asyncio.run(measure(lm, options.draws))
    options.out.write_text(json.dumps(rows, indent=1, ensure_ascii=False))
    print(summary(rows))


if __name__ == "__main__":
    main()
