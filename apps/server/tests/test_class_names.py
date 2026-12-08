"""The class a name says in a country's catalogue, and the catalogue's check that a name says one
class only."""

import pytest

from app.education.catalogue import SYSTEMS, checked, systems
from app.education.checks import problems
from app.education.class_names import countries_with, school_class


@pytest.mark.parametrize(
    ("code", "name", "found"),
    [
        ("NG", "SS3", "SS 3"),
        ("NG", "ss 3", "SS 3"),
        ("SL", "SS 3", "SSS 3"),
        ("KE", "Grade 7", "Grade 7"),
        ("KE", "Junior Secondary", None),
        ("AW", "Klas 1", "Klas 1"),
        ("NG", "Undergraduate", None),
    ],
)
def test_a_name_says_one_class_of_the_country_or_none(code, name, found):
    assert school_class(code, name) == found


def test_the_countries_with_a_class_name_are_those_whose_schools_have_it():
    assert countries_with("SS 3") == {"NG", "SL"}
    assert countries_with("postgraduate") == frozenset()


@pytest.mark.parametrize("path", sorted(SYSTEMS.glob("*.json")), ids=lambda p: p.stem)
def test_no_system_file_gives_one_name_to_two_levels(path):
    assert checked(path)[1] == []


def test_a_name_given_to_two_levels_is_a_problem():
    kenya = systems()["KE"]
    levels = [
        level.model_copy(update={"aliases": ["Junior Secondary"]})
        if level.name.en in ("Grade 7", "Grade 8")
        else level
        for level in kenya.levels
    ]

    found = problems(kenya.model_copy(update={"levels": levels}))

    assert found == ["Names given to more than one level: ['juniorsecondary']."]
