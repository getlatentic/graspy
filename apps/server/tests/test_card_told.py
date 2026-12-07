"""What the tutor is told of a card's answer: only what the turn saves of it, never the raw call; and
what set_details does for a learner whose class is kept, or was never kept."""

from card_calls import form_answer, path_choice
from test_about_you import DONE, NEW, reply_to, run, say

from app.agent.about_you import details_in, form_card
from app.agent.cards import DetailsCard
from app.agent.closing import FORM_NOT_TAKEN, PATH_NOT_TAKEN, app_said
from app.agent.context import LearnerContext
from app.agent.details import DETAILS_KEPT
from app.agent.memory import Exchange, InMemoryConversationStore
from app.agent.reply import SetDetails

KEPT = LearnerContext(gradeLevel="JSS 1")
STRAY_PATH = path_choice({"Chess": [("Openings", "Beginner")]})


def test_a_saved_form_answer_is_told_as_saved():
    calls = form_answer("SK", "Grade 7")

    told = app_said(calls, details_in(calls, NEW), None)

    assert told == "They answered the About you form: Slovakia, Grade 7."


def test_a_form_answer_the_turn_does_not_save_is_told_as_not_saved():
    calls = form_answer("SK", "Grade 7")

    told = app_said(calls, details_in(calls, KEPT), None)

    assert told == FORM_NOT_TAKEN
    assert "Grade 7" not in told


def test_a_path_answer_nothing_is_added_of_is_told_as_not_added():
    told = app_said(STRAY_PATH, None, None)

    assert told == PATH_NOT_TAKEN
    assert "Chess" not in told


def test_nothing_done_in_the_app_says_nothing():
    assert app_said([], None, None) == ""


def kept_after_school(grade: str) -> LearnerContext:
    return LearnerContext(gradeLevel=grade, countryCode="NG", country="Nigeria")


def test_a_kept_class_is_never_changed_and_nothing_is_said_to_be_saved():
    for grade in (
        "Undergraduate student",
        "Undergraduate student, studying Law",
        "JSS 1",
    ):
        result, outputs = run(
            "set_details", kept_after_school(grade), course="Accounting"
        )

        assert outputs.actions == [], grade
        assert DETAILS_KEPT in str(result)


def test_a_course_alone_asks_for_the_class_and_the_class_in_words_saves_both():
    """An older conversation whose form answer named a level after school with no course kept
    nothing: the course alone asks the class, and the class said in words saves both."""
    learner = LearnerContext(countryCode="NG", country="Nigeria", emptyPlan=True)

    result, outputs = run("set_details", learner, course="Accounting")
    assert outputs.actions == []
    assert "Their class is not known" in str(result)

    _, outputs = run(
        "set_details", learner, class_name="Undergraduate", course="Accounting"
    )
    assert outputs.actions == [
        SetDetails(
            class_name="Undergraduate",
            country="Nigeria",
            course="Accounting",
            country_code="NG",
        )
    ]


async def test_a_form_answer_the_turn_refuses_brings_the_form_back_to_answer():
    """The card shows what the learner pressed, but nothing was saved: the tutor is told so, and
    the form comes again though it was the last card."""
    memory = InMemoryConversationStore()
    await memory.append(
        "c",
        Exchange(message="Hi", answer="About you", card=form_card(NEW).describe()),
    )
    crafted = form_answer("NG", "SS 3", language=("de", "German"), started_on="en")

    reply = await reply_to(
        NEW, [DONE, say("That was not saved.")], "Continue", memory, calls=crafted
    )

    assert [type(card) for card in reply.cards] == [DetailsCard]
