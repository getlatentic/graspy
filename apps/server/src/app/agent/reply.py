"""What a tutor turn sends the app beside the answer: actions for it to do and
cards to show. scripts/export_reply_contract.py exports examples the app's
types are checked against."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from pydantic import Field

from ..wire import Wire
from .cards import Card, PlannedPath


class OpenTopic(Wire):
    type: Literal["open_topic"] = "open_topic"
    subject_slug: str
    topic_index: int
    topic: str


class OpenSubject(Wire):
    type: Literal["open_subject"] = "open_subject"
    subject_slug: str
    subject: str


class AddTopic(Wire):
    type: Literal["add_topic"] = "add_topic"
    subject_slug: str
    subject: str
    topic: str


class ChangeSubjects(Wire):
    type: Literal["change_subjects"] = "change_subjects"
    add: list[str]
    remove: list[str]


class RebuildPlan(Wire):
    type: Literal["rebuild_plan"] = "rebuild_plan"


class SetDetails(Wire):
    type: Literal["set_details"] = "set_details"
    # What the learner said, empty when they did not say it.
    class_name: str
    country: str
    course: str
    # The catalogue's code for the country, when the server could place it: the app saves by it,
    # and by the name only when this is empty.
    country_code: str = ""
    # The language the form confirmed for the course, by name and code; empty when the answer
    # names none. The app keeps it as the language of this plan, and as the saved default only
    # when the learner changed it.
    language: str = ""
    language_code: str = ""
    # Whether the learner changed the language from the one the form showed: only then does it
    # replace the language they saved.
    language_changed: bool = False


class SetLanguage(Wire):
    """The language the learner asked their lessons in, by the English name the lessons are made
    with and the code the apps keep. It changes no other detail and not the app's own language."""

    type: Literal["set_language"] = "set_language"
    language: str
    language_code: str


class AddedPath(PlannedPath):
    """A course the learner chose topics of. The slug is the subject's place in their plan, which
    the app keeps when it is free: the lesson made for a topic is found by it."""

    slug: str


class AddPaths(Wire):
    """What the learner chose to add from a path card: new subjects, each with the topics they
    kept."""

    type: Literal["add_paths"] = "add_paths"
    paths: list[AddedPath]


Action = Annotated[
    OpenTopic
    | OpenSubject
    | AddTopic
    | ChangeSubjects
    | RebuildPlan
    | AddPaths
    | SetDetails
    | SetLanguage,
    Field(discriminator="type"),
]


class ReplyData(Wire):
    follow_ups: list[str] = Field(default_factory=list)
    actions: list[Action] = Field(default_factory=list)
    cards: list[Card] = Field(default_factory=list)


def actions_wire(actions: Iterable[Action]) -> list[dict[str, Any]]:
    """The actions as the app reads them, in a reply or on their own."""
    data = ReplyData(actions=list(actions))
    return data.model_dump(by_alias=True, mode="json")["actions"]


# The key of the data part that carries the plan changes of the learner's answer ahead of the
# reply, in a status update. The reply's own `actions` is another key, so no client takes one for
# the other.
EARLY_ACTIONS_KEY = "earlyActions"


@dataclass(frozen=True)
class Outcome:
    """What a tool gives back: what the model reads, and what reaches the
    app. A tool that only answers the model returns a plain dict."""

    told: dict
    actions: tuple[Action, ...] = ()
    card: Card | None = None
    # The skill this call loaded, kept with the turn so the conversation knows it.
    skill: str | None = None


# Courses one turn can offer, so a long list does not plan a dozen at once.
MAX_PATH_GOALS = 5
