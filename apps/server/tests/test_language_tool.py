"""The language a learner asks to learn in: the model decides what they asked and quotes their words;
the tool saves a language only for words that are theirs, from this message, and name it."""

import dspy
import pytest
from stand_in import stand_in
from test_about_you import DONE, NEW, say, step
from test_tutor import finish
from workshops import FakePlanner, keeping, workshop

from app.agent.cards import DetailsCard, PathCard
from app.agent.context import LearnerContext
from app.agent.language import LanguageNow
from app.agent.language_said import names, quoted_from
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
IN_SPANISH = LearnerContext(
    planId="plan-1",
    country="Spain",
    language="Spanish",
    planLanguage="Spanish",
    gradeLevel="ESO 1",
)
YORUBA = SetLanguage(language="Yoruba", language_code="yo")
ENGLISH = SetLanguage(language="English", language_code="en")
SPANISH = SetLanguage(language="Spanish", language_code="es")
FIRST_MESSAGE = "I will like to learn in Yoruba, AI at SS3 nigerial level"
ASK = "I want to learn in Yoruba"


def tool_of(message: str, context: LearnerContext = KNOWN):
    outputs = TurnOutputs()
    tool = next(
        t
        for t in tools_for(Turn(context, message), outputs)
        if t.__name__ == "set_language"
    )
    return dspy.Tool(tool), outputs


def run(message: str, context: LearnerContext = KNOWN, **arguments):
    """A call of the language tool, as when the learner wrote `message`."""
    tool, outputs = tool_of(message, context)
    return tool(**arguments), outputs


def test_what_the_learner_asked_for_becomes_an_action_for_the_app():
    told, outputs = run(ASK, language="Yoruba", said="learn in Yoruba")

    assert outputs.actions == [YORUBA]
    assert "Yoruba" in told["done"]


@pytest.mark.parametrize("passed", ["yoruba", " YORUBA ", "Yorùbá", "Èdè Yorùbá"])
def test_the_name_the_model_passes_is_the_languages_whatever_its_spelling(passed):
    _, outputs = run("teach me in Yoruba please", language=passed, said="in Yoruba")

    assert outputs.actions == [YORUBA]


def test_pidgin_is_saved_under_the_name_lessons_are_translated_with():
    _, outputs = run(
        "Can you teach me in pidgin?", language="Nigerian Pidgin", said="in pidgin"
    )

    assert outputs.actions == [
        SetLanguage(language="Nigerian Pidgin", language_code="pcm")
    ]


def test_the_words_may_differ_from_the_message_in_case_accents_and_spacing():
    _, outputs = run(
        "Please  TEACH me in   Yorùbá now", language="Yoruba", said="teach me in yoruba"
    )

    assert outputs.actions == [YORUBA]


def test_a_language_lessons_cannot_be_written_in_is_refused_and_the_tutor_is_told_what_stays():
    told, outputs = run(
        "I want to learn in Klingon",
        KNOWN.model_copy(update={"language": "Yoruba"}),
        language="Klingon",
        said="in Klingon",
    )

    assert "stay in Yoruba" in told["error"]
    assert "never offer another language" in told["error"]
    assert "Nothing was done." in told["error"]
    assert outputs.actions == []


def test_words_that_are_not_in_the_learners_message_save_nothing():
    told, outputs = run(
        "Teach me fractions", language="Yoruba", said="teach me in Yoruba"
    )

    assert "own words" in told["error"] and "Nothing was saved" in told["error"]
    assert outputs.actions == []


def test_words_from_an_earlier_message_save_nothing_in_a_later_turn():
    told, outputs = run(
        "Country: Nigeria (NG). Class: SS 3.", language="Yoruba", said=ASK
    )

    assert "error" in told and outputs.actions == []


def test_words_that_do_not_name_the_language_save_nothing():
    told, outputs = run(
        "I want to learn in Yoruba", language="Hausa", said="learn in Yoruba"
    )

    assert "error" in told and outputs.actions == []


def test_a_language_that_is_only_part_of_a_word_is_not_named():
    told, outputs = run(
        "I live in Yorubaland", language="Yoruba", said="I live in Yorubaland"
    )

    assert "error" in told and outputs.actions == []


def test_empty_words_save_nothing():
    told, outputs = run(ASK, language="Yoruba", said="  ")

    assert "error" in told and outputs.actions == []


def test_asking_for_english_again_switches_back():
    context = KNOWN.model_copy(update={"language": "Yoruba"})

    _, outputs = run(
        "Please teach me in English from now on",
        context,
        language="English",
        said="teach me in English",
    )

    assert outputs.actions == [ENGLISH]


def test_a_language_the_lessons_are_already_in_changes_nothing():
    told, outputs = run("in English please", language="English", said="in English")

    assert "already" in told["note"]
    assert outputs.actions == []

    told, outputs = run(
        "in Yoruba please",
        KNOWN.model_copy(update={"language": "Yoruba"}),
        language="Yoruba",
        said="in Yoruba",
    )
    assert outputs.actions == []


def test_a_learner_on_a_plan_in_another_language_can_ask_for_it_back():
    in_yoruba = IN_SPANISH.model_copy(update={"language": "Yoruba"})

    told, outputs = run(
        "Back to Spanish please", in_yoruba, language="spanish", said="Back to Spanish"
    )

    assert outputs.actions == [SPANISH]
    assert "Spanish" in told["done"]


def test_a_plans_language_is_asked_for_by_its_own_words_too():
    in_yoruba = IN_SPANISH.model_copy(update={"language": "Yoruba"})

    _, outputs = run(
        "Cambia a Español por favor",
        in_yoruba,
        language="Spanish",
        said="Cambia a Español",
    )

    assert outputs.actions == [SPANISH]


def test_a_language_that_is_not_the_plans_own_or_one_lessons_come_in_is_refused():
    told, outputs = run(
        "Teach me in French", IN_SPANISH, language="French", said="in French"
    )

    assert "error" in told and outputs.actions == []


def _tools(message: str = ASK):
    outputs = TurnOutputs()
    return {
        t.__name__: dspy.Tool(t) for t in tools_for(Turn(KNOWN, message), outputs)
    }, outputs


async def _lesson(tools) -> str:
    return str(await tools["start_lesson"].acall(topic="Limits"))


async def test_a_lesson_waits_in_a_turn_where_the_words_were_refused_and_not_otherwise():
    tools, _ = _tools()

    assert "not settled" not in await _lesson(tools)
    tools["set_language"](language="Yoruba", said="teach my cousin")
    assert "not settled" in await _lesson(tools)
    tools["set_language"](language="Yoruba", said="learn in Yoruba")
    assert "not settled" not in await _lesson(tools)


async def test_a_language_lessons_cannot_be_written_in_does_not_hold_a_lesson_back():
    tools, _ = _tools()

    tools["set_language"](language="Klingon", said="in Klingon")

    assert "not settled" not in await _lesson(tools)


async def test_a_refused_call_after_a_saved_language_does_not_block_the_lesson():
    tools, outputs = _tools()
    tools["set_language"](language="Yoruba", said="learn in Yoruba")

    tools["set_language"](language="Yoruba", said="teach my cousin")

    assert outputs.actions == [YORUBA]
    assert "not settled" not in await _lesson(tools)


@pytest.mark.parametrize(
    "message",
    [
        "Country: Nigeria (NG). Class: Undergraduate. Course: Teaching in Yoruba.",
        "Add to my plan:\nCourse: Teaching in Yoruba\n- Limits | SS 3",
    ],
)
def test_a_message_the_app_wrote_never_asks_for_a_language(message):
    told, outputs = run(message, language="Yoruba", said="Teaching in Yoruba")

    assert "error" in told and outputs.actions == []


def test_the_words_are_checked_whole_and_in_any_accent():
    yoruba = lesson_language_named("Yoruba")

    assert names(yoruba.spellings(), "mo fe ko eko ni Yorùbá")
    assert not names(yoruba.spellings(), "Yorubaland is a place")
    assert quoted_from("TEACH  me", "Please teach me in Yoruba")
    assert not quoted_from("teach us", "Please teach me in Yoruba")
    assert not quoted_from("", "Please teach me in Yoruba")


@pytest.mark.parametrize(
    ("said", "message"),
    [
        ("I\u2019d like Yoruba", "I'd like Yoruba please"),
        ("I'd like Yoruba", "I\u2019d like Yoruba please"),
        ("teach me \u201cin Yoruba\u201d", 'teach me "in Yoruba" now'),
        ("Yoruba \u2013 please", "Yoruba - please"),
        ("teach me in Yoruba...", "teach me in Yoruba please"),
        ("teach me in Yoruba\u2026", "Hello, teach me in Yoruba"),
    ],
)
def test_a_faithful_quote_is_not_refused_for_its_punctuation(said, message):
    assert quoted_from(said, message)


def test_every_language_is_english_or_one_the_lesson_pipeline_translates():
    for language in LESSON_LANGUAGES:
        assert language.name == "English" or needs_translation(language.name)


def test_the_language_does_not_count_as_a_change_to_the_plan_so_it_comes_with_one():
    outputs = TurnOutputs()
    turn = Turn(KNOWN.model_copy(update={"empty_plan": True}), "Add Physics in Yoruba")
    tools = {t.__name__: t for t in tools_for(turn, outputs)}

    dspy.Tool(tools["set_language"])(language="Yoruba", said="in Yoruba")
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

    async def plan_path(
        self, country, language, grade_level, goal, revision=None, known=""
    ):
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
        dspy.Tool(tools["set_language"])(language="Yoruba", said="in Yoruba")
    await dspy.Tool(tools["propose_path"]).acall(goals=["AI"])

    assert planner.languages == [planned_in]


async def test_a_language_asked_for_after_a_course_was_offered_is_not_taken_up():
    outputs = TurnOutputs()
    turn = Turn(KNOWN, "AI in Yoruba", workshop=workshop(AskedPlanner()))
    tools = {t.__name__: t for t in tools_for(turn, outputs)}

    await dspy.Tool(tools["propose_path"]).acall(goals=["AI"])
    told = dspy.Tool(tools["set_language"])(language="Yoruba", said="in Yoruba")

    assert "not changed yet" in told["error"]
    assert [a for a in outputs.actions if isinstance(a, SetLanguage)] == []


async def turn_of(
    context, message, script, planner=None, memory=None, with_model=False
):
    lm, model = stand_in(script)
    with model:
        items = [
            item
            async for item in Tutor(
                memory or InMemoryConversationStore(), planner or FakePlanner()
            ).stream("c", message, context, caller=Caller(None, keeping()))
        ]
    assert isinstance(items[-1], TutorReply)
    return (items[-1], lm) if with_model else items[-1]


async def test_the_model_is_given_the_tool_with_both_arguments_required_and_when_not_to_call_it():
    """Read from what the model is sent, not from the function: the schema and the rules."""
    _, lm = await turn_of(NEW, ASK, finish("Hi."), with_model=True)
    sent = "\n".join(str(m["content"]) for m in lm.history[0]["messages"])

    described = sent[sent.index("set_language, whose description is") :]
    described = described[: described.index("(15)")]
    assert (
        "It takes arguments {'language': {'type': 'string'}, 'said': {'type': 'string'}}"
        in described
    )
    for example in (
        "don't teach me in Yoruba",
        "teach my daughter in Yoruba",
        "I want to learn Yoruba",
        "how do you say hello in Yoruba",
    ):
        assert example in described
    assert "copied exactly" in described
    rules = sent[sent.index("to learn in a language, such as Yoruba") :][:1400]
    assert "`said`" in rules and "don't teach me in Yoruba" in rules
    assert "Ada is struggling" in rules


async def test_a_first_message_naming_a_language_a_goal_and_a_class_gives_the_form_and_the_language():
    reply = await turn_of(
        NEW,
        FIRST_MESSAGE,
        [
            step("set_language", language="Yoruba", said="learn in Yoruba"),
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
            step("set_language", language="Yoruba", said="learn in Yoruba"),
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
        [
            step("set_language", language="Yoruba", said="learn in Yoruba"),
            DONE,
            say("Ó dára."),
        ],
        memory=memory,
    )

    assert YORUBA not in reply.actions
