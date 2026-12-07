"""The card of a class's subjects: built by the server from the class it kept, refused for a learner
it does not suit, and the whole of its turn."""

import asyncio

import dspy
import pytest
from card_calls import form_answer
from stand_in import stand_in
from test_one_decision import DONE, say, step
from workshops import FakeSubjects, keeping, workshop

from app.agent.app_tools import AppCall
from app.agent.cards import ChoiceCard, DetailsCard, SubjectsCard
from app.agent.class_subjects import MAX_SUBJECT, MAX_SUBJECTS
from app.agent.context import LearnerContext, SubjectRef
from app.agent.decision import WAITING
from app.agent.memory import InMemoryConversationStore
from app.agent.subject_offer import (
    AFTER_SCHOOL_COURSE,
    ANSWER_HEAD,
    CLASS_FIRST,
    HAS_SUBJECTS,
    NOT_HERE,
    UNLISTED,
    VOICE_ONLY,
)
from app.agent.toolkit import TOOLS, Turn, TurnOutputs, tools_for
from app.agent.tutor import Tutor, TutorReply
from app.agent.tutor_rules import TUTOR_RULES
from app.caller import Caller

SS1 = "SS 1 (Senior Secondary School), Nigeria, age 15"
NURSERY = "Nursery 1 (Early childhood), Nigeria, age 3"
# A learner whose class is saved and who has no subject yet.
SAVED = LearnerContext(
    country="Nigeria",
    countryCode="NG",
    gradeLevel=SS1,
    language="English",
    emptyPlan=True,
)


def offered(
    context: LearnerContext = SAVED,
    subjects: FakeSubjects | None = None,
    message: str = "",
    **shop,
):
    """The tool as the model calls it: what it reads back, and the cards the turn kept."""
    outputs = TurnOutputs()
    turn = Turn(context, message, workshop=workshop(subjects=subjects, **shop))
    tool = next(t for t in tools_for(turn, outputs) if t.__name__ == "offer_subjects")
    return asyncio.run(dspy.Tool(tool).acall()), outputs.cards


def test_the_card_lists_the_subjects_of_the_class_the_learner_saved():
    lister = FakeSubjects("Mathematics", "Biology", "Civic Education")

    told, [card] = offered(subjects=lister)

    assert card.resource_uri == "ui://graspy/subjects"
    assert card.tool_result.structured_content.subjects == [
        "Mathematics",
        "Biology",
        "Civic Education",
    ]
    assert "as a card below your answer" in told["done"]
    assert lister.asked == [("Nigeria", "English", SS1)]


def test_the_model_passes_nothing_the_server_builds_the_list():
    tool = next(
        t
        for t in tools_for(Turn(SAVED, "", workshop=workshop()), TurnOutputs())
        if t.__name__ == "offer_subjects"
    )

    assert dspy.Tool(tool).args == {}


def test_the_list_is_in_english_whatever_language_the_learner_writes_in():
    lister = FakeSubjects()

    offered(SAVED.model_copy(update={"language": "Yoruba"}), lister)

    assert lister.asked == [("Nigeria", "English", SS1)]


def test_the_subjects_are_cleaned_each_once_with_the_recommended_first():
    lister = FakeSubjects(" Maths ", "Biology", "maths", "", "Eng\u0007lish", "x" * 100)

    _, [card] = offered(subjects=lister)

    assert card.tool_result.structured_content.subjects == [
        "Maths",
        "Biology",
        "English",
        "x" * MAX_SUBJECT,
    ]


def test_the_subjects_a_class_is_recommended_come_first():
    class Recommending(FakeSubjects):
        async def subjects_for(self, country, language, grade_level):
            listed = await super().subjects_for(country, language, grade_level)
            return list(reversed(listed))

    _, [card] = offered(subjects=Recommending("Mathematics", "Biology", "Art"))

    assert card.tool_result.structured_content.subjects[0] == "Mathematics"


def test_the_card_holds_a_bounded_number_of_subjects():
    lister = FakeSubjects(*(f"Subject {n}" for n in range(MAX_SUBJECTS + 10)))

    _, [card] = offered(subjects=lister)

    assert len(card.tool_result.structured_content.subjects) == MAX_SUBJECTS


def test_the_history_names_the_subjects_so_a_later_turn_can_tell_a_goal_from_one():
    _, [card] = offered(subjects=FakeSubjects("Mathematics", "Biology"))

    described = card.describe()

    assert "subjects of the learner's class" in described
    assert "Mathematics, Biology" in described


@pytest.mark.parametrize(
    ("context", "reason"),
    [
        (SAVED.model_copy(update={"grade_level": None}), CLASS_FIRST),
        (
            LearnerContext(country="Nigeria", countryCode="NG", emptyPlan=True),
            CLASS_FIRST,
        ),
        (SAVED.model_copy(update={"grade_level": NURSERY}), VOICE_ONLY),
        (
            SAVED.model_copy(update={"grade_level": "Undergraduate"}),
            AFTER_SCHOOL_COURSE,
        ),
        (SAVED.model_copy(update={"grade_level": "Graduate"}), AFTER_SCHOOL_COURSE),
        (
            SAVED.model_copy(
                update={"grade_level": "Undergraduate student, studying Law"}
            ),
            AFTER_SCHOOL_COURSE,
        ),
        (
            SAVED.model_copy(
                update={"grade_level": "Graduate student, studying Physics"}
            ),
            AFTER_SCHOOL_COURSE,
        ),
        (SAVED.model_copy(update={"grade_level": "Form 9 of nowhere"}), UNLISTED),
        (
            SAVED.model_copy(
                update={"subjects": [SubjectRef(name="Mathematics", slug="maths")]}
            ),
            HAS_SUBJECTS,
        ),
        (SAVED.model_copy(update={"empty_plan": False}), HAS_SUBJECTS),
        (
            SAVED.model_copy(update={"subject": "Biology", "subject_slug": "biology"}),
            HAS_SUBJECTS,
        ),
    ],
    ids=[
        "no class",
        "no class, new learner",
        "early years",
        "undergraduate",
        "graduate",
        "undergraduate with a course",
        "graduate with a course",
        "a class the catalogue does not hold",
        "has subjects",
        "plan is not empty",
        "a subject is open",
    ],
)
def test_a_learner_it_does_not_suit_is_refused_and_no_card_is_kept(context, reason):
    lister = FakeSubjects()

    told, cards = offered(context, lister)

    assert reason in told["error"]
    assert "Nothing was done." in told["error"]
    assert cards == []
    assert lister.asked == []


def test_a_learner_without_a_class_is_sent_to_the_form():
    told, _ = offered(SAVED.model_copy(update={"grade_level": None}))

    assert "ask_about_you" in told["error"]


@pytest.mark.parametrize(
    "grade_level",
    [
        "Nursery 2 (Early childhood), Nigeria, age 4",
        "Kindergarten (Early childhood), Nigeria, age 5",
    ],
)
def test_every_early_years_class_is_voice_only_and_never_shown_the_card(grade_level):
    told, cards = offered(SAVED.model_copy(update={"grade_level": grade_level}))

    assert VOICE_ONLY in told["error"]
    assert cards == []


def test_a_turn_with_no_workshop_lists_nothing():
    outputs = TurnOutputs()
    tool = next(
        t for t in tools_for(Turn(SAVED, ""), outputs) if t.__name__ == "offer_subjects"
    )

    told = asyncio.run(dspy.Tool(tool).acall())

    assert NOT_HERE in told["error"]
    assert outputs.cards == []


def test_a_class_whose_subjects_could_not_be_listed_is_asked_in_words():
    told, cards = offered(subjects=FakeSubjects(failing=True))

    assert UNLISTED in told["error"]
    assert cards == []


def test_a_list_with_nothing_left_after_cleaning_is_not_shown():
    told, cards = offered(subjects=FakeSubjects(" ", "\u0000"))

    assert UNLISTED in told["error"]
    assert cards == []


def test_the_card_is_not_listed_when_a_question_already_waits():
    outputs = TurnOutputs()
    lister = FakeSubjects()
    turn = Turn(SAVED, "", workshop=workshop(subjects=lister), form_shown=True)
    tools = {t.__name__: dspy.Tool(t) for t in tools_for(turn, outputs)}

    asyncio.run(tools["give_choice"].acall(question="Which?", options=["A", "B"]))
    told = asyncio.run(tools["offer_subjects"].acall())

    assert WAITING in told["error"]
    assert [type(c) for c in outputs.cards] == [ChoiceCard]
    assert lister.asked == []


def test_a_path_offered_after_the_subjects_waits_for_the_answer():
    outputs = TurnOutputs()
    turn = Turn(SAVED, "", workshop=workshop(), form_shown=True)
    tools = {t.__name__: dspy.Tool(t) for t in tools_for(turn, outputs)}

    asyncio.run(tools["offer_subjects"].acall())
    told = asyncio.run(tools["propose_path"].acall(goals=["AI"]))

    assert WAITING in told["error"]
    assert [type(c) for c in outputs.cards] == [SubjectsCard]


def test_the_card_is_a_tool_the_mcp_host_is_not_offered():
    spec = next(spec for spec in TOOLS if spec.name == "offer_subjects")

    assert spec.ui == "ui://graspy/subjects"
    assert not spec.listed
    assert spec.makes


def test_the_rules_name_the_words_the_learners_answer_arrives_in():
    assert f'"{ANSWER_HEAD} ..."' in TUTOR_RULES
    assert "offer_subjects" in TUTOR_RULES


async def reply_to(
    message: str,
    context: LearnerContext,
    script: list[dict],
    calls: list[AppCall] | None = None,
) -> TutorReply:
    _, model = stand_in(script)
    with model:
        items = [
            item
            async for item in Tutor(
                InMemoryConversationStore(), subjects=FakeSubjects("Mathematics")
            ).stream("c", message, context, calls, caller=Caller(None, keeping()))
        ]
    assert isinstance(items[-1], TutorReply)
    return items[-1]


FORM_ANSWER = form_answer("NG", "SS 1")
NEW = LearnerContext(country="Nigeria", countryCode="NG", emptyPlan=True)


async def test_the_forms_answer_with_no_goal_is_met_by_the_card_and_one_line():
    reply = await reply_to(
        "Continue",
        NEW,
        [
            step("offer_subjects"),
            DONE,
            say("I've saved your details: Nigeria, SS 1."),
        ],
        FORM_ANSWER,
    )

    assert [type(card) for card in reply.cards] == [SubjectsCard]
    assert reply.answer == "I've saved your details: Nigeria, SS 1."
    assert reply.cards[0].tool_result.structured_content.subjects == ["Mathematics"]


async def test_a_nursery_learner_is_never_shown_the_card_whatever_the_model_calls():
    nursery = SAVED.model_copy(update={"grade_level": NURSERY})

    reply = await reply_to(
        "Hello",
        nursery,
        [step("offer_subjects"), DONE, say("Hello!")],
    )

    assert reply.cards == []


async def test_the_card_is_the_whole_of_its_turn_beside_the_form():
    reply = await reply_to(
        "Hello",
        NEW,
        [
            step("ask_about_you"),
            step("offer_subjects"),
            DONE,
            say("First, a little about you."),
        ],
    )

    assert [type(card) for card in reply.cards] == [DetailsCard]
