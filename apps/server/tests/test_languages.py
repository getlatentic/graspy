"""Which language a lesson is written in before it is translated."""

import pytest

from app.agent.context import LearnerContext
from app.config.languages import (
    GENERATION_LANGUAGE,
    TRANSLATED_LANGUAGES,
    generation_language_for,
    lesson_language_named,
    needs_translation,
)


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


def test_a_language_taken_in_from_outside_is_english_unless_lessons_come_in_it():
    assert LearnerContext(language="yorùbá").lesson_language() == "Yoruba"
    assert LearnerContext(language="Klingon").lesson_language() == "English"
    assert LearnerContext(language="x" * 500).lesson_language() == "English"
    assert LearnerContext().lesson_language() == "English"
