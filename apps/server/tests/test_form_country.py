"""The model decides which country the About you form starts on: the one the learner named, else the
one whose schools use the class name they said ("SS3" is Nigerian). The server resolves the name it
passes and ticks the class only when that country has it; what it cannot place, it tells the model,
and the form starts on the connection's country with no class ticked."""

import dspy
import pytest

from app.agent.about_you import form_for
from app.agent.context import LearnerContext
from app.agent.details import name_for_form
from app.agent.toolkit import Turn, TurnOutputs, tools_for

IN_SLOVAKIA = LearnerContext(emptyPlan=True, edgeCountry="SK")
SS3_RUST = "I will like to learn about rust - but give me an SS3 version"


def ask(context: LearnerContext, message: str, **arguments):
    """The ask_about_you call the model makes in a turn whose message is `message`: what the model
    reads back, and the form the learner is shown."""
    outputs = TurnOutputs()
    tool = next(
        t
        for t in tools_for(Turn(context, message), outputs)
        if t.__name__ == "ask_about_you"
    )
    told = dspy.Tool(tool)(**arguments)
    [card] = outputs.cards
    return told, card.tool_result.structured_content


def test_a_class_name_with_the_country_its_schools_use_ticks_the_class():
    named = name_for_form("SS3", "Nigeria", (SS3_RUST,))

    assert (named.country_code, named.class_name, named.class_said) == (
        "NG",
        "SS 3",
        True,
    )
    assert named.unplaced == ""
    form = form_for(IN_SLOVAKIA, named)
    assert (form.country, form.class_name) == ("NG", "SS 3")


def test_sierra_leone_is_as_good_a_guess_for_ss3():
    form = form_for(IN_SLOVAKIA, name_for_form("SS3", "Sierra Leone", (SS3_RUST,)))

    assert (form.country, form.class_name) == ("SL", "SSS 3")


def test_the_ss3_learner_is_shown_nigeria_with_ss3_ticked_and_no_course_question():
    told, form = ask(
        IN_SLOVAKIA, SS3_RUST, country="Nigeria", class_name="SS3", goal_stated=True
    )

    assert (form.country, form.class_name, form.asks_course) == ("NG", "SS 3", False)
    assert set(told) == {"done"}


def test_a_country_that_does_not_have_the_class_is_dropped_and_the_model_told():
    named = name_for_form("SS3", "Slovakia", (SS3_RUST,))
    told, form = ask(IN_SLOVAKIA, SS3_RUST, country="Slovakia", class_name="SS3")

    assert (named.country_code, named.class_name) == (None, None)
    assert (form.country, form.class_name) == ("SK", None)
    assert told["not_placed"] == (
        "SS3 is not a class of Slovakia, so the form starts on Slovakia with no class "
        "ticked, for the learner to choose theirs."
    )


def test_a_wrong_guess_falls_back_to_the_connections_country_not_the_guess():
    edge_ng = LearnerContext(emptyPlan=True, edgeCountry="NG")

    told, form = ask(edge_ng, "I'm in Grade 7", country="Slovakia", class_name="JSS 2")

    assert (form.country, form.class_name) == ("NG", None)
    assert "JSS 2 is not a class of Slovakia" in told["not_placed"]


def test_a_country_the_learner_named_stays_though_it_lacks_the_class():
    told, form = ask(
        IN_SLOVAKIA, "I'm in Ghana, SS3", country="Ghana", class_name="SS3"
    )

    assert (form.country, form.class_name) == ("GH", None)
    assert "so the form starts on Ghana with no class ticked" in told["not_placed"]


def test_a_country_name_the_app_cannot_resolve_is_told_and_the_connection_stands():
    told, form = ask(IN_SLOVAKIA, SS3_RUST, country="Naija", class_name="SS3")

    assert (form.country, form.class_name) == ("SK", None)
    assert told["not_placed"].startswith(
        "The app has no country named Naija, so the form"
    )


def test_a_class_with_no_country_is_sent_back_once_for_the_country_its_schools_use():
    outputs = TurnOutputs()
    tool = next(
        t
        for t in tools_for(Turn(IN_SLOVAKIA, SS3_RUST), outputs)
        if t.__name__ == "ask_about_you"
    )

    first = dspy.Tool(tool)(class_name="SS3")
    assert outputs.cards == []
    assert first["error"].startswith(
        "SS3 came with no country, and the form starts on its country. Call ask_about_you "
        "again with the country whose schools use the class name SS3"
    )

    again = dspy.Tool(tool)(class_name="SS3")
    [card] = outputs.cards
    form = card.tool_result.structured_content
    assert (form.country, form.class_name) == ("SK", None)
    assert again["not_placed"].startswith(
        "SS3 came with no country, so the form starts on"
    )


def test_a_class_with_no_country_is_not_sent_back_when_the_plan_holds_the_country():
    planned = LearnerContext(emptyPlan=True, countryCode="NG", edgeCountry="SK")

    told, form = ask(planned, "I'm in JSS 2", class_name="JSS 2")

    assert form.country == "NG"
    assert "error" not in told


@pytest.mark.parametrize("level", ["Undergraduate", "graduate"])
def test_a_level_after_school_needs_no_country(level):
    told, form = ask(IN_SLOVAKIA, f"I'm a {level}, teach me Rust", class_name=level)

    assert form.country == "SK"
    assert set(told) == {"done"}


def test_a_learner_with_nothing_said_of_school_gets_the_connections_country_and_plain_told():
    told, form = ask(IN_SLOVAKIA, "Teach me Rust", goal_stated=True)

    assert (form.country, form.class_name) == ("SK", None)
    assert set(told) == {"done"}


def test_a_class_the_model_inferred_from_nothing_the_learner_typed_is_not_ticked():
    told, form = ask(IN_SLOVAKIA, "Teach me Rust", country="Nigeria", class_name="SS 3")

    assert (form.country, form.class_name) == ("NG", None)
    assert set(told) == {"done"}


@pytest.mark.parametrize("typed", ["give me an SS 3 version", "give me an ss3 version"])
def test_a_class_typed_spaced_or_not_is_ticked(typed):
    form = form_for(IN_SLOVAKIA, name_for_form("SS 3", "Nigeria", (typed,)))

    assert form.class_name == "SS 3"


def test_the_model_reads_that_the_country_may_come_from_the_class_name():
    tool = next(
        t
        for t in tools_for(Turn(IN_SLOVAKIA, SS3_RUST), TurnOutputs())
        if t.__name__ == "ask_about_you"
    )
    schema = dspy.Tool(tool).format_as_litellm_function_call()["function"]
    read = " ".join(schema["description"].split())

    assert (
        "for a class named with no country, the country that class name belongs to. The form "
        "starts on the country and class you pass"
    ) in read
    assert (
        'class_name: The class they named, as they said it, e.g. "JSS 2", also one whose level '
        'they ask for, as in "explain it at Grade 5 level". Leave out if they did not. '
        'country: Their country by its English name, e.g. "Nigeria", never an abbreviation: the '
        "one they named, else the one their class name comes from, which you always pass with a "
        'class (for "I\'m in SHS 2": class_name "SHS 2", country "Ghana"); for a class name '
        "of several countries, the likelier one. Leave out only if they named neither."
    ) in read
    properties = schema["parameters"]["properties"]
    assert list(properties)[:2] == ["class_name", "country"]
    assert set(properties["country"]) == {"anyOf", "default"}
