"""Whether a country and class a tool was passed are in the learner's own words.

Text can show that the learner wrote a country and a class together; it cannot show that the
class is theirs and not a cousin's. What is checked is that the resolved country is named in a
message, by its English name or what its people are called, and that the class is in the same
message. A bare code never counts: "IN" is a word."""

from __future__ import annotations

import re
from collections.abc import Iterable
from difflib import get_close_matches
from functools import cache

from ..education.catalogue import countries, country_name

# What may follow a country's name to say what its people are called: Nigeria, Nigerian.
DEMONYM_ENDINGS = ("n", "ese", "ish")

# How near a written word must be to a country's name to count as that name misspelt.
MISSPELT_CUTOFF = 0.85
MISSPELT_MIN_LENGTH = 5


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


def _misspells(code: str, message: str) -> bool:
    """Whether a word of the message is a near miss of the country's name or what its people are
    called ("nigerial" for Nigeria). Short words are never near misses: "in" is not India."""
    _, forms = _forms()
    spellings = [form for form, owner in forms.items() if owner == code]
    return any(
        len(word) >= MISSPELT_MIN_LENGTH
        and get_close_matches(word.casefold(), spellings, n=1, cutoff=MISSPELT_CUTOFF)
        for word in re.findall(r"\w+", message)
    )


def said_with_country_misspelt(
    code: str, class_text: str, messages: Iterable[str]
) -> bool:
    """Whether one message holds the class and a near miss of the country's name, which is enough for
    the form to tick the class for the learner to confirm."""
    return any(
        class_in(class_text, message) and _misspells(code, message)
        for message in messages
    )
