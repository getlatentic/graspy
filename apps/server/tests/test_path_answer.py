"""What the learner chose on a path card, as its view's call to answer_path says it."""

import pytest
from pydantic import ValidationError

from app.agent.cards import PathChoice, PathStep, PlannedPath
from app.agent.context import LearnerContext, SubjectRef
from app.agent.path_answer import (
    MAX_STEPS,
    PathAnswer,
    describe_added,
    merged,
    path_answer,
)
from app.agent.reply import MAX_PATH_GOALS, AddPaths
from app.agent.title import MAX_GOAL, MAX_LEVEL, MAX_TITLE
from app.utils.slug import slugify

PLANNED = LearnerContext(
    planId="plan-1",
    country="Nigeria",
    language="English",
    gradeLevel="JSS 1",
    subjects=[SubjectRef(name="Mathematics", slug="mathematics")],
)


def chose(*courses: tuple[str, list[str | tuple[str, str]]]) -> PathAnswer:
    """A path card's answer: each course with its topics, a topic as a title or (title, level)."""
    return PathAnswer.model_validate(
        {
            "courses": [
                {
                    "subject": name,
                    "steps": [
                        {"title": step[0], "level": step[1]}
                        if isinstance(step, tuple)
                        else {"title": step}
                        for step in steps
                    ],
                }
                for name, steps in courses
            ]
        }
    )


def test_the_courses_and_the_topics_kept_are_read_in_the_order_the_card_sent_them():
    message = chose(
        ("Real analysis", [("Limits", "SS 3"), ("Sequences", "Undergraduate")]),
        ("Quantum computing", ["Qubits"]),
    )

    added = path_answer(message, PLANNED)

    assert added is not None
    first, second = added.paths
    assert (first.subject, first.slug) == ("Real analysis", "real-analysis")
    assert [(s.title, s.level) for s in first.steps] == [
        ("Limits", "SS 3"),
        ("Sequences", "Undergraduate"),
    ]
    assert [(s.title, s.level) for s in second.steps] == [("Qubits", "")]


@pytest.mark.parametrize(
    "answer",
    [
        {"courses": []},
        {"courses": [{"subject": "Chess", "steps": [{"title": " \u0000 "}]}]},
        {"courses": [{"subject": "  ", "steps": [{"title": "Openings"}]}]},
    ],
    ids=["nothing-chosen", "blank-topic", "blank-course"],
)
def test_an_answer_with_nothing_left_once_cleaned_adds_nothing(answer):
    assert path_answer(PathAnswer.model_validate(answer), PLANNED) is None


@pytest.mark.parametrize(
    "answer",
    [
        {"courses": [{"subject": "Chess", "steps": []}]},
        {
            "courses": [
                {"subject": "Chess", "steps": [{"title": "x"}] * (MAX_STEPS + 1)}
            ]
        },
        {
            "courses": [
                {"subject": f"C{n}", "steps": [{"title": "x"}]} for n in range(9)
            ]
        },
        {"courses": [{"subject": "x" * (MAX_GOAL + 1), "steps": [{"title": "x"}]}]},
        {"courses": [{"subject": "C", "steps": [{"title": "x" * (MAX_TITLE + 1)}]}]},
        {"courses": [{"subject": "C", "steps": [{"title": "x", "level": "x" * 500}]}]},
        {"courses": "Add to my plan: Chess"},
    ],
    ids=[
        "course-without-topics",
        "too-many-topics",
        "too-many-courses",
        "course-too-long",
        "title-too-long",
        "level-too-long",
        "text",
    ],
)
def test_an_answer_past_the_cards_caps_is_refused_whole(answer):
    with pytest.raises(ValidationError):
        PathAnswer.model_validate(answer)


def test_a_course_the_learner_has_is_not_added_again_whatever_its_spelling():
    message = chose(("Maths", ["Surds"]), ("Chess", ["Openings"]))

    added = path_answer(message, PLANNED)

    assert added is not None
    assert [p.subject for p in added.paths] == ["Chess"]


def test_a_course_named_twice_in_one_answer_is_added_once():
    message = chose(("Chess", ["Openings"]), ("chess", ["Endings"]))

    added = path_answer(message, PLANNED)

    assert added is not None
    assert [p.subject for p in added.paths] == ["Chess"]


def card(*courses: tuple[str, list[str]]) -> str:
    """A path card as the conversation keeps it."""
    return PathChoice(
        paths=[
            PlannedPath(
                subject=name,
                goal=name,
                steps=[PathStep(title=t, level="Beginner") for t in topics],
            )
            for name, topics in courses
        ]
    ).describe()


GAMES = card(("Chess", ["Openings", "Endings"]), ("Go", ["Ko"]))
CHESS_AGAIN = card(("Chess", ["Openings", "Endings", "Tactics"]))


def topics_of(answer: PathAnswer | None) -> list[tuple[str, list[str]]]:
    assert answer is not None
    return [(c.subject, [s.title for s in c.steps]) for c in answer.courses]


def test_the_newest_answer_to_a_card_replaces_its_earlier_ones_whole():
    first = chose(("Chess", ["Openings"]), ("Go", ["Ko"]))
    later = chose(("Chess", ["Endings"]))

    assert topics_of(merged([first, later], [GAMES])) == [("Chess", ["Endings"])]


def test_answers_to_different_cards_keep_each_course_once_as_it_was_chosen_last():
    first = chose(("Chess", ["Openings"]), ("Go", ["Ko"]))
    later = chose(("chess", ["Tactics"]))

    assert topics_of(merged([first, later], [GAMES, CHESS_AGAIN])) == [
        ("chess", ["Tactics"]),
        ("Go", ["Ko"]),
    ]


def test_no_answers_merge_into_none():
    assert merged([], [GAMES]) is None
    assert merged([PathAnswer(courses=[])], [GAMES]) is None


def test_a_slug_the_plan_holds_is_not_taken_again_but_numbered():
    held = PLANNED.model_copy(
        update={"subjects": [SubjectRef(name="Other", slug="chess")]}
    )

    added = path_answer(chose(("Chess", ["Openings"])), held)

    assert added is not None
    assert added.paths[0].slug == "chess-2"


def test_the_slug_is_the_one_the_app_makes_of_the_name():
    added = path_answer(chose(("Pré-calcul été", ["Limites"])), PLANNED)

    assert added is not None
    assert added.paths[0].slug == slugify("Pré-calcul été")


def test_the_courses_the_plan_has_no_room_for_are_left_out():
    many = PLANNED.model_copy(
        update={
            "subjects": [SubjectRef(name=f"S {n}", slug=f"s{n}") for n in range(14)]
        }
    )

    added = path_answer(chose(("A", ["x"]), ("B", ["y"])), many)

    assert added is not None
    assert [p.subject for p in added.paths] == ["A"]


def test_a_full_plan_adds_nothing():
    full = PLANNED.model_copy(
        update={
            "subjects": [SubjectRef(name=f"S {n}", slug=f"s{n}") for n in range(15)]
        }
    )

    assert path_answer(chose(("A", ["x"])), full) is None


def test_a_topic_listed_twice_is_kept_once():
    added = path_answer(chose(("Chess", ["Openings", "openings", "Endings"])), PLANNED)

    assert added is not None
    assert [s.title for s in added.paths[0].steps] == ["Openings", "Endings"]


def test_names_titles_and_levels_are_made_one_line():
    controls = "\u0000" + chr(0x202E)

    added = path_answer(
        chose((f"Real{controls}  analysis", [(f"Two{controls} lines", " SS   3 ")])),
        PLANNED,
    )

    assert added is not None
    [path] = added.paths
    assert path.subject == "Real analysis"
    assert (path.steps[0].title, path.steps[0].level) == ("Two lines", "SS 3")


def test_the_longest_names_the_card_allows_are_kept_whole():
    added = path_answer(
        chose(("g" * MAX_GOAL, [("t" * MAX_TITLE, "l" * MAX_LEVEL)])), PLANNED
    )

    assert added is not None
    [path] = added.paths
    assert len(path.subject) == MAX_GOAL
    assert (len(path.steps[0].title), len(path.steps[0].level)) == (
        MAX_TITLE,
        MAX_LEVEL,
    )


def test_no_more_courses_than_a_turn_offers():
    answer = chose(*[(f"Course {n}", ["Topic"]) for n in range(MAX_PATH_GOALS)])

    added = path_answer(answer, LearnerContext(planId="p"))

    assert added is not None
    assert len(added.paths) == MAX_PATH_GOALS


def test_the_tutor_is_told_what_was_chosen_and_to_start_one_lesson_and_not_to_say_it_is_ready():
    added = path_answer(chose(("Real analysis", ["Limits", "Sequences"])), PLANNED)

    told = describe_added(added)

    assert "Real analysis (Limits, Sequences)" in told
    assert "start_lesson" in told
    assert "Never say it is ready before it returns" in told
    assert "We'll begin with Limits, the first of your 2." in told
    assert "Never ask which to start with" in told


def test_the_start_line_counts_every_topic_added_across_the_courses():
    added = path_answer(
        chose(
            ("Real analysis", ["Limits", "Sequences"]),
            ("Quantum computing", ["Qubits", "Gates", "Circuits"]),
        ),
        PLANNED,
    )

    told = describe_added(added)

    assert "We'll begin with Limits, the first of your 5." in told


def test_the_start_line_is_left_out_when_no_topic_was_kept():
    told = describe_added(AddPaths(paths=[]))

    assert "We'll begin with" not in told
    assert "say so in your reply" not in told
    assert not told.rstrip().endswith(":")
