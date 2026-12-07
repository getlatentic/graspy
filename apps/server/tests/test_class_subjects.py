"""The subjects of a class are listed once and kept: the second learner of a class is not made to
wait for the model, and sees the same list."""

import asyncio

import dspy
import pytest
from workshops import FakeSubjects, keeping, workshop

from app.agent.class_subjects import NoSubjects, placed, subjects_of
from app.agent.context import LearnerContext
from app.agent.subject_offer import UNLISTED
from app.agent.toolkit import Turn, TurnOutputs, tools_for
from app.domains.subjects.kept import D1KeptSubjects, InMemoryKeptSubjects
from app.local_d1 import LocalD1

SS1 = "SS 1 (Senior Secondary School), Nigeria, age 15"
SS2 = "SS 2 (Senior Secondary School), Nigeria, age 16"
SAVED = LearnerContext(
    country="Nigeria", countryCode="NG", gradeLevel=SS1, emptyPlan=True
)


@pytest.fixture(params=["memory", "d1"])
def kept(request):
    return (
        InMemoryKeptSubjects()
        if request.param == "memory"
        else D1KeptSubjects(LocalD1())
    )


def test_a_class_is_placed_by_the_catalogue_and_one_it_does_not_hold_is_not():
    where = placed(SS1)

    assert where is not None
    assert where.country == "Nigeria"
    assert where.key != placed(SS2).key
    assert placed("Form 9 of nowhere") is None


async def test_the_second_learner_of_a_class_is_served_from_what_was_kept(kept):
    lister = FakeSubjects("Mathematics", "Biology")
    where = placed(SS1)

    first = await subjects_of(where, lister, kept)
    second = await subjects_of(where, lister, kept)

    assert first == second == ["Mathematics", "Biology"]
    assert len(lister.asked) == 1


async def test_each_class_is_listed_once_for_itself(kept):
    lister = FakeSubjects()

    await subjects_of(placed(SS1), lister, kept)
    await subjects_of(placed(SS2), lister, kept)
    await subjects_of(placed(SS2), lister, kept)

    assert [asked[2] for asked in lister.asked] == [SS1, SS2]


async def test_a_list_that_finished_after_another_was_kept_gives_way_to_it(kept):
    await kept.keep("NG/ss-1", ["Mathematics"])

    assert await kept.keep("NG/ss-1", ["Biology"]) == ["Mathematics"]
    assert await kept.get("NG/ss-1") == ["Mathematics"]


async def test_a_listing_that_failed_or_came_back_empty_is_not_kept(kept):
    where = placed(SS1)

    with pytest.raises(RuntimeError):
        await subjects_of(where, FakeSubjects(failing=True), kept)
    with pytest.raises(NoSubjects):
        await subjects_of(where, FakeSubjects(" ", "\u0000"), kept)

    assert await kept.get(where.key) is None
    lister = FakeSubjects("Mathematics")
    assert await subjects_of(where, lister, kept) == ["Mathematics"]


async def test_the_card_of_a_second_learner_of_the_class_does_not_call_the_model():
    shared = keeping()
    lister = FakeSubjects("Mathematics", "Biology")

    async def card_for_a_learner():
        outputs = TurnOutputs()
        turn = Turn(SAVED, "", workshop=workshop(subjects=lister, kept=shared))
        tool = next(
            t for t in tools_for(turn, outputs) if t.__name__ == "offer_subjects"
        )
        await dspy.Tool(tool).acall()
        return outputs.cards[0].tool_result.structured_content.subjects

    first = await card_for_a_learner()
    second = await card_for_a_learner()

    assert first == second == ["Mathematics", "Biology"]
    assert len(lister.asked) == 1


def test_a_class_the_catalogue_does_not_hold_is_never_listed():
    lister = FakeSubjects()
    outputs = TurnOutputs()
    unplaced = SAVED.model_copy(update={"grade_level": "Form 9 of nowhere"})
    turn = Turn(unplaced, "", workshop=workshop(subjects=lister))
    tool = next(t for t in tools_for(turn, outputs) if t.__name__ == "offer_subjects")

    told = asyncio.run(dspy.Tool(tool).acall())

    assert UNLISTED in told["error"]
    assert lister.asked == []
