"""The tools a card's view calls with the learner's answer, called through the MCP endpoint as a
host calls them. The arguments are the ones the views send and the web reads back
(tests/fixtures/details-answers.json and path-answers.json)."""

import json
from pathlib import Path

import pytest
from mcp_client import connected, http_to, mcp_app

from app.agent.details_answer import NO_COURSE, NOT_A_COUNTRY, NOT_A_LANGUAGE
from app.agent.path_answer import NOTHING_CHOSEN, PathAnswer

FIXTURES = Path(__file__).parents[3] / "tests/fixtures"
DETAILS = json.loads((FIXTURES / "details-answers.json").read_text())
PATHS = json.loads((FIXTURES / "path-answers.json").read_text())


@pytest.fixture
def app(tmp_path):
    return mcp_app(tmp_path)


async def test_both_are_offered_to_the_views_alone_with_the_fields_they_need(app):
    async with connected(app) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}

    details, path = tools["answer_details"], tools["answer_path"]
    assert details.meta == {"ui": {"visibility": ["app"]}}
    assert path.meta == {"ui": {"visibility": ["app"]}}
    assert details.input_schema["required"] == ["country", "className"]
    assert set(details.input_schema["properties"]) == {
        "country",
        "className",
        "course",
        "language",
        "startedOn",
    }
    assert path.input_schema["required"] == ["courses"]


@pytest.mark.parametrize(
    "answer", DETAILS["answers"], ids=lambda a: json.dumps(a["arguments"])
)
async def test_the_form_shows_the_answer_the_server_checked(app, answer):
    async with connected(app) as client:
        result = await client.call_tool("answer_details", answer["arguments"])

    assert not result.is_error
    assert result.structured_content == answer["answered"]
    assert result.content[0].text.startswith("They answered the About you form:")


@pytest.mark.parametrize("arguments", DETAILS["refused"], ids=json.dumps)
async def test_an_answer_the_catalogue_does_not_hold_is_refused(app, arguments):
    async with connected(app) as client:
        result = await client.call_tool("answer_details", arguments)

    assert result.is_error
    assert result.structured_content is None


async def test_the_refusal_says_what_to_change(app):
    async with connected(app) as client:
        country = await client.call_tool("answer_details", DETAILS["refused"][0])
        course = await client.call_tool("answer_details", DETAILS["refused"][2])

        language = await client.call_tool("answer_details", DETAILS["refused"][4])

    assert country.content[0].text == NOT_A_COUNTRY
    assert course.content[0].text == NO_COURSE
    assert language.content[0].text == NOT_A_LANGUAGE


def answer_in(code: str, name: str, started_on: str) -> dict:
    return {
        "country": "NG",
        "className": "SS 3",
        "language": {"code": code, "name": name},
        "startedOn": started_on,
    }


@pytest.mark.parametrize(
    ("learner", "arguments", "saved"),
    [
        # The plan's own language, which the form offers beside the lesson languages.
        ({"planLanguage": "Spanish"}, answer_in("es", "Spanish", "en"), "es"),
        # The device's locale, which lessons cannot be asked in, passed through as the start.
        ({"formLanguage": "Swahili"}, answer_in("sw", "Swahili", "sw"), "sw"),
        # The learner's saved language picked back after a language was asked for in the chat.
        (
            {"formLanguage": "Yoruba", "planLanguage": "French"},
            answer_in("fr", "French", "yo"),
            "fr",
        ),
    ],
    ids=["plan-language", "device-locale", "saved-language-picked-back"],
)
async def test_a_language_the_learners_form_offered_is_taken_with_their_context(
    app, learner, arguments, saved
):
    async with connected(app) as client:
        result = await client.call_tool(
            "answer_details", arguments, meta={"learner": learner}
        )

    assert not result.is_error, result.content[0].text
    assert result.structured_content["language"] == saved


async def test_a_language_the_learners_form_never_offered_is_refused_with_their_context(
    app,
):
    async with connected(app) as client:
        crafted = await client.call_tool(
            "answer_details",
            answer_in("de", "German", "en"),
            meta={"learner": {"planLanguage": "Spanish"}},
        )
        without = await client.call_tool(
            "answer_details", answer_in("es", "Spanish", "en")
        )

    assert crafted.is_error and crafted.content[0].text == NOT_A_LANGUAGE
    assert without.is_error and without.content[0].text == NOT_A_LANGUAGE


@pytest.mark.parametrize(
    "arguments",
    [
        {"country": "Nigeria", "className": "SS 3"},
        {"country": "NG"},
        {"country": "NG", "className": "SS 3", "language": "yo"},
        {"country": "NG", "className": "x" * 500},
        {
            "country": "NG",
            "className": "SS 3",
            "language": {"code": "y" * 40, "name": "Y"},
        },
        {
            "country": "NG",
            "className": "SS 3",
            "language": {"code": "yo", "name": "Y" * 81},
        },
        {"country": "NG", "className": "SS 3", "startedOn": "s" * 40},
    ],
    ids=[
        "country-by-name",
        "no-class",
        "language-as-text",
        "class-too-long",
        "language-code-too-long",
        "language-name-too-long",
        "started-on-too-long",
    ],
)
async def test_arguments_of_the_wrong_shape_are_a_tool_error(app, arguments):
    async with connected(app) as client:
        result = await client.call_tool("answer_details", arguments)

    assert result.is_error
    assert result.content[0].text.startswith("Invalid arguments for answer_details")


@pytest.mark.parametrize("answer", PATHS["answers"], ids=lambda a: a["name"])
async def test_the_topics_a_path_card_kept_are_accepted(app, answer):
    async with connected(app) as client:
        result = await client.call_tool("answer_path", answer["arguments"])

    assert not result.is_error
    assert result.content[0].text.startswith("They chose on the path card:")


async def test_a_path_answer_with_no_topic_left_is_refused(app):
    blank = {"courses": [{"subject": "Chess", "steps": [{"title": " \u0000 "}]}]}

    async with connected(app) as client:
        result = await client.call_tool("answer_path", blank)
        empty = await client.call_tool("answer_path", {"courses": []})

    assert result.is_error and result.content[0].text == NOTHING_CHOSEN
    assert empty.is_error and empty.content[0].text == NOTHING_CHOSEN


@pytest.mark.parametrize("answer", PATHS["answers"], ids=lambda a: a["name"])
def test_the_views_arguments_are_the_answer_the_server_reads(answer):
    courses = PathAnswer.model_validate(answer["arguments"]).courses

    assert [course.subject for course in courses] == [
        path["subject"]
        for at, path in enumerate(answer["paths"])
        if any(
            f"{at}:{step}" not in answer["off"] for step in range(len(path["steps"]))
        )
    ]


@pytest.mark.parametrize("name", ["answer_details", "answer_path"])
async def test_no_answer_is_taken_without_a_session(app, name):
    call = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": name, "arguments": DETAILS["answers"][0]["arguments"]},
    }

    async with http_to(app, authorized=False) as http:
        signed_out = await http.post("/mcp", json=call)
        public = (await http.post("/mcp/public", json=call)).json()

    assert signed_out.status_code == 401
    assert public["error"]["message"] == f"Unknown tool: {name}"
