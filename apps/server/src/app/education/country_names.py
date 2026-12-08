"""The catalogue country an English name says: the catalogue's own name for it, the name of any of
its school systems (England, Quebec), or a name English speakers commonly use instead (Ivory Coast,
South Korea). Names are compared folded: in any case, without accents or a leading "the"."""

from __future__ import annotations

import re
import unicodedata
from functools import cache

from .catalogue import countries, country_name, systems

# Common English names the catalogue's names and its systems' names do not cover.
OTHER_NAMES = {
    "AE": ("Emirates",),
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
    "NL": ("Holland",),
    "RU": ("Russian Federation",),
    "SZ": ("Swaziland",),
    "TL": ("East Timor",),
    "TR": ("Turkey",),
    "TZ": ("United Republic of Tanzania",),
    "US": ("United States of America",),
    "VA": ("Holy See", "Vatican"),
    "VN": ("Vietnam",),
}

# Names read only as a tool's argument: in a learner's words they are part of other names (South
# America, North Korea).
ARGUMENT_ONLY_NAMES = {"KR": ("Korea",), "US": ("America",)}

# Abbreviations, said only in capitals: "us" is a word.
ABBREVIATIONS = {"UK": "GB", "USA": "US", "UAE": "AE", "DRC": "CD"}

_QUALIFIER = re.compile(r"\s*\(.*\)\s*$")


def plain(text: str) -> str:
    """Text without accents, with one space between words, in lower case."""
    decomposed = unicodedata.normalize("NFKD", text)
    bare = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(bare.split()).casefold()


def folded(name: str) -> str:
    """A name as names are compared: plain, with no dots or leading "the"."""
    return plain(name.replace(".", "").replace("&", "and")).removeprefix("the ")


def _system_names(local: bool) -> list[tuple[str, str]]:
    """Each system's English names, and with `local` its names in its own languages, without a
    qualifier such as "(8-4-4)", main systems first so a country's own name wins over a part of
    another's."""
    ordered = sorted(systems().values(), key=lambda s: (not s.main, s.id))
    return [
        (_QUALIFIER.sub("", name), system.country)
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


@cache
def names_in_words() -> dict[str, str]:
    """Every English name a learner's words can say a country by, folded, with its code: the
    catalogue's own names first, then its systems', then the common ones."""
    pairs = [(country_name(code), code) for code in sorted(countries())]
    return _by_folded_name(pairs + _system_names(False) + _pairs(OTHER_NAMES))


@cache
def _codes_by_name() -> dict[str, str]:
    """Every name a tool's argument can say a country by, which adds the names that would be read
    wrongly in a learner's words: a system's name in its own language ("Island" is Iceland's), and
    "America" and "Korea"."""
    others = _system_names(True) + _pairs(ARGUMENT_ONLY_NAMES)
    return _by_folded_name(others) | names_in_words()


def code_named(name: str) -> str | None:
    """The catalogue country a name says, or its code or a common abbreviation as written, in
    capitals ("SK", "UK"; "in" and "no" are words, not countries)."""
    said = " ".join(name.split())
    if said in countries():
        return said
    if said.replace(".", "") in ABBREVIATIONS:
        return ABBREVIATIONS[said.replace(".", "")]
    return _codes_by_name().get(folded(said))
