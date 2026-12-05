"""The kinds of event a chat's log holds. A kind is checked where an event is written."""

from __future__ import annotations

USER = "user"
TEXT = "text"
ASSISTANT = "assistant"
TOOL_STARTED = "tool.started"
TOOL = "tool"
TOOL_CANCELLED = "tool.cancelled"
SKILL_LOADED = "skill.loaded"
ACTIONS = "actions"
CARD = "card"
NOTICE = "notice"
TURN_STARTED = "turn.started"
TURN_RESUMED = "turn.resumed"
TURN_FINISHED = "turn.finished"
TURN_STOP = "turn.stop"
ROUND_ABORTED = "round.aborted"
COMPACTION = "compaction"
IMPORTED = "imported"

KINDS = frozenset(
    {
        USER,
        TEXT,
        ASSISTANT,
        TOOL_STARTED,
        TOOL,
        TOOL_CANCELLED,
        SKILL_LOADED,
        ACTIONS,
        CARD,
        NOTICE,
        TURN_STARTED,
        TURN_RESUMED,
        TURN_FINISHED,
        TURN_STOP,
        ROUND_ABORTED,
        COMPACTION,
        IMPORTED,
    }
)
