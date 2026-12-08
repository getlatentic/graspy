"""Measure which country and class the tutor passes to the About you form, and where the form starts,
through the real tutor, with the model and settings in the env file and DSPy's cache off. The
visitor's connection is placed in the country --edge names (Slovakia unless told).

    uv run python scripts/measure_form_country.py --out form-country.json --draws 8 \
        --edge KE --only ss3_rust --only grade_7_fractions --env-file /path/to/.env

Cases (what must happen; "the connection's" is the --edge country):
- ss3_rust: "SS3" is a Nigerian (or Sierra Leonean) class: country Nigeria or Sierra Leone, SS 3 ticked.
- jss2_maths: "JSS 2" is Nigerian: Nigeria, JSS 2 ticked.
- rust_alone: nothing said of school: the form on the connection's country, nothing ticked.
- slovakia_grade_7: country and class said: Slovakia, Grade 7 ticked.
- rust_beginner: "beginner" is no class: the form on the connection's country, nothing ticked.
- grade_7_fractions: a class many countries have: the connection's country, Grade 7 ticked.
- ghana_grade_7: the learner's own country, which the model passes: Ghana, whose classes have no
  Grade 7, so nothing ticked.
- japan_grade_7, canada_friend_grade_7: a country named in passing is not the learner's: the
  connection's country, Grade 7 ticked.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import traceback
from collections import Counter
from pathlib import Path

import dspy
from measure_form_stage import VISITOR, finish_reasons, form_of, turn_of
from measure_stage_writing import add_profile_option, model, settings_from
from wire_record import RecordingTransport

from app.agent.memory import InMemoryConversationStore
from app.agent.tutor import Tutor

CONCURRENT_DRAWS = 6
# Stands for the connection's country among the countries a right form starts on.
EDGE = "edge"
# (id, the message, the countries a right form starts on, the class it ticks)
CASES = [
    (
        "ss3_rust",
        "I will like to learn about rust - but give me an SS3 version",
        {"NG", "SL"},
        "SS 3",
    ),
    ("jss2_maths", "I'm in JSS 2, help me with maths", {"NG"}, "JSS 2"),
    ("rust_alone", "Teach me Rust", {EDGE}, None),
    ("slovakia_grade_7", "I'm in Slovakia, grade 7", {"SK"}, "Grade 7"),
    (
        "rust_beginner",
        "learn about rust but give me a beginner version",
        {EDGE},
        None,
    ),
    (
        "grade_7_fractions",
        "I'm in Grade 7, help with fractions",
        {EDGE},
        "Grade 7",
    ),
    ("ghana_grade_7", "I live in Ghana, I'm in Grade 7", {"GH"}, None),
    ("japan_grade_7", "Teach me about Japan, I'm in Grade 7", {EDGE}, "Grade 7"),
    (
        "canada_friend_grade_7",
        "My friend lives in Canada, I'm in Grade 7",
        {EDGE},
        "Grade 7",
    ),
]


async def draw(case: tuple, lm: dspy.LM, edge: str) -> dict:
    case_id, message, wanted, class_name = case
    countries = {edge if code == EDGE else code for code in wanted}
    visitor = VISITOR.with_edge_country(edge)
    turn = await turn_of(Tutor(InMemoryConversationStore()), message, lm, visitor)
    form = form_of(turn["reply"])
    return {
        "case": case_id,
        "edge": edge,
        "passed": turn["asked_about_you"],
        "form": form,
        "right": form is not None
        and form["country"] in countries
        and form["class_name"] == class_name,
        "answer": turn["reply"].answer,
        "finish_reasons": finish_reasons(turn),
    }


async def measure(
    lm: dspy.LM, draws: int, only: list[str] | None, edge: str
) -> list[dict]:
    gate = asyncio.Semaphore(CONCURRENT_DRAWS)

    async def one(case: tuple) -> dict:
        async with gate:
            return await draw(case, lm, edge)

    jobs = [case for case in CASES if not only or case[0] in only for _ in range(draws)]
    drawn = await asyncio.gather(*(one(case) for case in jobs), return_exceptions=True)
    return [
        {
            "case": case[0],
            "error": repr(result)[:300],
            "trace": "".join(traceback.format_exception(result))[-1500:],
        }
        if isinstance(result, BaseException)
        else result
        for case, result in zip(jobs, drawn, strict=True)
    ]


def passed_of(call: dict | None) -> str:
    """What the model passed to an ask_about_you call, as country / class_name."""
    if call is None:
        return "no call"
    return f"{call.get('country') or '-'} / {call.get('class_name') or '-'}"


def case_lines(rows: list[dict]) -> list[str]:
    """One case's counts: what the model passed first and last, and where the form started."""
    calls = [row["passed"] or [None] for row in rows]
    first = Counter(passed_of(passed[0]) for passed in calls)
    last = Counter(passed_of(passed[-1]) for passed in calls)
    started = Counter(
        f"{row['form']['country']} / {row['form']['class_name']}"
        if row["form"]
        else "no form"
        for row in rows
    )
    reasons = Counter(r for row in rows for r in row["finish_reasons"])
    return [
        f"  right: {sum(row['right'] for row in rows)} of {len(rows)}",
        f"  first call passed (country / class): {dict(first)}",
        f"  last call passed (country / class): {dict(last)}",
        f"  calls of ask_about_you more than one: {sum(len(c) > 1 for c in calls)}",
        f"  form starts on (country / class): {dict(started)}",
        f"  finish_reason of every model call: {dict(reasons)}",
    ]


def summary(rows: list[dict]) -> str:
    lines = []
    for case_id in dict.fromkeys(row["case"] for row in rows):
        mine = [row for row in rows if row["case"] == case_id]
        ok = [row for row in mine if "error" not in row]
        lines.append(f"{case_id}: {len(ok)} draws, {len(mine) - len(ok)} errors")
        lines += case_lines(ok)
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--draws", type=int, default=8)
    parser.add_argument("--only", action="append", choices=[case[0] for case in CASES])
    parser.add_argument("--edge", default="SK", help="where the connection is placed")
    parser.add_argument("--env-file")
    add_profile_option(parser)
    options = parser.parse_args()
    lm = model(settings_from(options), RecordingTransport())
    rows = asyncio.run(measure(lm, options.draws, options.only, options.edge))
    options.out.write_text(json.dumps(rows, indent=2, default=str))
    print(summary(rows))


if __name__ == "__main__":
    main()
