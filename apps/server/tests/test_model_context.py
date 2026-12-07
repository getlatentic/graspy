"""What a card asked the app to keep in the tutor's context (ui/update-model-context): read from the
learner's next message, given to the tutor as the card's own words, and remembered with the
exchange so later turns still read it."""

import pytest
from stand_in import stand_in
from test_a2a import FakeTutor, agent_app, turn
from test_tutor import finish
from workshops import keeping

from app.agent.context import LearnerContext
from app.agent.memory import InMemoryConversationStore
from app.agent.model_context import MAX_CONTEXT, model_context
from app.agent.tutor import Tutor, TutorReply
from app.caller import Caller

KEPT = "The learner is on question 3 of 5 and has 2 right."


@pytest.mark.parametrize(
    ("parts", "read"),
    [
        ([], ""),
        ([{"text": "hi"}], ""),
        ([{"data": {"modelContext": f"  {KEPT}\n"}}], KEPT),
        ([{"data": {"modelContext": {"text": KEPT}}}], ""),
        ([{"data": {"modelContext": 3}}], ""),
        ([{"data": "x"}, {"data": {"modelContext": KEPT}}], KEPT),
    ],
    ids=["none", "text-only", "stripped", "not-text", "number", "second-part"],
)
def test_the_context_is_the_text_a_card_kept_or_nothing(parts, read):
    assert model_context(parts) == read


def test_a_context_past_the_cap_is_cut_to_it():
    assert (
        model_context([{"data": {"modelContext": "x" * 10_000}}]) == "x" * MAX_CONTEXT
    )


async def test_a_turn_over_a2a_gives_the_tutor_the_context_its_message_carried():
    tutor = FakeTutor()

    await turn(agent_app(tutor), "Next", data={"modelContext": KEPT})
    await turn(agent_app(tutor), "Next")

    assert tutor.model_contexts == [KEPT, ""]


async def ask(memory, message: str, context: str = ""):
    lm, model = stand_in(finish("Well done."))
    with model:
        items = [
            item
            async for item in Tutor(memory).stream(
                "c",
                message,
                LearnerContext(),
                model_context=context,
                caller=Caller(None, keeping()),
            )
        ]
    assert isinstance(items[-1], TutorReply)
    return "\n".join(
        str(message["content"]) for entry in lm.history for message in entry["messages"]
    )


async def test_the_tutor_reads_the_context_as_the_cards_words_and_later_turns_still_do():
    memory = InMemoryConversationStore()

    first = await ask(memory, "How am I doing?", KEPT)
    later = await ask(memory, "And now?")

    assert f"in its own words:\n{KEPT}" in first
    [exchange] = (await memory.load("c")).exchanges[:1]
    assert exchange["context"] == KEPT
    assert f"(A card kept this in your context.\n{KEPT})" in later


async def test_a_message_without_context_keeps_none():
    memory = InMemoryConversationStore()

    read = await ask(memory, "Hello")

    assert "in its own words" not in read
    assert "context" not in (await memory.load("c")).exchanges[-1]
