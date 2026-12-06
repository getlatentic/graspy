"""Whether a country and class a tool was passed are in the learner's own words.

Text can show that the learner wrote a country and a class together; it cannot show that the
class is theirs and not a cousin's. Saving from words checks that the resolved country is named in a
message, by its English name or what its people are called, and that the class is in the same
message; the form only starts on them for the learner to confirm. A bare code never counts: "IN" is a word."""

from __future__ import annotations

import re
from collections.abc import Iterable
from functools import cache

from ..education.catalogue import countries, country_name

# What may follow a country's name to say what its people are called: Nigeria, Nigerian.
DEMONYM_ENDINGS = ("n", "ese", "ish")


@cache
def _forms() -> tuple[re.Pattern[str], dict[str, str]]:
    """Every way the catalogue's countries are named in words, longest first, so that a name inside
    a longer one (Sudan in South Sudan) is never found on its own. A demonym that is also the start
    of another country's name (Dominican, for Dominica and the Dominican Republic) names no one."""
    names = {country_name(code).casefold(): code for code in sorted(countries())}
    named_by: dict[str, list[str]] = {name: [code] for name, code in names.items()}
    for name, code in names.items():
        for ending in DEMONYM_ENDINGS:
            form = name + ending
            if form not in names and not any(o.startswith(form) for o in names):
                named_by.setdefault(form, []).append(code)
    forms = {form: codes[0] for form, codes in named_by.items() if len(codes) == 1}
    ordered = sorted(forms, key=len, reverse=True)
    pattern = re.compile(
        r"(?<!\w)(?:" + "|".join(map(re.escape, ordered)) + r")(?!\w)", re.IGNORECASE
    )
    return pattern, forms


def countries_in(message: str) -> set[str]:
    """The catalogue countries a message names."""
    pattern, forms = _forms()
    text = " ".join(message.split())
    return {forms[found.group(0).casefold()] for found in pattern.finditer(text)}


def class_in(text: str, message: str) -> bool:
    """Whether the message holds the class as whole words in any case ("SS 1" is in "ss1" and not
    in "JSS 1")."""
    pattern = r"(?<!\w)" + r"\s*".join(map(re.escape, text.split())) + r"(?!\w)"
    return re.search(pattern, message, re.IGNORECASE) is not None


def phrase_said(text: str, messages: Iterable[str]) -> bool:
    """Whether any message holds the class or course as whole words."""
    return any(class_in(text, message) for message in messages)


def country_said(code: str, messages: Iterable[str]) -> bool:
    return any(code in countries_in(message) for message in messages)


def said_together(code: str, class_text: str, messages: Iterable[str]) -> bool:
    """Whether one message names the country and holds the class, never the two paired across
    messages. With no class, whether any message names the country."""
    return any(
        code in countries_in(message)
        and (not class_text or class_in(class_text, message))
        for message in messages
    )
