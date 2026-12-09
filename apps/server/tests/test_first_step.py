"""The first step of a topic the learner asked for, written when the turn did not teach it."""

import dspy
import pytest

from app.agent import first_step
from app.agent.cards import ChoiceCard
from app.agent.context import LearnerContext
from app.agent.first_step import (
    first_step_due,
    fits,
    teach_first,
    teaches_already,
    without_promises,
)
from app.agent.reply import ChangeSubjects, SetLanguage
from app.agent.said import Said
from app.agent.toolkit import Turn

ASK = "Teach me how to order fractions."
LINE = "Please confirm your country and class below."
STEP = dspy.Prediction(
    topic="Ordering fractions",
    in_school_syllabus=True,
    subject="Mathematics",
    level="JSS 1",
    teaching="Compare the denominators first. " * 4,
    fit_note="I pitched this for JSS 1; confirm your class below.",
)
NOBODY = Said("", "")


@pytest.fixture
def writes(monkeypatch):
    """What the first step is written from, and what it is written as."""
    asked: list[str] = []

    async def written(request, _context):
        asked.append(request)
        return STEP

    async def safe(_text, _said, before=""):
        return None

    monkeypatch.setattr(first_step, "_written", written)
    monkeypatch.setattr(first_step, "reason_not_to_send", safe)
    return asked


def turn(message=ASK, **learner) -> Turn:
    return Turn(LearnerContext.model_validate(learner), message)


def test_a_long_answer_with_no_promise_teaches_already():
    assert teaches_already("word " * 70)
    assert not teaches_already("word " * 70 + "I'll start the lesson in the next step.")
    assert not teaches_already(LINE)


def test_promises_of_a_later_step_are_left_out_of_what_is_kept():
    kept = without_promises(
        "I've saved your details: Nigeria, JSS 1. We'll add the topic in the next step."
    )

    assert kept == "I've saved your details: Nigeria, JSS 1."


async def test_a_learner_with_no_class_is_taught_and_told_the_level(writes):
    taught = await teach_first(
        LINE, turn(emptyPlan=True), NOBODY, False, True, [], [], {}
    )

    assert writes == [ASK]
    assert taught.kept == {"level": "JSS 1", "subject": "Mathematics"}
    assert taught.answer.startswith(STEP.teaching.strip())
    assert taught.answer.endswith(STEP.fit_note)
    assert LINE not in taught.answer
    assert taught.actions == ()


async def test_a_saved_form_keeps_what_was_saved_teaches_and_adds_the_subject(writes):
    context = {"gradeLevel": "JSS 1", "emptyPlan": True, "goalSaidEarlier": ASK}
    saved = "I've saved your details: Nigeria, JSS 1. I'll add it in the next step."

    taught = await teach_first(
        saved, turn("Continue", **context), NOBODY, True, False, [], [], {}
    )

    assert writes == [ASK]
    assert taught.answer.startswith("I've saved your details: Nigeria, JSS 1.")
    assert "next step" not in taught.answer
    assert taught.answer.endswith(STEP.teaching.strip())
    assert taught.actions == (ChangeSubjects(add=["Mathematics"], remove=[]),)


async def test_a_class_already_taught_at_is_not_written_again_but_its_subject_is_added(
    writes,
):
    context = {"gradeLevel": "JSS 1", "emptyPlan": True, "goalSaidEarlier": ASK}
    before = {"level": "jss 1", "subject": "Mathematics"}

    taught = await teach_first(
        "Saved.", turn("Continue", **context), NOBODY, True, False, [], [], before
    )

    assert writes == []
    assert taught.answer == "Saved."
    assert taught.actions == (ChangeSubjects(add=["Mathematics"], remove=[]),)


async def test_a_subject_the_turn_already_changed_is_not_added_again(writes):
    context = {"gradeLevel": "JSS 1", "emptyPlan": True, "goalSaidEarlier": ASK}
    changed = [ChangeSubjects(add=["Mathematics"], remove=[])]
    before = {"level": "JSS 1", "subject": "Mathematics"}

    taught = await teach_first(
        "Saved.", turn("Continue", **context), NOBODY, True, False, changed, [], before
    )

    assert taught is None


async def test_a_class_other_than_the_one_taught_at_is_taught_again(writes):
    context = {"gradeLevel": "JSS 2", "emptyPlan": True, "goalSaidEarlier": ASK}
    before = {"level": "JSS 1", "subject": "Mathematics"}

    taught = await teach_first(
        "Saved.", turn("Continue", **context), NOBODY, True, False, [], [], before
    )

    assert writes == [ASK]
    assert taught.answer.endswith(STEP.teaching.strip())


async def test_a_turn_that_asks_nothing_of_the_class_is_left_alone(writes):
    assert (
        await teach_first(
            LINE, turn(gradeLevel="JSS 1"), NOBODY, False, False, [], [], {}
        )
        is None
    )
    assert writes == []


async def test_a_message_that_names_no_goal_is_not_taught(writes):
    assert (
        await teach_first(LINE, turn("Hello"), NOBODY, False, True, [], [], {}) is None
    )
    assert writes == []


async def test_a_request_that_is_not_one_topic_is_left_to_the_turn(monkeypatch, writes):
    async def none(_request, _context):
        return None

    monkeypatch.setattr(first_step, "_written", none)

    assert (
        await teach_first(LINE, turn(emptyPlan=True), NOBODY, False, True, [], [], {})
        is None
    )


async def test_what_the_safety_check_refuses_is_not_sent(monkeypatch, writes):
    async def refuses(_text, _said, before=""):
        return "unsafe"

    monkeypatch.setattr(first_step, "reason_not_to_send", refuses)

    assert (
        await teach_first(LINE, turn(emptyPlan=True), NOBODY, False, True, [], [], {})
        is None
    )


async def test_an_earlier_goal_is_not_taught_again_in_answer_to_another_message(writes):
    asked_again = turn("what is 2+2?", emptyPlan=True)
    taught_before = {"level": "JSS 1", "subject": "Mathematics"}

    assert (
        await teach_first(LINE, asked_again, NOBODY, False, True, [], [], taught_before)
        is None
    )
    assert await teach_first(LINE, asked_again, NOBODY, False, True, [], [], {}) is None
    assert writes == []


async def test_a_turn_the_safety_check_ended_is_not_taught(writes):
    stopped = await teach_first(
        LINE, turn(emptyPlan=True), NOBODY, False, True, [], [], {}, True
    )

    assert stopped is None
    assert writes == []


async def test_no_subject_is_added_while_the_class_is_not_known(writes):
    taught = await teach_first(
        LINE, turn(emptyPlan=True, goalSaidEarlier=ASK), NOBODY, True, True, [], [], {}
    )

    assert taught.actions == ()


def test_the_paragraphs_of_what_is_kept_stay_apart():
    kept = without_promises("Saved.\n\nWe'll add it in the next step.\n\n- one\n- two")

    assert kept == "Saved.\n\n\n- one\n- two"


def test_a_question_of_what_to_learn_is_left_out_of_what_is_kept():
    assert without_promises("Saved. What would you like to learn next?") == "Saved."


async def test_the_step_is_written_in_the_language_the_turn_asked_for(
    monkeypatch, writes
):
    seen = []

    async def written(request, context):
        seen.append(context.lesson_language())
        return STEP

    monkeypatch.setattr(first_step, "_written", written)
    asked = [SetLanguage(language="Yoruba", language_code="yo")]

    await teach_first(LINE, turn(emptyPlan=True), NOBODY, False, True, asked, [], {})

    assert seen == ["Yoruba"]


async def test_no_school_subject_is_added_when_the_turn_took_the_goal_for_a_course(
    writes,
):
    context = {"gradeLevel": "SS 3", "emptyPlan": True, "goalSaidEarlier": "AI at SS3"}
    asks_how_much = ChoiceCard.model_construct(tool_name="give_choice")

    taught = await teach_first(
        "Saved.",
        turn("Continue", **context),
        NOBODY,
        True,
        False,
        [],
        [asks_how_much],
        {},
    )

    assert taught.actions == ()
    assert taught.answer.endswith(STEP.teaching.strip())


def test_a_wait_for_the_first_step_is_announced_only_when_one_is_owed():
    asked = turn(emptyPlan=True)

    assert first_step_due(LINE, asked, False, True, {}, False)
    assert not first_step_due(LINE, asked, False, True, {"level": "JSS 1"}, False)
    assert not first_step_due(LINE, asked, False, True, {}, True)
    assert not first_step_due("word " * 70, asked, False, True, {}, False)
    assert not first_step_due(
        LINE, turn("Hello", emptyPlan=True), False, True, {}, False
    )


def test_a_resumed_turn_may_do_the_first_step_again():
    from app.agent.tools_known import FIRST_STEP_ACTIVITY, RESUMABLE

    assert FIRST_STEP_ACTIVITY in RESUMABLE


async def test_a_topic_outside_the_school_syllabus_names_no_subject(
    monkeypatch, writes
):
    async def written(request, context):
        return dspy.Prediction(
            **{**STEP, "in_school_syllabus": False, "subject": "Basic Science"}
        )

    monkeypatch.setattr(first_step, "_written", written)

    taught = await teach_first(
        LINE, turn(emptyPlan=True), NOBODY, False, True, [], [], {}
    )

    assert taught.kept["subject"] == ""


@pytest.mark.parametrize(
    ("level", "saved", "same"),
    [
        ("JSS 1", "JSS 1 (Junior Secondary School), Nigeria, age 12", True),
        ("jss  1", "JSS 1", True),
        ("JSS 1", "JSS 10 (x)", False),
        ("Year 6", "JSS 1 (Junior Secondary School), Nigeria, age 12", False),
        ("", "JSS 1", False),
    ],
)
def test_a_step_written_for_the_class_the_learner_saved_is_not_written_again(
    level, saved, same
):
    assert fits(level, saved) is same
