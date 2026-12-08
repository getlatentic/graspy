"""The catalogue country an English name says: the catalogue's own name for it, the name of any of
its school systems (England, Quebec), or a name English speakers commonly use instead (Ivory Coast,
South Korea). Names are compared folded: in any case, without accents, dots or a leading "the"."""

from __future__ import annotations

import re
import unicodedata
from functools import cache

from .catalogue import countries, country_name, systems, without_qualifier

# Common English names the catalogue's names and its systems' names do not cover.
OTHER_NAMES = {
    "BN": ("Brunei",),
    "CD": ("DR Congo", "Congo-Kinshasa", "Congo Kinshasa"),
    "CG": ("Republic of the Congo", "Congo-Brazzaville", "Congo Brazzaville"),
    "CI": ("Ivory Coast",),
    "CV": ("Cape Verde",),
    "CZ": ("Czech Republic",),
    "FM": ("Micronesia",),
    "GB": (
        "Britain",
        "Great Britain",
        "United Kingdom of Great Britain and Northern Ireland",
    ),
    "KP": ("Democratic People's Republic of Korea",),
    "KR": ("South Korea",),
    "LA": ("Laos",),
    "MK": ("Macedonia",),
    "MM": ("Burma",),
    "RU": ("Russian Federation",),
    "SZ": ("Swaziland",),
    "TL": ("East Timor",),
    "TR": ("Turkey",),
    "TZ": ("United Republic of Tanzania",),
    "US": ("United States of America",),
    "VA": ("Holy See",),
    "VN": ("Vietnam",),
}

# Names read only as a tool's argument: in a learner's words they are often something else (South
# America, North Korea, an airline, a surname).
ARGUMENT_ONLY_NAMES = {
    "AE": ("Emirates",),
    "KR": ("Korea",),
    "NL": ("Holland",),
    "US": ("America",),
    "VA": ("Vatican",),
}

# Abbreviations, said only in capitals: "us" is a word.
ABBREVIATIONS = {"UK": "GB", "USA": "US", "UAE": "AE", "DRC": "CD"}

_SAINT = re.compile(r"\bSt\b\.?", re.IGNORECASE)
_THE = re.compile(r"^the\s+", re.IGNORECASE)


def unaccented(text: str) -> str:
    """Text without accents, one space between words, "St" and "&" spelt out and a straight
    apostrophe, in its own case: as names and a learner's words are both compared."""
    decomposed = unicodedata.normalize("NFKD", text.replace("’", "'"))
    bare = "".join(c for c in decomposed if not unicodedata.combining(c))
    spelt = _SAINT.sub("Saint", bare.replace("&", " and "))
    return " ".join(spelt.split())


def plain(text: str) -> str:
    """Text unaccented and in lower case."""
    return unaccented(text).casefold()


def folded(name: str) -> str:
    """A name as names are compared: plain, with no dots or leading "the"."""
    return _THE.sub("", plain(_SAINT.sub("Saint", name).replace(".", "")))


def _system_names(local: bool) -> list[tuple[str, str]]:
    """Each system's English names, and with `local` its names in its own languages, main systems
    first so a country's own name wins over a part of another's."""
    ordered = sorted(systems().values(), key=lambda s: (not s.main, s.id))
    return [
        (without_qualifier(name), system.country)
        for system in ordered
        for name in (system.name.en, *(system.name.local.values() if local else ()))
    ]


def _by_folded_name(pairs: list[tuple[str, str]]) -> dict[str, str]:
    """By folded name. Where two countries share one, the first pair wins."""
    named: dict[str, str] = {}
    for name, code in pairs:
        if code in countries():
            named.setdefault(folded(name), code)
    return named


def _pairs(names: dict[str, tuple[str, ...]]) -> list[tuple[str, str]]:
    return [(name, code) for code, others in names.items() for name in others]


def _catalogue_pairs() -> list[tuple[str, str]]:
    return [(country_name(c), c) for c in sorted(countries())]


@cache
def names_in_words() -> dict[str, str]:
    """The catalogue's own country names, folded, with their codes: a learner's words say them in
    any case ("nigeria")."""
    return _by_folded_name(_catalogue_pairs())


@cache
def proper_names_in_words() -> dict[str, str]:
    """The other English names a learner's words say a country by, as written, unaccented: they
    count only capitalised, since several are also words ("turkey") or parts of other places'
    names. A catalogue name is left out."""
    catalogue = names_in_words()
    named: dict[str, str] = {}
    for name, code in _system_names(False) + _pairs(OTHER_NAMES):
        if code in countries() and folded(name) not in catalogue:
            named.setdefault(unaccented(name), code)
    return named


@cache
def _codes_by_name() -> dict[str, str]:
    """Every name a tool's argument can say a country by: those of a learner's words, a system's
    name in its own language ("Island" is Iceland's), and the argument-only names."""
    words = _catalogue_pairs() + _system_names(False) + _pairs(OTHER_NAMES)
    others = _system_names(True) + _pairs(ARGUMENT_ONLY_NAMES)
    return _by_folded_name(others) | _by_folded_name(words)


def code_named(name: str) -> str | None:
    """The catalogue country a name says, or its code or a common abbreviation, in capitals with or
    without dots ("SK", "U.K.", "the US"; "in" and "no" are words, not countries)."""
    said = " ".join(name.split())
    letters = _THE.sub("", said.replace(".", ""))
    if letters in countries():
        return letters
    if letters in ABBREVIATIONS:
        return ABBREVIATIONS[letters]
    return _codes_by_name().get(folded(said))
