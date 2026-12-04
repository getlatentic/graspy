"""What the learner already said: a country and class the model passes are resolved once, held
against the learner's own messages, and either saved with no form or start the form."""

import dspy
import pytest
from test_about_you import DONE, NEW, reply_to, say, step

from app.agent.about_you import form_for
from app.agent.cards import DetailsCard
from app.agent.context import LearnerContext
from app.agent.details import (
    Verdict,
    in_words,
    resolve_said,
)
from app.agent.memory import InMemoryConversationStore
from app.agent.reply import SetDetails
from app.agent.toolkit import Turn, TurnOutputs, tools_for

SS_1 = SetDetails(class_name="SS 1", country="Nigeria", course="", country_code="NG")
SAID = "I am in SS 1 in Nigeria and want to learn AI"
EDGE = LearnerContext(emptyPlan=True, edgeCountry="SK")


def run(name: str, context: LearnerContext = NEW, said: str = SAID, **arguments):
    outputs = TurnOutputs()
    tool = next(
        t for t in tools_for(Turn(context, said), outputs) if t.__name__ == name
    )
    return dspy.Tool(tool)(**arguments), outputs


def formed(context: LearnerContext, country=None, class_name=None, said: str = SAID):
    return form_for(context, resolve_said(class_name, country, None, said))


# Where the form starts.


def test_the_country_the_learner_named_wins_over_every_guess():
    context = LearnerContext(
        emptyPlan=True, countryCode="GH", edgeCountry="SK", deviceCountry="CZ"
    )

    assert formed(context, "Nigeria").country == "NG"
    assert form_for(context).country == "GH"


def test_a_country_the_catalogue_does_not_have_is_dropped_and_the_guess_stands():
    assert formed(EDGE, "Narnia", said="Narnia").country == "SK"
    assert formed(EDGE, "  ").country == "SK"
    assert formed(NEW, "Narnia", said="Narnia").country is None


@pytest.mark.parametrize(
    ("country", "klass", "expected"),
    [
        ("Nigeria", "JSS 2", "JSS 2"),
        ("Slovakia", "Grade 7", "Grade 7"),
        ("Nigeria", "jss 2", "JSS 2"),
        ("Nigeria", "undergraduate", "Undergraduate"),
        ("Nigeria", "Graduate", "Graduate"),
    ],
)
def test_a_class_of_the_named_country_is_where_the_form_starts(
    country, klass, expected
):
    assert formed(NEW, country, klass).class_name == expected


def test_high_school_in_nigeria_starts_on_the_country_with_no_class():
    form = formed(NEW, "Nigeria", "high school")

    assert (form.country, form.class_name) == ("NG", None)


def test_a_class_the_country_does_not_have_is_dropped():
    form = formed(NEW, "Nigeria", "Grade 7")

    assert (form.country, form.class_name) == ("NG", None)


def test_a_class_is_ticked_only_when_the_learner_named_the_country():
    said = "Grade 7"

    assert formed(EDGE, None, "Grade 7", said).class_name is None
    assert formed(NEW, None, "Grade 7", said).class_name is None
    form = formed(EDGE, "Kenyan", "Grade 7", "Kenyan, Grade 7")
    assert (form.country, form.class_name) == ("SK", None)


def test_an_iso_code_names_the_country_when_the_learner_wrote_it():
    form = formed(NEW, "NG", "JSS 2", "I am in NG, JSS 2")

    assert (form.country, form.class_name) == ("NG", "JSS 2")


# What the learner wrote.


@pytest.mark.parametrize(
    ("text", "words", "found"),
    [
        ("SS 1", "I am in SS 1 now", True),
        ("SS 1", "i am in ss1", True),
        ("SS 1", "I am in JSS 1", False),
        ("SS 1", "I am in SS 12", False),
        ("Grade 7", "my cousin is in Grade 7", True),
        ("Grade 7", "I am in Grade 6", False),
    ],
)
def test_a_class_is_found_in_the_learners_words_as_whole_words(text, words, found):
    assert in_words(text, words) is found


@pytest.mark.parametrize(
    ("words", "found"),
    [
        ("I live in Nigeria", True),
        ("I am Nigerian", True),
        ("I am Nigerien", False),
        ("I live in Niger", False),
        ("Naija", False),
    ],
)
def test_a_country_is_found_by_its_name_or_what_its_people_are_called(words, found):
    assert in_words("Nigeria", words, "(?:n|ese|ish)?") is found


def test_a_country_and_class_the_learner_did_not_write_are_not_saved():
    resolved = resolve_said("Grade 7", "Slovakia", None, "teach me fractions")

    assert resolved.verdict is Verdict.REFUSED
    assert resolved.saved is None
    assert (resolved.country_code, resolved.class_name) == ("SK", "Grade 7")
    assert "not said" in resolved.why


def test_a_country_the_learner_wrote_and_a_class_they_did_not_is_not_saved():
    resolved = resolve_said("JSS 2", "Nigeria", None, "I live in Nigeria")

    assert resolved.verdict is Verdict.REFUSED
    assert resolved.saved is None
    assert resolved.class_name == "JSS 2"


def test_both_written_by_the_learner_are_saved():
    resolved = resolve_said("SS 1", "Nigeria", None, SAID)

    assert resolved.verdict is Verdict.SAVED
    assert resolved.saved == SS_1


def test_nothing_said_is_told_apart_from_a_refusal():
    assert resolve_said(None, "  ", None, SAID).verdict is Verdict.NOTHING_SAID
    assert (
        resolve_said("JSS 2", "Atlantis", None, "Atlantis").verdict is Verdict.REFUSED
    )


def test_a_class_said_to_be_someone_elses_is_never_saved_when_the_words_lack_it():
    said = "my cousin is in Primary 3, teach me fractions"
    told, outputs = run(
        "set_details", said=said, country="Slovakia", class_name="JSS 2"
    )

    assert "Nothing was done." in told["error"]
    assert outputs.actions == []


def test_what_the_tutor_or_a_card_said_is_not_the_learners_words():
    told, outputs = run(
        "set_details", said="teach me fractions", country="Nigeria", class_name="SS 1"
    )

    assert "Nothing was done." in told["error"]
    assert outputs.actions == []


# The tools.


def test_a_country_and_class_the_learner_said_are_saved_with_no_form():
    told, outputs = run("ask_about_you", country="Nigeria", class_name="SS 1")

    assert outputs.cards == []
    assert outputs.actions == [SS_1]
    assert "Nigeria, SS 1" in told["done"]
    assert "You page" in told["done"]


def test_a_country_and_class_not_in_the_learners_words_show_the_form_on_what_resolved():
    _, outputs = run(
        "ask_about_you",
        said="teach me fractions",
        country="Slovakia",
        class_name="Grade 7",
    )

    assert outputs.actions == []
    form = outputs.cards[0].tool_result.structured_content
    assert (form.country, form.class_name) == ("SK", "Grade 7")


def test_a_said_country_with_a_class_it_does_not_have_still_shows_the_form():
    _, outputs = run("ask_about_you", country="Nigeria", class_name="Grade 7")

    assert outputs.actions == []
    form = outputs.cards[0].tool_result.structured_content
    assert (form.country, form.class_name) == ("NG", None)


def test_a_refusal_lets_the_form_open_on_the_guess_through_the_tool():
    _, outputs = run(
        "ask_about_you",
        EDGE,
        said="I am in Atlantis",
        country="Atlantis",
        class_name="JSS 2",
    )

    form = outputs.cards[0].tool_result.structured_content
    assert (form.country, form.class_name) == ("SK", None)


def test_a_country_alone_shows_the_form_with_its_classes_and_saves_nothing():
    _, outputs = run("ask_about_you", said="I live in Nigeria", country="Nigeria")

    assert outputs.actions == []
    form = outputs.cards[0].tool_result.structured_content
    assert (form.country, form.class_name) == ("NG", None)


def test_undergraduate_said_with_no_course_shows_the_form_on_that_class():
    _, outputs = run(
        "ask_about_you",
        said="I am an undergraduate in Nigeria",
        country="Nigeria",
        class_name="Undergraduate",
    )

    assert outputs.actions == []
    form = outputs.cards[0].tool_result.structured_content
    assert (form.country, form.class_name) == ("NG", "Undergraduate")


def test_set_details_takes_null_for_what_the_learner_did_not_say():
    _, outputs = run("set_details", class_name="SS 1", country="Nigeria", course=None)

    assert outputs.actions == [SS_1]


@pytest.mark.parametrize("sent", [None, "", "   "])
def test_the_tool_takes_null_or_blank_for_what_the_learner_did_not_say(sent):
    _, outputs = run("ask_about_you", country=sent, class_name=sent)

    form = outputs.cards[0].tool_result.structured_content
    assert (form.country, form.class_name) == (None, None)


def test_the_tool_cuts_what_it_is_passed_before_resolving_it():
    _, outputs = run(
        "ask_about_you", country="Nigeria", class_name="SS 1 " + "x" * 5000
    )

    form = outputs.cards[0].tool_result.structured_content
    assert (form.country, form.class_name) == ("NG", None)


def test_details_already_kept_win_over_a_country_and_class_said():
    kept = LearnerContext(planId="plan-1", gradeLevel="JSS 1")
    for name in ("ask_about_you", "set_details"):
        told, outputs = run(name, kept, country="Nigeria", class_name="SS 1")

        assert "You page" in told["error"]
        assert outputs.actions == [] and outputs.cards == []


def test_a_country_and_class_said_are_saved_even_when_the_form_was_shown_enough():
    spent = NEW.model_copy(update={"forms_due": False})
    _, saved = run("ask_about_you", spent, country="Nigeria", class_name="SS 1")
    told, shown = run("ask_about_you", spent, country="Nigeria", class_name="JSS 2")

    assert saved.actions == [SS_1] and saved.cards == []
    assert "words" in told["error"]
    assert shown.cards == []


def test_a_second_details_call_in_the_turn_is_refused_after_a_no_form_save():
    outputs = TurnOutputs()
    tools = {t.__name__: dspy.Tool(t) for t in tools_for(Turn(NEW, SAID), outputs)}
    tools["ask_about_you"](country="Nigeria", class_name="SS 1")

    again = tools["ask_about_you"](country="Nigeria", class_name="SS 1")
    other = tools["set_details"](country="Nigeria", class_name="SS 1")
    form = tools["ask_about_you"](country="Nigeria")

    assert "saved this turn" in again["error"]
    assert "saved this turn" in other["error"]
    assert "saved this turn" in form["error"]
    assert outputs.actions == [SS_1] and outputs.cards == []


async def test_a_no_form_save_in_a_turn_the_safety_check_ends_is_not_kept(monkeypatch):
    from app.agent import safety_judge

    async def unsafe(sentence, before, said):
        return "unsafe"

    monkeypatch.setattr(safety_judge, "judged", unsafe)
    memory = InMemoryConversationStore()
    script = [
        step("ask_about_you", country="Nigeria", class_name="SS 1"),
        DONE,
        say("Here is a sentence."),
    ]

    stopped = await reply_to(NEW, script, SAID, memory)

    assert stopped.actions == []
    assert stopped.cards == []


async def test_the_tutor_holds_what_the_model_passes_against_the_learners_earlier_messages():
    memory = InMemoryConversationStore()
    await reply_to(NEW, [DONE, say("Hello.")], "I am in SS 1 in Nigeria", memory)

    reply = await reply_to(
        NEW,
        [step("set_details", country="Nigeria", class_name="SS 1"), DONE, say("Ok.")],
        "teach me about AI",
        memory,
    )

    assert reply.actions == [SS_1]


async def test_the_tutor_refuses_a_country_and_class_no_message_of_the_learner_holds():
    reply = await reply_to(
        NEW,
        [
            step("ask_about_you", country="Slovakia", class_name="Grade 7"),
            DONE,
            say("Please look below."),
        ],
        "my cousin is somewhere and I want fractions",
    )

    assert reply.actions == []
    assert [type(c) for c in reply.cards] == [DetailsCard]
    form = reply.cards[0].tool_result.structured_content
    assert (form.country, form.class_name) == ("SK", "Grade 7")


def test_the_tool_schema_the_model_sees_names_the_country_and_class_it_takes():
    tool = next(
        t
        for t in tools_for(Turn(NEW, ""), TurnOutputs())
        if t.__name__ == "ask_about_you"
    )
    function = dspy.Tool(tool).format_as_litellm_function_call()["function"]

    assert set(function["parameters"]["properties"]) == {"country", "class_name"}
    assert function["parameters"]["required"] == []
    assert (
        "country: The country they named, by its English name"
        in function["description"]
    )
    assert (
        'class_name: The class they named, as they said it, e.g. "JSS 2"'
        in (function["description"])
    )
    assert "never about someone else" in function["description"]
