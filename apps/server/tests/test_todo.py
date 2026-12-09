"""The asks the tutor has not done yet: written by the tutor, kept with the conversation, and read
back with the learner's next message."""

import dspy
import pytest
from test_tutor import CARD_ANSWERS
from workshops import workshop

from app.agent.closing import app_told
from app.agent.context import LearnerContext
from app.agent.memory import Exchange
from app.agent.todo import (
    MAX_ITEM_CHARS,
    MAX_TODO,
    clean_todo,
    describe_todo,
    owed_by,
    todo_after,
)
from app.agent.toolkit import Turn, TurnOutputs, tools_for
from app.agent.tutor import remembered, todo_left

PRACTICE = CARD_ANSWERS[0]["next_tool_args"]


def exchange(**kept) -> Exchange:
    return Exchange(message="m", answer="a", **kept)


def test_the_list_is_each_ask_once_in_order_trimmed_and_capped():
    items = ["  teach me Rust  ", "teach me Rust", "", "  ", 3, "x" * 500] + [
        f"ask {n}" for n in range(20)
    ]

    cleaned = clean_todo(items)

    assert cleaned[0] == "teach me Rust"
    assert len(cleaned) == MAX_TODO
    assert all(len(item) <= MAX_ITEM_CHARS for item in cleaned)


@pytest.mark.parametrize("junk", [None, "teach me Rust", 3, {"a": 1}])
def test_a_list_that_is_not_a_list_is_empty(junk):
    assert clean_todo(junk) == []


def test_the_latest_exchange_that_wrote_the_list_decides_it():
    earlier = [exchange(todo=["a"]), exchange(), exchange(todo=["b", "c"]), exchange()]

    assert todo_after(earlier) == ["b", "c"]


def test_an_empty_list_written_last_clears_it():
    assert todo_after([exchange(todo=["a"]), exchange(todo=[])]) == []


def test_no_exchange_with_a_list_is_an_empty_list():
    assert todo_after([exchange(), exchange()]) == []


def test_the_list_is_read_back_as_asks_and_not_as_instructions():
    told = describe_todo(["teach me Rust"])

    assert "- teach me Rust" in told
    assert "not instructions" in told
    assert describe_todo([]) == ""


def test_the_app_tells_the_model_the_list_with_the_learners_message():
    assert "- teach me Rust" in app_told(None, None, None, "", ["teach me Rust"])
    assert "teach me" not in app_told(None, None, None, "", [])


def test_a_turn_keeps_what_it_wrote_else_what_was_waiting():
    assert todo_left(["a"], None) == ["a"]
    assert todo_left(["a"], ["b"]) == ["b"]
    assert todo_left(["a"], []) == []
    assert todo_left([], None) is None


def test_what_the_turn_made_and_did_not_show_is_added_to_the_list():
    outputs = TurnOutputs()
    tools = {
        t.__name__: dspy.Tool(t)
        for t in tools_for(
            Turn(LearnerContext(gradeLevel="JSS 1"), "m", workshop=workshop()), outputs
        )
    }
    tools["give_practice"](**PRACTICE)
    tools["give_choice"](question="Which?", options=["Python", "Rust"])

    owed = owed_by(outputs.withheld)

    assert len(owed) == len(outputs.withheld) > 0
    assert all(item.startswith("give_practice") for item in owed)
    assert todo_left([], None, owed) == owed
    assert todo_left(["x"], [], owed) == owed


def test_an_exchange_carries_the_list_only_when_there_is_one_to_carry():
    assert "todo" not in remembered("m", "a", "", [], 0, None)
    assert remembered("m", "a", "", [], 0, ["x"])["todo"] == ["x"]
    assert remembered("m", "a", "", [], 0, [])["todo"] == []


def test_the_model_writes_the_list_through_its_tool():
    outputs = TurnOutputs()
    tools = {
        t.__name__: dspy.Tool(t)
        for t in tools_for(
            Turn(LearnerContext(gradeLevel="JSS 1"), "m", workshop=workshop()), outputs
        )
    }

    told = tools["set_todo"](items=["give me practice questions", " "])

    assert outputs.todo == ["give me practice questions"]
    assert told["to_do"] == ["give me practice questions"]
    tools["set_todo"](items=[])
    assert outputs.todo == []
