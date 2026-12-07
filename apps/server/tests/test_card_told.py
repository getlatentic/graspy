"""What the tutor is told of a card's answer: only what the turn saves of it, never the raw call; and
the course of a learner whose kept class is a level after school with no course yet."""

from card_calls import form_answer, path_choice
from test_about_you import NEW, run

from app.agent.about_you import details_in
from app.agent.closing import FORM_NOT_TAKEN, PATH_NOT_TAKEN, app_said
from app.agent.context import LearnerContext
from app.agent.details import DETAILS_KEPT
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


def test_a_kept_level_after_school_with_no_course_takes_the_course_the_learner_says():
    for grade in (
        "Undergraduate",
        "Undergraduate student",
        "Undergraduate student, studying ",
    ):
        _, outputs = run("set_details", kept_after_school(grade), course="Accounting")

        assert outputs.actions == [
            SetDetails(
                class_name="Undergraduate",
                country="Nigeria",
                course="Accounting",
                country_code="NG",
            )
        ], grade


def test_a_kept_class_with_its_course_or_a_school_class_is_never_changed():
    for grade in ("Undergraduate student, studying Law", "JSS 1"):
        result, outputs = run(
            "set_details", kept_after_school(grade), course="Accounting"
        )

        assert outputs.actions == [], grade
        assert DETAILS_KEPT in str(result)
