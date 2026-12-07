"""What a learner's own answer changes in their plan reaches the app before the tutor writes: the
tutor reports it first, the runner keeps it as an `actions` event, and both transports carry it."""

import pytest
from stand_in import stand_in
from test_a2a import FakeTutor, agent_app, turn
from test_about_you import DONE, say
from test_durable_turn import durable_app
from test_lesson_start import ADD, ADDED, CHOSEN, PLANNED, tutor
from test_turn_frames import keep
from workshops import ScriptedMaking, keeping, memory_showing

from app.agent.reply import actions_wire
from app.agent.streaming import ActionsReady, AnswerDelta
from app.caller import Caller
from app.chatlog import kinds
from app.chatlog.log import ChatLog
from app.local_d1 import LocalD1
from app.turns.frames import pending
from app.turns.relay import SHOWN


async def items_of(message, memory=None, calls=None):
    _, model = stand_in([DONE, say("Starting.")])
    with model:
        return [
            item
            async for item in tutor(memory).stream(
                "c",
                message,
                PLANNED,
                calls=calls,
                caller=Caller("learner-1", keeping(ScriptedMaking("ready"))),
            )
        ]


async def test_the_choice_is_reported_before_the_first_word_of_the_answer():
    items = await items_of(ADD, await memory_showing(ADDED), CHOSEN)

    assert items[0] == ActionsReady((ADDED,))
    assert any(isinstance(item, AnswerDelta) for item in items)


async def test_a_message_that_chooses_nothing_reports_nothing():
    items = await items_of("What is a limit?", await memory_showing(ADDED))

    assert not any(isinstance(item, ActionsReady) for item in items)


async def test_an_answer_for_a_card_the_chat_never_showed_reports_nothing():
    items = await items_of(ADD, calls=CHOSEN)

    assert not any(isinstance(item, ActionsReady) for item in items)


async def test_a_choice_whose_turn_failed_is_reported_again_with_the_next_message():
    items = await items_of("hello", await memory_showing(ADDED), CHOSEN)

    assert items[0] == ActionsReady((ADDED,))


def test_the_actions_are_written_as_the_app_reads_them():
    [action] = actions_wire([ADDED])

    assert action["type"] == "add_paths"
    assert action["paths"][0]["subject"] == "Real analysis"
    assert action["paths"][0]["steps"][0] == {"title": "Limits", "level": "SS 3"}


@pytest.fixture
def log():
    return ChatLog(LocalD1())


async def test_the_frame_of_the_actions_carries_them_between_the_turns_other_frames(
    log,
):
    wire = actions_wire([ADDED])
    await keep(log, kinds.TURN_RESUMED, turn="t1", run=1)
    await keep(log, kinds.ACTIONS, turn="t1", run=1, actions=wire)
    await keep(log, kinds.TEXT, turn="t1", run=1, text="Thanks")

    frames = await pending(log, "c", "t1", 0)

    assert [(f["kind"], f["prev"]) for f in frames] == [
        ("turn.resumed", 0),
        ("actions", 1),
        ("text", 2),
    ]
    assert frames[1]["actions"] == wire
    assert kinds.ACTIONS in SHOWN


async def test_a_turn_over_a2a_tells_the_app_the_actions_before_the_answer():
    fake = FakeTutor(happenings=[ActionsReady((ADDED,)), AnswerDelta("Thanks")])

    result = await turn(agent_app(fake), ADD)

    assert result["ready"] == [actions_wire([ADDED])]
    assert result["states"].index("WORKING") < result["states"].index("ARTIFACT")


async def test_a_durable_turn_tells_the_app_the_actions_from_the_log(log):
    fake = FakeTutor(happenings=[ActionsReady((ADDED,)), AnswerDelta("Thanks")])
    app, host = durable_app(log, fake)

    result = await turn(app, ADD)
    await host.idle()

    assert result["ready"] == [actions_wire([ADDED])]
    seen = [e.kind for e in await log.since(result["context"], 0, 500)]
    assert seen.index(kinds.ACTIONS) < seen.index(kinds.TEXT)
