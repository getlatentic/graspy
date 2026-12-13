"""Which country the About you form starts on for the class a learner named. The plan's country is
never overridden; the model's country wins when the learner's words name it too; else the country of
their connection wins when its schools have the class; else the model's choice of the country whose
schools use the class name ("SS3" is Nigerian) counts. Only when the model passed no country does the
one country named in the class's own message place it, and else the class is sent back once for a
country. A country in the learner's words never overrides one the model passed or a connection whose
schools have the class. What the server cannot place, it tells the model, and the form starts on the
connection's country with no class ticked."""

import dspy
import pytest

from app.agent.about_you import form_for
from app.agent.context import LearnerContext
from app.agent.form_start import name_for_form
from app.agent.toolkit import Turn, TurnOutputs, tools_for

IN_SLOVAKIA = LearnerContext(emptyPlan=True, edgeCountry="SK")
IN_KENYA = LearnerContext(emptyPlan=True, edgeCountry="KE")
IN_BRITAIN = LearnerContext(emptyPlan=True, edgeCountry="GB")
GRADE_7 = "I am in Grade 7, help with fractions"
SS3_RUST = "I will like to learn about rust - but give me an SS3 version"


def tool_in(context: LearnerContext, message: str, earlier: tuple[str, ...] = ()):
    """The ask_about_you tool of a turn whose message is `message`, after the learner's `earlier`
    messages, and what the turn shows."""
    outputs = TurnOutputs()
    turn = Turn(context, message, earlier_messages=earlier)
    tool = next(t for t in tools_for(turn, outputs) if t.__name__ == "ask_about_you")
    return dspy.Tool(tool), outputs


def ask(context: LearnerContext, message: str, **arguments):
    """The ask_about_you call the model makes in a turn whose message is `message`: what the model
    reads back, and the form the learner is shown."""
    tool, outputs = tool_in(context, message)
    told = tool(**arguments)
    [card] = outputs.cards
    return told, card.tool_result.structured_content


def ask_saved(context: LearnerContext, message: str, **arguments):
    """The ask_about_you call when the learner's words are clear: what the model reads back, and the
    details saved with no form shown."""
    tool, outputs = tool_in(context, message)
    told = tool(**arguments)
    assert outputs.cards == []
    [saved] = outputs.actions
    return told, saved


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
        "ticked, for the learner to confirm or change."
    )


def test_the_connections_country_beats_the_models_guess_when_it_has_the_class():
    tool, outputs = tool_in(IN_KENYA, GRADE_7)

    told = tool(class_name="Grade 7", country="United States")

    [card] = outputs.cards
    form = card.tool_result.structured_content
    assert (form.country, form.class_name) == ("KE", "Grade 7")
    assert told["not_placed"] == (
        "Grade 7 is a class of Kenya, where they connect from, so the form starts on Kenya "
        "with Grade 7 ticked, for the learner to confirm or change."
    )


def test_a_class_the_connections_country_has_is_ticked_with_no_send_back():
    tool, outputs = tool_in(IN_KENYA, GRADE_7)

    told = tool(class_name="Grade 7")

    [card] = outputs.cards
    form = card.tool_result.structured_content
    assert (form.country, form.class_name) == ("KE", "Grade 7")
    assert set(told) == {"done"}


def test_a_class_the_connections_country_lacks_is_sent_back_and_the_models_country_counts():
    tool, outputs = tool_in(IN_KENYA, "I'm in SS 3, teach me physics")

    first = tool(class_name="SS 3")
    assert outputs.cards == []
    assert "Call ask_about_you again" in first["error"]

    told = tool(class_name="SS 3", country="Nigeria")
    [card] = outputs.cards
    form = card.tool_result.structured_content
    assert (form.country, form.class_name) == ("NG", "SS 3")
    assert set(told) == {"done"}


@pytest.mark.parametrize(
    ("message", "country", "start"),
    [
        ("I live in Ghana, I'm in Grade 7", "Ghana", ("GH", None)),
    ],
)
def test_the_models_country_wins_when_the_learners_words_name_it(
    message, country, start
):
    told, form = ask(IN_KENYA, message, class_name="Grade 7", country=country)

    assert (form.country, form.class_name) == start
    assert "error" not in told


def test_a_country_and_class_the_learner_named_are_saved_with_no_form():
    told, saved = ask_saved(
        IN_KENYA,
        "I live in Canada, I'm in Grade 7",
        class_name="Grade 7",
        country="Canada",
    )

    assert (saved.country_code, saved.class_name) == ("CA", "Grade 7")
    assert "saving" in told["done"]


@pytest.mark.parametrize(
    ("message", "country"),
    [
        ("I live in Ghana, I'm in Grade 7", None),
        ("I live in Ghana, I'm in Grade 7", "Nigeria"),
        ("Teach me about Japan, I'm in Grade 7", None),
        ("My friend lives in Canada, I'm in Grade 7", None),
        ("My name is Chad, Grade 7", None),
    ],
)
def test_a_country_in_the_learners_words_never_overrides_a_connection_with_the_class(
    message, country
):
    told, form = ask(IN_KENYA, message, class_name="Grade 7", country=country)

    assert (form.country, form.class_name) == ("KE", "Grade 7")
    assert "error" not in told


@pytest.mark.parametrize(
    ("earlier", "message"),
    [(("I live in France",), "I'm in Year 9"), ((), "I'm Jordan, Year 9")],
)
def test_a_country_in_passing_leaves_the_connection_with_the_class(earlier, message):
    tool, outputs = tool_in(IN_BRITAIN, message, earlier)

    told = tool(class_name="Year 9")

    [card] = outputs.cards
    form = card.tool_result.structured_content
    assert (form.country, form.class_name) == ("GB", "Year 9")
    assert set(told) == {"done"}


def test_a_country_in_an_earlier_message_does_not_place_a_class_the_connection_lacks():
    tool, outputs = tool_in(IN_KENYA, "I'm in Year 9", ("I live in France",))

    told = tool(class_name="Year 9")

    assert outputs.cards == []
    assert "Call ask_about_you again" in told["error"]


def test_a_class_with_no_country_is_placed_by_the_one_country_named_with_it():
    told, saved = ask_saved(IN_KENYA, "I'm in SS 3 in Nigeria", class_name="SS 3")

    assert (saved.country_code, saved.class_name) == ("NG", "SS 3")
    assert set(told) == {"done"}


def test_a_country_named_with_the_class_never_overrides_the_one_the_model_passed():
    told, form = ask(
        IN_KENYA, "I'm in SS 3 in Nigeria", class_name="SS 3", country="Sierra Leone"
    )

    assert (form.country, form.class_name) == ("SL", "SSS 3")
    assert set(told) == {"done"}


def test_a_country_named_with_a_class_it_lacks_does_not_skip_the_send_back():
    tool, outputs = tool_in(IN_KENYA, "I visited Ghana, I'm in SS 3")

    first = tool(class_name="SS 3")
    assert outputs.cards == []
    assert "Call ask_about_you again" in first["error"]

    told = tool(class_name="SS 3", country="Nigeria")
    [card] = outputs.cards
    form = card.tool_result.structured_content
    assert (form.country, form.class_name) == ("NG", "SS 3")
    assert set(told) == {"done"}


def test_the_model_is_told_of_the_country_named_with_the_class_when_its_own_is_unknown():
    told, form = ask(
        IN_SLOVAKIA, "I'm in SS 3 in Ghana", class_name="SS 3", country="Naija"
    )

    assert (form.country, form.class_name) == ("SK", None)
    assert told["not_placed"].startswith(
        "The app has no country named Naija; their message names Ghana, so the form"
    )


def test_words_naming_several_countries_fix_none_and_the_connection_places_the_class():
    _told, form = ask(
        IN_KENYA,
        "I moved from Ghana to Nigeria, I'm in Grade 7",
        class_name="Grade 7",
    )

    assert (form.country, form.class_name) == ("KE", "Grade 7")


def test_an_unknown_plan_country_is_no_plan_country():
    unknown = LearnerContext(emptyPlan=True, countryCode="ZZ", edgeCountry="KE")
    tool, outputs = tool_in(unknown, GRADE_7)

    told = tool(class_name="Grade 7")

    [card] = outputs.cards
    form = card.tool_result.structured_content
    assert (form.country, form.class_name) == ("KE", "Grade 7")
    assert "error" not in told


def test_a_country_the_learner_named_wins_over_the_connection():
    told, form = ask(
        IN_KENYA,
        "I live in Ghana, I'm in Grade 7",
        class_name="Grade 7",
        country="Ghana",
    )

    assert form.country == "GH"
    assert "error" not in told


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
    tool, outputs = tool_in(IN_SLOVAKIA, SS3_RUST)

    first = tool(class_name="SS3")
    assert outputs.cards == []
    assert first["error"].startswith(
        "SS3 came with no country, and the form starts on its country. Call ask_about_you "
        "again with the country whose schools use the class name SS3"
    )

    again = tool(class_name="SS3")
    [card] = outputs.cards
    form = card.tool_result.structured_content
    assert (form.country, form.class_name) == ("SK", None)
    assert again["not_placed"].startswith(
        "SS3 came with no country, so the form starts on"
    )


def test_the_plans_country_ticks_a_class_of_its_own_with_no_send_back():
    planned = LearnerContext(emptyPlan=True, countryCode="NG", edgeCountry="SK")

    told, saved = ask_saved(
        planned, "I'm in JSS 2", class_name="JSS 2", country="Ghana"
    )

    assert (saved.country_code, saved.class_name) == ("NG", "JSS 2")
    assert set(told) == {"done"}


def test_the_plans_country_lacking_the_class_is_said_plainly():
    planned = LearnerContext(emptyPlan=True, countryCode="NG", edgeCountry="SK")

    told, form = ask(planned, "I'm in Grade 7", class_name="Grade 7")

    assert (form.country, form.class_name) == ("NG", None)
    assert told["not_placed"].startswith("Grade 7 is not a class of Nigeria")


@pytest.mark.parametrize(
    "said",
    [
        "Undergraduate",
        "graduate",
        "Undergraduate student",
        "postgraduate",
        "university",
    ],
)
def test_what_is_no_school_class_is_never_sent_back(said):
    told, form = ask(
        IN_SLOVAKIA, f"I'm a {said} student, teach me Rust", class_name=said
    )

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


@pytest.mark.parametrize(
    ("message", "arguments", "asks"),
    [
        (
            "I am in Grade 7",
            {"class_name": "Grade 7", "country": "Slovakia"},
            (True, False),
        ),
        ("I live in Nigeria", {"country": "Nigeria"}, (False, True)),
        ("Teach me fractions", {}, (True, True)),
    ],
)
def test_the_form_asks_only_what_the_learner_did_not_say(message, arguments, asks):
    _, form = ask(IN_KENYA, message, **arguments)

    assert (form.asks_country, form.asks_class) == asks
