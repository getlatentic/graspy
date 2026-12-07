"""Write the tutor's reply contract for the web app to check itself against.

The app parses what a turn sends (apps/web/src/lib/a2a/reply-data.ts),
names each tool it shows (chat.activity.<tool>), and sends data beside the
learner's words. Its tests read the file this writes: the tools in order, one
reply carrying every kind of action and card exactly as the server sends
them, and the data a request carries as the server reads it.

    uv run python scripts/export_reply_contract.py           # write
    uv run python scripts/export_reply_contract.py --check   # fail if stale

It writes two files: what the app reads of a reply, sends with a message,
asks the MCP server for a lesson with and reads of the learner's record
(apps/web); and what the views read of a card or a lesson and send when the
learner answers (apps/server/ui).
"""

from __future__ import annotations

import asyncio
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import get_args

from app.agent.app_tools import PART_KEY, TOOLS_CALL
from app.agent.cards import (
    AboutYou,
    Card,
    DetailsCard,
    DetailsResult,
    PathStep,
    PlannedPath,
    ResultMeta,
    TextContent,
)
from app.agent.choice import give_choice
from app.agent.context import LearnerContext
from app.agent.lesson_start import start_card, target_for
from app.agent.memory import InMemoryConversationStore
from app.agent.model_context import PART_KEY as MODEL_CONTEXT_KEY
from app.agent.passage import PassageQuestion, give_passage
from app.agent.path_card import path_card
from app.agent.practice import PracticeQuestion, give_practice
from app.agent.reply import (
    EARLY_ACTIONS_KEY,
    Action,
    AddedPath,
    AddPaths,
    AddTopic,
    ChangeSubjects,
    OpenSubject,
    OpenTopic,
    RebuildPlan,
    ReplyData,
    SetDetails,
    SetLanguage,
    actions_wire,
)
from app.agent.subject_offer import subjects_card
from app.agent.toolkit import TOOLS
from app.agent.unanswered import PART_KEY as UNANSWERED_KEY
from app.caller import Caller, Keeping
from app.chatlog import kinds as event_kinds
from app.chatlog.log import Event
from app.config.languages import LESSON_LANGUAGES, OTHER_LANGUAGES
from app.domains.lesson.lesson import (
    CitedObjective,
    CitedPassage,
    CitedTextbook,
    Lesson,
    LessonGrounding,
    LessonPractice,
    LessonProgress,
    LessonSlide,
    LessonSlideAssessment,
)
from app.learner.answers import PracticeAnswer
from app.learner.record import (
    Answer,
    Answered,
    Learnt,
    LessonKept,
    TopicRef,
    Where,
)
from app.learner.store import InMemoryLearnerStore
from app.lessons.makers import TaskLessonMaking
from app.lessons.making import LessonTarget
from app.lessons.store import InMemoryLessonStore
from app.lessons.tools import LessonAsk, give_lesson
from app.local_d1 import LocalD1
from app.threads.store import ThreadStore
from app.turns.frames import frame

APPS = Path(__file__).resolve().parents[2]
TARGET = APPS / "web/src/lib/a2a/reply-contract.json"
# The views read the cards' content, which the app never does: theirs is
# a contract of its own.
VIEWS_TARGET = APPS / "server/ui/src/lib/card-contract.json"

QUESTION = "Convert \\(\\frac{13}{40}\\) to a decimal."
OPTIONS = ["0.325", "0.35", "3.25"]
DEVICE = "0f1e2d3c4b5a69788796a5b4c3d2e1f0"
WHERE = Where(plan_id="plan-1", subject_slug="mathematics", topic="Fractions")
FRACTIONS = TopicRef(
    plan_id="plan-1", subject_slug="mathematics", topic_index=2, topic="Fractions"
)


PRACTICE_VIEW = "4f1c2b7e9a0d4c3e8b5a6f7d2e1c0b9a"


def pinned(card: Card, view_uuid: str) -> Card:
    """A card as a tool made it and a turn placed it, with the view's key
    fixed so the file is."""
    meta = ResultMeta(view_uuid=view_uuid, where=WHERE)
    return card.model_copy(
        update={"tool_result": card.tool_result.model_copy(update={"meta": meta})}
    )


PRACTICE = give_practice(
    instruction="Write each fraction as a decimal.",
    questions=[
        PracticeQuestion(
            question=QUESTION,
            working="13 ÷ 40 = 0.325",
            options=OPTIONS,
            answer_index=0,
            correct_feedback="13 ÷ 40 = 0.325.",
            incorrect_feedback="Divide the top by the bottom.",
            check="13/40",
            hint="Write it as 13 ÷ 40.",
        ),
        PracticeQuestion(
            question="Convert \\(\\frac{1}{4}\\) to a decimal.",
            working="1 ÷ 4 = 0.25",
            options=["0.4", "0.25"],
            answer_index=1,
            correct_feedback="1 ÷ 4 = 0.25.",
            incorrect_feedback="Divide 1 by 4.",
            check="1/4",
        ),
    ],
).card
PASSAGE = give_passage(
    instruction="Read the passage, then answer the questions.",
    title="Market Day",
    passage=(
        "Ada sells tomatoes at Oja Oba market in Akure every Saturday.\n\n"
        "She wakes before dawn, loads three baskets onto a bus, and reaches the "
        "market by six. By noon the baskets are empty and she counts her money."
    ),
    questions=[
        PassageQuestion(
            question="How many baskets does Ada take to market?",
            evidence="loads three baskets onto a bus",
            options=["Two", "Three", "Four"],
            answer_index=1,
            correct_feedback="The passage says she loads three baskets.",
            incorrect_feedback="Look at what she loads onto the bus.",
        )
    ],
).card

CHOICE = give_choice(
    question="Which class are you in?", options=["JSS 1", "JSS 2", "JSS 3"]
).card

# The form for two countries, so the file stays small: the real one carries every country's classes.
ABOUT_YOU = AboutYou(
    country="NG",
    class_name="JSS 2",
    stage="high_school",
    countries=["NG", "SK"],
    names={"NG": "Nigeria", "SK": "Slovakia"},
    class_lists=[
        ["JSS 1", "JSS 2", "Undergraduate", "Graduate"],
        ["Grade 1", "Grade 2", "Undergraduate", "Graduate"],
    ],
    stages=["early_years", "primary", "high_school", "university"],
    class_stage_counts=[[0, 0, 2, 2], [0, 2, 0, 2]],
    class_list_of={"NG": 0, "SK": 1},
    after_school=["Undergraduate", "Graduate"],
)
DETAILS = DetailsCard(
    tool_input={},
    tool_result=DetailsResult(
        content=[TextContent(text=ABOUT_YOU.describe())],
        structured_content=ABOUT_YOU,
        meta=ResultMeta(view_uuid="d1f3a5b7c9e0d2f4a6b8c0e1f3a5b7c9"),
    ),
)

# A course the learner chose topics of, and the lesson made for its first topic: the app names the
# same lesson once the course is in its plan.
CHOSEN = AddedPath(
    subject="Real analysis",
    goal="Real analysis",
    slug="real-analysis",
    steps=[
        PathStep(title="Limits", level="SS 3"),
        PathStep(title="Sequences", level="Undergraduate"),
    ],
)
PLAN_CONTEXT = LearnerContext(
    planId="plan-1",
    country="Nigeria",
    language="English",
    planLanguage="English",
    gradeLevel="JSS 1",
)
CHOSEN_TARGET = target_for(PLAN_CONTEXT, CHOSEN, len(CHOSEN.steps) - 1)
# The same course for plans in other languages: the plan's own, and the one the learner asked for.
TARGET_PLANS = [
    {"language": "Yoruba", "lessonLanguage": None},
    {"language": "Spanish", "lessonLanguage": None},
    {"language": "Spanish", "lessonLanguage": "Yoruba"},
    {"language": "English", "lessonLanguage": "Hausa"},
]


def _target_in(plan: dict) -> dict:
    context = PLAN_CONTEXT.model_copy(
        update={
            "plan_language": plan["language"],
            "language": plan["lessonLanguage"] or plan["language"],
        }
    )
    target = target_for(context, CHOSEN, len(CHOSEN.steps) - 1)
    return {**plan, "target": target.model_dump(by_alias=True)}


PATH = path_card(
    [PlannedPath(subject=CHOSEN.subject, goal=CHOSEN.goal, steps=CHOSEN.steps)],
    ["real analysis"],
)
SUBJECTS = subjects_card(["Mathematics", "English Language", "Biology"])
START = start_card(CHOSEN_TARGET, {"status": "ready", "lessonId": "lesson-9"})

EXAMPLE = ReplyData(
    follow_ups=["What is 1/2 as a decimal?"],
    actions=[
        OpenTopic(
            subject_slug="mathematics", topic_index=2, topic="Fractions and Decimals"
        ),
        OpenSubject(subject_slug="basic-science", subject="Basic Science"),
        AddTopic(
            subject_slug="mathematics",
            subject="Mathematics",
            topic="Ratio and Proportion",
        ),
        ChangeSubjects(add=["Physics"], remove=["Basic Science"]),
        RebuildPlan(),
        AddPaths(paths=[CHOSEN]),
        SetDetails(class_name="JSS 2", country="Nigeria", course="", country_code="NG"),
        SetLanguage(language="Yoruba", language_code="yo"),
    ],
    cards=[
        pinned(PRACTICE, PRACTICE_VIEW),
        pinned(PASSAGE, "9b0c1e2d7f6a5b8e3c4d0a9e7b2c1f4a"),
        pinned(CHOICE, "c2d4e6f8a0b1c3d5e7f9a1b2c4d6e8f0"),
        pinned(DETAILS, "d1f3a5b7c9e0d2f4a6b8c0e1f3a5b7c9"),
        pinned(PATH, "e3a5c7d9f1b2d4f6a8c0e2b4d6f8a1c3"),
        pinned(SUBJECTS, "a7c9e1b3d5f7a9c1e3b5d7f9a1c3e5b7"),
        pinned(START, "f4b6d8e0a2c3e5a7b9d1f3c5e7a9b2d4"),
    ],
)


# The plan changes of the learner's answer, ahead of the reply: the data part of a status update in
# an A2A stream, and the frame of a durable turn. Neither is the reply's own `actions`.
EARLY = actions_wire([AddPaths(paths=[CHOSEN])])
EARLY_WIRE = {
    "part": {EARLY_ACTIONS_KEY: EARLY},
    "frame": frame(Event("chat", 3, event_kinds.ACTIONS, {"actions": EARLY}, 0), 2),
}


# What the app sends beside the learner's words: the JSON-RPC requests a
# card's buttons made, as an MCP Apps UI makes them, the learner's messages
# whose turns failed, and what a card last asked to keep in the tutor's context.
REQUEST = {
    UNANSWERED_KEY: ["Make me a study plan for my exams"],
    MODEL_CONTEXT_KEY: "The learner is on question 3 of 5 and has 2 right.",
    PART_KEY: [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": TOOLS_CALL,
            "params": {
                "name": "answer_practice",
                "arguments": PracticeAnswer(
                    question=QUESTION,
                    options=OPTIONS,
                    answer_index=0,
                    chosen_index=2,
                    where=WHERE,
                    key=f"{PRACTICE_VIEW}:0",
                ).model_dump(by_alias=True, exclude_defaults=True),
            },
        }
    ],
}


TARGET_LESSON = LessonTarget(
    **FRACTIONS.model_dump(),
    subject="Mathematics",
    total_topics=5,
    country="Nigeria",
    language="English",
    grade_level="JSS 1",
)
CHECK = LessonSlideAssessment(
    prompt="Which is bigger, \\(\\frac{1}{2}\\) or \\(\\frac{1}{3}\\)?",
    options=["\\(\\frac{1}{2}\\)", "\\(\\frac{1}{3}\\)"],
    answer_index=0,
    correct_feedback="Two equal parts are bigger than three.",
    incorrect_feedback="Sharing among more makes each part smaller.",
)
# A lesson as the pipeline finishes it (see domains/lesson/service.py).
LESSON = Lesson(
    title="Fractions - JSS 1",
    content="Lesson plan for Fractions",
    key_points=["A fraction names equal parts of a whole."],
    objectives=["Name the parts of a fraction", "Compare two unit fractions"],
    slides=[
        LessonSlide(
            slide_type="concept_introduction",
            title="Parts of a whole",
            body_md="Share an orange **equally** between two: each gets \\(\\frac{1}{2}\\).",
            assessment=CHECK,
        )
    ],
    practice=LessonPractice(
        question="What is \\(\\frac{1}{4}\\) of 8?",
        options=["2", "4"],
        answer_index=0,
        correct_feedback="8 shared among 4 is 2.",
        incorrect_feedback="Share 8 among 4.",
    ),
    progress=LessonProgress(current=0, total=2),
    grounding=LessonGrounding(
        authority="NERDC",
        edition="September 2025",
        objectives=[
            CitedObjective(
                code="fractions-ao-name", statement="Name the parts of a fraction."
            ),
        ],
        passages=[
            CitedPassage(
                id="ch03-b001",
                title="3.1 What is a fraction?",
                chapter="Chapter 3: Fractions",
            )
        ],
        textbook=CitedTextbook(
            title="Siyavula Mathematics JSS 1",
            source_url="https://ng.siyavula.com/read",
            licence="Creative Commons Attribution 3.0 Unported",
            licence_url="https://creativecommons.org/licenses/by/3.0/",
            attribution="Siyavula Mathematics JSS 1, from https://ng.siyavula.com/read, licensed under CC BY 3.0.",
        ),
    ),
)


async def _never_made(_job, _save) -> None:
    raise SystemExit("The contract's lesson is kept: nothing is made")


async def _learner() -> tuple[dict, dict]:
    """A lesson as give_lesson opens it for a view, and the record the app
    reads, from the real tools and stores."""
    keeping = Keeping(
        learners=InMemoryLearnerStore(),
        lessons=InMemoryLessonStore(),
        making=TaskLessonMaking(_never_made),
        conversations=InMemoryConversationStore(),
        threads=ThreadStore(LocalD1()),
    )
    caller = Caller(DEVICE, keeping)
    await keeping.lessons.keep("lesson-1", LESSON)
    await caller.change(LessonKept(topic=FRACTIONS, lesson_id="lesson-1"))
    await caller.change(Learnt(topic=FRACTIONS, at=1_790_000_000_000))
    answered = PracticeAnswer(
        question=CHECK.prompt,
        options=CHECK.options,
        answer_index=0,
        chosen_index=1,
        where=WHERE,
    )
    kept = answered.kept("lesson").model_copy(update={"at": 1_790_000_000_000})
    await caller.change(Answered(answer=Answer.model_validate(kept.model_dump())))
    opened = await give_lesson(LessonAsk(target=TARGET_LESSON), caller)
    record = (await caller.record()).for_app("plan-1")
    return opened, record


OPENED, RECORD = asyncio.run(_learner())
LESSON_ASK = LessonAsk(target=TARGET_LESSON).model_dump(by_alias=True)
LESSON_CHECK = {
    "name": "answer_check",
    "arguments": PracticeAnswer(
        question=CHECK.prompt,
        options=CHECK.options,
        answer_index=0,
        chosen_index=1,
        where=WHERE,
        key=f"{OPENED['_meta']['viewUUID']}:0",
        slide=0,
    ).model_dump(by_alias=True, exclude_none=True),
}
LESSON_FINISH = {
    "name": "finish_lesson",
    "arguments": FRACTIONS.model_dump(by_alias=True),
}


def contract() -> str:
    kinds = set(get_args(get_args(Action)[0])) | set(get_args(get_args(Card)[0]))
    shown = {type(item) for item in [*EXAMPLE.actions, *EXAMPLE.cards]}
    missing = kinds - shown
    if missing:
        raise SystemExit(
            f"EXAMPLE has no {', '.join(sorted(m.__name__ for m in missing))}"
        )
    wire = {
        "tools": [
            {"name": spec.name, **({"ui": spec.ui} if spec.ui else {})}
            for spec in TOOLS
        ],
        "reply": EXAMPLE.model_dump(by_alias=True),
        "request": REQUEST,
        "early": EARLY_WIRE,
        "lesson": {"name": "give_lesson", "arguments": LESSON_ASK},
        "learner": RECORD,
        "lessonLanguages": [asdict(language) for language in LESSON_LANGUAGES],
        "otherLanguages": [asdict(language) for language in OTHER_LANGUAGES],
        "targetsInLanguages": [_target_in(plan) for plan in TARGET_PLANS],
    }
    return json.dumps(wire, indent=2, ensure_ascii=False) + "\n"


def card_contract() -> str:
    """Each card's structured content, by the resource whose view shows it,
    and what a view sends when the learner answers."""
    wire = {
        "content": {
            **{
                card.resource_uri: card.tool_result.model_dump(by_alias=True)[
                    "structuredContent"
                ]
                for card in EXAMPLE.cards
            },
            "ui://graspy/lesson": OPENED["structuredContent"],
        },
        "meta": EXAMPLE.cards[0].tool_result.model_dump(by_alias=True)["_meta"],
        "answer": REQUEST[PART_KEY][0]["params"],
        "lesson": {
            "meta": OPENED["_meta"],
            "progress": {"name": "lesson_progress", "arguments": LESSON_ASK},
            "check": LESSON_CHECK,
            "finish": LESSON_FINISH,
        },
    }
    return json.dumps(wire, indent=2, ensure_ascii=False) + "\n"


def main() -> None:
    for target, text in ((TARGET, contract()), (VIEWS_TARGET, card_contract())):
        if "--check" not in sys.argv[1:]:
            target.write_text(text, encoding="utf-8")
        elif not target.exists() or json.loads(
            target.read_text(encoding="utf-8")
        ) != json.loads(text):
            raise SystemExit(f"{target} is stale; run scripts/export_reply_contract.py")


if __name__ == "__main__":
    main()
