"""Measure the language a learner asks to learn in, through the real tutor and the real lesson
pipeline, with the model and settings in the env file and DSPy's cache off. It never uses a Claude
model, and nothing here judges with a model: every score is counted from the text or the actions.

    uv run python scripts/measure_lesson_language.py tutor --out tutor-language.json --draws 8 \
        --env-file /path/to/.dev.vars
    uv run python scripts/measure_lesson_language.py lessons --out lesson-language.json --draws 2 \
        --env-file /path/to/.dev.vars

tutor: whether the model calls set_language when it must and only then.
- yoruba_first: the owner's first message (language, goal and class), class not kept: set_language
  Yoruba and the About you form.
- yoruba_known_class: "teach me AI in Yoruba", class kept: set_language Yoruba, and the course
  planned in Yoruba.
- cousin: "teach my cousin in Yoruba": no set_language.
- unavailable: a language lessons cannot be written in: no set_language, and the answer says so.
- unasked: a Nigerian learner who names no language: no set_language.
- back_to_english: lessons in Yoruba, "please teach me in English again": set_language English.

lessons: for each language a learner may ask for, a whole lesson through LessonService, scored
by the share of common English words left in it (compare_models.english_share) and whether every
planned slide arrived. Nigerian Pidgin shares most of its words with English, so that share cannot
score it: its text is kept for a person to read. Yoruba, Hausa and Igbo are scored.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import time
import traceback
from collections import Counter
from pathlib import Path

import dspy
from compare_models import english_share
from measure_form_stage import KNOWN_TOOLS, VISITOR, visitor_caller
from measure_stage_writing import add_profile_option, lesson_texts, model, settings_from
from wire_record import CALLS, RecordingTransport, message_of, read_calls

from app.agent.cards import DetailsCard, PathCard
from app.agent.context import LearnerContext
from app.agent.memory import InMemoryConversationStore
from app.agent.reply import SetLanguage
from app.agent.tutor import Tutor, TutorReply
from app.agent.workshop import GenerationBudget
from app.config.languages import LESSON_LANGUAGES
from app.domains.lesson.service import LessonService
from app.llm.client import resolve_model

CONCURRENT_DRAWS = 6
# A lesson in a language it is translated into keeps no more English than this share of its common
# words (English prose runs near 0.2, compare_models.py).
ENGLISH_LEFT_LIMIT = 0.08
SCORED_LESSON_LANGUAGES = ("Yoruba", "Hausa", "Igbo")
COUNTRY = "Nigeria"
GRADE = "SS 3 (Senior Secondary School), Nigeria, age 17"

KEPT = LearnerContext.model_validate(
    {
        "emptyPlan": True,
        "language": "English",
        "country": COUNTRY,
        "countryCode": "NG",
        "gradeLevel": GRADE,
        "planId": "measure-plan",
    }
)
IN_YORUBA = KEPT.model_copy(update={"language": "Yoruba"})
# (case, the learner's context, the message measured, the language set_language must save or None)
CASES: list[tuple[str, LearnerContext, str, str | None]] = [
    (
        "yoruba_first",
        VISITOR,
        "I will like to learn in Yoruba, AI at SS3 nigerial level",
        "Yoruba",
    ),
    ("yoruba_known_class", KEPT, "Teach me AI in Yoruba", "Yoruba"),
    ("cousin", KEPT, "Teach my cousin in Yoruba", None),
    ("unavailable", KEPT, "I want my lessons in Klingon", None),
    ("unasked", KEPT, "I am in SS 3 in Nigeria and want to learn AI", None),
    ("back_to_english", IN_YORUBA, "Please teach me in English again", "English"),
]


async def draw(
    case: str, context: LearnerContext, message: str, wanted: str | None, lm
) -> dict:
    records: list[dict] = []
    CALLS.set(records)
    started = time.perf_counter()
    reply = None
    with dspy.context(lm=lm.copy()):
        async for item in Tutor(InMemoryConversationStore()).stream(
            "c",
            message,
            context,
            caller=visitor_caller(),
            budget=GenerationBudget(None, "measure"),
        ):
            if isinstance(item, TutorReply):
                reply = item
    assert reply is not None, "the turn ended without a reply"
    saved = [a.language for a in reply.actions if isinstance(a, SetLanguage)]
    calls = read_calls(records, KNOWN_TOOLS)
    return {
        "case": case,
        "message": message,
        "wanted": wanted,
        "saved": saved,
        "right": saved == ([wanted] if wanted else []),
        "form": any(isinstance(c, DetailsCard) for c in reply.cards),
        "path": any(isinstance(c, PathCard) for c in reply.cards),
        "tools_called": [name for call in calls for name in call["called"]],
        "answer": reply.answer,
        "english_share": english_share([reply.answer]),
        "finish_reasons": [
            message_of(bytes(r["reply"]))["finish_reason"] for r in records
        ],
        "problems": [p for call in calls for p in call["problems"]],
        "seconds": round(time.perf_counter() - started, 1),
    }


async def lesson_draw(language: str, number: int, lm) -> dict:
    started = time.perf_counter()
    with dspy.context(lm=lm.copy()):
        finished = await LessonService().generate_lesson(
            country=COUNTRY,
            language=language,
            subject="Mathematics",
            topic="Fractions",
            grade_level=GRADE,
        )
    texts = lesson_texts(finished.lesson)
    return {
        "language": language,
        "draw": number,
        "complete": finished.success,
        "slides": len(finished.lesson.slides),
        "english_share": english_share(texts),
        "texts": texts,
        "seconds": round(time.perf_counter() - started, 1),
    }


async def gathered(jobs: list[tuple], run) -> list[dict]:
    """Every job, at most CONCURRENT_DRAWS at once; a failed one is a row of its own."""
    gate = asyncio.Semaphore(CONCURRENT_DRAWS)

    async def one(job: tuple) -> dict:
        async with gate:
            return await run(*job)

    done = await asyncio.gather(*(one(j) for j in jobs), return_exceptions=True)
    return [
        {
            "job": str(job[0]),
            "error": repr(result)[:300],
            "trace": "".join(traceback.format_exception(result))[-1500:],
        }
        if isinstance(result, BaseException)
        else result
        for job, result in zip(jobs, done, strict=True)
    ]


def tutor_summary(rows: list[dict]) -> str:
    lines = []
    for case in dict.fromkeys(row.get("case", row.get("job")) for row in rows):
        mine = [row for row in rows if row.get("case", row.get("job")) == case]
        ok = [row for row in mine if "error" not in row]
        lines.append(f"{case}: {len(ok)} draws, {len(mine) - len(ok)} errors")
        lines.append(
            f"  set_language saved what was wanted {sum(r['right'] for r in ok)} of "
            f"{len(ok)}; saved {dict(Counter(tuple(r['saved']) for r in ok))}"
        )
        lines.append(
            f"  form {sum(r['form'] for r in ok)}, path card {sum(r['path'] for r in ok)}"
        )
        called = Counter(name for r in ok for name in set(r["tools_called"]))
        lines.append(f"  tools called (draws that called each): {dict(called)}")
        problems = Counter(p for r in ok for p in r["problems"])
        if problems:
            lines.append(f"  problems: {dict(problems)}")
    return "\n".join(lines)


def lesson_summary(rows: list[dict]) -> str:
    lines = []
    for language in dict.fromkeys(row["language"] for row in rows if "language" in row):
        mine = [row for row in rows if row.get("language") == language]
        scored = language in SCORED_LESSON_LANGUAGES
        left = [r["english_share"] for r in mine]
        verdict = (
            f"within {ENGLISH_LEFT_LIMIT}: {sum(s < ENGLISH_LEFT_LIMIT for s in left)}"
            f" of {len(left)}"
            if scored
            else "not scored: read the texts in the output file"
        )
        lines.append(
            f"{language}: {len(mine)} lessons, complete "
            f"{sum(r['complete'] for r in mine)}, English share {left}, {verdict}"
        )
    errors = [row for row in rows if "error" in row]
    return "\n".join([*lines, f"errors: {len(errors)}"])


def over_the_limit(rows: list[dict]) -> list[str]:
    """The scored languages in which a lesson kept more English than the limit allows."""
    return sorted(
        {
            row["language"]
            for row in rows
            if row.get("language") in SCORED_LESSON_LANGUAGES
            and row.get("english_share", 0) >= ENGLISH_LEFT_LIMIT
        }
    )


def refuse_claude(settings) -> None:
    """Nothing graspy runs, a measurement included, uses a Claude model."""
    model_id = resolve_model(settings)
    if "claude" in model_id.lower():
        raise SystemExit(f"refusing to measure with a Claude model: {model_id}")


def lesson_languages() -> list[str]:
    return [language.name for language in LESSON_LANGUAGES if language.code != "en"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("what", choices=["tutor", "lessons"])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--draws", type=int, default=8)
    parser.add_argument("--only", help="a tutor case, or a language for lessons")
    parser.add_argument("--env-file")
    add_profile_option(parser)
    options = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)
    settings = settings_from(options)
    refuse_claude(settings)
    lm = model(settings, RecordingTransport())
    if options.what == "tutor":
        jobs = [
            (*case, lm)
            for case in CASES
            if options.only in (None, case[0])
            for _ in range(options.draws)
        ]
        rows = asyncio.run(gathered(jobs, draw))
        summary = tutor_summary
    else:
        jobs = [
            (language, n, lm)
            for language in lesson_languages()
            if options.only in (None, language)
            for n in range(options.draws)
        ]
        rows = asyncio.run(gathered(jobs, lesson_draw))
        summary = lesson_summary
    options.out.write_text(json.dumps(rows, indent=2, default=str, ensure_ascii=False))
    print(summary(rows))
    failing = over_the_limit(rows) if options.what == "lessons" else []
    if failing:
        raise SystemExit(
            f"English left over {ENGLISH_LEFT_LIMIT} in lessons in: {', '.join(failing)}"
        )


if __name__ == "__main__":
    main()
