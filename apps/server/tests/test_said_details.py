"""The two tools that take what the learner said: `ask_about_you` shows the form starting on it and
saves nothing, `set_details` saves what their words answer once the form has been shown. The
learner's messages are given apart from the tool's arguments, so a call passes only when the
words are there."""

import dspy
import pytest

from app.agent.context import LearnerContext
from app.agent.reply import SetDetails
from app.agent.toolkit import Turn, TurnOutputs, tools_for

NEW = LearnerContext(emptyPlan=True)
EDGE_NG = LearnerContext(emptyPlan=True, edgeCountry="NG")
EDGE_SK = LearnerContext(emptyPlan=True, edgeCountry="SK")
COUNTRY_ONLY = LearnerContext(emptyPlan=True, countryCode="NG", country="Nigeria")
SS_1 = SetDetails(class_name="SS 1", country="Nigeria", course="", country_code="NG")
SAID = "I am in SS 1 in Nigeria and want to learn AI"


def run(
    name: str,
    context: LearnerContext = NEW,
    messages: tuple[str, ...] = (SAID,),
    form_shown: bool = True,
    **arguments,
):
    """A call of the tool in a turn whose last message is `messages[-1]`."""
    outputs = TurnOutputs()
    turn = Turn(
        context,
        messages[-1],
        earlier_messages=messages[:-1],
        form_shown=form_shown,
    )
    tool = next(t for t in tools_for(turn, outputs) if t.__name__ == name)
    return dspy.Tool(tool)(**arguments), outputs


def form_of(outputs: TurnOutputs):
    return outputs.cards[0].tool_result.structured_content


# set_details: what the learner's words answer.


def test_a_country_and_class_in_the_learners_words_are_saved_and_said_back():
    told, outputs = run("set_details", country="Nigeria", class_name="SS 1")

    assert outputs.actions == [SS_1]
    assert "Nigeria, SS 1" in told["done"] and "You page" in told["done"]


def test_nothing_is_saved_before_the_form_has_been_shown():
    told, outputs = run(
        "set_details", form_shown=False, country="Nigeria", class_name="SS 1"
    )

    assert "ask_about_you" in told["error"]
    assert outputs.actions == []


def test_a_country_and_a_class_in_two_messages_are_saved():
    messages = ("I live in Nigeria", "I am in SS 1")

    _, outputs = run(
        "set_details", messages=messages, country="Nigeria", class_name="SS 1"
    )

    assert outputs.actions == [SS_1]


def test_a_class_alone_is_saved_with_the_country_the_connection_gave():
    _, outputs = run("set_details", EDGE_NG, ("I'm in JSS 2",), class_name="JSS 2")

    assert outputs.actions == [
        SetDetails(class_name="JSS 2", country="Nigeria", course="", country_code="NG")
    ]


def test_a_class_after_a_country_only_save_is_saved_with_that_country():
    _, outputs = run("set_details", COUNTRY_ONLY, ("I'm in SS 1",), class_name="SS 1")

    assert outputs.actions == [SS_1]


def test_a_class_the_connections_country_does_not_have_is_refused_with_the_country_named():
    told, outputs = run("set_details", EDGE_SK, ("I'm in JSS 2",), class_name="JSS 2")

    assert "not a class of Slovakia" in told["error"]
    assert outputs.actions == []


@pytest.mark.parametrize(
    "arguments",
    [
        {"country": "Slovakia", "class_name": "Grade 7"},
        {"country": "Nigeria", "class_name": "JSS 2"},
        {"country": "Kenya", "class_name": "Grade 7"},
        {"country": "Nigeria", "class_name": "SS 1", "course": "Law"},
    ],
)
def test_what_the_learner_never_said_is_refused(arguments):
    told, outputs = run("set_details", messages=("teach me fractions",), **arguments)

    assert "Nothing was done." in told["error"]
    assert outputs.actions == []


@pytest.mark.parametrize(
    ("said", "class_name"),
    [
        ("I'm a graduate in Nigeria", "Graduate"),
        ("I am an undergraduate in Nigeria", "Undergraduate"),
    ],
)
def test_a_level_after_school_said_with_no_course_is_saved_alone(said, class_name):
    told, outputs = run(
        "set_details", messages=(said,), country="Nigeria", class_name=class_name
    )

    assert "study" not in told["done"]
    assert outputs.actions == [
        SetDetails(
            class_name=class_name, country="Nigeria", course="", country_code="NG"
        )
    ]


def test_nothing_passed_is_refused():
    told, _ = run("set_details")

    assert "Say which" in told["error"]


def test_null_for_what_the_learner_did_not_say_is_accepted():
    _, outputs = run("set_details", class_name="SS 1", country="Nigeria", course=None)

    assert outputs.actions == [SS_1]


def test_details_already_kept_win():
    kept = LearnerContext(planId="plan-1", gradeLevel="JSS 1")
    for name in ("ask_about_you", "set_details"):
        told, outputs = run(name, kept, country="Nigeria", class_name="SS 1")

        assert "You page" in told["error"]
        assert outputs.actions == [] and outputs.cards == []


# The course after Undergraduate or Graduate.


def course_call(**arguments):
    messages = ("Machine learning", "I am an undergraduate in Nigeria", "Accounting")
    return run("set_details", COUNTRY_ONLY, messages, **arguments)


@pytest.mark.parametrize(
    "arguments",
    [
        {"class_name": "Undergraduate", "course": "Accounting"},
        {"class_name": "Undergraduate", "country": "Nigeria", "course": "Accounting"},
    ],
)
def test_the_course_is_saved_when_it_is_in_the_learners_words(arguments):
    _, outputs = course_call(**arguments)

    assert outputs.actions == [
        SetDetails(
            class_name="Undergraduate",
            country="Nigeria",
            course="Accounting",
            country_code="NG",
        )
    ]


def test_a_course_the_learner_did_not_write_is_not_saved():
    told, outputs = course_call(class_name="Undergraduate", course="Law")

    assert "not said that course" in told["error"]
    assert outputs.actions == []


def test_a_course_with_no_class_said_is_refused():
    told, _ = run("set_details", COUNTRY_ONLY, ("Accounting",), course="Accounting")

    assert "class is not known" in told["error"]


# Every refusal leaves a next step that does not contradict the tools.


REFUSED = [
    {"class_name": "JSS 2"},
    {"country": "Narnia", "class_name": "Grade 7"},
]


@pytest.mark.parametrize("arguments", REFUSED)
def test_a_refusal_names_the_form_while_it_is_due_and_words_once_it_is_not(arguments):
    due = EDGE_SK.model_copy(update={"forms_due": True})
    spent = EDGE_SK.model_copy(update={"forms_due": False})

    asked, _ = run("set_details", due, ("teach me fractions",), **arguments)
    told, _ = run("set_details", spent, ("teach me fractions",), **arguments)

    assert "ask_about_you" in asked["error"]
    assert "ask_about_you" not in told["error"]
    assert "in words, once, then save" in told["error"]


def test_the_form_shown_enough_tells_the_model_to_ask_in_words_and_save():
    spent = EDGE_SK.model_copy(update={"forms_due": False})

    told, outputs = run("ask_about_you", spent, country="Nigeria")

    assert "in words, once" in told["error"] and "set_details" in told["error"]
    assert outputs.cards == []


# ask_about_you: what the learner clearly said is saved with no form; the rest is asked.


def test_the_country_and_class_the_learner_typed_are_saved_with_no_form():
    told, outputs = run("ask_about_you", country="Nigeria", class_name="SS 1")

    assert outputs.cards == []
    [saved] = outputs.actions
    assert (saved.country_code, saved.class_name) == ("NG", "SS 1")
    assert "saving" in told["done"]


def test_a_class_typed_with_no_country_named_is_asked_with_the_form():
    _, outputs = run(
        "ask_about_you",
        messages=("I am in Grade 7",),
        country="Slovakia",
        class_name="Grade 7",
    )

    assert outputs.actions == []
    assert form_of(outputs).class_name == "Grade 7"


def test_what_the_learner_never_typed_starts_the_form_on_the_country_alone():
    _, outputs = run(
        "ask_about_you",
        messages=("teach me fractions",),
        country="Slovakia",
        class_name="Grade 7",
    )

    form = form_of(outputs)
    assert (form.country, form.class_name) == ("SK", None)


def test_a_country_the_catalogue_lacks_opens_the_form_on_the_guess():
    _, outputs = run(
        "ask_about_you",
        EDGE_SK,
        ("I am in Atlantis",),
        country="Atlantis",
        class_name="JSS 2",
    )

    form = form_of(outputs)
    assert (form.country, form.class_name) == ("SK", None)


@pytest.mark.parametrize("sent", [None, "", "   "])
def test_null_or_blank_starts_the_form_on_the_guess(sent):
    _, outputs = run(
        "ask_about_you", messages=("teach me AI",), country=sent, class_name=sent
    )

    form = form_of(outputs)
    assert (form.country, form.class_name) == (None, None)


def test_what_is_passed_is_cut_before_it_is_resolved():
    _, outputs = run(
        "ask_about_you", country="Nigeria", class_name="SS 1 " + "x" * 5000
    )

    form = form_of(outputs)
    assert (form.country, form.class_name) == ("NG", None)


def test_the_tool_schema_the_model_sees_names_the_country_and_class_it_takes():
    tool = next(
        t
        for t in tools_for(Turn(NEW, ""), TurnOutputs())
        if t.__name__ == "ask_about_you"
    )
    function = dspy.Tool(tool).format_as_litellm_function_call()["function"]
    text = function["description"]

    assert set(function["parameters"]["properties"]) == {
        "country",
        "class_name",
        "stage",
        "goal_stated",
    }
    assert function["parameters"]["required"] == []
    assert 'country: Their country by its English name, e.g. "Nigeria"' in text
    assert 'class_name: The class they named, as they said it, e.g. "JSS 2"' in text
    assert "stage: The stage of school they named, one of" in text
    assert "goal_stated: true when they already said what they want to learn" in text
    assert "never about someone else" in text


# Once a class is saved in a turn the details are settled.


def tools_of(outputs: TurnOutputs) -> dict[str, dspy.Tool]:
    turn = Turn(NEW, SAID, form_shown=True)
    return {t.__name__: dspy.Tool(t) for t in tools_for(turn, outputs)}


def test_a_second_details_call_is_refused_after_a_save_with_a_class():
    outputs = TurnOutputs()
    tools = tools_of(outputs)
    tools["set_details"](country="Nigeria", class_name="SS 1")

    again = tools["ask_about_you"](country="Nigeria", class_name="SS 1")
    other = tools["set_details"](country="Nigeria", class_name="SS 1")

    assert "saved this turn" in again["error"]
    assert "saved this turn" in other["error"]
    assert outputs.actions == [SS_1] and outputs.cards == []


def test_a_country_saved_alone_does_not_block_the_class_or_the_form():
    outputs = TurnOutputs()
    tools = tools_of(outputs)
    tools["set_details"](country="Nigeria")

    tools["set_details"](class_name="SS 1", country="Nigeria")

    assert [a.class_name for a in outputs.actions] == ["", "SS 1"]
    other = TurnOutputs()
    more = tools_of(other)
    more["set_details"](country="Nigeria")
    more["ask_about_you"](country="Nigeria")
    assert len(other.cards) == 1


# A country the learner worded differently, or another country in their words.


@pytest.mark.parametrize("due", [True, False])
def test_a_country_worded_differently_is_refused_toward_its_name_in_words(due):
    context = EDGE_NG.model_copy(update={"forms_due": due})

    told, outputs = run(
        "set_details",
        context,
        ("I'm from the UK, JSS 3",),
        country="Ghana",
        class_name="JSS 3",
    )

    assert "say their country's name" in told["error"]
    assert outputs.actions == []


def test_a_class_alone_is_not_saved_against_the_connection_when_another_country_is_said():
    told, outputs = run(
        "set_details", EDGE_NG, ("SS 1, I'm in Ghana",), class_name="SS 1"
    )

    assert "another country than Nigeria" in told["error"]
    assert "say their country's name" in told["error"]
    assert outputs.actions == []


def test_a_country_alone_the_plan_does_not_hold_is_not_taken_from_someone_else():
    held = LearnerContext(emptyPlan=True, countryCode="GH", country="Ghana")

    told, outputs = run(
        "set_details", held, ("my sister lives in Nigeria",), country="Nigeria"
    )

    assert "kept as Ghana" in told["error"]
    assert outputs.actions == []


def test_a_country_of_the_plan_is_replaced_by_one_said_with_the_class():
    held = LearnerContext(emptyPlan=True, countryCode="GH", country="Ghana")

    _, outputs = run(
        "set_details",
        held,
        ("SS 1, I'm in Nigeria",),
        country="Nigeria",
        class_name="SS 1",
    )

    assert outputs.actions == [SS_1]


def test_the_form_first_gate_names_the_form_only_while_one_is_due():
    due = NEW.model_copy(update={"forms_due": True})
    spent = NEW.model_copy(update={"forms_due": False})

    asked, _ = run(
        "set_details", due, form_shown=False, country="Nigeria", class_name="SS 1"
    )
    _, saved = run(
        "set_details", spent, form_shown=False, country="Nigeria", class_name="SS 1"
    )

    assert "ask_about_you" in asked["error"]
    assert saved.actions == [SS_1]
