"""One decision at a time: a question the learner taps an answer to is alone in
its reply, and what is offered before the class is known waits for it."""

import asyncio

import dspy
import pytest
from stand_in import stand_in
from test_tutor import CARD_ANSWERS, finish
from workshops import FakePlanner, keeping, workshop

from app.agent.about_you import form_card
from app.agent.answer_gate import AnswerGate
from app.agent.cards import ChoiceCard, DetailsCard, PathCard, PracticeCard
from app.agent.context import LearnerContext, SubjectRef
from app.agent.decision import WAITING, WITHDRAWN, withdraw_offers
from app.agent.memory import Exchange, InMemoryConversationStore
from app.agent.reply import OpenSubject, RebuildPlan, SetDetails
from app.agent.toolkit import Turn, TurnOutputs, tools_for
from app.agent.tutor import Tutor, TutorReply
from app.caller import Caller

# A learner with a plan, so a class is not asked for and a course can be offered.
PLANNED = LearnerContext(
    gradeLevel="JSS 1",
    subjects=[SubjectRef(name="Mathematics", slug="mathematics")],
)
# The start of /try: nothing yet, not even a class.
NEW = LearnerContext(country="Nigeria", countryCode="NG", emptyPlan=True)
WHICH = {"question": "Which do you mean?", "options": ["Python", "Rust"]}
PRACTICE = CARD_ANSWERS[0]["next_tool_args"]

# What the learner wrote, for the country and class a call saves to be theirs.
LEARNER_SAYS = "I am in JSS 1 and SS 2 in Nigeria"


def called(tool: dspy.Tool, **arguments) -> dict:
    """The tool as the model calls it, waited for when it is one that runs a while."""
    return asyncio.run(tool.acall(**arguments))


class Built:
    def __init__(self, context: LearnerContext) -> None:
        self.outputs = TurnOutputs()
        self.tools = {
            t.__name__: dspy.Tool(t)
            for t in tools_for(
                Turn(context, LEARNER_SAYS, workshop=workshop(), form_shown=True),
                self.outputs,
            )
        }

    def __call__(self, name: str, **arguments) -> dict:
        return called(self.tools[name], **arguments)

    def card_types(self) -> list[type]:
        return [type(card) for card in self.outputs.cards]


def test_a_course_offered_after_a_question_is_refused_and_the_model_is_told():
    built = Built(PLANNED)

    built("give_choice", **WHICH)
    told = built("propose_path", goals=["Machine learning"])

    assert WAITING in told["error"]
    assert built.card_types() == [ChoiceCard]
    assert built.outputs.actions == []


def test_a_course_offered_before_a_question_is_withdrawn_and_the_model_is_told():
    built = Built(PLANNED)

    built("propose_path", goals=["Machine learning"])
    told = built("give_choice", **WHICH)

    assert told["withdrawn"] == WITHDRAWN
    assert built.card_types() == [ChoiceCard]
    assert built.outputs.actions == []


def test_a_path_is_not_planned_for_a_turn_whose_question_waits():
    """Planning takes the budget and a while: it is not spent on a card that is never shown."""
    planner = FakePlanner()
    outputs = TurnOutputs()
    tools = {
        t.__name__: dspy.Tool(t)
        for t in tools_for(
            Turn(PLANNED, LEARNER_SAYS, workshop=workshop(planner), form_shown=True),
            outputs,
        )
    }

    called(tools["give_choice"], **WHICH)
    called(tools["propose_path"], goals=["Machine learning"])

    assert planner.asked == []


def test_a_question_with_no_offer_before_it_is_told_nothing_withdrawn():
    built = Built(PLANNED)

    told = built("give_choice", **WHICH)

    assert "withdrawn" not in told


def test_a_button_to_open_a_subject_stays_beside_a_question():
    built = Built(PLANNED)

    built("open_subject", subject="Mathematics")
    built("give_choice", **WHICH)

    assert [a.type for a in built.outputs.actions] == ["open_subject"]
    assert built.card_types() == [ChoiceCard]


def test_a_button_to_open_a_subject_after_a_question_is_not_refused():
    built = Built(PLANNED)

    built("give_choice", **WHICH)
    told = built("open_subject", subject="Mathematics")

    assert "error" not in told
    assert [a.type for a in built.outputs.actions] == ["open_subject"]


def test_rebuilding_the_plan_after_a_question_is_still_withdrawn():
    built = Built(PLANNED)

    built("rebuild_plan")
    built("give_choice", **WHICH)

    assert built.outputs.actions == []


@pytest.mark.parametrize("link_first", [True, False])
def test_a_button_to_open_a_subject_stays_beside_a_path_in_either_order(link_first):
    built = Built(PLANNED)
    calls = [
        ("open_subject", {"subject": "Mathematics"}),
        ("propose_path", {"goals": ["Machine learning"]}),
    ]

    for name, arguments in calls if link_first else reversed(calls):
        built(name, **arguments)

    assert [a.type for a in built.outputs.actions] == ["open_subject"]
    assert built.card_types() == [PathCard]


def test_rebuilding_the_plan_beside_a_path_is_withdrawn():
    built = Built(PLANNED)

    built("rebuild_plan")
    built("propose_path", goals=["Machine learning"])

    assert built.outputs.actions == []
    assert built.card_types() == [PathCard]


def test_the_form_takes_every_offer_away_links_too():
    actions = [
        OpenSubject(subject_slug="mathematics", subject="Mathematics"),
        RebuildPlan(),
    ]
    cards = [form_card(NEW)]

    withdrew, _ = withdraw_offers(actions, cards)

    assert withdrew
    assert actions == []
    assert [type(c) for c in cards] == [DetailsCard]


def test_a_question_takes_away_what_is_not_a_link():
    link = OpenSubject(subject_slug="mathematics", subject="Mathematics")
    actions = [link, RebuildPlan()]
    built = Built(PLANNED)
    built("give_choice", **WHICH)
    cards = list(built.outputs.cards)

    withdrew, _ = withdraw_offers(actions, cards)

    assert withdrew
    assert actions == [link]


def test_questions_to_practise_after_a_question_are_refused():
    built = Built(PLANNED)

    built("give_choice", **WHICH)
    told = built("give_practice", **PRACTICE)

    assert WAITING in told["error"]
    assert built.card_types() == [ChoiceCard]


def test_questions_to_practise_before_a_question_are_withdrawn():
    built = Built(PLANNED)

    built("give_practice", **PRACTICE)
    told = built("give_choice", **WHICH)

    assert told["withdrawn"] == WITHDRAWN
    assert built.card_types() == [ChoiceCard]


@pytest.mark.parametrize("first", ["practice", "choice"])
def test_the_answers_of_questions_that_are_not_shown_are_still_not_said(first):
    built = Built(PLANNED)
    calls = {
        "practice": lambda: built("give_practice", **PRACTICE),
        "choice": lambda: built("give_choice", **WHICH),
    }

    for name in (first, "choice" if first == "practice" else "practice"):
        calls[name]()
    gate = AnswerGate(built.outputs, ())

    sent = gate.feed("Think about it. The answer is 0.375. ") + gate.finish()

    assert not any(isinstance(c, PracticeCard) for c in built.outputs.cards)
    assert "0.375" not in sent


def test_a_second_question_joins_the_first_as_two_cards_always_have():
    built = Built(PLANNED)

    built("give_choice", **WHICH)
    built("give_choice", question="Which one?", options=["A", "B"])

    assert built.card_types() == [ChoiceCard, ChoiceCard]


def test_a_course_is_not_offered_before_the_class_is_known():
    built = Built(NEW)

    told = built("propose_path", goals=["Machine learning"])

    assert "ask_about_you" in told["error"]
    assert "propose the course" in told["error"]
    assert built.outputs.actions == []


def test_a_subject_is_not_added_before_the_class_is_known():
    built = Built(NEW)

    told = built("change_subjects", add=["Physics"])

    assert "ask_about_you" in told["error"]
    assert built.outputs.actions == []


def test_a_course_is_offered_in_the_message_that_saves_the_class():
    built = Built(NEW)

    built("set_details", class_name="SS 2", country="Nigeria")
    told = built("propose_path", goals=["Machine learning"])

    assert "error" not in told
    assert built.outputs.actions == [
        SetDetails(
            class_name="SS 2",
            country="Nigeria",
            course="",
            country_code="NG",
        ),
    ]
    assert built.card_types() == [PathCard]


def test_saving_only_the_country_does_not_open_the_way_to_a_course():
    built = Built(NEW)

    built("set_details", country="Nigeria")
    told = built("propose_path", goals=["Machine learning"])

    assert "ask_about_you" in told["error"]


def test_saving_the_class_and_adding_the_subject_are_one_message():
    built = Built(NEW)

    built("set_details", class_name="JSS 1", country="Nigeria")
    told = built("change_subjects", add=["Physics"])

    assert "error" not in told
    assert [a.type for a in built.outputs.actions] == [
        "set_details",
        "change_subjects",
    ]


def step(tool: str, **arguments) -> dict:
    return {"next_thought": tool, "next_tool_name": tool, "next_tool_args": arguments}


DONE = finish("")[0]


def say(answer: str) -> dict:
    return finish(answer)[1]


async def reply_to(
    context: LearnerContext,
    script: list[dict],
    memory: InMemoryConversationStore | None = None,
) -> TutorReply:
    _, model = stand_in(script)
    with model:
        items = [
            item
            async for item in Tutor(
                memory or InMemoryConversationStore(), FakePlanner()
            ).stream(
                "c",
                "Machine learning for students. I am in SS 2 in Nigeria",
                context,
                caller=Caller(None, keeping()),
            )
        ]
    assert isinstance(items[-1], TutorReply)
    return items[-1]


async def test_a_new_learner_naming_a_goal_is_asked_the_class_and_nothing_else():
    """The staging turn that showed the class card, a course and "ready" at once."""
    reply = await reply_to(
        NEW,
        [
            step("propose_path", goals=["Machine learning"]),
            step("ask_about_you"),
            DONE,
            say("Good choice. One thing first."),
        ],
    )

    assert [type(card) for card in reply.cards] == [DetailsCard]
    assert reply.actions == []


async def test_the_choice_wins_whichever_order_the_model_calls_in():
    reply = await reply_to(
        PLANNED,
        [
            step("give_choice", **WHICH),
            step("propose_path", goals=["Machine learning"]),
            DONE,
            say("Which do you mean?"),
        ],
    )

    assert [type(card) for card in reply.cards] == [ChoiceCard]
    assert reply.actions == []


async def test_the_class_said_after_the_form_saves_and_offers_the_course_in_one_reply():
    memory = InMemoryConversationStore()
    await memory.append(
        "c",
        Exchange(message="Hi", answer="First.", card=form_card(NEW).describe()),
    )
    reply = await reply_to(
        NEW,
        [
            step("set_details", class_name="SS 2", country="Nigeria"),
            step("propose_path", goals=["Machine learning"]),
            DONE,
            say("Thanks. Here is the path to machine learning."),
        ],
        memory,
    )

    assert [a.type for a in reply.actions] == ["set_details"]
    assert [type(card) for card in reply.cards] == [PathCard]
