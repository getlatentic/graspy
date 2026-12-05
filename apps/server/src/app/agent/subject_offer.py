"""The card of a class's subjects, which a learner with a class and no subject yet taps one of, or
types another goal beside. The server builds the list from the class it kept: the model passes
nothing."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable

from ..education.stage import Stage, stage_of
from .cards import (
    ResultMeta,
    SubjectPick,
    SubjectsCard,
    SubjectsResult,
    TextContent,
)
from .context import LearnerContext
from .refusal import refusal
from .reply import Outcome
from .title import clean_title
from .workshop import Workshop

logger = logging.getLogger(__name__)

# How a subject on the card, or a goal typed beside it, comes back as the learner's message.
ANSWER_HEAD = "I want to learn:"
MAX_SUBJECTS = 24
MAX_SUBJECT = 40
# Listing a class's subjects is one model call, and the longest a learner waits for it.
LIST_SECONDS = 30

CLASS_FIRST = (
    "The learner's class is not known, and the subjects are those of their class. Ask for it with "
    "ask_about_you"
)
VOICE_ONLY = (
    "This learner learns by voice lessons alone, so nothing is offered to tap. Say nothing of "
    "subjects or lessons"
)
HAS_SUBJECTS = (
    "The learner already has subjects. Offer a subject with open_subject, a school subject they "
    "ask for with change_subjects, and any other course with propose_path"
)
NOT_HERE = "Subjects cannot be listed in this conversation. Ask in words what they would like to learn"
BUSY = (
    "The app is busy for others, so nothing was listed. Ask in words what they would like to "
    "learn"
)
UNLISTED = "The subjects of their class could not be listed. Ask in words what they would like to learn"
SHOWN = (
    "The app shows the learner their class's subjects as a card below your answer, to tap, with "
    "a field for any other goal. Write only a short lead-in, never the subjects again, and wait "
    "for their reply."
)


def _refused_for(context: LearnerContext) -> dict | None:
    if not context.grade_level:
        return refusal(CLASS_FIRST)
    learner = stage_of(context.grade_level)
    if learner is not None and learner.stage is Stage.EARLY_YEARS:
        return refusal(VOICE_ONLY)
    if not context.empty_plan or context.held_subjects():
        return refusal(HAS_SUBJECTS)
    return None


def _shown(labels: list[str]) -> list[str]:
    """Each subject once, cleaned and cut to what a chip holds, at most a card's worth."""
    shown: dict[str, str] = {}
    for label in labels:
        name = clean_title(label, MAX_SUBJECT)
        if name:
            shown.setdefault(name.casefold(), name)
    return list(shown.values())[:MAX_SUBJECTS]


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
    context: LearnerContext, workshop: Workshop | None
) -> Callable[[], Awaitable[dict | Outcome]]:
    async def offer_subjects() -> dict | Outcome:
        """Show a learner whose class is saved and who has no subject yet the subjects of their
        class, as a card to tap with a field for any other goal. Use it instead of asking in
        words what they want to learn, but only when their message names no subject, course
        or goal: "I want to learn AI" names a goal, so use propose_path. The app
        builds the list from their class, so pass nothing. Their tap or typed goal arrives as
        their next message, "I want to learn: ...".
        """
        if (refused := _refused_for(context)) is not None:
            return refused
        if workshop is None:
            return refusal(NOT_HERE)
        if not await workshop.budget.spend():
            return refusal(BUSY)
        try:
            listed = await asyncio.wait_for(
                workshop.subjects.subjects_for(
                    context.country or "",
                    context.language or "English",
                    context.grade_level or "",
                ),
                LIST_SECONDS,
            )
        except Exception:
            logger.exception("Listing a class's subjects failed")
            return refusal(UNLISTED)
        recommended_first = sorted(listed, key=lambda subject: not subject.recommended)
        subjects = _shown([subject.label for subject in recommended_first])
        if not subjects:
            return refusal(UNLISTED)
        return Outcome(told={"done": SHOWN}, card=subjects_card(subjects))

    return offer_subjects
