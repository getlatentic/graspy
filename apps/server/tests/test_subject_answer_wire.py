"""The learner's answer to the subjects card is one format on three sides: the view writes it, the
web app reads it for the bubble, the tutor's rules name it. They share tests/fixtures/subject-answers.json."""

import json
from pathlib import Path

import pytest

from app.agent.subject_offer import ANSWER_HEAD
from app.agent.title import MAX_GOAL, clean_title

FIXTURE = json.loads(
    (Path(__file__).parents[3] / "tests/fixtures/subject-answers.json").read_text()
)


def test_the_answer_begins_with_the_words_the_rules_name():
    assert FIXTURE["head"] == ANSWER_HEAD


def test_the_goal_is_cut_to_the_length_the_server_keeps_of_a_goal():
    assert FIXTURE["maxGoal"] == MAX_GOAL


@pytest.mark.parametrize("answer", FIXTURE["answers"], ids=lambda a: a["text"][:40])
def test_an_answer_is_the_head_the_goal_and_a_full_stop(answer):
    assert answer["text"] == f"{ANSWER_HEAD} {answer['goal']}."
    assert len(answer["goal"]) <= MAX_GOAL


@pytest.mark.parametrize("answer", FIXTURE["answers"], ids=lambda a: a["text"][:40])
def test_the_server_keeps_a_goal_as_the_card_wrote_it(answer):
    assert clean_title(answer["goal"], MAX_GOAL) == answer["goal"]


def test_a_goal_is_cut_by_whole_characters_never_in_the_middle_of_one():
    cut = next(a for a in FIXTURE["answers"] if len(a["typed"]) > MAX_GOAL - 1)

    assert len(cut["goal"]) == MAX_GOAL
    assert cut["goal"].encode("utf-8").decode("utf-8") == cut["goal"]
