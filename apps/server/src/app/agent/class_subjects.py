"""The subjects of a class, for the card a new learner taps. The model lists them once for each class
of the education catalogue and the list is kept, so every later learner of the class sees the same
one and none waits for it. A class the catalogue does not hold is not listed: that bounds what the
listing can ever cost to the catalogue's classes, which is why it is not charged to a learner's
generation budget."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from ..domains.subjects.kept import KeptSubjects
from ..education.route import named
from .title import clean_title
from .workshop import SubjectLister

MAX_SUBJECTS = 24
MAX_SUBJECT = 40
# Listing a class's subjects is one model call, and the longest a learner waits for it.
LIST_SECONDS = 30
# One list is kept for each class and shared by every learner of it, so it is in English whatever
# language a learner's lessons are in.
LIST_LANGUAGE = "English"


class NoSubjects(Exception):
    """The class could not be listed."""


@dataclass(frozen=True)
class PlacedClass:
    key: str
    country: str
    grade_level: str


def placed(grade_level: str) -> PlacedClass | None:
    """The class as the catalogue holds it, by the name the apps write; None for one it does not."""
    found = named(grade_level)
    if found is None:
        return None
    system, level = found
    return PlacedClass(f"{system.id}/{level.id}", system.name.en, grade_level)


def _shown(labels: list[str]) -> list[str]:
    """Each subject once, cleaned and cut to what a chip holds, at most a card's worth."""
    shown: dict[str, str] = {}
    for label in labels:
        name = clean_title(label, MAX_SUBJECT)
        if name:
            shown.setdefault(name.casefold(), name)
    return list(shown.values())[:MAX_SUBJECTS]


async def subjects_of(
    where: PlacedClass, lister: SubjectLister, kept: KeptSubjects
) -> list[str]:
    """The kept list of the class, or the one the model lists now and the class keeps."""
    if held := await kept.get(where.key):
        return held
    listed = await asyncio.wait_for(
        lister.subjects_for(where.country, LIST_LANGUAGE, where.grade_level),
        LIST_SECONDS,
    )
    recommended_first = sorted(listed, key=lambda subject: not subject.recommended)
    if not (names := _shown([subject.label for subject in recommended_first])):
        raise NoSubjects(where.key)
    return await kept.keep(where.key, names)
