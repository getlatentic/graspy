"""What a turn owes the learner at its end, and what it is told of what they did: the form or the
lesson the model left out, the app's word of the learner's taps and choices, and what it can make."""

from __future__ import annotations

from dataclasses import dataclass

import dspy

from ..caller import Caller
from ..learner.answers import PracticeAnswer
from .about_you import DEFAULT_LINE, describe_answer, form_card, lacks_class
from .answer_gate import verdicts_in
from .app_tools import AppCall, describe_calls
from .cards import Card, placed
from .decision import withdraw_offers
from .details_answer import ANSWER_DETAILS
from .lesson_start import NOT_MADE, lacks_start, owed_start
from .memory import Exchange
from .model_context import describe_context
from .path_answer import ANSWER_PATH, describe_added
from .reply import AddPaths, SetDetails
from .subject_intent import names_a_goal
from .todo import describe_todo
from .toolkit import Turn, TurnOutputs
from .workshop import GenerationBudget, PathPlanner, SubjectLister, Workshop

NO_APP_CALLS = "None: the learner did nothing in the app with this message."
FORM_NOT_TAKEN = (
    "They pressed the About you form's button, but nothing of it is saved: their details are "
    "already kept, or the answer is not one the form offered. Say in a few words that it was not "
    "saved; when their details are not kept, the app shows them the form again to answer."
)
PATH_NOT_TAKEN = (
    "They pressed the path card's button, but nothing of it is added: none of what they chose "
    "is on a path card this conversation showed."
)


@dataclass(frozen=True)
class Answered:
    prediction: dspy.Prediction
    outputs: TurnOutputs
    answer: str
    # Ended by the safety check, which nothing else of the turn is added to.
    stopped: bool = False


async def owed(answered: Answered, turn: Turn) -> tuple[str, list[Card]]:
    """The turn's answer and its one card, the last of the turn's (of two cards in one turn the
    last counts), with the card the learner is owed when the model left it out: the form for a
    learner whose class is not known, the lesson for the topics they just added."""
    context, answer = turn.context, answered.answer
    cards = answered.outputs.cards[-1:]
    actions = answered.outputs.actions
    if answered.stopped:
        return answer, cards
    if context.forms_due and lacks_class(context, cards, actions):
        # The form is the whole of its turn: whatever else was accepted is withdrawn. Like the
        # model's, it asks no course of a learner who said what they want to learn (read in English
        # only, as `names_a_goal` reads it).
        goal = any(names_a_goal(m) for m in turn.learner_messages())
        cards = [form_card(context, asks_course=not goal)]
        withdraw_offers(actions, cards)
        return answer.strip() or DEFAULT_LINE, cards
    if turn.added and lacks_start(turn.added, cards):
        started = await owed_start(turn.context, turn.added, turn.workshop)
        if started is None:
            return NOT_MADE, cards
        return answer, [placed(started, turn.where())]
    return answer, cards


def verdicts_of(
    calls: list[AppCall] | None, earlier: tuple[Exchange, ...]
) -> tuple[bool, ...]:
    """A tap marked in this turn; or the last one, when the learner asks about it next."""
    return tuple(
        call.arguments.correct
        for call in calls or []
        if isinstance(call.arguments, PracticeAnswer)
    ) or verdicts_in(earlier[-1].get("app", "") if earlier else "")


def workshop_for(
    paths: PathPlanner,
    subjects: SubjectLister,
    caller: Caller | None,
    budget: GenerationBudget | None,
) -> Workshop | None:
    """What the turn can plan and make, for the learner it is for; none for a turn with no one."""
    if caller is None:
        return None
    return Workshop(paths, subjects, caller, budget or GenerationBudget(None, None))


def app_said(
    calls: list[AppCall] | None, form_answer: SetDetails | None, added: AddPaths | None
) -> str:
    """What the learner did in the app with their message, as the conversation keeps it: the
    cards' taps, and of a card's answer only what the turn saves."""
    calls = calls or []
    told = [describe_calls(calls)] if any(call.told for call in calls) else []
    if form_answer:
        told.append(describe_answer(form_answer))
    elif any(call.name == ANSWER_DETAILS for call in calls):
        told.append(FORM_NOT_TAKEN)
    if added:
        told.append(describe_added(added))
    elif any(call.name == ANSWER_PATH for call in calls):
        told.append(PATH_NOT_TAKEN)
    return "\n\n".join(told)


def app_told(
    calls: list[AppCall] | None,
    form_answer: SetDetails | None,
    added: AddPaths | None,
    model_context: str = "",
    todo: list[str] | None = None,
    note: str = "",
) -> str:
    """What the tutor reads of the app with this message: what it did, then what a card keeps in
    the tutor's context for this turn only, then the asks it has still to do, then a note of
    the server's."""
    told = [app_said(calls, form_answer, added)]
    if model_context:
        told.append(describe_context(model_context))
    told.append(describe_todo(todo or []))
    told.append(note)
    return "\n\n".join(filter(None, told)) or NO_APP_CALLS
