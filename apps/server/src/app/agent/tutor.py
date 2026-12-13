"""The tutor: a DSPy ReAct agent that knows where the learner is."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

import dspy
from dspy.streaming import StreamListener, StreamResponse
from dspy.utils.exceptions import AdapterParseError

from ..caller import Caller
from ..domains.lesson.maths import reply_text
from ..domains.path.service import LearningPathService
from ..domains.subjects.service import SubjectService
from ..education.stage import stage_of
from ..learner.notes import NOTHING_YET
from .about_you import (
    MAX_FORMS,
    details_in,
    form_due,
    form_refused,
    forms_shown,
    learner_with,
    surviving,
)
from .answer_gate import AnswerGate
from .app_tools import AppCall
from .cards import Card, DetailsCard
from .closing import (
    Answered,
    app_said,
    app_told,
    owed,
    verdicts_of,
    workshop_for,
)
from .confirm_details import (
    NO,
    confirm_answer,
    confirm_told,
    path_offer_answer,
    path_offer_told,
)
from .context import LearnerContext
from .courses import earlier_path_in
from .first_step import (
    ALREADY_TAUGHT,
    confirming,
    first_step_due,
    held_back_subject,
    saved_in_turn,
    taught_in,
    teach_first,
    turn_after_saving,
    with_path_offer,
)
from .labels import DATA_ONLY
from .lesson_start import lacks_start
from .memory import ConversationStore, Exchange
from .native_react import NativeReAct
from .path_answer import PathAnswer, confirmed, merged, path_answer
from .persona import WITHOUT_STAGE, persona
from .reply import Action, AddPaths
from .runaway import RETRY_TEMPERATURE, Runaway, RunawayWatch
from .safety_screen import SafetyScreen, safe_ones
from .said import Said, said_by
from .skills.active import in_effect, rendered, stamped
from .skills.registry import catalogue
from .streaming import (
    ActionsReady,
    AnswerDelta,
    AnswerRestart,
    Silent,
    SkillLoaded,
    ToolActivity,
    ToolFinished,
)
from .subject_intent import goal_said_earlier, subjects_due
from .summary import recalled
from .todo import clean_todo, owed_by, todo_after, without_shown
from .toolkit import Turn, TurnOutputs, tools_for
from .tools_known import FIRST_STEP_ACTIVITY
from .transcript import render
from .tutor_rules import TUTOR_RULES
from .unanswered import NO_ANSWER
from .workshop import GenerationBudget, PathPlanner, SubjectLister

logger = logging.getLogger(__name__)

# Each step is a model call; a turn needing more than this is looping, not
# tutoring.
MAX_TOOL_STEPS = 6
MAX_FOLLOW_UPS = 1


class TutorTurn(dspy.Signature):
    __doc__ = f"{WITHOUT_STAGE}\n\n{TUTOR_RULES}"

    learner: str = dspy.InputField(
        desc=f"Who the learner is: grade, country and language. {DATA_ONLY}"
    )
    studying: str = dspy.InputField(
        desc="What this conversation is about: a topic of the learner's plan and "
        f"the lesson on it they have, or none. {DATA_ONLY}"
    )
    record: str = dspy.InputField(
        desc="What the learner has finished and the questions they recently "
        "got wrong. Use it to aim at what they find hard; never recite it. " + DATA_ONLY
    )
    # A text field rather than dspy.History: ReAct renders History against
    # each predictor's own output fields, so the step that chooses tools would
    # see the learner's earlier questions but never the tutor's answers.
    conversation: str = dspy.InputField(
        desc=f"Earlier exchanges in this conversation, oldest first. {DATA_ONLY}"
    )
    app: str = dspy.InputField(
        desc="What the learner did in the app with this message, such as "
        "answering a practice question: each call their tap made, and its result. "
        + DATA_ONLY
    )
    skills_in_effect: str = dspy.InputField(
        desc="Teaching methods you loaded in the last few turns, which still apply: "
        "follow them, and do not load them again."
    )
    message: str = dspy.InputField(desc="The learner's new message")
    answer: str = dspy.OutputField(desc="The reply the learner reads")
    follow_ups: list[str] = dspy.OutputField(
        desc="The one short question the learner is most likely to ask next, in their language"
    )


@dataclass(frozen=True)
class TutorReply:
    answer: str
    follow_ups: list[str] = field(default_factory=list)
    actions: list[Action] = field(default_factory=list)
    cards: list[Card] = field(default_factory=list)


class Tutor:
    def __init__(
        self,
        memory: ConversationStore,
        paths: PathPlanner | None = None,
        subjects: SubjectLister | None = None,
    ) -> None:
        self._memory = memory
        self._paths = paths or LearningPathService()
        self._subjects = subjects or SubjectService()

    async def stream(
        self,
        conversation_id: str,
        message: str,
        context: LearnerContext | None = None,
        calls: list[AppCall] | None = None,
        unanswered: list[str] | None = None,
        record: str = NOTHING_YET,
        model_context: str = "",
        turn: str | None = None,
        caller: Caller | None = None,
        budget: GenerationBudget | None = None,
    ) -> AsyncIterator[
        AnswerDelta
        | AnswerRestart
        | ToolActivity
        | ToolFinished
        | SkillLoaded
        | ActionsReady
        | TutorReply
    ]:
        """Tools as they start, the answer as it is written, and last the
        finished reply. ``unanswered`` are the learner's messages whose turns
        failed, kept as exchanges with no answer. ``model_context`` is what a card asked the app
        to keep in the tutor's context. ``turn`` names the turn: a store that keeps an exchange
        once per turn is not made to keep it twice by a turn run again. ``caller`` is who lessons are
        made for, and ``budget`` what the turn may spend making them and planning paths."""
        context = context or LearnerContext()
        form_answer = details_in(calls or [], context)
        if form_answer:
            context = learner_with(context, form_answer)
        # Without this turn's own exchange from a run before it was run again: the model and the
        # form's count read the conversation as it was when the turn began.
        earlier = await recalled(self._memory, conversation_id, turn)
        shown = [e.get("card", "") for e in earlier.exchanges]
        added = _added(calls or [], context, shown)
        context = context.model_copy(
            update={
                "forms_due": form_due(
                    list(earlier.exchanges),
                    form_refused(calls or [], context, form_answer),
                ),
                "subjects_due": subjects_due(list(earlier.exchanges)),
                "goal_said_earlier": goal_said_earlier(list(earlier.exchanges)),
            }
        )
        confirmed = confirm_answer(earlier.exchanges, message)
        if confirmed == NO:
            # The form is never shown to a learner who has just said they do not want it.
            context = context.model_copy(update={"forms_due": False})
        todo = todo_after(list(earlier.exchanges))
        before = taught_in(earlier.exchanges)
        history = list(earlier.exchanges)
        for text in unanswered or []:
            missed_one = Exchange(message=text, answer=NO_ANSWER)
            history.append(stamped(missed_one, history, context.topic))
        missed = history[len(earlier.exchanges) :]
        ages = in_effect(history, context.topic)
        active = tuple(ages)
        inputs = {
            "learner": context.describe_learner(),
            "studying": context.describe_studying(),
            "record": record,
            "conversation": render([*earlier.exchanges, *missed], earlier.summary),
            "app": app_told(
                calls,
                form_answer,
                added,
                model_context,
                todo,
                "\n\n".join(
                    filter(
                        None,
                        (
                            ALREADY_TAUGHT if before and form_answer else "",
                            confirm_told(confirmed),
                            path_offer_told(
                                path_offer_answer(earlier.exchanges, message)
                            ),
                        ),
                    )
                ),
            ),
            "skills_in_effect": rendered(ages),
            "message": message,
        }
        verdicts = verdicts_of(calls, earlier.exchanges)
        said = said_by_learner(context, inputs, earlier.exchanges, missed)
        saved = [a for a in (form_answer, added) if a]
        this_turn = Turn(
            context,
            message,
            active,
            workshop_for(self._paths, self._subjects, caller, budget),
            earlier_path_in([e.get("card", "") for e in earlier.exchanges]),
            added,
            earlier_messages=tuple(e["message"] for e in history),
            form_shown=forms_shown(list(earlier.exchanges)) > 0,
            form_answered=form_answer is not None,
        )
        if added:
            yield ActionsReady((added,))
        async for item in _answered(this_turn, inputs, verdicts, said, saved):
            if isinstance(item, Answered):
                answered = item
            else:
                yield item
        owes_lesson = bool(
            added
            and not answered.stopped
            and lacks_start(added, answered.outputs.cards[-1:])
        )
        if owes_lesson:
            yield ToolActivity("start_lesson")
        answer, cards = await owed(answered, this_turn)
        if owes_lesson:
            yield ToolFinished("start_lesson")
        in_words = None if form_answer else saved_in_turn(answered.outputs.actions)
        taught_turn = turn_after_saving(this_turn, in_words) if in_words else this_turn
        class_saved = form_answer is not None or in_words is not None
        first_step_owed = first_step_due(
            answer,
            taught_turn,
            class_saved,
            any(isinstance(card, DetailsCard) for card in cards),
            before,
            answered.stopped,
        )
        held = held_back_subject(answered.outputs.actions) if form_answer else ""
        if first_step_owed:
            # The model's line about the form is not shown while the lesson is written.
            yield AnswerRestart()
            yield ToolActivity(FIRST_STEP_ACTIVITY)
        asked_form = any(isinstance(card, DetailsCard) for card in cards)
        teaching = await teach_first(
            answer,
            taught_turn,
            said,
            class_saved,
            any(isinstance(card, DetailsCard) for card in cards),
            answered.outputs.actions,
            cards,
            before,
            answered.stopped,
        )
        if first_step_owed:
            yield ToolFinished(FIRST_STEP_ACTIVITY)
        if teaching and asked_form:
            cards = confirming(cards)
        if teaching:
            answer = teaching.answer
            yield AnswerRestart()
            yield AnswerDelta(answer)
        elif first_step_owed:
            yield AnswerDelta(answer)
        offered = (
            teaching.offer if teaching and teaching.offer is not None else held or None
        )
        cards = with_path_offer(cards, offered)
        forms = (
            MAX_FORMS
            if confirmed == NO
            else forms_shown(list(earlier.exchanges))
            + any(isinstance(card, DetailsCard) for card in cards)
            if context.needs_class()
            else 0
        )
        exchanges = [
            *missed,
            stamped(
                remembered(
                    message,
                    answer,
                    app_said(calls, form_answer, added),
                    cards,
                    forms,
                    todo_left(
                        todo,
                        answered.outputs.todo,
                        owed_by(answered.outputs.withheld),
                        [card.tool_name for card in cards],
                    ),
                    teaching.kept if teaching else {},
                ),
                history,
                context.topic,
                answered.outputs.skills,
            ),
        ]
        await self._keep(conversation_id, exchanges, len(missed), turn)
        yield TutorReply(
            # Remembered as written, so the model's own history stays its words.
            answer=reply_text(answer),
            follow_ups=await safe_ones(
                clean_follow_ups(answered.prediction.follow_ups), said
            ),
            actions=answered.outputs.actions,
            cards=cards,
        )

    async def _keep(
        self,
        conversation_id: str,
        exchanges: list[Exchange],
        missed: int,
        turn: str | None,
    ) -> None:
        """The turn's exchanges, the learner's own message being the turn and the ones that failed
        before it its first."""
        for n, exchange in enumerate(exchanges):
            named = (
                None
                if turn is None
                else (turn if n == missed else f"{turn}:missed:{n}")
            )
            await self._memory.append(conversation_id, exchange, turn=named)


async def _answered(
    turn: Turn,
    inputs: dict,
    verdicts: tuple[bool, ...],
    said: Said,
    saved: list[Action],
) -> AsyncIterator[
    AnswerDelta | AnswerRestart | ToolActivity | ToolFinished | SkillLoaded | Answered
]:
    """An answer that runs away is withdrawn and written again, once, with
    some sampling."""
    for again in (False, True):
        try:
            async for item in _attempt(turn, inputs, verdicts, said, saved, again):
                yield item
            return
        except (Runaway, AdapterParseError) as error:
            if again:
                raise
            logger.warning("The answer ran away, so it is written again: %s", error)
            yield AnswerRestart()


async def _attempt(
    turn: Turn,
    inputs: dict,
    verdicts: tuple[bool, ...],
    said: Said,
    saved: list[Action],
    again: bool,
) -> AsyncIterator[AnswerDelta | ToolActivity | ToolFinished | SkillLoaded | Answered]:
    """Closing it stops the model. ``saved`` are the actions the learner's own answer has made."""
    outputs = TurnOutputs(actions=list(saved))
    agent = _streamed_agent(turn, outputs, again)
    watch = RunawayWatch()
    gate = AnswerGate(outputs, verdicts)
    screen = SafetyScreen(said)
    finished = False
    items = agent(**inputs)
    announced = 0
    try:
        async for item in items:
            for name in outputs.skills[announced:]:
                yield SkillLoaded(name)
            announced = len(outputs.skills)
            if isinstance(item, StreamResponse):
                watch.add(item.chunk)
                screen.submit(gate.feed(item.chunk))
                if sent := await screen.released():
                    yield AnswerDelta(sent)
                if screen.reason:
                    finished = True
                    yield AnswerDelta(await screen.finish())
                    _log_stopped(gate, screen)
                    # What the model goes on to write, call or suggest is not used.
                    yield _stopped_answer(screen, saved)
                    return
            elif isinstance(item, (ToolActivity, ToolFinished)):
                yield item
            elif isinstance(item, dspy.Prediction):
                finished = True
                unstreamed = "" if gate.fed else gate.feed(item.answer)
                screen.submit(unstreamed + gate.finish())
                if sent := await screen.finish():
                    yield AnswerDelta(sent)
                _log_stopped(gate, screen)
                yield (
                    _stopped_answer(screen, saved)
                    if screen.reason
                    else Answered(item, outputs, screen.answer())
                )
    except BaseExceptionGroup as group:
        # streamify runs the turn in a task group; the caller wants the
        # model's own error, not the group around it.
        if len(group.exceptions) == 1:
            raise group.exceptions[0] from None
        raise
    finally:
        screen.close()
        await _stopped(items)
    if not finished:
        raise RuntimeError("The tutor turn ended without an answer")


def _stopped_answer(screen: SafetyScreen, saved: list[Action]) -> Answered:
    """What the model goes on to write, call or suggest is not used; what the learner's own answer
    saved is, so far as it is safe to keep."""
    return Answered(
        dspy.Prediction(answer="", follow_ups=[]),
        TurnOutputs(actions=surviving(saved)),
        screen.answer(),
        stopped=True,
    )


def _log_stopped(gate: AnswerGate, screen: SafetyScreen) -> None:
    """What stopped a sentence, never the sentence."""
    if gate.breaches:
        logger.warning(
            "Sentences of the answer were dropped: %s",
            sorted({breach.value for breach in gate.breaches}),
        )
    if screen.reason:
        logger.warning("The answer was ended by the safety check: %s", screen.reason)


def _added(
    calls: list[AppCall], context: LearnerContext, shown: list[str]
) -> AddPaths | None:
    """What the learner chose on path cards the conversation showed: in this message's answer, and
    in the answer of a message whose turn failed, which the app sends again with it, since an
    add_paths action reaches the app only with a reply."""
    answers = [c.arguments for c in calls if isinstance(c.arguments, PathAnswer)]
    chosen = merged(answers, shown)
    return confirmed(path_answer(chosen, context), shown) if chosen else None


def said_by_learner(
    context: LearnerContext,
    inputs: dict,
    exchanges: list[Exchange],
    missed: list[Exchange],
) -> Said:
    earlier = [exchange["message"] for exchange in reversed([*missed, *exchanges])]
    return said_by(
        inputs["message"],
        context.describe_learner(),
        inputs["app"],
        context.describe_studying(),
        earlier,
    )


def signature_for(context: LearnerContext) -> type[dspy.Signature]:
    """The tutor for the learner's own stage of schooling, told of its skills.
    The catalogue is read here, not at import: Worker startup reads no files."""
    learner = stage_of(context.grade_level)
    instructions = (
        TutorTurn.instructions
        if learner is None
        else f"{persona(learner)}\n\n{TUTOR_RULES}"
    )
    return TutorTurn.with_instructions(f"{instructions}\n\n{catalogue()}")


def _streamed_agent(turn: Turn, outputs: TurnOutputs, again: bool):
    react = NativeReAct if dspy.settings.lm.supports_function_calling else dspy.ReAct
    agent = react(
        signature_for(turn.context),
        tools=tools_for(turn, outputs),
        max_iters=MAX_TOOL_STEPS,
    )
    if again:
        agent.set_lm(dspy.settings.lm.copy(temperature=RETRY_TEMPERATURE))
    listener = StreamListener(
        signature_field_name="answer",
        predict=agent.extract.predict,
        predict_name="extract.predict",
    )
    return dspy.streamify(
        agent,
        stream_listeners=[listener],
        status_message_provider=Silent(),
        is_async_program=True,
    )


async def _stopped(items: AsyncIterator) -> None:
    """streamify's task group reports a close as a group of GeneratorExit:
    the close working, not an error."""
    try:
        await items.aclose()
    except BaseExceptionGroup as group:
        if not all(isinstance(error, GeneratorExit) for error in group.exceptions):
            raise


def clean_follow_ups(follow_ups: list[str] | None) -> list[str]:
    cleaned = [
        item.strip()
        for item in follow_ups or []
        if isinstance(item, str) and item.strip()
    ]
    return list(dict.fromkeys(cleaned))[:MAX_FOLLOW_UPS]


def todo_left(
    before: list[str],
    written: list[str] | None,
    owed: list[str] | None = None,
    shown: list[str] | None = None,
) -> list[str] | None:
    """The list to keep with the turn's exchange: what the turn wrote, else what was waiting before
    it less the cards this turn shows, and what the turn made without showing; nothing when there
    is none and none was written."""
    kept = without_shown(before, shown or []) if written is None else written
    if owed:
        return clean_todo([*kept, *owed])
    return kept or None if written is None else kept


def remembered(
    message: str,
    answer: str,
    app: str,
    cards: list[Card],
    forms: int = 0,
    todo: list[str] | None = None,
    taught: dict[str, str] | None = None,
) -> Exchange:
    exchange = Exchange(message=message, answer=answer)
    if taught:
        exchange["taught"] = taught
    if forms:
        exchange["forms"] = forms
    if todo is not None:
        exchange["todo"] = todo
    if app:
        exchange["app"] = app
    if cards:
        exchange["card"] = cards[-1].describe()
    return exchange
