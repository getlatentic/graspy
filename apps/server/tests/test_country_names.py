"""The catalogue country an English name says, as the model passes it to a tool, and as a learner's
words say it."""

import pytest

from app.agent.said_words import countries_in
from app.education.country_names import code_named


@pytest.mark.parametrize(
    ("name", "code"),
    [
        ("Nigeria", "NG"),
        ("nigeria", "NG"),
        ("Sierra Leone", "SL"),
        ("United Kingdom", "GB"),
        ("UK", "GB"),
        ("U.K.", "GB"),
        ("Great Britain", "GB"),
        ("England", "GB"),
        ("Scotland", "GB"),
        ("United States", "US"),
        ("United States of America", "US"),
        ("USA", "US"),
        ("US", "US"),
        ("America", "US"),
        ("the Netherlands", "NL"),
        ("Gambia", "GM"),
        ("The Gambia", "GM"),
        ("Canada", "CA"),
        ("Quebec", "CA"),
        ("Kenya", "KE"),
        ("Ivory Coast", "CI"),
        ("Cote d'Ivoire", "CI"),
        ("Côte d'Ivoire", "CI"),
        ("Turkey", "TR"),
        ("Turkiye", "TR"),
        ("South Korea", "KR"),
        ("Vietnam", "VN"),
        ("Czech Republic", "CZ"),
        ("UAE", "AE"),
        ("U.S.", "US"),
        ("the US", "US"),
        ("The U.S.A.", "US"),
        ("St. Lucia", "LC"),
        ("St Kitts and Nevis", "KN"),
        ("Trinidad & Tobago", "TT"),
        ("Cote d\u2019Ivoire", "CI"),
        ("Holland", "NL"),
        ("Deutschland", "DE"),
    ],
)
def test_a_country_resolves_by_its_name_a_common_name_or_an_abbreviation(name, code):
    assert code_named(name) == code


@pytest.mark.parametrize("name", ["Narnia", "Nigerian", "us", "uk", "Africa", ""])
def test_a_name_no_country_goes_by_resolves_to_none(name):
    assert code_named(name) is None


@pytest.mark.parametrize(
    ("message", "found"),
    [
        ("I live in Canada", {"CA"}),
        ("I'm in Kenya, Grade 7", {"KE"}),
        ("I go to school in the UK", set()),
        ("I live in Ivory Coast", {"CI"}),
        ("I am from Côte d'Ivoire", {"CI"}),
        ("I live in Scotland", {"GB"}),
        ("I'm in South America", set()),
        ("I live on an island", set()),
        ("I live in Vietnam, I am Vietnamese", {"VN"}),
        ("I live in Northern Ireland", {"GB"}),
        ("I live in Ireland", {"IE"}),
        ("I live in Turkey", {"TR"}),
        ("Grade 7, teach me about turkey farming", set()),
        ("I flew Emirates to see Mr Holland", set()),
        ("I live in New England", set()),
        ("I live in New Mexico", set()),
        ("I live in Papua New Guinea", {"PG"}),
        ("I live in the Democratic Republic of the Congo", {"CD"}),
        ("I live in St. Lucia", {"LC"}),
        ("I am from Trinidad & Tobago", {"TT"}),
        ("I am from Cote d\u2019Ivoire", {"CI"}),
    ],
)
def test_a_learners_words_name_a_country_by_its_english_names_only(message, found):
    assert countries_in(message) == found
