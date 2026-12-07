"""The language a plan's lessons are written in, as the plan carries it between devices: the
learner's last request follows them, and a plan without one never wipes out a plan with one."""

import pytest

from app.learner.plan import Plan, joined, newer

BOTH = ("mathematics", "english")


def plan(
    plan_id: str = "p",
    updated: int = 1,
    language: str | None = None,
    level: str = "JSS 1",
    subjects: tuple[str, ...] = ("mathematics",),
    own: str = "en",
) -> Plan:
    return Plan.model_validate(
        {
            "planId": plan_id,
            "updatedAt": updated,
            "country": "NG",
            "language": own,
            "gradeLevel": level,
            "subjects": [{"name": s.title(), "slug": s} for s in subjects],
            "topics": {s: [f"{s} 1"] for s in subjects},
            **({"lessonLanguage": language} if language is not None else {}),
        }
    )


def test_a_plan_names_the_language_asked_for_by_its_english_name():
    assert plan(language="yorùbá").lesson_language() == "Yoruba"
    assert plan(language="English (Nigeria)").lesson_language() == "English"
    assert plan().lesson_language() is None


@pytest.mark.parametrize("bad", ["Klingon", "x" * 200, "", 7])
def test_a_language_lessons_cannot_be_written_in_is_dropped_from_the_plan(bad):
    kept = plan(language=bad)

    assert kept.lesson_language() is None
    assert "lessonLanguage" not in kept.model_dump(by_alias=True)


def test_the_newer_plan_wins_and_the_language_asked_last_comes_with_it():
    stored = plan(updated=1, language="Yoruba")
    sent = plan(updated=2, language="English")

    assert newer(stored, sent).lesson_language() == "English"
    assert newer(sent, stored).lesson_language() == "English"


def test_a_newer_plan_with_no_language_keeps_the_one_the_older_has():
    stored = plan(updated=1, language="Yoruba")
    sent = plan(updated=2)

    kept = newer(stored, sent)

    assert kept.updated_at == 2
    assert kept.lesson_language() == "Yoruba"
    assert sent.lesson_language() is None


def test_an_older_plan_with_no_language_does_not_take_the_newer_ones_away():
    stored = plan(updated=2, language="Yoruba")

    assert newer(stored, plan(updated=1)).lesson_language() == "Yoruba"


def test_a_first_plan_keeps_its_language():
    assert newer(None, plan(language="Yoruba")).lesson_language() == "Yoruba"


def test_signing_in_to_the_same_plan_keeps_the_device_language():
    account = plan(updated=2)
    device = plan(updated=1, language="Yoruba")

    assert joined(account, device, now=3).plan.lesson_language() == "Yoruba"


def test_signing_in_with_a_plan_for_another_class_keeps_the_language_asked_for():
    account = plan("a", updated=2, level="SS 3")
    device = plan("d", updated=1, language="Yoruba")

    assert joined(account, device, now=3).plan.lesson_language() == "Yoruba"


def test_merged_plans_take_the_language_of_the_one_saved_last():
    account = plan("a", updated=2, language="Hausa")
    device = plan("d", updated=5, language="Yoruba", subjects=BOTH)
    older_device = plan("d", updated=1, language="Yoruba", subjects=BOTH)

    assert joined(account, device, now=9).plan.lesson_language() == "Yoruba"
    assert joined(account, older_device, now=9).plan.lesson_language() == "Hausa"


def test_merged_plans_keep_a_language_only_the_device_has():
    account = plan("a", updated=2)
    device = plan("d", updated=1, language="Yoruba", subjects=BOTH)

    merged = joined(account, device, now=9).plan

    assert merged.lesson_language() == "Yoruba"
    assert [s.slug for s in merged.subjects] == ["mathematics", "english"]


def test_a_plan_keeps_its_own_language_as_the_one_asked_for_back():
    spanish = Plan.model_validate(
        {
            "planId": "p",
            "updatedAt": 1,
            "language": "Spanish",
            "subjects": [],
            "lessonLanguage": "Spanish",
        }
    )

    assert spanish.lesson_language() == "Spanish"


def test_a_plan_drops_a_language_that_is_neither_supported_nor_its_own():
    other = Plan.model_validate(
        {
            "planId": "p",
            "updatedAt": 1,
            "language": "Spanish",
            "subjects": [],
            "lessonLanguage": "French",
        }
    )

    assert other.lesson_language() is None


def test_a_language_asked_for_in_the_chat_never_changes_the_plans_own_language():
    stored = plan(updated=1, own="ha")
    sent = plan(updated=2, own="ha", language="Yoruba")

    for kept in (newer(stored, sent), newer(sent, stored)):
        assert (kept.language, kept.lesson_language()) == ("ha", "Yoruba")


def test_a_language_the_learner_saved_on_one_device_is_not_undone_by_a_mention_on_another():
    account = plan("a", updated=5, own="ha")
    device = plan("d", updated=1, own="en", language="Yoruba")

    merged = joined(account, device, now=9).plan

    assert merged.language == "ha"


def test_a_saved_language_changed_in_the_form_comes_with_the_language_of_its_course():
    stored = plan(updated=1, own="en", language="Yoruba")
    sent = plan(updated=2, own="ha", language="Hausa")

    kept = newer(stored, sent)

    assert (kept.language, kept.lesson_language()) == ("ha", "Hausa")
