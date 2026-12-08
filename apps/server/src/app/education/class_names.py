"""The school class a learner's words name in a country's catalogue: a level's name or one of its
aliases, compared without spaces in any case ("SS3" is "SS 3"). The catalogue's checks keep a name
from naming two levels of one system, so a name says one class or none."""

from __future__ import annotations

from functools import cache

from .catalogue import countries, of_country


def bare(name: str) -> str:
    """A class name as class names are compared: no spaces, any case."""
    return "".join(name.split()).casefold()


@cache
def _classes_by_name(country_code: str) -> dict[str, str]:
    """Each name and alias of the country's main system, bare, with the name of its level."""
    named: dict[str, str] = {}
    for level in of_country(country_code)[0].levels:
        for name in (level.name.en, *level.aliases):
            named.setdefault(bare(name), level.name.en)
    return named


def school_class(country_code: str, name: str) -> str | None:
    """The name of the country's class that the name says, or None."""
    return _classes_by_name(country_code).get(bare(name))


def countries_with(name: str) -> frozenset[str]:
    """The catalogue countries whose schools have a class of that name."""
    wanted = bare(name)
    return frozenset(c for c in countries() if wanted in _classes_by_name(c))
