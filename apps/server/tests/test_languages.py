"""Which language a lesson is written in before it is translated."""

import json
from pathlib import Path

import pytest

from app.agent.context import LearnerContext
from app.config.languages import (
    GENERATION_LANGUAGE,
    TRANSLATED_LANGUAGES,
    generation_language_for,
    language_key,
    lesson_language_named,
    needs_translation,
    same_language,
)

KEY_FIXTURE = json.loads(
    (Path(__file__).parents[3] / "tests/fixtures/language-keys.json").read_text()
)


@pytest.mark.parametrize("case", KEY_FIXTURE["keys"], ids=lambda c: repr(c["input"]))
def test_a_language_is_filed_under_the_key_the_web_files_it_under(case):
    assert language_key(case["input"]) == case["key"]


@pytest.mark.parametrize("language", sorted(TRANSLATED_LANGUAGES))
def test_the_translated_languages_are_generated_in_english(language):
    assert needs_translation(language)
    assert generation_language_for(language) == GENERATION_LANGUAGE


@pytest.mark.parametrize("language", ["English", "French", "Arabic", "Swahili"])
def test_every_other_language_is_generated_directly(language):
    assert not needs_translation(language)
    assert generation_language_for(language) == language


@pytest.mark.parametrize("spelling", ["Yoruba", "YORUBA", "  yoruba  ", "YoRuBa"])
def test_the_match_ignores_case_and_padding(spelling):
    """The locale reaches this from a cookie and a request body, spelled
    differently by each."""
    assert needs_translation(spelling)


@pytest.mark.parametrize("spelling", ["Nigerian Pidgin", "nigerian pidgin"])
def test_nigerian_pidgin_is_generated_in_english_as_the_web_names_it(spelling):
    """The web sends a language's English name: Nigerian Pidgin for pcm."""
    assert generation_language_for(spelling) == GENERATION_LANGUAGE


@pytest.mark.parametrize(
    ("said", "code"),
    [
        ("english", "en"),
        ("Yorùbá", "yo"),
        ("hausa", "ha"),
        ("Ibo", "ig"),
        ("Pidgin", "pcm"),
        ("naija pidgin", "pcm"),
        ("Yoruba (Nigeria)", "yo"),
        ("yo", "yo"),
        ("en-NG", "en"),
        ("Nigerian  Pidgin", "pcm"),
    ],
)
def test_a_language_the_learner_may_ask_for_is_found_by_how_they_write_it(said, code):
    assert lesson_language_named(said).code == code


@pytest.mark.parametrize("said", ["French", "Klingon", "", "naija", "x" * 100])
def test_a_language_lessons_cannot_be_written_in_is_not_found(said):
    assert lesson_language_named(said) is None


@pytest.mark.parametrize("said", ["Yorùbá", "YORUBA", "Yoruba (Nigeria)", "yo"])
def test_a_translated_language_is_translated_however_it_is_written(said):
    assert needs_translation(said)
    assert generation_language_for(said) == GENERATION_LANGUAGE


@pytest.mark.parametrize(
    "plan", ["Spanish", "Arabic", "French", "English (Nigeria)", "en"]
)
def test_a_plans_language_passes_through_to_the_lessons_whatever_it_is(plan):
    assert LearnerContext(language=plan).lesson_language() == plan


@pytest.mark.parametrize("bad", [None, "", "   ", "x" * 500, "a\nb", 7])
def test_a_language_that_is_not_a_short_name_is_english(bad):
    assert LearnerContext(language=bad).lesson_language() == "English"


@pytest.mark.parametrize(
    ("a", "b"), [("en", "English (Nigeria)"), ("Yorùbá", "yo"), ("Español", "espanol")]
)
def test_two_writings_of_a_language_are_one(a, b):
    assert same_language(a, b)


def test_two_languages_lessons_cannot_be_asked_in_are_two_and_neither_is_english():
    assert not same_language("Spanish", "English")
    assert not same_language("Spanish", "Arabic")


@pytest.mark.parametrize(
    "written", ["es", "Spanish", "spanish", "Spanish (Mexico)", "Español", "es-MX"]
)
def test_every_writing_of_a_language_lessons_cannot_be_asked_in_is_one_key(written):
    assert language_key(written) == "es"
    assert same_language(written, "Spanish")


def test_an_unlisted_language_is_filed_by_its_own_name_without_its_region():
    assert language_key("Fula (Nigeria)") == "fula"
    assert not same_language("Fula", "Spanish")
