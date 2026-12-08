"""The About you form asks a country and class, never a language, and asks a learner after school
what they study only when they have not already said what they want to learn. The model decides
that, and how much of the goal the learner knows reaches the path it plans."""

import json

import dspy
import pytest
from card_calls import details_arguments, form_answer, view_call
from stand_in import inputs, stand_in
from test_a2a import agent_app, turn
from test_native_tools import final_answer, model, text_reply, tool_call_reply
from test_tutor import finish
from workshops import FakePlanner, keeping

from app.agent.about_you import details_in, form_card, learner_with
from app.agent.cards import AboutYou, DetailsCard, PathCard
from app.agent.context import METADATA_KEY, LearnerContext
from app.agent.details_answer import ANSWER_DETAILS
from app.agent.memory import InMemoryConversationStore
from app.agent.reply import SetDetails, SetLanguage
from app.agent.toolkit import Turn, TurnOutputs, tools_for
from app.agent.tutor import Tutor, TutorReply
from app.caller import Caller
from app.education.stage import Stage, stage_of

NEW = LearnerContext(emptyPlan=True)
RUST = "I wanted to re-learn Rust and build a mini postgres clone"
PRESSED = "Continue"
NO_COURSE = {
    "appCalls": [view_call(ANSWER_DETAILS, details_arguments("NG", "Undergraduate"))]
}
EMPTY_PLAN = {METADATA_KEY: {"emptyPlan": True}}
UNDERGRADUATE = SetDetails(
    class_name="Undergraduate", country="Nigeria", course="", country_code="NG"
)


def tools(context: LearnerContext, message: str) -> tuple[dict, TurnOutputs]:
    outputs = TurnOutputs()
    built = tools_for(Turn(context, message), outputs)
    return {t.__name__: dspy.Tool(t) for t in built}, outputs


def form_from(**arguments) -> AboutYou:
    by_name, outputs = tools(NEW, RUST)
    by_name["ask_about_you"](**arguments)
    [card] = outputs.cards
    assert isinstance(card, DetailsCard)
    return card.tool_result.structured_content


# The form.


def test_a_learner_who_stated_a_goal_is_not_asked_what_they_study():
    assert form_from(goal_stated=True).asks_course is False


@pytest.mark.parametrize("arguments", [{}, {"goal_stated": False}])
def test_a_learner_with_no_goal_stated_is_asked_what_they_study(arguments):
    assert form_from(**arguments).asks_course is True


def test_the_form_card_asks_what_they_study_unless_told_otherwise():
    assert form_card(NEW).tool_result.structured_content.asks_course is True


@pytest.mark.parametrize(
    ("message", "asks_course"),
    [(RUST, False), ("Hi, I'm a university student", True)],
)
async def test_the_form_the_server_adds_follows_the_same_rule(message, asks_course):
    reply = await reply_to(NEW, FakePlanner(), [], message)

    [card] = reply.cards
    assert isinstance(card, DetailsCard)
    assert card.tool_result.structured_content.asks_course is asks_course


def test_the_form_asks_no_language():
    card = form_card(NEW)
    sent = card.tool_result.structured_content.model_dump(by_alias=True)

    assert {"language", "languages"}.isdisjoint(sent)
    assert sent["asksCourse"] is True
    assert card.tool_result.content[0].text.endswith("country and class.")


# The answer of a form that asked no course.


def test_an_answer_after_school_with_no_course_saves_the_level_alone():
    saved = details_in(form_answer("NG", "Undergraduate"), NEW)
    learner = learner_with(NEW, saved)

    assert saved == UNDERGRADUATE
    assert learner.grade_level == "Undergraduate student"
    assert stage_of(learner.grade_level).stage is Stage.AFTER_SCHOOL
    assert not learner.needs_class()
    assert "the course they study" not in learner.describe_learner()


def test_a_course_typed_with_nothing_left_of_it_is_refused_not_dropped():
    assert details_in(form_answer("NG", "Undergraduate", course="???"), NEW) is None


async def test_the_answer_through_the_chat_route_is_country_and_class_and_nothing_else():
    tutor = Tutor(InMemoryConversationStore(), FakePlanner())
    done, said = finish("Saved.")
    _, stand = stand_in([done, said])

    with stand:
        result = await turn(
            agent_app(tutor), PRESSED, metadata=EMPTY_PLAN, data=NO_COURSE
        )

    [data] = result["data"]
    assert data["actions"] == [
        {
            "type": "set_details",
            "className": "Undergraduate",
            "country": "Nigeria",
            "course": "",
            "countryCode": "NG",
        }
    ]


async def test_the_tutor_reads_the_answer_and_is_told_to_ask_how_much_they_know():
    tutor = Tutor(InMemoryConversationStore(), FakePlanner())
    done, said = finish("Saved.")
    lm, stand = stand_in([done, said])

    with stand:
        await turn(agent_app(tutor), PRESSED, metadata=EMPTY_PLAN, data=NO_COURSE)

    told = inputs(lm, 0)["app"]
    assert "They answered the About you form: Nigeria, Undergraduate." in told
    assert "ask how much of it they know first" in told


# A language mentioned in the chat.


def test_a_language_mentioned_with_the_goal_is_the_courses_and_the_form_asks_none():
    message = "Teach me Rust in Yoruba"
    by_name, outputs = tools(NEW, message)

    by_name["set_language"](language="Yoruba", said="Teach me Rust in Yoruba")
    by_name["ask_about_you"](goal_stated=True)

    assert outputs.actions == [SetLanguage(language="Yoruba", language_code="yo")]
    [card] = outputs.cards
    sent = card.tool_result.structured_content.model_dump(by_alias=True)
    assert {"language", "languages"}.isdisjoint(sent)


async def test_after_the_form_a_path_is_planned_in_the_language_the_plan_keeps():
    planner = FakePlanner()
    languages: list[str] = []
    original = planner.plan_path

    async def plan_path(country, language, grade_level, goal, revision=None, known=""):
        languages.append(language)
        return await original(country, language, grade_level, goal, revision, known)

    planner.plan_path = plan_path
    asked_in_yoruba = NEW.model_copy(update={"language": "Yoruba"})
    reply = await reply_to(
        asked_in_yoruba,
        planner,
        [step("propose_path", goals=["Rust"], known="New to it")],
        PRESSED,
        form_answer("NG", "Undergraduate"),
    )

    assert languages == ["Yoruba"]
    assert reply.actions == [UNDERGRADUATE]


# The tools as the model sees and calls them.


def step(tool: str, **arguments) -> dict:
    return {"next_thought": tool, "next_tool_name": tool, "next_tool_args": arguments}


async def reply_to(
    context: LearnerContext,
    planner: FakePlanner,
    steps: list[dict],
    message: str,
    calls: list | None = None,
) -> TutorReply:
    done, said = finish("Here it is.")
    _, stand = stand_in([*steps, done, said])
    with stand:
        items = [
            item
            async for item in Tutor(InMemoryConversationStore(), planner).stream(
                "c", message, context, calls, caller=Caller(None, keeping())
            )
        ]
    assert isinstance(items[-1], TutorReply)
    return items[-1]


async def test_what_the_learner_knows_of_the_goal_reaches_the_planner():
    planner = FakePlanner()
    known_context = NEW.model_copy(
        update={"empty_plan": False, "grade_level": "Undergraduate student"}
    )

    reply = await reply_to(
        known_context,
        planner,
        [step("propose_path", goals=["Rust"], known="Used to know it, rusty")],
        "Used to know it, rusty",
    )

    assert [type(card) for card in reply.cards] == [PathCard]
    assert planner.known == ["Used to know it, rusty"]


def _call(name: str, arguments: dict) -> dict:
    return {
        "id": f"call_{name}",
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(arguments)},
    }


async def native_turn(context: LearnerContext, message: str, call: dict):
    lm, asked = model(
        tool_call_reply(call), text_reply("done"), final_answer(), llm_native_tools=True
    )
    with dspy.context(lm=lm):
        tutor = Tutor(InMemoryConversationStore(), FakePlanner())
        items = [
            item
            async for item in tutor.stream(
                "c1", message, context, caller=Caller(None, keeping())
            )
        ]
    return items[-1], {tool["function"]["name"]: tool for tool in asked[0]["tools"]}


async def test_the_model_sees_goal_stated_as_an_optional_flag_and_its_call_drops_the_course():
    reply, sent = await native_turn(
        NEW, RUST, _call("ask_about_you", {"goal_stated": True})
    )

    parameters = sent["ask_about_you"]["function"]["parameters"]
    assert parameters["required"] == []
    assert set(parameters["properties"]) == {
        "country",
        "class_name",
        "stage",
        "goal_stated",
    }
    assert "boolean" in json.dumps(parameters["properties"]["goal_stated"])
    [card] = reply.cards
    assert card.tool_result.structured_content.asks_course is False


async def test_the_model_sees_known_as_an_optional_argument_of_propose_path():
    planner_context = NEW.model_copy(
        update={"empty_plan": False, "grade_level": "Undergraduate student"}
    )

    reply, sent = await native_turn(
        planner_context,
        "Comfortable with it",
        _call("propose_path", {"goals": ["Rust"], "known": "Comfortable with it"}),
    )

    parameters = sent["propose_path"]["function"]["parameters"]
    assert "known" in parameters["properties"]
    assert "known" not in parameters.get("required", [])
    assert [type(card) for card in reply.cards] == [PathCard]
