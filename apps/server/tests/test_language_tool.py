"""The language a learner asks to learn in: saved only from their own words, and what is written
for them after it follows it."""

import dspy
import pytest
from stand_in import stand_in
from test_about_you import DONE, NEW, say, step
from test_tutor import finish
from workshops import FakePlanner, keeping, workshop

from app.agent.cards import DetailsCard, PathCard
from app.agent.context import LearnerContext, SubjectRef
from app.agent.language import LanguageNow
from app.agent.language_said import names
from app.agent.memory import InMemoryConversationStore
from app.agent.reply import ChangeSubjects, SetDetails, SetLanguage
from app.agent.toolkit import Turn, TurnOutputs, tools_for
from app.agent.tutor import Tutor, TutorReply
from app.caller import Caller
from app.config.languages import (
    LESSON_LANGUAGES,
    lesson_language_named,
    needs_translation,
)

KNOWN = LearnerContext(
    planId="plan-1", country="Nigeria", countryCode="NG", gradeLevel="JSS 1"
)
YORUBA = SetLanguage(language="Yoruba", language_code="yo")
ENGLISH = SetLanguage(language="English", language_code="en")
FIRST_MESSAGE = "I will like to learn in Yoruba, AI at SS3 nigerial level"


def run(message: str, context: LearnerContext = KNOWN, **arguments):
    """A call of the language tool, as when the learner wrote `message`."""
    outputs = TurnOutputs()
    tool = next(
        t
        for t in tools_for(Turn(context, message), outputs)
        if t.__name__ == "set_language"
    )
    return dspy.Tool(tool)(**arguments), outputs


def test_what_the_learner_asked_for_becomes_an_action_for_the_app():
    told, outputs = run("I want to learn in Yoruba", language="Yoruba")

    assert outputs.actions == [YORUBA]
    assert "Yoruba" in told["done"]


@pytest.mark.parametrize("passed", ["yoruba", " YORUBA ", "Yorùbá", "Èdè Yorùbá"])
def test_the_name_the_model_passes_is_the_languages_whatever_its_spelling(passed):
    _, outputs = run("teach me in Yoruba please", language=passed)

    assert outputs.actions == [YORUBA]


def test_pidgin_is_saved_under_the_name_lessons_are_translated_with():
    _, outputs = run("Can you teach me in pidgin?", language="Nigerian Pidgin")

    assert outputs.actions == [
        SetLanguage(language="Nigerian Pidgin", language_code="pcm")
    ]


def test_a_language_lessons_cannot_be_written_in_is_refused_and_the_tutor_is_told_what_stays():
    told, outputs = run(
        "I want to learn in Klingon",
        KNOWN.model_copy(update={"language": "Yoruba"}),
        language="Klingon",
    )

    assert "stay in Yoruba" in told["error"]
    assert "never offer another language" in told["error"]
    assert "Nothing was done." in told["error"]
    assert outputs.actions == []


def test_a_language_the_learner_did_not_ask_for_is_never_saved():
    """The model guessed it from the language they write in, or from their country."""
    told, outputs = run("Teach me fractions", language="Yoruba")

    assert "not asked for that language" in told["error"]
    assert outputs.actions == []


def test_a_language_asked_for_someone_else_is_never_saved():
    told, outputs = run("Teach my cousin in Yoruba", language="Yoruba")

    assert "someone else" in told["error"]
    assert outputs.actions == []


@pytest.mark.parametrize(
    "message",
    [
        "Can you teach him in Yoruba",
        "My little brother wants to learn in Yoruba",
        "It is for her, in Yoruba",
    ],
)
def test_someone_else_is_told_by_a_relation_or_a_pronoun(message):
    told, _ = run(message, language="Yoruba")

    assert "someone else" in told["error"]


def test_the_learner_who_then_says_it_is_for_themselves_is_heard():
    outputs = TurnOutputs()
    turn = Turn(
        KNOWN,
        "No, I want to learn in Yoruba myself",
        earlier_messages=("Teach my cousin in Yoruba",),
    )
    tool = next(t for t in tools_for(turn, outputs) if t.__name__ == "set_language")

    dspy.Tool(tool)(language="Yoruba")

    assert outputs.actions == [YORUBA]


@pytest.mark.parametrize(
    "message",
    [
        "in Yoruba",
        "I want to learn in Yoruba",
        "Please teach me in Yoruba",
        "can you write the lessons in Yoruba",
        "Yoruba please",
        "switch to Yoruba",
        "change to yoruba",
        "My mother tongue is Yoruba, teach me in Yoruba",
        "Teach Coding in Yoruba",
        "Teach me in Yoruba, the class is SS3",
        "Teach me about the people of Nigeria in Yoruba",
        "My mother's language is Yoruba, teach me in Yoruba",
        "Not English but Yoruba",
        "I dont understand explain in Yoruba",
        "Please explain word problems in Yoruba",
        "Yoruba",
        "Teach me in Yoruba please",
    ],
)
def test_a_message_that_asks_for_the_language_for_the_learner_saves_it(message):
    _, outputs = run(message, language="Yoruba")

    assert outputs.actions == [YORUBA]


@pytest.mark.parametrize(
    "message",
    [
        "My mother tongue is Yoruba",
        "I am Yoruba",
        "I do not want Yoruba",
        "not in Yoruba please",
        "teach me in English, not Yoruba",
        "I want to learn Yoruba",
        "I have a Yoruba class today",
        "Help me with my Yoruba lesson",
        "Yoruba subject notes",
        "How do you say hello in Yoruba",
        "What is AI in Yoruba?",
        "I live in Yoruba land, teach me fractions",
        "Translate good morning in Yoruba",
    ],
)
def test_a_message_that_only_mentions_the_language_saves_nothing(message):
    told, outputs = run(message, language="Yoruba")

    assert "not asked for that language" in told["error"]
    assert outputs.actions == []


def test_a_subject_of_the_plan_is_taught_not_taken_for_a_person():
    known = KNOWN.model_copy(
        update={"subjects": [SubjectRef(name="Photography", slug="photography")]}
    )

    _, outputs = run("Teach Photography in Yoruba", known, language="Yoruba")

    assert outputs.actions == [YORUBA]


def test_naija_alone_is_not_pidgin():
    told, outputs = run("Teach me in Naija", language="Nigerian Pidgin")

    assert "error" in told and outputs.actions == []


def test_english_inside_an_english_subject_message_does_not_switch_back():
    told, outputs = run(
        "Help me with my English essay",
        KNOWN.model_copy(update={"language": "Yoruba"}),
        language="English",
    )

    assert "error" in told and outputs.actions == []


@pytest.mark.parametrize(
    "message",
    [
        "Teach Ada in Yoruba",
        "teach the kids in Yoruba",
        "I want my class to learn in Yoruba",
        "Teach my students in Yoruba",
        "Lessons for the children in Yoruba",
        "teach ada in Yoruba",
        "Teach Ada maths in Yoruba",
        "I want Ada to learn in Yoruba",
        "Ada wants lessons in Yoruba",
        "Explain to Ada in Yoruba",
        "It is for her, in Yoruba",
        "Help my mother learn in Yoruba",
    ],
)
def test_a_language_asked_for_a_named_group_or_person_is_never_saved(message):
    told, outputs = run(message, language="Yoruba")

    assert "someone else" in told["error"]
    assert outputs.actions == []


def test_the_form_answer_is_never_the_learners_word_for_a_language():
    outputs = TurnOutputs()
    turn = Turn(KNOWN, "Country: Nigeria (NG). Class: SS 3.")
    tool = next(t for t in tools_for(turn, outputs) if t.__name__ == "set_language")

    told = dspy.Tool(tool)(language="Yoruba")

    assert "error" in told and outputs.actions == []


def test_asking_for_english_again_switches_back():
    context = KNOWN.model_copy(update={"language": "Yoruba"})

    _, outputs = run(
        "Please teach me in English from now on", context, language="English"
    )

    assert outputs.actions == [ENGLISH]


def test_a_language_the_lessons_are_already_in_changes_nothing():
    told, outputs = run("in English please", language="English")

    assert "already" in told["note"]
    assert outputs.actions == []

    told, outputs = run(
        "in Yoruba please",
        KNOWN.model_copy(update={"language": "Yoruba"}),
        language="Yoruba",
    )
    assert outputs.actions == []


def test_a_name_is_found_as_a_whole_word_in_any_accent():
    yoruba = lesson_language_named("Yoruba")

    assert names(yoruba, "mo fe ko eko ni Yorùbá")
    assert not names(yoruba, "Yorubaland is a place")


def test_every_language_is_english_or_one_the_lesson_pipeline_translates():
    for language in LESSON_LANGUAGES:
        assert language.name == "English" or needs_translation(language.name)


def test_the_language_does_not_count_as_a_change_to_the_plan_so_it_comes_with_one():
    outputs = TurnOutputs()
    turn = Turn(KNOWN.model_copy(update={"empty_plan": True}), "Add Physics in Yoruba")
    tools = {t.__name__: t for t in tools_for(turn, outputs)}

    dspy.Tool(tools["set_language"])(language="Yoruba")
    dspy.Tool(tools["change_subjects"])(add=["Physics"])

    assert [type(a) for a in outputs.actions] == [SetLanguage, ChangeSubjects]


def test_what_a_turn_asked_for_reaches_the_tools_that_write_for_the_learner():
    now = LanguageNow()

    assert now.of(KNOWN).language is None
    now.asked = "Yoruba"
    assert now.of(KNOWN).language == "Yoruba"


class AskedPlanner(FakePlanner):
    """Keeps the language each path was planned in."""

    def __init__(self) -> None:
        super().__init__()
        self.languages: list[str] = []

    async def plan_path(self, country, language, grade_level, goal, revision=None):
        self.languages.append(language)
        return await super().plan_path(country, language, grade_level, goal)


@pytest.mark.parametrize(
    ("first", "planned_in"), [(True, "Yoruba"), (False, "English")]
)
async def test_a_course_is_planned_in_the_language_asked_for_in_the_same_message(
    first, planned_in
):
    planner = AskedPlanner()
    turn = Turn(KNOWN, "AI in Yoruba", workshop=workshop(planner))
    tools = {t.__name__: t for t in tools_for(turn, TurnOutputs())}

    if first:
        dspy.Tool(tools["set_language"])(language="Yoruba")
    await dspy.Tool(tools["propose_path"]).acall(goals=["AI"])

    assert planner.languages == [planned_in]


async def test_a_language_asked_for_after_a_course_was_offered_is_not_taken_up():
    outputs = TurnOutputs()
    turn = Turn(KNOWN, "AI in Yoruba", workshop=workshop(AskedPlanner()))
    tools = {t.__name__: t for t in tools_for(turn, outputs)}

    await dspy.Tool(tools["propose_path"]).acall(goals=["AI"])
    told = dspy.Tool(tools["set_language"])(language="Yoruba")

    assert "not changed yet" in told["error"]
    assert [a for a in outputs.actions if isinstance(a, SetLanguage)] == []


async def turn_of(context, message, script, planner=None, memory=None) -> TutorReply:
    _, model = stand_in(script)
    with model:
        items = [
            item
            async for item in Tutor(
                memory or InMemoryConversationStore(), planner or FakePlanner()
            ).stream("c", message, context, caller=Caller(None, keeping()))
        ]
    assert isinstance(items[-1], TutorReply)
    return items[-1]


async def test_a_first_message_naming_a_language_a_goal_and_a_class_gives_the_form_and_the_language():
    reply = await turn_of(
        NEW,
        FIRST_MESSAGE,
        [
            step("set_language", language="Yoruba"),
            step("ask_about_you", country="Nigeria", class_name="SS 3"),
            DONE,
            say("Jẹ́ kí a bẹ̀rẹ̀ lórí AI lẹ́yìn tí o bá jẹ́rìí sí i."),
        ],
    )

    assert reply.actions == [YORUBA]
    assert [type(card) for card in reply.cards] == [DetailsCard]
    assert not any(isinstance(a, SetDetails) for a in reply.actions)


async def test_the_language_is_kept_whichever_the_model_calls_first():
    reply = await turn_of(
        NEW,
        FIRST_MESSAGE,
        [
            step("ask_about_you", country="Nigeria", class_name="SS 3"),
            step("set_language", language="Yoruba"),
            DONE,
            say("Jẹ́ kí a bẹ̀rẹ̀."),
        ],
    )

    assert reply.actions == [YORUBA]
    assert [type(card) for card in reply.cards] == [DetailsCard]


async def test_after_the_form_the_course_is_planned_in_the_language_the_app_kept():
    planner = AskedPlanner()
    kept = LearnerContext(emptyPlan=True, language="Yoruba")

    reply = await turn_of(
        kept,
        "Country: Nigeria (NG). Class: SS 3.",
        [step("propose_path", goals=["AI"]), DONE, say("Eyi ni ọ̀nà rẹ.")],
        planner,
    )

    assert planner.languages == ["Yoruba"]
    assert [type(card) for card in reply.cards] == [PathCard]
    assert [type(a) for a in reply.actions] == [SetDetails]


async def test_an_earlier_message_naming_the_language_does_not_save_it_in_a_later_turn():
    """Only the learner's message of the turn asks: the form answer that follows the first message
    saves nothing, and the learner is asked to say it."""
    memory = InMemoryConversationStore()
    await turn_of(NEW, FIRST_MESSAGE, finish("Form."), memory=memory)

    reply = await turn_of(
        LearnerContext(emptyPlan=True),
        "Country: Nigeria (NG). Class: SS 3.",
        [step("set_language", language="Yoruba"), DONE, say("Ó dára.")],
        memory=memory,
    )

    assert YORUBA not in reply.actions
