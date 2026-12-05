"""What the learner typed, held against the country and class the model passes, for the About you form
to start on: the country the learner named, and the class only when one message names both."""

import pytest

from app.agent.about_you import form_for
from app.agent.context import LearnerContext
from app.agent.details import name_for_form
from app.agent.said_words import class_in, countries_in, said_together

NEW = LearnerContext(emptyPlan=True)
EDGE = LearnerContext(emptyPlan=True, edgeCountry="SK")
SAID = "I am in SS 1 in Nigeria and want to learn AI"


def formed(context, country=None, class_name=None, typed=(SAID,)):
    return form_for(context, name_for_form(class_name, country, typed))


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
    assert formed(EDGE, "Narnia", typed=("Narnia",)).country == "SK"
    assert formed(EDGE, "  ").country == "SK"
    assert formed(NEW, "Narnia", typed=("Narnia",)).country is None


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
def test_a_class_of_the_named_country_is_ticked(country, klass, expected):
    form = formed(NEW, country, klass, (f"{country} {klass}",))

    assert form.class_name == expected


@pytest.mark.parametrize(
    ("klass", "typed"),
    [
        ("high school", "Nigeria high school"),
        ("Grade 7", "Nigeria Grade 7"),
    ],
)
def test_a_class_nigeria_does_not_have_is_not_ticked(klass, typed):
    form = formed(NEW, "Nigeria", klass, (typed,))

    assert (form.country, form.class_name) == ("NG", None)


def test_a_class_is_ticked_only_when_the_learner_named_the_country():
    assert formed(EDGE, None, "Grade 7", ("Grade 7",)).class_name is None
    assert formed(NEW, None, "Grade 7", ("Grade 7",)).class_name is None
    form = formed(EDGE, "Kenyan", "Grade 7", ("Kenyan, Grade 7",))
    assert (form.country, form.class_name) == ("SK", None)


def test_a_country_the_model_names_but_the_learner_did_not_starts_the_form_with_no_class():
    form = formed(NEW, "Nigeria", "SS 1", ("teach me fractions",))

    assert (form.country, form.class_name) == ("NG", None)


def test_the_country_and_class_must_be_in_the_same_message():
    apart = ("I live in Nigeria", "I am in SS 1")

    named = name_for_form("SS 1", "Nigeria", apart)

    assert (named.country_code, named.class_name, named.class_said) == (
        "NG",
        "SS 1",
        False,
    )
    assert said_together("NG", "SS 1", (SAID,))
    assert not said_together("NG", "SS 1", apart)
    assert said_together("NG", "", apart)


def test_a_cousins_or_a_teachers_class_in_the_country_message_is_only_pre_filled():
    cousin = "my cousin is in Grade 7, teach me fractions. I live in Slovakia"
    teacher = "I'm a teacher in Nigeria teaching JSS 2, help me plan fractions"

    assert formed(NEW, "Slovakia", "Grade 7", (cousin,)).class_name == "Grade 7"
    assert formed(NEW, "Nigeria", "JSS 2", (teacher,)).class_name == "JSS 2"


def test_a_cousins_class_in_another_message_than_the_country_is_not_ticked():
    messages = ("I live in Slovakia", "my cousin is in Grade 7")

    assert formed(NEW, "Slovakia", "Grade 7", messages).class_name is None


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
        ("I am Dominican", set()),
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


def test_a_bare_code_is_never_a_country_in_the_learners_words():
    assert countries_in("I am in Grade 5") == set()
    assert formed(NEW, "IN", "Grade 5", ("I am in Grade 5",)).class_name is None


def test_a_class_said_with_the_country_misspelt_is_ticked_for_the_learner_to_confirm():
    typed = ("I will like to learn in Yoruba, AI at SS3 nigerial level",)

    form = formed(NEW, "Nigeria", "SS 3", typed)

    assert (form.country, form.class_name) == ("NG", "SS 3")


def test_a_class_said_beside_another_country_is_not_ticked_for_the_form_country():
    typed = ("my cousin in Ghana is in SS 3",)

    assert formed(NEW, "Nigeria", "SS 3", typed).class_name is None
