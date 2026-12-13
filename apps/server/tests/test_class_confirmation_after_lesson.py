"""A learner whose class is not known is taught first, and confirms their class when they choose."""

import dspy
import pytest
from stand_in import stand_in
from test_about_you import DONE, NEW, say, step
from workshops import FakePlanner, keeping

from app.agent import first_step
from app.agent.cards import ChoiceCard, DetailsCard
from app.agent.confirm_details import confirm_answer, path_offer_answer
from app.agent.first_step import CONFIRM_QUESTION, offering_path
from app.agent.memory import Exchange, InMemoryConversationStore
from app.agent.streaming import AnswerRestart, ToolActivity
from app.agent.tools_known import FIRST_STEP_ACTIVITY
from app.agent.tutor import Tutor, TutorReply
from app.caller import Caller

ASK = "Teach me how to order fractions."
FORM_LINE = "Please confirm your country and class in the form below."
LESSON = "Compare the denominators first. " * 4
STEP = dspy.Prediction(
    topic="Ordering fractions",
    in_school_syllabus=True,
    subject="Mathematics",
    level="JSS 1",
    teaching=LESSON,
    fit_note="This is pitched for JSS 1; you can confirm your class to fit it to you.",
)


@pytest.fixture
def writes(monkeypatch):
    """The first step as written, or None for a step that could not be."""
    written = {"step": STEP}

    async def write(_request, _context):
        return written["step"]

    async def safe(_text, _said, before=""):
        return None

    monkeypatch.setattr(first_step, "_written", write)
    monkeypatch.setattr(first_step, "reason_not_to_send", safe)
    return written


async def turn_items() -> list:
    _, model = stand_in([step("ask_about_you"), DONE, say(FORM_LINE)])
    with model:
        return [
            item
            async for item in Tutor(InMemoryConversationStore(), FakePlanner()).stream(
                "c", ASK, NEW, None, caller=Caller(None, keeping())
            )
        ]


async def test_a_lesson_is_not_followed_by_the_form_but_by_the_question_whether_to_confirm(
    writes,
):
    reply = (await turn_items())[-1]

    assert isinstance(reply, TutorReply)
    [card] = reply.cards
    assert isinstance(card, ChoiceCard)
    assert card.tool_result.structured_content.question == CONFIRM_QUESTION
    assert card.tool_result.structured_content.options == ["Yes", "No"]
    assert LESSON.strip() in reply.answer
    assert FORM_LINE not in reply.answer


async def test_the_form_stays_when_the_lesson_could_not_be_written(writes):
    writes["step"] = None

    reply = (await turn_items())[-1]

    assert [type(card) for card in reply.cards] == [DetailsCard]
    assert FORM_LINE in reply.answer


async def test_the_line_about_the_form_goes_before_the_lesson_is_written(writes):
    items = await turn_items()

    waiting = next(
        n
        for n, item in enumerate(items)
        if isinstance(item, ToolActivity) and item.tool == FIRST_STEP_ACTIVITY
    )
    assert isinstance(items[waiting - 1], AnswerRestart)


# What their answer to the question does

CONFIRMING = Exchange(
    message=ASK,
    answer=LESSON,
    card=f"{CONFIRM_QUESTION}\n1. Yes\n2. No",
)


async def answered_with(tap: str):
    memory = InMemoryConversationStore()
    await memory.append("c", CONFIRMING)
    _, model = stand_in([DONE, say("Next: arranging fractions.")])
    with model:
        items = [
            item
            async for item in Tutor(memory, FakePlanner()).stream(
                "c", tap, NEW, None, caller=Caller(None, keeping())
            )
        ]
    return items[-1], model


async def test_no_is_not_followed_by_the_form_and_does_not_bring_it_back():
    reply, _ = await answered_with("No")

    assert reply.cards == []


async def test_yes_is_not_taken_for_no_and_still_gets_the_form_the_model_asks_for():
    _, model = stand_in(
        [step("ask_about_you"), DONE, say("Please fill in the form below.")]
    )
    memory = InMemoryConversationStore()
    await memory.append("c", CONFIRMING)
    with model:
        items = [
            item
            async for item in Tutor(memory, FakePlanner()).stream(
                "c", "Yes", NEW, None, caller=Caller(None, keeping())
            )
        ]

    assert [type(card) for card in items[-1].cards] == [DetailsCard]


def test_only_the_taps_of_that_question_are_its_answers():
    assert confirm_answer((CONFIRMING,), "no") == "No"
    assert confirm_answer((CONFIRMING,), "Maybe") is None
    assert confirm_answer((Exchange(message="hi", answer="hello"),), "No") is None
    assert confirm_answer((), "No") is None


def test_the_learning_path_question_is_answered_by_its_own_taps_only():
    asked = Exchange(
        message="Continue",
        answer="Saved.",
        card=offering_path("Mathematics").describe(),
    )

    assert path_offer_answer((asked,), "yes") == "Yes"
    assert path_offer_answer((asked,), "Maybe") is None
    assert path_offer_answer((CONFIRMING,), "Yes") is None
    assert confirm_answer((asked,), "Yes") is None


def test_no_subject_is_added_in_the_turn_that_answers_the_form_when_the_app_asks_about_it():
    from app.agent.context import LearnerContext
    from app.agent.toolkit import TOOLS, Turn, TurnOutputs, _refusal_before

    specs = {spec.name: spec for spec in TOOLS}
    for answering, goal in (
        (True, "I want to learn fractions"),
        (False, "I want to learn fractions"),
        (True, ""),
    ):
        context = LearnerContext.model_validate({"goalSaidEarlier": goal})
        asked = Turn(context, "Continue", form_answered=answering)
        refused = {
            name: "custom learning path"
            in str(_refusal_before(asked, TurnOutputs(), specs[name])())
            for name in ("add_topic", "change_subjects")
        }
        expected = answering and bool(goal)
        assert refused == {"add_topic": expected, "change_subjects": expected}


def test_the_learning_path_question_takes_the_place_of_the_practice_the_model_ended_with():
    from app.agent.cards import PracticeCard
    from app.agent.first_step import with_path_offer

    asked = with_path_offer([PracticeCard.model_construct()], "Mathematics")

    assert len(asked) == 1 and asked[0].describe().startswith(
        "Would you like a custom Mathematics learning path"
    )
    assert with_path_offer([PracticeCard.model_construct()], "") != asked
