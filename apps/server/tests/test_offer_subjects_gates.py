"""When the subjects card is not shown: a class the catalogue cannot place, a class saved by words in
this very turn, a message that names a goal, and a card already shown."""

import asyncio

import dspy
import pytest
from stand_in import stand_in
from test_one_decision import DONE, say, step
from workshops import FakeSubjects, keeping, workshop

from app.agent.cards import SubjectsCard
from app.agent.context import LearnerContext
from app.agent.memory import Exchange, InMemoryConversationStore
from app.agent.reply import SetDetails
from app.agent.subject_intent import goal_said_earlier
from app.agent.subject_offer import (
    ALREADY_SHOWN,
    CLASS_SAVED_NOW,
    NAMED_GOAL,
    VOICE_ONLY,
    subjects_card,
)
from app.agent.toolkit import Turn, TurnOutputs, tools_for
from app.agent.tutor import Tutor, TutorReply
from app.caller import Caller
from app.learner.plan import Plan

SS1 = "SS 1 (Senior Secondary School), Nigeria, age 15"
NURSERY = "Nursery 1 (Early childhood), Nigeria, age 3"
SAVED = LearnerContext(
    country="Nigeria",
    countryCode="NG",
    gradeLevel=SS1,
    language="English",
    emptyPlan=True,
)
FORM_ANSWER = "Country: Nigeria (NG). Class: SS 1."


def offered(context: LearnerContext = SAVED, message: str = "", lister=None):
    outputs = TurnOutputs()
    turn = Turn(context, message, workshop=workshop(subjects=lister))
    tool = next(t for t in tools_for(turn, outputs) if t.__name__ == "offer_subjects")
    return asyncio.run(dspy.Tool(tool).acall()), outputs.cards


async def test_a_class_the_catalogue_cannot_place_is_voice_only_when_the_stored_plan_says_so():
    nursery_plan = Plan(
        plan_id="p", updated_at=1, subjects=[], grade_level=NURSERY
    ).json()
    kept = keeping()
    await kept.learners.keep_plan("learner-1", nursery_plan)
    lister = FakeSubjects()
    outputs = TurnOutputs()
    turn = Turn(
        SAVED.model_copy(update={"grade_level": "Nursery"}),
        "",
        workshop=workshop(learner="learner-1", subjects=lister, kept=kept),
    )
    tool = next(t for t in tools_for(turn, outputs) if t.__name__ == "offer_subjects")

    told = await dspy.Tool(tool).acall()

    assert VOICE_ONLY in told["error"]
    assert lister.asked == []


def test_a_class_saved_by_words_in_this_turn_gets_its_card_on_the_next_message():
    lister = FakeSubjects()
    saving = SetDetails(
        class_name="SS 1", country="Nigeria", course="", country_code="NG"
    )
    outputs = TurnOutputs(actions=[saving])
    new = LearnerContext(country="Nigeria", countryCode="NG", emptyPlan=True)
    turn = Turn(new, "I am in SS 1 in Nigeria", workshop=workshop(subjects=lister))
    tool = next(t for t in tools_for(turn, outputs) if t.__name__ == "offer_subjects")

    told = asyncio.run(dspy.Tool(tool).acall())

    assert CLASS_SAVED_NOW in told["error"]
    assert "next message" in told["error"]
    assert "ask_about_you" not in told["error"]
    assert outputs.cards == []
    assert lister.asked == []


@pytest.mark.parametrize(
    "message",
    [
        "I am in SS 1 in Nigeria and want to learn AI",
        "I'd like to study law",
        "teach me fractions",
        "I am learning Python",
    ],
)
def test_a_message_that_names_a_goal_gets_no_card(message):
    lister = FakeSubjects()

    told, cards = offered(message=message, lister=lister)

    assert NAMED_GOAL in told["error"]
    assert cards == []
    assert lister.asked == []


@pytest.mark.parametrize(
    "message",
    [
        FORM_ANSWER,
        "What can I learn?",
        "which subjects are there",
        "what do you teach",
        "I want to learn something new",
        "hello",
        "",
    ],
)
def test_a_form_answer_a_question_about_what_there_is_or_no_goal_gets_the_card(message):
    _, cards = offered(message=message)

    assert [type(c) for c in cards] == [SubjectsCard]


def test_a_goal_said_before_the_form_was_answered_gets_no_card():
    said_first = SAVED.model_copy(update={"goal_said_earlier": "teach me fractions"})
    lister = FakeSubjects()

    told, cards = offered(said_first, FORM_ANSWER, lister)

    assert "teach me fractions" in told["error"]
    assert "change_subjects" in told["error"]
    assert cards == []
    assert lister.asked == []


@pytest.mark.parametrize(
    ("earlier", "said"),
    [
        ("Teach me how to order fractions. I am in JSS 1 in Nigeria.", True),
        ("I want to learn Rust", True),
        ("I want to learn how to code", True),
        ("Help me understand photosynthesis", True),
        ("help me with algebra", True),
        ("Can you help me?", False),
        ("help me with my homework", False),
        ("Can you help me with this question?", False),
        ("help me with it", False),
        ("Can you teach me how this works?", False),
        ("show me how it works", False),
        ("hello", False),
        ("What can I learn?", False),
        ("I want to learn something new", False),
    ],
)
def test_a_goal_said_before_the_form_is_read_from_the_conversation(earlier, said):
    assert bool(goal_said_earlier([Exchange(message=earlier, answer="ok")])) is said


def test_a_learner_who_was_shown_the_card_and_ignored_it_is_not_shown_it_again():
    lister = FakeSubjects()
    shown = SAVED.model_copy(update={"subjects_due": False})

    told, cards = offered(shown, "hmm", lister)

    assert ALREADY_SHOWN in told["error"]
    assert cards == []
    assert lister.asked == []


def test_a_learner_who_ignored_it_and_asks_what_they_can_learn_is_shown_it_again():
    shown = SAVED.model_copy(update={"subjects_due": False})

    _, cards = offered(shown, "What can I learn here?")

    assert [type(c) for c in cards] == [SubjectsCard]


async def reply_after_card(message: str, script: list[dict]) -> TutorReply:
    memory = InMemoryConversationStore()
    shown = subjects_card(["Mathematics"])
    await memory.append(
        "c", Exchange(message=FORM_ANSWER, answer="Saved.", card=shown.describe())
    )
    _, model = stand_in(script)
    with model:
        items = [
            item
            async for item in Tutor(
                memory, subjects=FakeSubjects("Mathematics")
            ).stream("c", message, SAVED, caller=Caller(None, keeping()))
        ]
    assert isinstance(items[-1], TutorReply)
    return items[-1]


async def test_a_turn_after_the_card_that_the_learner_ignored_gets_no_second_card():
    reply = await reply_after_card(
        "explain photosynthesis",
        [step("offer_subjects"), DONE, say("Plants make food from light.")],
    )

    assert reply.cards == []
    assert reply.answer == "Plants make food from light."


def test_the_tutor_is_told_to_offer_the_card_only_until_it_has_been_shown():
    shown = SAVED.model_copy(update={"subjects_due": False})

    assert "offer_subjects" in SAVED.describe_studying()
    assert "offer_subjects" not in shown.describe_studying()


@pytest.mark.parametrize(
    "grade_level", [NURSERY, "Kindergarten (Early childhood), Nigeria, age 5"]
)
def test_an_early_years_learner_is_never_told_of_the_card(grade_level):
    early = SAVED.model_copy(update={"grade_level": grade_level})

    assert "offer_subjects" not in early.describe_studying()
