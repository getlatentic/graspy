"""Whole tutor turns after the About you form was shown: what the learner's words and form answer
let `set_details` save, across messages, with the learner's text given apart from the tool's arguments."""

from stand_in import stand_in
from test_one_decision import DONE, say, step
from workshops import FakePlanner, keeping

from app.agent.about_you import form_card
from app.agent.context import LearnerContext
from app.agent.memory import Exchange, InMemoryConversationStore
from app.agent.reply import SetDetails
from app.agent.tutor import Tutor, TutorReply
from app.caller import Caller

NEW = LearnerContext(emptyPlan=True)
COUNTRY_ONLY = LearnerContext(emptyPlan=True, countryCode="NG", country="Nigeria")
EDGE_NG = LearnerContext(emptyPlan=True, edgeCountry="NG")
FORM_ANSWER = "Country: Nigeria (NG). Class: Undergraduate."
FORM = form_card(NEW).describe()


async def conversation(
    context: LearnerContext,
    earlier: list[Exchange],
    message: str,
    script: list[dict],
) -> TutorReply:
    memory = InMemoryConversationStore()
    for exchange in earlier:
        await memory.append("c", exchange)
    _, model = stand_in(script)
    with model:
        items = [
            item
            async for item in Tutor(memory, FakePlanner()).stream(
                "c", message, context, caller=Caller(None, keeping())
            )
        ]
    assert isinstance(items[-1], TutorReply)
    return items[-1]


def shown(message: str = "Machine learning") -> Exchange:
    return Exchange(message=message, answer="First.", card=FORM)


def saved(reply: TutorReply) -> list[SetDetails]:
    return [a for a in reply.actions if isinstance(a, SetDetails)]


async def test_the_course_typed_after_an_undergraduate_form_answer_is_saved():
    earlier = [shown(), Exchange(message=FORM_ANSWER, answer="What do you study?")]

    reply = await conversation(
        COUNTRY_ONLY,
        earlier,
        "Accounting",
        [step("set_details", course="Accounting"), DONE, say("Accounting, noted.")],
    )

    assert saved(reply) == [
        SetDetails(
            class_name="Undergraduate",
            country="Nigeria",
            course="Accounting",
            country_code="NG",
        )
    ]


async def test_a_form_ignored_then_a_class_with_the_connections_country_is_saved():
    reply = await conversation(
        EDGE_NG,
        [shown()],
        "I'm in JSS 2",
        [step("set_details", class_name="JSS 2"), DONE, say("JSS 2, noted.")],
    )

    assert saved(reply) == [
        SetDetails(class_name="JSS 2", country="Nigeria", course="", country_code="NG")
    ]


async def test_a_country_and_a_class_in_two_messages_are_saved():
    earlier = [shown(), Exchange(message="I live in Nigeria", answer="Which class?")]

    reply = await conversation(
        NEW,
        earlier,
        "I am in SS 1",
        [
            step("set_details", class_name="SS 1", country="Nigeria"),
            DONE,
            say("Noted."),
        ],
    )

    assert [(a.class_name, a.country_code) for a in saved(reply)] == [("SS 1", "NG")]


async def test_a_class_after_a_country_only_plan_is_saved_with_that_country():
    reply = await conversation(
        COUNTRY_ONLY,
        [shown()],
        "I'm in SS 1",
        [step("set_details", class_name="SS 1"), DONE, say("Noted.")],
    )

    assert [(a.class_name, a.country_code) for a in saved(reply)] == [("SS 1", "NG")]


async def test_a_turn_a_safety_stop_took_the_form_from_does_not_count_as_a_form_shown():
    earlier = [Exchange(message="Machine learning", answer="")]

    reply = await conversation(
        EDGE_NG,
        earlier,
        "I'm in JSS 2",
        [step("set_details", class_name="JSS 2"), DONE, say("Noted.")],
    )

    assert saved(reply) == []


async def test_what_the_learner_never_said_is_not_saved_after_a_shown_form():
    reply = await conversation(
        EDGE_NG,
        [shown()],
        "teach me fractions",
        [step("set_details", class_name="JSS 2"), DONE, say("Which class are you in?")],
    )

    assert saved(reply) == []


async def test_a_country_worded_as_its_people_is_refused_then_saved_once_its_name_is_said():
    spent = EDGE_NG.model_copy(update={"forms_due": False})
    earlier = [shown(), Exchange(message="hi", answer="Which class?", forms=2)]
    refused = await conversation(
        spent,
        earlier,
        "I'm Ghanaian, JHS 3",
        [
            step("set_details", class_name="JHS 3", country="Ghana"),
            DONE,
            say("Which country are you in?"),
        ],
    )
    earlier += [
        Exchange(message="I'm Ghanaian, JHS 3", answer="Which country are you in?")
    ]

    said = await conversation(
        spent,
        earlier,
        "Ghana",
        [
            step("set_details", class_name="JHS 3", country="Ghana"),
            DONE,
            say("Noted."),
        ],
    )

    assert saved(refused) == []
    assert [(a.class_name, a.country_code) for a in saved(said)] == [("JHS 3", "GH")]
