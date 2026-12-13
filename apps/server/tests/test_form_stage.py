"""The stage of school a learner names ("high school", "primary"): validated, mapped to a country's
classes through the catalogue, and carried on the About you card so the form starts narrowed."""

import pytest
from card_calls import form_answer
from test_said_details import EDGE_SK, NEW, form_of, run

from app.agent.about_you import _stage_to_show, details_in, form_for
from app.agent.details import classes_of, stage_named, stages_of
from app.agent.form_start import NOTHING_NAMED
from app.agent.reply import SetDetails
from app.education.catalogue import countries
from app.education.stage import FormStage

HIGH_SCHOOL = "I am an high school student from Nigeria, I will like to learn AI"
PRIMARY_5 = "I am a primary 5 pupil in Ghana"


def shown(country: str, stage: FormStage) -> list[str]:
    """The classes the form shows for a stage, read from what the card carries."""
    form = form_for(NEW)
    index = form.class_list_of[country]
    sizes = form.class_stage_counts[index]
    start = sum(sizes[: form.stages.index(stage)])
    return form.class_lists[index][start : start + sizes[form.stages.index(stage)]]


@pytest.mark.parametrize(
    ("said", "stage"),
    [
        ("high_school", FormStage.HIGH_SCHOOL),
        ("Primary", FormStage.PRIMARY),
        ("early years", FormStage.EARLY_YEARS),
        (" university ", FormStage.UNIVERSITY),
        ("early-years", FormStage.EARLY_YEARS),
    ],
)
def test_the_stage_the_model_passes_is_read_from_a_closed_set(said, stage):
    assert stage_named(said) is stage


@pytest.mark.parametrize(
    "said", [None, "", "  ", "student", "middle school", "x" * 500]
)
def test_any_other_stage_is_ignored_never_an_error(said):
    assert stage_named(said) is None


def test_a_class_is_in_the_stage_its_year_says_and_after_school_is_the_universitys():
    stages = stages_of("NG")
    names = classes_of("NG")

    assert stages[names.index("Primary 5")] is FormStage.PRIMARY
    assert stages[names.index("JSS 1")] is FormStage.HIGH_SCHOOL
    assert stages[names.index("SS 3")] is FormStage.HIGH_SCHOOL
    assert stages[names.index("Undergraduate")] is FormStage.UNIVERSITY
    assert stages[names.index("Graduate")] is FormStage.UNIVERSITY


def test_every_country_runs_its_classes_through_the_stages_in_school_order():
    order = list(FormStage)
    for code in countries():
        stages = stages_of(code)
        assert len(stages) == len(classes_of(code))
        assert [order.index(s) for s in stages] == sorted(
            order.index(s) for s in stages
        )


def test_the_card_counts_each_stage_of_a_list_in_the_order_it_names():
    form = form_for(NEW)

    assert form.stages == list(FormStage)
    for code in countries():
        index = form.class_list_of[code]
        assert sum(form.class_stage_counts[index]) == len(form.class_lists[index])
        assert form.class_stage_counts[index][-1] >= 2


def test_nigeria_at_high_school_shows_the_junior_and_senior_secondary_classes():
    assert shown("NG", FormStage.HIGH_SCHOOL) == [
        "JSS 1",
        "JSS 2",
        "JSS 3",
        "SS 1",
        "SS 2",
        "SS 3",
    ]
    assert shown("NG", FormStage.UNIVERSITY) == ["Undergraduate", "Graduate"]


def test_the_model_names_a_stage_and_no_class_and_the_form_starts_on_it():
    _, outputs = run(
        "ask_about_you", messages=(HIGH_SCHOOL,), country="Nigeria", stage="high_school"
    )

    form = form_of(outputs)
    assert (form.country, form.class_name, form.stage) == (
        "NG",
        None,
        FormStage.HIGH_SCHOOL,
    )
    assert outputs.actions == []


def test_a_stage_with_no_country_still_narrows_for_whichever_country_is_chosen():
    _, outputs = run(
        "ask_about_you", EDGE_SK, ("I study law at university",), stage="university"
    )

    form = form_of(outputs)
    assert (form.country, form.stage) == ("SK", FormStage.UNIVERSITY)


def test_an_unknown_stage_narrows_nothing_and_the_form_still_opens():
    _, outputs = run(
        "ask_about_you", messages=(HIGH_SCHOOL,), country="Nigeria", stage="student"
    )

    form = form_of(outputs)
    assert (form.country, form.stage) == ("NG", None)
    assert len(outputs.cards) == 1


def test_the_class_the_learner_typed_decides_the_stage_over_the_one_named():
    _, outputs = run(
        "ask_about_you",
        messages=("I am a primary 5 pupil",),
        country="Ghana",
        class_name="Primary 5",
        stage="high_school",
    )

    form = form_of(outputs)
    assert (form.country, form.class_name, form.stage) == (
        "GH",
        "Basic 5",
        FormStage.PRIMARY,
    )


def test_a_class_not_typed_with_its_country_leaves_the_stage_the_learner_named():
    _, outputs = run(
        "ask_about_you",
        messages=("teach me fractions",),
        country="Ghana",
        class_name="Primary 5",
        stage="primary",
    )

    form = form_of(outputs)
    assert (form.class_name, form.stage) == (None, FormStage.PRIMARY)


def test_the_last_answer_the_forms_view_called_with_is_the_one_saved():
    calls = [*form_answer("GH", "Primary 5"), *form_answer("NG", "SS 3")]

    assert details_in(calls, NEW) == SetDetails(
        class_name="SS 3", country="Nigeria", course="", country_code="NG"
    )
    assert details_in(
        form_answer("NG", "Undergraduate", course="Law"), NEW
    ) == SetDetails(
        class_name="Undergraduate", country="Nigeria", course="Law", country_code="NG"
    )


def test_an_answer_the_catalogue_refuses_saves_nothing():
    assert details_in(form_answer("NG", "Grade 7"), NEW) is None
    assert details_in([], NEW) is None


def test_a_ticked_class_the_country_lacks_narrows_nothing_and_does_not_raise():
    assert _stage_to_show("NG", NOTHING_NAMED, "Grade 99") is None
