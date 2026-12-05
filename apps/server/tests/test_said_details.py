"""What the learner already said: a country and class the model passes are resolved once, held
against the learner's own messages, and either saved with no form or start the form."""

import dspy
import pytest
from test_about_you import DONE, NEW, reply_to, say, step

from app.agent.about_you import form_for
from app.agent.cards import DetailsCard
from app.agent.context import LearnerContext
from app.agent.details import resolve_said
from app.agent.memory import InMemoryConversationStore
from app.agent.reply import SetDetails
from app.agent.said_words import class_in, countries_in, said_together
from app.agent.toolkit import Turn, TurnOutputs, tools_for

SS_1 = SetDetails(class_name="SS 1", country="Nigeria", course="", country_code="NG")
SAID = "I am in SS 1 in Nigeria and want to learn AI"
EDGE = LearnerContext(emptyPlan=True, edgeCountry="SK")


def run(
    name: str,
    context: LearnerContext = NEW,
    said: str = SAID,
    earlier: tuple[str, ...] = (),
    form_shown: bool = True,
    **arguments,
):
    outputs = TurnOutputs()
    turn = Turn(context, said, earlier_messages=earlier, form_shown=form_shown)
    tool = next(t for t in tools_for(turn, outputs) if t.__name__ == name)
    return dspy.Tool(tool)(**arguments), outputs


def formed(context: LearnerContext, country=None, class_name=None, said=SAID):
    return form_for(context, resolve_said(class_name, country, None, (said,)))


def shown(outputs: TurnOutputs):
    return outputs.cards[0].tool_result.structured_content


# Where the form starts.


def test_the_country_the_learner_named_wins_over_the_connection_and_the_device():
    context = LearnerContext(emptyPlan=True, edgeCountry="SK", deviceCountry="CZ")

    assert formed(context, "Nigeria").country == "NG"
    assert form_for(context).country == "SK"


def test_a_country_the_plan_holds_is_never_overridden_and_takes_no_class_with_it():
    context = LearnerContext(emptyPlan=True, countryCode="GH", edgeCountry="SK")

    form = formed(context, "Nigeria", "SS 1")

    assert (form.country, form.class_name) == ("GH", None)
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
    assert formed(NEW, country, klass, f"{country} {klass}").class_name == expected


def test_high_school_in_nigeria_starts_on_the_country_with_no_class():
    form = formed(NEW, "Nigeria", "high school", "Nigeria high school")

    assert (form.country, form.class_name) == ("NG", None)


def test_a_class_the_country_does_not_have_is_dropped():
    form = formed(NEW, "Nigeria", "Grade 7", "Nigeria Grade 7")

    assert (form.country, form.class_name) == ("NG", None)


def test_a_class_is_ticked_only_when_the_learner_named_the_country():
    assert formed(EDGE, None, "Grade 7", "Grade 7").class_name is None
    assert formed(NEW, None, "Grade 7", "Grade 7").class_name is None
    form = formed(EDGE, "Kenyan", "Grade 7", "Kenyan, Grade 7")
    assert (form.country, form.class_name) == ("SK", None)


def test_a_country_the_model_names_but_the_learner_did_not_starts_the_form_with_no_class():
    form = formed(NEW, "Nigeria", "SS 1", "teach me fractions")

    assert (form.country, form.class_name) == ("NG", None)


# What the learner wrote.


@pytest.mark.parametrize(
    ("text", "message", "found"),
    [
        ("SS 1", "I am in SS 1 now", True),
        ("SS 1", "i am in ss1", True),
        ("SS 1", "I am in JSS 1", False),
        ("SS 1", "I am in SS 12", False),
        ("Grade 7", "I am in Grade 6", False),
    ],
)
def test_a_class_is_found_as_whole_words(text, message, found):
    assert class_in(text, message) is found


@pytest.mark.parametrize(
    ("message", "found"),
    [
        ("I live in Nigeria", {"NG"}),
        ("I am Nigerian", {"NG"}),
        ("I live in Niger", {"NE"}),
        ("I am from nigeria.", {"NG"}),
        ("Naija", set()),
        ("I am in Grade 5", set()),
    ],
)
def test_a_country_is_found_by_its_name_or_what_its_people_are_called(message, found):
    assert countries_in(message) == found


@pytest.mark.parametrize(
    ("message", "found"),
    [
        ("I live in South Sudan", {"SS"}),
        ("I live in Sudan", {"SD"}),
        ("I live in Papua New Guinea", {"PG"}),
        ("I live in Equatorial Guinea", {"GQ"}),
        ("I live in Guinea", {"GN"}),
        ("I live in American Samoa", {"AS"}),
        ("I live in Samoa", {"WS"}),
        ("I live in the Dominican Republic", {"DO"}),
        ("I live in Dominica", {"DM"}),
    ],
)
def test_a_country_inside_a_longer_countrys_name_is_not_found_on_its_own(
    message, found
):
    assert countries_in(message) == found


def test_a_demonym_that_starts_another_countrys_name_names_no_one():
    assert countries_in("I am Dominican") == set()


def test_a_bare_code_is_never_a_country_in_the_learners_words():
    assert countries_in("I am in Grade 5") == set()
    resolved = resolve_said("Grade 5", "IN", None, ("I am in Grade 5",))

    assert resolved.saved is None
    assert resolved.class_said is False


def test_a_code_the_model_passes_is_verified_by_the_countrys_english_name():
    said = "I live in Nigeria and I am in SS 1"

    assert resolve_said("SS 1", "NG", None, (said,)).saved == SS_1
    assert resolve_said("SS 1", "NG", None, ("I am in NG, SS 1",)).saved is None


# The country and class together, in one message.


def test_the_country_and_class_must_be_in_the_same_message():
    apart = ("I live in Nigeria", "I am in SS 1")

    resolved = resolve_said("SS 1", "Nigeria", None, apart)

    assert resolved.saved is None
    assert resolved.class_said is False
    assert (resolved.country_code, resolved.class_name) == ("NG", "SS 1")
    assert said_together("NG", "SS 1", (SAID,))
    assert not said_together("NG", "SS 1", apart)
    assert said_together("NG", "", apart)


def test_both_written_in_one_message_are_saved():
    assert resolve_said("SS 1", "Nigeria", None, ("hi", SAID)).saved == SS_1


def test_nothing_said_has_no_save_and_no_reason():
    resolved = resolve_said(None, "  ", None, (SAID,))

    assert resolved.saved is None and resolved.why == ""


def test_a_country_or_class_the_catalogue_lacks_is_refused_toward_the_form():
    for klass, land in (("JSS 2", "Atlantis"), ("Grade 7", "Nigeria")):
        why = resolve_said(klass, land, None, (f"{land} {klass}",)).why
        assert "ask_about_you" in why


# What the check does and does not catch, pinned honestly.


def test_a_cousins_class_in_the_same_message_as_the_learners_country_is_pre_filled():
    said = "my cousin is in Grade 7, teach me fractions. I live in Slovakia"
    resolved = resolve_said("Grade 7", "Slovakia", None, (said,))

    assert resolved.saved is not None  # one message holds both: text cannot tell whose


def test_a_cousins_class_in_another_message_than_the_country_is_not_saved():
    messages = ("I live in Slovakia", "my cousin is in Grade 7")

    assert resolve_said("Grade 7", "Slovakia", None, messages).saved is None


def test_a_teachers_class_in_the_same_message_passes_the_check_and_is_saved_after_the_form():
    said = "I'm a teacher in Nigeria teaching JSS 2, help me plan fractions"

    assert resolve_said("JSS 2", "Nigeria", None, (said,)).saved is not None


def test_a_teachers_class_is_only_pre_filled_for_them_to_confirm():
    said = "I'm a teacher in Nigeria teaching JSS 2, help me plan fractions"

    form = formed(NEW, "Nigeria", "JSS 2", said)

    assert (form.country, form.class_name) == ("NG", "JSS 2")


def test_a_class_nowhere_in_the_learners_words_is_not_saved():
    told, outputs = run(
        "set_details",
        said="teach me fractions",
        country="Slovakia",
        class_name="Grade 7",
    )

    assert "Nothing was done." in told["error"]
    assert "ask_about_you" in told["error"]
    assert outputs.actions == []


def test_what_the_tutor_or_a_card_said_is_not_the_learners_words():
    told, outputs = run(
        "set_details", said="teach me fractions", country="Nigeria", class_name="SS 1"
    )

    assert "Nothing was done." in told["error"]
    assert outputs.actions == []


@pytest.mark.parametrize(
    "app_written",
    [
        "Country: Nigeria (NG). Class: SS 1.",
        "Add to my plan: Real analysis",
    ],
)
def test_a_message_a_card_wrote_does_not_count_as_the_learners_words(app_written):
    turn = Turn(NEW, "teach me fractions", earlier_messages=(app_written, "hi"))

    assert turn.own_messages() == ("hi", "teach me fractions")
    assert Turn(NEW, app_written).own_messages() == ()


def test_the_answer_a_form_wrote_is_not_a_source_for_the_class():
    told, outputs = run(
        "set_details",
        said="teach me fractions",
        earlier=("Country: Nigeria (NG). Class: SS 1.",),
        country="Nigeria",
        class_name="SS 1",
    )

    assert "Nothing was done." in told["error"]
    assert outputs.actions == []


# The tools.


def test_a_country_and_class_the_learner_said_start_the_form_and_save_nothing():
    _, outputs = run("ask_about_you", country="Nigeria", class_name="SS 1")

    assert outputs.actions == []
    form = shown(outputs)
    assert (form.country, form.class_name) == ("NG", "SS 1")


def test_nothing_is_saved_from_what_they_wrote_before_the_form_has_been_shown():
    told, outputs = run(
        "set_details", form_shown=False, country="Nigeria", class_name="SS 1"
    )

    assert "ask_about_you" in told["error"]
    assert outputs.actions == []


def test_a_country_and_class_not_in_the_learners_words_show_the_form_on_the_country():
    _, outputs = run(
        "ask_about_you",
        said="teach me fractions",
        country="Slovakia",
        class_name="Grade 7",
    )

    assert outputs.actions == []
    form = shown(outputs)
    assert (form.country, form.class_name) == ("SK", None)


def test_a_said_country_with_a_class_it_does_not_have_still_shows_the_form():
    _, outputs = run("ask_about_you", country="Nigeria", class_name="Grade 7")

    assert outputs.actions == []
    form = shown(outputs)
    assert (form.country, form.class_name) == ("NG", None)


def test_a_refusal_lets_the_form_open_on_the_guess_through_the_tool():
    _, outputs = run(
        "ask_about_you",
        EDGE,
        said="I am in Atlantis",
        country="Atlantis",
        class_name="JSS 2",
    )

    form = shown(outputs)
    assert (form.country, form.class_name) == ("SK", None)


def test_a_country_alone_shows_the_form_with_its_classes_and_saves_nothing():
    _, outputs = run("ask_about_you", said="I live in Nigeria", country="Nigeria")

    assert outputs.actions == []
    form = shown(outputs)
    assert (form.country, form.class_name) == ("NG", None)


def test_undergraduate_said_with_no_course_shows_the_form_on_that_class():
    _, outputs = run(
        "ask_about_you",
        said="I am an undergraduate in Nigeria",
        country="Nigeria",
        class_name="Undergraduate",
    )

    assert outputs.actions == []
    form = shown(outputs)
    assert (form.country, form.class_name) == ("NG", "Undergraduate")


def test_set_details_takes_null_for_what_the_learner_did_not_say():
    _, outputs = run("set_details", class_name="SS 1", country="Nigeria", course=None)

    assert outputs.actions == [SS_1]


@pytest.mark.parametrize("sent", [None, "", "   "])
def test_the_tool_takes_null_or_blank_for_what_the_learner_did_not_say(sent):
    _, outputs = run("ask_about_you", country=sent, class_name=sent)

    form = shown(outputs)
    assert (form.country, form.class_name) == (None, None)


def test_the_tool_cuts_what_it_is_passed_before_resolving_it():
    _, outputs = run(
        "ask_about_you", country="Nigeria", class_name="SS 1 " + "x" * 5000
    )

    form = shown(outputs)
    assert (form.country, form.class_name) == ("NG", None)


def test_details_already_kept_win_over_a_country_and_class_said():
    kept = LearnerContext(planId="plan-1", gradeLevel="JSS 1")
    for name in ("ask_about_you", "set_details"):
        told, outputs = run(name, kept, country="Nigeria", class_name="SS 1")

        assert "You page" in told["error"]
        assert outputs.actions == [] and outputs.cards == []


def test_a_form_shown_enough_is_not_shown_again_whatever_was_said():
    spent = NEW.model_copy(update={"forms_due": False})

    told, outputs = run("ask_about_you", spent, country="Nigeria", class_name="SS 1")

    assert "words" in told["error"]
    assert outputs.cards == [] and outputs.actions == []


def tools_of(outputs: TurnOutputs, said: str = SAID) -> dict[str, dspy.Tool]:
    return {
        t.__name__: dspy.Tool(t)
        for t in tools_for(Turn(NEW, said, form_shown=True), outputs)
    }


def test_a_second_details_call_in_the_turn_is_refused_after_a_save_with_a_class():
    outputs = TurnOutputs()
    tools = tools_of(outputs)
    tools["set_details"](country="Nigeria", class_name="SS 1")

    again = tools["ask_about_you"](country="Nigeria", class_name="SS 1")
    other = tools["set_details"](country="Nigeria", class_name="SS 1")
    form = tools["ask_about_you"](country="Nigeria")

    assert "saved this turn" in again["error"]
    assert "saved this turn" in other["error"]
    assert "saved this turn" in form["error"]
    assert outputs.actions == [SS_1] and outputs.cards == []


def test_a_country_saved_alone_does_not_block_the_class_or_the_form():
    outputs = TurnOutputs()
    tools = tools_of(outputs)
    tools["set_details"](country="Nigeria")

    tools["set_details"](class_name="SS 1", country="Nigeria")

    assert [a.class_name for a in outputs.actions] == ["", "SS 1"]
    other = TurnOutputs()
    more = tools_of(other, "I live in Nigeria")
    more["set_details"](country="Nigeria")
    more["ask_about_you"](country="Nigeria")
    assert len(other.cards) == 1
    assert [a.class_name for a in other.actions] == [""]


async def test_a_turn_the_safety_check_ends_keeps_nothing_the_model_passed(monkeypatch):
    from app.agent import safety_judge

    async def unsafe(sentence, before, said):
        return "unsafe"

    monkeypatch.setattr(safety_judge, "judged", unsafe)
    script = [
        step("ask_about_you", country="Nigeria", class_name="SS 1"),
        DONE,
        say("Here is a sentence."),
    ]

    stopped = await reply_to(NEW, script, SAID, InMemoryConversationStore())

    assert stopped.actions == []
    assert stopped.cards == []


async def test_the_tutor_holds_what_the_model_passes_against_one_earlier_message():
    memory = InMemoryConversationStore()
    await reply_to(NEW, [DONE, say("Hello.")], "I am in SS 1 in Nigeria", memory)

    reply = await reply_to(
        NEW,
        [step("set_details", country="Nigeria", class_name="SS 1"), DONE, say("Ok.")],
        "teach me about AI",
        memory,
    )

    assert reply.actions == [SS_1]


async def test_the_tutor_does_not_pair_a_country_and_a_class_across_messages():
    memory = InMemoryConversationStore()
    await reply_to(NEW, [DONE, say("Hello.")], "I live in Nigeria", memory)
    await reply_to(NEW, [DONE, say("Hello.")], "my cousin is in SS 1", memory)

    reply = await reply_to(
        NEW,
        [
            step("set_details", country="Nigeria", class_name="SS 1"),
            step("ask_about_you", country="Nigeria", class_name="SS 1"),
            DONE,
            say("Please look below."),
        ],
        "teach me about AI",
        memory,
    )

    assert reply.actions == []
    form = reply.cards[0].tool_result.structured_content
    assert (form.country, form.class_name) == ("NG", None)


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
    assert (form.country, form.class_name) == ("SK", None)


def test_the_tool_schema_the_model_sees_names_the_country_and_class_it_takes():
    tool = next(
        t
        for t in tools_for(Turn(NEW, ""), TurnOutputs())
        if t.__name__ == "ask_about_you"
    )
    function = dspy.Tool(tool).format_as_litellm_function_call()["function"]
    text = function["description"]

    assert set(function["parameters"]["properties"]) == {"country", "class_name"}
    assert function["parameters"]["required"] == []
    assert (
        'country: The country they named, by its English name, e.g. "Nigeria"' in text
    )
    assert 'class_name: The class they named, as they said it, e.g. "JSS 2"' in text
    assert "never about someone else" in text
