"""The card of a class's subjects, which a learner with a class and no subject yet taps one of, or
types another goal beside. The server builds the list from the class it kept: the model passes
nothing."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Awaitable, Callable

from ..education.route import ClassAsk
from ..education.stage import is_after_school
from ..learner.route import learns_by_voice
from .cards import (
    ResultMeta,
    SubjectPick,
    SubjectsCard,
    SubjectsResult,
    TextContent,
)
from .class_subjects import placed, subjects_of
from .context import LearnerContext
from .details import AFTER_SCHOOL
from .refusal import refusal
from .reply import Outcome
from .subject_intent import asks_what_to_learn, names_a_goal
from .workshop import Workshop

logger = logging.getLogger(__name__)

# How a subject on the card, or a goal typed beside it, comes back as the learner's message.
ANSWER_HEAD = "I want to learn:"

CLASS_FIRST = (
    "The learner's class is not known, and the subjects are those of their class. Ask for it with "
    "ask_about_you"
)
CLASS_SAVED_NOW = (
    "The learner's class is saved in this message, so their subjects come as a card on their next "
    "message. Say in a few words what you saved, and nothing of subjects or what to learn"
)
VOICE_ONLY = (
    "This learner learns by voice lessons alone, so nothing is offered to tap. Say nothing of "
    "subjects or lessons"
)
AFTER_SCHOOL_COURSE = (
    "This learner is past school, so they have no school subjects. Ask what they want to learn in "
    "words, and take it up with propose_path"
)
HAS_SUBJECTS = (
    "The learner already has subjects. Offer a subject with open_subject, a school subject they "
    "ask for with change_subjects, and any other course with propose_path"
)
NAMED_GOAL = (
    "The learner named what they want to learn, so no card of subjects is shown. Carry on with it: "
    "a school subject taught at their grade is change_subjects, any other goal propose_path"
)
SAID_EARLIER = (
    "The learner said earlier what they want to learn: {goal!r}. Take it up now, without asking "
    "what they want to learn or which subject. A topic of a school subject taught at their grade "
    "is that subject (ordering fractions is Mathematics): change_subjects, then answer it. Any "
    "other goal is propose_path"
)
ALREADY_SHOWN = (
    "The learner was shown the subjects of their class earlier in this conversation. Answer what "
    "they said in words, and never show the subjects again"
)
NOT_HERE = "Subjects cannot be listed in this conversation. Ask in words what they would like to learn"
UNLISTED = "The subjects of their class could not be listed. Ask in words what they would like to learn"
SHOWN = (
    "The app shows the learner their class's subjects as a card below your answer, to tap, with "
    "a field for any other goal. Write only a short lead-in, never the subjects again, and wait "
    "for their reply."
)


def _past_school(grade_level: str) -> bool:
    return grade_level in AFTER_SCHOOL or is_after_school(grade_level)


async def _refused_for(
    context: LearnerContext, message: str, workshop: Workshop | None
) -> dict | None:
    """Why the card is not shown to this learner on this message, in the words that tell the model
    what to do instead."""
    grade_level = context.grade_level
    if not grade_level:
        return refusal(CLASS_FIRST)
    if _past_school(grade_level):
        return refusal(AFTER_SCHOOL_COURSE)
    caller = workshop.caller if workshop else None
    if await learns_by_voice(ClassAsk(grade_level=grade_level), caller):
        return refusal(VOICE_ONLY)
    if not context.empty_plan or context.held_subjects():
        return refusal(HAS_SUBJECTS)
    if workshop is None:
        return refusal(NOT_HERE)
    return _refused_for_message(context, message)


def _refused_for_message(context: LearnerContext, message: str) -> dict | None:
    """A question about what there is to learn is always answered with the card. Otherwise a message
    that names a goal, a goal said earlier in the conversation (before the form was answered, say),
    or a card already shown, has none."""
    if asks_what_to_learn(message):
        return None
    if names_a_goal(message):
        return refusal(NAMED_GOAL)
    if context.goal_said_earlier:
        return refusal(SAID_EARLIER.format(goal=context.goal_said_earlier))
    if not context.subjects_due:
        return refusal(ALREADY_SHOWN)
    return None


def subjects_card(subjects: list[str]) -> SubjectsCard:
    pick = SubjectPick(subjects=subjects)
    return SubjectsCard(
        tool_input={},
        tool_result=SubjectsResult(
            content=[TextContent(text=pick.describe())],
            structured_content=pick,
            meta=ResultMeta(view_uuid=uuid.uuid4().hex),
        ),
    )


def offer_subjects_tool(
    context: LearnerContext, workshop: Workshop | None, message: str
) -> Callable[[], Awaitable[dict | Outcome]]:
    async def offer_subjects() -> dict | Outcome:
        """Show a learner whose class is saved and who has no subject yet the subjects of their
        class, as a card to tap with a field for any other goal. Use it instead of asking in
        words what they want to learn, but only when their message names no subject, course
        or goal: "I want to learn AI" names a goal, so use propose_path. The app
        builds the list from their class, so pass nothing. Their tap or typed goal arrives as
        their next message, "I want to learn: ...".
        """
        if (refused := await _refused_for(context, message, workshop)) is not None:
            return refused
        where = placed(context.grade_level or "")
        if where is None or workshop is None:
            return refusal(UNLISTED)
        try:
            subjects = await subjects_of(
                where, workshop.subjects, workshop.caller.keeping.class_subjects
            )
        except Exception:
            logger.exception("Listing a class's subjects failed")
            return refusal(UNLISTED)
        return Outcome(told={"done": SHOWN}, card=subjects_card(subjects))

    return offer_subjects
