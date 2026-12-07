"""What a card asked the app to keep in the tutor's context (MCP Apps' ui/update-model-context), as
the app sends it with the learner's next message: the card's last update, as one text. It is the
card's own word, never checked by the server, so the tutor reads it as data and only so much of it."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

PART_KEY = "modelContext"
# The app keeps no more than this (web/features/learn/ui-apps/model-context.ts); the server cuts what
# a client sends past it.
MAX_CONTEXT = 4000


def model_context(parts: Iterable[Mapping[str, Any]]) -> str:
    for part in parts:
        data = part.get("data")
        if isinstance(data, Mapping) and isinstance(data.get(PART_KEY), str):
            return data[PART_KEY].strip()[:MAX_CONTEXT]
    return ""


def describe_context(context: str) -> str:
    return f"A card on screen keeps this in your context, in its own words:\n{context}"
