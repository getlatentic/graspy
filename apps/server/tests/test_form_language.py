"""The language field of the About you form: it starts on what the app worked out (the language they
asked for, else the saved one, else the device's), offers the languages lessons can be asked in, and
an answer of the form names the language the course is written in."""

import dspy
import pytest
from test_about_you import NEW

from app.agent.about_you import answer_in, form_for, learner_with
from app.agent.cards import DetailsCard
from app.agent.reply import SetLanguage
from app.agent.toolkit import Turn, TurnOutputs, tools_for
from app.config.languages import LESSON_LANGUAGES

ANSWER = "Country: Nigeria (NG). Language: {} ({}). Class: SS 3."


def started_on(**fields) -> str | None:
    return form_for(NEW.model_copy(update=fields)).language


def test_the_form_offers_the_languages_lessons_can_be_asked_in():
    form = form_for(NEW)

    assert [(o.code, o.name) for o in form.languages] == [
        (language.code, language.name) for language in LESSON_LANGUAGES
    ]


def test_the_form_starts_on_english_when_nothing_says_otherwise():
    assert started_on() == "en"


def test_the_form_starts_on_the_language_the_app_worked_out_for_it():
    assert started_on(form_language="Yoruba") == "yo"


def test_a_form_from_an_app_that_sends_none_starts_on_the_plans_language():
    assert started_on(language="Hausa") == "ha"


def test_the_apps_choice_wins_over_the_plans_language():
    assert started_on(form_language="Igbo", language="Hausa") == "ig"


def test_a_language_of_the_device_lessons_cannot_be_asked_in_is_offered_to_start_on():
    form = form_for(NEW.model_copy(update={"form_language": "Spanish"}))

    assert form.language == "es"
    assert [o.code for o in form.languages] == ["en", "yo", "ha", "ig", "pcm", "es"]


def test_a_supported_language_is_never_listed_twice():
    form = form_for(NEW.model_copy(update={"form_language": "yoruba"}))

    assert [o.code for o in form.languages].count("yo") == 1


@pytest.mark.parametrize(
    ("code", "name"), [("yo", "Yoruba"), ("en", "English"), ("pcm", "Nigerian Pidgin")]
)
def test_an_answer_names_the_language_the_learner_confirmed(code, name):
    saved = answer_in(ANSWER.format(name, code), NEW)

    assert (saved.language, saved.language_code) == (name, code)


def test_an_answer_with_no_language_names_none():
    saved = answer_in("Country: Nigeria (NG). Class: SS 3.", NEW)

    assert (saved.language, saved.language_code, saved.class_name) == ("", "", "SS 3")


def test_the_code_decides_not_the_name_in_the_text():
    saved = answer_in(ANSWER.format("Klingon", "yo"), NEW)

    assert saved.language == "Yoruba"


def test_a_language_the_form_did_not_offer_is_not_taken_and_the_class_still_is():
    saved = answer_in(ANSWER.format("Klingon", "tlh"), NEW)

    assert (saved.language, saved.class_name) == ("", "SS 3")


def test_the_language_the_form_started_on_is_taken_though_lessons_cannot_be_asked_in_it():
    context = NEW.model_copy(update={"form_language": "Spanish"})

    saved = answer_in(ANSWER.format("Spanish", "es"), context)

    assert (saved.language, saved.language_code) == ("Spanish", "es")


def test_a_language_the_app_knows_is_taken_when_left_alone_though_the_context_has_moved_on():
    saved = answer_in(ANSWER.format("Spanish", "es"), NEW)

    assert (saved.language_code, saved.language_changed) == ("es", False)


def test_a_language_nobody_showed_is_not_taken_and_the_class_still_is():
    saved = answer_in(ANSWER.format("Klingon", "tlh"), NEW)

    assert (saved.language, saved.class_name) == ("", "SS 3")


def test_a_language_the_plan_holds_is_taken_when_left_alone():
    context = NEW.model_copy(update={"plan_language": "Tamil"})

    saved = answer_in(ANSWER.format("Tamil", "tamil"), context)

    assert (saved.language, saved.language_changed) == ("Tamil", False)


@pytest.mark.parametrize(
    ("line", "changed"),
    [
        ("Hausa (ha)", False),
        ("Hausa (ha, was ha)", False),
        ("Hausa (ha, was yo)", True),
        ("Hausa (ha, was Yoruba)", True),
    ],
)
def test_the_answer_says_what_the_form_started_on_and_that_decides_if_it_changed(
    line, changed
):
    saved = answer_in(f"Country: Nigeria (NG). Language: {line}. Class: SS 3.", NEW)

    assert saved.language_changed is changed


def test_the_learners_saved_language_can_be_picked_back_after_a_mention():
    context = NEW.model_copy(
        update={"plan_language": "Spanish", "form_language": "Yoruba"}
    )

    form = form_for(context)
    saved = answer_in(
        "Country: Nigeria (NG). Language: Spanish (es, was yo). Class: SS 3.",
        context,
    )

    assert "es" in [o.code for o in form.languages]
    assert form.language == "yo"
    assert (saved.language_code, saved.language_changed) == ("es", True)


def test_a_language_lessons_cannot_be_asked_in_is_not_a_change_to_take_unless_it_is_saved():
    saved = answer_in(
        "Country: Nigeria (NG). Language: Spanish (es, was yo). Class: SS 3.", NEW
    )

    assert saved.language == ""


def test_whether_the_learner_changed_the_language_is_read_from_the_card_not_from_the_context():
    for context in (
        NEW,
        NEW.model_copy(update={"form_language": "English"}),
        NEW.model_copy(update={"language": "Hausa", "form_language": "Hausa"}),
    ):
        saved = answer_in(ANSWER.format("Yoruba", "yo"), context)

        assert (saved.language_code, saved.language_changed) == ("yo", False)


def test_the_learner_reads_in_the_language_their_answer_confirmed_for_the_rest_of_the_turn():
    saved = answer_in(ANSWER.format("Yoruba", "yo"), NEW)

    assert learner_with(NEW, saved).language == "Yoruba"
    assert (
        learner_with(
            NEW, answer_in("Country: Nigeria (NG). Class: SS 3.", NEW)
        ).language
        is None
    )


def test_a_language_asked_for_in_the_turn_is_where_the_form_starts():
    outputs = TurnOutputs()
    context = NEW.model_copy(update={"form_language": "English"})
    turn = Turn(context, "I want to learn AI in Yoruba")
    tools = {t.__name__: dspy.Tool(t) for t in tools_for(turn, outputs)}

    tools["set_language"](language="Yoruba", said="learn AI in Yoruba")
    tools["ask_about_you"]()

    form = next(c for c in outputs.cards if isinstance(c, DetailsCard))
    assert form.tool_result.structured_content.language == "yo"
    assert outputs.actions == [SetLanguage(language="Yoruba", language_code="yo")]
