"""The tutor's tools, built per turn for the learner's situation. What a tool
does for the app travels in its Outcome; the model reads only its words."""

from __future__ import annotations

import functools
import inspect
from collections.abc import Callable
from dataclasses import dataclass, field, replace

from ..learner.record import Where
from .about_you import ask_about_you_tool
from .cards import (
    ASKING,
    CHOICE_UI,
    DETAILS_UI,
    PASSAGE_UI,
    PATH_UI,
    PRACTICE_UI,
    START_UI,
    SUBJECTS_UI,
    Card,
    PathCard,
    placed,
)
from .choice import give_choice
from .context import LearnerContext
from .courses import propose_path_tool
from .decision import (
    WAITING,
    WITHDRAWN,
    asks_choice,
    refused_beside_choice,
    withdraw_offers,
)
from .details import (
    DETAILS_SAVED,
    class_first,
    details_saved,
    saves_class,
    set_details_tool,
)
from .language import AFTER_COURSE, LanguageNow, set_language_tool
from .lesson_start import start_lesson_tool
from .passage import give_passage
from .practice import give_practice
from .refusal import refusal
from .reply import Action, AddPaths, Outcome
from .skills.load import load_skill_for_turn
from .streaming import announce, announce_done
from .subject_offer import CLASS_SAVED_NOW, offer_subjects_tool
from .todo import set_todo_tool
from .tools import (
    add_topic_tool,
    calculate,
    change_subjects_tool,
    open_subject_tool,
    open_topic_tool,
    rebuild_plan_tool,
)
from .turn_policy import admit
from .workshop import Workshop

Tool = Callable[..., "dict | Outcome"]


@dataclass(frozen=True)
class Turn:
    context: LearnerContext
    message: str
    # Skills already in effect: loading one again is told to use what it has.
    active_skills: tuple[str, ...] = ()
    # What the turn can plan and make; none where nothing is made, as for a host's own tools.
    workshop: Workshop | None = None
    # The path card the conversation last showed, as the tutor read it, for a path to be revised.
    earlier_path: str = ""
    # The courses the learner's own message just chose on a path card.
    added: AddPaths | None = None
    # What the turn's tools that make things have made, by call, so that the turn run again after
    # a failed attempt reuses it and neither spends the budget nor waits a second time.
    made: dict = field(default_factory=dict)
    # The learner's messages before this one, which a said country and class are held against.
    earlier_messages: tuple[str, ...] = ()
    # Whether the learner has been shown the About you form in this conversation.
    form_shown: bool = False
    # The message answers the About you form: the app asks next whether they want a custom
    # learning path, so no subject is added to their plan in this turn.
    form_answered: bool = False
    # The language the learner asks for in this turn, which what is written for them follows.
    language: LanguageNow = field(default_factory=LanguageNow)

    def learner_messages(self) -> tuple[str, ...]:
        """What the learner said in this conversation, one message each: never the tutor's side. A
        card's answer reaches the turn as the view's call, so its message is only the words of the
        button the learner pressed."""
        return (*self.earlier_messages, self.message)

    def where(self) -> Where:
        return Where(
            plan_id=self.context.plan_id,
            subject_slug=self.context.subject_slug,
            topic=self.context.topic,
        )


@dataclass(frozen=True)
class ToolSpec:
    name: str
    build: Callable[[Turn], Tool]
    # The ui:// resource that shows the tool's result, in MCP Apps' terms.
    ui: str | None = None
    # Whether an MCP host is offered the tool. One that needs the learner's situation is not: a
    # host has none to give it.
    listed: bool = True
    # What the tool offers once the learner's class is known, for tools that need it.
    after_class: str | None = None
    # Whether the tool spends the generation budget making something: it is not run for a turn
    # whose question is waiting for the learner's answer.
    makes: bool = False
    # Whether the tool saves or asks the learner's details: once they are saved in a turn, it is not run again.
    settles_details: bool = False
    # What the tool tells the model when the learner's class is saved in this very turn and is not
    # yet known to it: what it makes is offered on the learner's next message.
    next_message_after_class: str | None = None
    # Whether the tool saves the language lessons and courses are written in: it is refused once
    # a course has been offered in this turn, in the language before it.
    sets_language: bool = False


def _as_is(tool: Tool) -> Callable[[Turn], Tool]:
    return lambda _turn: tool


def _for_context(build: Callable[[LearnerContext], Tool]) -> Callable[[Turn], Tool]:
    return lambda turn: build(turn.context)


TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec("calculate", _as_is(calculate)),
    ToolSpec("open_subject", _for_context(open_subject_tool)),
    ToolSpec("open_topic", lambda turn: open_topic_tool(turn.context, turn.message)),
    ToolSpec("add_topic", _for_context(add_topic_tool)),
    ToolSpec(
        "propose_path",
        lambda turn: propose_path_tool(
            turn.context, turn.workshop, turn.earlier_path, turn.language
        ),
        ui=PATH_UI,
        listed=False,
        after_class="propose the course",
        makes=True,
    ),
    ToolSpec(
        "change_subjects",
        _for_context(change_subjects_tool),
        after_class="add the subject",
    ),
    ToolSpec("rebuild_plan", _for_context(rebuild_plan_tool)),
    ToolSpec("give_practice", _as_is(give_practice), ui=PRACTICE_UI),
    ToolSpec("give_passage", _as_is(give_passage), ui=PASSAGE_UI),
    ToolSpec("give_choice", _as_is(give_choice), ui=CHOICE_UI),
    ToolSpec(
        "ask_about_you",
        lambda turn: ask_about_you_tool(turn.context, turn.learner_messages()),
        ui=DETAILS_UI,
        listed=False,
        settles_details=True,
    ),
    ToolSpec(
        "offer_subjects",
        lambda turn: offer_subjects_tool(turn.context, turn.workshop, turn.message),
        ui=SUBJECTS_UI,
        listed=False,
        makes=True,
        next_message_after_class=CLASS_SAVED_NOW,
    ),
    ToolSpec(
        "set_details",
        lambda turn: set_details_tool(
            turn.context, turn.learner_messages(), turn.form_shown
        ),
        settles_details=True,
    ),
    ToolSpec(
        "set_language",
        lambda turn: set_language_tool(turn.context, turn.language, turn.message),
        sets_language=True,
    ),
    ToolSpec(
        "start_lesson",
        lambda turn: start_lesson_tool(
            turn.context, turn.added, turn.workshop, turn.language
        ),
        ui=START_UI,
        listed=False,
        makes=True,
    ),
    ToolSpec("load_skill", lambda turn: load_skill_for_turn(turn.active_skills)),
    ToolSpec("set_todo", lambda _turn: set_todo_tool(), listed=False),
)


@dataclass
class TurnOutputs:
    actions: list[Action] = field(default_factory=list)
    cards: list[Card] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    # Cards a question took the place of: never shown, but their answers stay unsaid.
    withheld: list[Card] = field(default_factory=list)
    # The asks still to do, when a call wrote the list in this turn (None when none did).
    todo: list[str] | None = None


def _keep(outputs: TurnOutputs, result: Outcome, where: Where) -> dict:
    """Puts what the call did for the app among the turn's, and returns what the
    model reads. A question the learner must answer takes the place of every
    other offer in the turn, whichever call came first."""
    if waiting := refused_beside_choice(outputs.cards, result):
        if result.card is not None:
            outputs.withheld.append(result.card)
        return waiting
    told = admit(outputs.actions, result)
    if result.card is not None:
        outputs.cards.append(placed(result.card, where))
    if isinstance(result.card, ASKING):
        withdrew, taken = withdraw_offers(outputs.actions, outputs.cards)
        outputs.withheld.extend(taken)
        if withdrew:
            told = {**told, "withdrawn": WITHDRAWN}
    if result.skill is not None and result.skill not in outputs.skills:
        outputs.skills.append(result.skill)
    if result.todo is not None:
        outputs.todo = result.todo
    return told


def _for_model(
    tool: Tool,
    outputs: TurnOutputs,
    where: Where,
    refused: Callable[[], dict | None],
) -> Callable[..., dict]:
    """The tool as the model sees it: announced as it starts, and returning
    only its words, with what it did for the app kept in ``outputs``.
    ``refused`` is the reason the call is not made now, if there is one."""

    def kept(result: dict | Outcome) -> dict:
        return _keep(outputs, result, where) if isinstance(result, Outcome) else result

    if inspect.iscoroutinefunction(tool):

        @functools.wraps(tool)
        async def run_async(*args, **kwargs) -> dict:
            announce(tool.__name__)
            try:
                return refused() or kept(await tool(*args, **kwargs))
            finally:
                announce_done(tool.__name__)

        return run_async

    @functools.wraps(tool)
    def run(*args, **kwargs) -> dict:
        announce(tool.__name__)
        try:
            return refused() or kept(tool(*args, **kwargs))
        finally:
            announce_done(tool.__name__)

    return run


def _once(tool: Tool, made: dict, name: str) -> Tool:
    """The tool, which keeps what it made for a call so that the same call is answered from it."""

    @functools.wraps(tool)
    async def once(*args, **kwargs):
        key = (name, repr(args), repr(sorted(kwargs.items())))
        if key not in made:
            result = await tool(*args, **kwargs)
            if not isinstance(result, Outcome):
                return result
            made[key] = result
        return made[key]

    return once


def _built(spec: ToolSpec, turn: Turn) -> Tool:
    tool = spec.build(turn)
    return _once(tool, turn.made, spec.name) if spec.makes else tool


def tools_for(turn: Turn, outputs: TurnOutputs) -> list[Callable[..., dict]]:
    # A language asked for in an earlier attempt of the turn is not kept by this one.
    turn = replace(turn, language=LanguageNow())
    where = turn.where()
    return [
        _for_model(
            _built(spec, turn), outputs, where, _refusal_before(turn, outputs, spec)
        )
        for spec in TOOLS
    ]


PLAN_CHANGES = frozenset({"add_topic", "change_subjects"})
PATH_FIRST = (
    "The app asks them next whether they want a custom learning path, so nothing is added to their "
    "plan in this turn: do not call this tool and do not say anything was added"
)


def _refusal_before(
    turn: Turn, outputs: TurnOutputs, spec: ToolSpec
) -> Callable[[], dict | None]:
    """Why the call is not made at all: a question waits for its answer, so nothing is made beside
    it, or the learner's class is not known and what it makes is written for it."""
    then = spec.after_class

    def refused() -> dict | None:
        if (
            spec.name in PLAN_CHANGES
            and turn.form_answered
            and turn.context.goal_said_earlier
        ):
            return refusal(PATH_FIRST)
        if spec.makes and asks_choice(outputs.cards):
            return refusal(WAITING)
        if spec.settles_details and details_saved(outputs.actions):
            return refusal(DETAILS_SAVED)
        if (
            spec.next_message_after_class is not None
            and turn.context.needs_class()
            and saves_class(outputs.actions)
        ):
            return refusal(spec.next_message_after_class)
        if spec.sets_language and any(isinstance(c, PathCard) for c in outputs.cards):
            return refusal(AFTER_COURSE)
        if then is not None:
            return class_first(turn.context, outputs.actions, then)
        return None

    return refused
