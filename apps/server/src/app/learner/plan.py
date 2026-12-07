"""A learner's plan as their devices share it. The server reads only what
syncing needs; every other field a device keeps passes through untouched."""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import ConfigDict, Field, model_validator

from ..config.languages import canonical_language, cleaned_language, same_language
from ..wire import Wire
from .record import Id, PlanMerged

MAX_PLAN_CHARS = 1_000_000


class Subject(Wire):
    model_config = ConfigDict(extra="allow")

    name: str = Field(min_length=1, max_length=300)
    slug: Id


class Plan(Wire):
    model_config = ConfigDict(extra="allow")

    plan_id: Id
    updated_at: int
    subjects: list[Subject] = Field(max_length=100)
    topics: dict[str, list[str]] = Field(default_factory=dict)
    levels: dict[str, dict[str, str]] = Field(default_factory=dict)
    goals: dict[str, str] = Field(default_factory=dict)
    country: str | None = None
    language: str | None = None
    grade_level: str | None = None

    @model_validator(mode="after")
    def _a_language_lessons_can_be_written_in(self) -> Plan:
        """The language the learner asked their lessons in, kept only as a name this app can write or
        the plan's own language, which they may ask for back: what a device or a stored plan holds in
        its place is dropped, so it reaches no prompt."""
        if self.model_extra and "lessonLanguage" in self.model_extra:
            asked = self.model_extra["lessonLanguage"]
            own = cleaned_language(self.language)
            kept = canonical_language(asked) or (
                cleaned_language(asked) if own and same_language(asked, own) else None
            )
            if kept:
                self.model_extra["lessonLanguage"] = kept
            else:
                del self.model_extra["lessonLanguage"]
        return self

    def lesson_language(self) -> str | None:
        return (self.model_extra or {}).get("lessonLanguage")

    @model_validator(mode="after")
    def _sources_of_its_subjects(self) -> Plan:
        """The official curriculum each subject's topics follow, kept only for a subject the plan has and in the shape
        the apps write: a subject removed and added again on a device that does not ask for held curricula is planned
        by a model, and a value in another shape is no source."""
        if self.model_extra and "sources" in self.model_extra:
            sent = self.model_extra["sources"]
            slugs = {subject.slug for subject in self.subjects}
            self.model_extra["sources"] = (
                {
                    slug: source
                    for slug, source in sent.items()
                    if slug in slugs and isinstance(source, dict)
                }
                if isinstance(sent, dict)
                else {}
            )
        return self

    def sources(self) -> dict:
        return (self.model_extra or {}).get("sources") or {}

    def written_for(self) -> tuple[str | None, str | None, str | None]:
        """What the plan was made for: its topics suit this and nothing else."""
        return (self.country, self.language, self.grade_level)

    def json(self) -> str:
        return self.model_dump_json(by_alias=True)


@dataclass(frozen=True)
class Joined:
    plan: Plan
    # Moves what the record kept for the device's plan into the merged one.
    carried: PlanMerged | None


def joined(account: Plan | None, device: Plan, now: int) -> Joined:
    """A device's first sign-in: one plan for the account. Plans for the same
    class merge, keeping the account's subjects and adding the device's
    others; plans for different classes do not mix, and the newer wins."""
    if (
        account is None
        or account.plan_id == device.plan_id
        or account.written_for() != device.written_for()
    ):
        return Joined(newer(account, device), None)
    own = {subject.slug for subject in account.subjects}
    added = [subject for subject in device.subjects if subject.slug not in own]
    merged = account.model_copy(
        update={
            "subjects": [*account.subjects, *added],
            "topics": _added(account.topics, device.topics, added),
            "levels": _added(account.levels, device.levels, added),
            "goals": _added(account.goals, device.goals, added),
            "updated_at": now,
        }
    )
    sources = _added(account.sources(), device.sources(), added)
    if sources:
        merged.model_extra["sources"] = sources
    newest_first = sorted((account, device), key=lambda p: p.updated_at, reverse=True)
    return Joined(_with_language(merged, *newest_first), _carried(device, merged))


def newer(stored: Plan | None, sent: Plan) -> Plan:
    """The plan saved last, with the language lessons are written in that the learner last asked for:
    the other plan's when this one has none, so a plan made again or on another device never
    silently drops it."""
    if stored is None:
        return sent
    winner, other = (
        (sent, stored) if sent.updated_at >= stored.updated_at else (stored, sent)
    )
    return _with_language(winner, winner, other)


def _with_language(plan: Plan, *newest_first: Plan) -> Plan:
    """The plan with the lesson language of the first of these that has one, as a copy when that
    changes it."""
    asked = next(
        (p.lesson_language() for p in newest_first if p.lesson_language()), None
    )
    if asked is None or asked == plan.lesson_language():
        return plan
    kept = plan.model_copy(deep=True)
    kept.model_extra["lessonLanguage"] = asked
    return kept


def _added(base: dict, extra: dict, subjects: list[Subject]) -> dict:
    slugs = {subject.slug for subject in subjects}
    return {**base, **{slug: value for slug, value in extra.items() if slug in slugs}}


def _carried(device: Plan, merged: Plan) -> PlanMerged:
    """By topic name, since a subject kept from the account may list its
    topics in another order than the device's copy."""
    places = {
        slug: {topic: index for index, topic in enumerate(topics)}
        for slug, topics in merged.topics.items()
    }
    moves = {
        slug: {topic: places[slug][topic] for topic in topics if topic in places[slug]}
        for slug, topics in device.topics.items()
        if slug in places
    }
    return PlanMerged(
        from_plan=device.plan_id,
        to_plan=merged.plan_id,
        topics={slug: found for slug, found in moves.items() if found},
    )
