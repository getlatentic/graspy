"""Whether a country and class a tool was passed are in the learner's own words.

Text can show that the learner wrote a country and a class together; it cannot show that the
class is theirs and not a cousin's. Saving from words checks that the resolved country is named in a
message, by an English name of it or what its people are called, and that the class is in the same
message; the form only starts on them for the learner to confirm. A bare code never counts: "IN" is
a word."""

from __future__ import annotations

import re
from collections.abc import Iterable
from functools import cache

from ..education.country_names import (
    names_in_words,
    proper_names_in_words,
    unaccented,
)

# What may follow a country's name to say what its people are called: Nigeria, Nigerian.
DEMONYM_ENDINGS = ("n", "ese", "ish")


def _demonyms(names: dict[str, str]) -> dict[str, str]:
    """The catalogue's names, and what each one's people are called where that names no other
    country: a demonym that is also the start of another country's name (Dominican, for Dominica
    and the Dominican Republic) names no one."""
    named_by: dict[str, list[str]] = {name: [code] for name, code in names.items()}
    for name, code in names.items():
        for ending in DEMONYM_ENDINGS:
            form = name + ending
            if form not in names and not any(o.startswith(form) for o in names):
                named_by.setdefault(form, []).append(code)
    return {form: codes[0] for form, codes in named_by.items() if len(codes) == 1}


@cache
def _forms() -> tuple[re.Pattern[str], dict[str, str], dict[str, str]]:
    """One pattern for every way the catalogue's countries are named in words, longest first, so a
    name inside a longer one (Sudan in South Sudan, Ireland in Northern Ireland) is never found on
    its own. The catalogue's names and their demonyms match in any case; the other names only as
    written, capitalised. None counts right after "New" (New England, New Mexico)."""
    any_case = _demonyms(names_in_words())
    proper = proper_names_in_words()
    spelled = [(form, f"(?i:{re.escape(form)})") for form in any_case]
    spelled += [(name, re.escape(name)) for name in proper]
    ordered = sorted(spelled, key=lambda pair: len(pair[0]), reverse=True)
    alternatives = "|".join(regex for _, regex in ordered)
    pattern = re.compile(r"(?<!\w)(?i:(?<!new ))(?:" + alternatives + r")(?!\w)")
    return pattern, any_case, proper


def countries_in(message: str) -> set[str]:
    """The catalogue countries a message names."""
    pattern, any_case, proper = _forms()
    found = (match.group(0) for match in pattern.finditer(unaccented(message)))
    return {proper.get(name) or any_case[name.casefold()] for name in found}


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
