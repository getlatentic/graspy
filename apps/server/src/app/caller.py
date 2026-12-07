from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from .agent.memory import ConversationStore
from .domains.subjects.kept import InMemoryKeptSubjects, KeptSubjects
from .learner.record import Change, LearnerRecord
from .learner.store import LearnerStore
from .lessons.makers import LessonMaking
from .lessons.store import LessonStore
from .security.rate_limit import Limiter
from .threads.store import ThreadStore
from .voice.keeping import NO_VOICE, VoiceKeeping


@dataclass(frozen=True)
class Keeping:
    learners: LearnerStore
    lessons: LessonStore
    making: LessonMaking
    conversations: ConversationStore
    threads: ThreadStore
    voice: VoiceKeeping = NO_VOICE
    # The subjects listed for each class, so a class is listed once.
    class_subjects: KeptSubjects = field(default_factory=InMemoryKeptSubjects)
    # The generation budget the paths and lessons a turn makes are spent from, as the routes that make
    # them spend it; none where no budget is bound.
    generate: Limiter | None = None


@dataclass(frozen=True)
class Caller:
    """Who a tool call or a turn acts for: the device its session names, if
    any. A session without a device keeps no record."""

    learner: str | None
    keeping: Keeping
    # What the app sent beside a tool call (MCP's `_meta`), as it sends it beside a turn: unchecked.
    sent: Mapping[str, Any] = field(default_factory=dict)

    async def record(self) -> LearnerRecord:
        if not self.learner:
            return LearnerRecord()
        return await self.keeping.learners.load(self.learner)

    async def plan(self) -> str | None:
        """The plan the learner's devices share, as kept."""
        if not self.learner:
            return None
        return await self.keeping.learners.plan(self.learner)

    async def change(self, change: Change) -> None:
        if self.learner:
            await self.keeping.learners.change(self.learner, change)
