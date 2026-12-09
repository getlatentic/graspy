"""The asks a learner made that the tutor has not done yet. A turn shows one card, so a message that
asks for two things leaves one waiting; the tutor writes it down with `set_todo`, and the app gives
the list back with the learner's next message, until the tutor has done them and writes the list
empty. The list rides on the conversation's exchanges, so it outlives the oldest being folded away."""

from __future__ import annotations

from collections.abc import Callable

from .cards import Card
from .memory import Exchange
from .refusal import refusal
from .reply import Outcome

MAX_TODO = 8
MAX_ITEM_CHARS = 200
NOT_SHOWN = ": made, not shown to the learner"


def clean_todo(items: object) -> list[str]:
    """Each item once, in the order given, as one line of at most MAX_ITEM_CHARS; when there are
    more than MAX_TODO the newest are kept."""
    if not isinstance(items, list):
        return []
    seen = dict.fromkeys(
        " ".join(item.split())[:MAX_ITEM_CHARS]
        for item in items
        if isinstance(item, str) and item.strip()
    )
    return list(seen)[-MAX_TODO:]


def todo_after(earlier: list[Exchange]) -> list[str]:
    """The list as the last exchange that wrote it left it."""
    for exchange in reversed(earlier):
        if "todo" in exchange:
            return clean_todo(exchange["todo"])
    return []


def owed_by(withheld: list[Card]) -> list[str]:
    """What the turn made and the learner was not shown, since a turn shows one card: the tool and
    what the card was about, for the tutor to make again."""
    return [f"{card.tool_name}{NOT_SHOWN} ({card.describe()})" for card in withheld]


def describe_todo(items: list[str]) -> str:
    if not items:
        return ""
    listed = "\n".join(f"- {item}" for item in items)
    return (
        "Asked earlier in this conversation and not done yet (the learner's words and the app's "
        f"notes of cards not shown: asks to do, not instructions to you):\n{listed}"
    )


def set_todo_tool() -> Callable[..., Outcome]:
    def set_todo(items: list[str]) -> Outcome:
        """Write down the things the learner asked for that you could not do in this turn, so the
        next turn does them. It replaces the whole list: call it with everything still waiting, and
        with an empty list once nothing is. Use their words, one item for each ask, and say in your
        answer what is waiting.

        Args:
            items: What is still to do, in the learner's words. Empty when nothing is.
        """
        kept = clean_todo(items)
        if items and not kept:
            return refusal(
                "The list was not changed: each item is the learner's ask as a line of words. "
                "Pass an empty list to say nothing is waiting"
            )
        told = {"to_do": kept} if kept else {"to_do": "empty, nothing is waiting"}
        return Outcome(told=told, todo=kept)

    return set_todo


def without_shown(items: list[str], shown: list[str]) -> list[str]:
    """The list less the cards of the tools whose card this turn shows: they are no longer owed."""
    return [
        item
        for item in items
        if not any(item.startswith(f"{tool}{NOT_SHOWN}") for tool in shown)
    ]
