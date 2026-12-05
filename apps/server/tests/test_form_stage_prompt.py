"""A primary child's prompt carries none of secondary school's vocabulary, whatever the form adds:
`high_school` is the form's word for those years, so the stage argument can be offered to every
learner."""

import dspy
import pytest
from stand_in import stand_in
from test_tutor import MATHS, finish, finished

from app.agent.about_you import FORM_TOLD
from app.agent.memory import InMemoryConversationStore
from app.agent.toolkit import Turn, TurnOutputs, tools_for
from app.agent.tutor import Tutor

PRIMARY_LEARNERS = [
    "Primary 2 (Primary), Nigeria, age 7",
    "Primary 5 (Primary), Nigeria, age 10",
]


@pytest.mark.parametrize("grade_level", PRIMARY_LEARNERS)
async def test_a_primary_child_is_never_told_the_word_secondary_by_the_form(
    grade_level,
):
    lm, context = stand_in(finish("Hello"))
    learner = MATHS.model_copy(update={"grade_level": grade_level})
    with context:
        await finished(Tutor(InMemoryConversationStore()), "c1", "hi", learner)
    request = str(lm.history[0])
    tool = next(
        t
        for t in tools_for(Turn(learner, ""), TurnOutputs())
        if t.__name__ == "ask_about_you"
    )
    schema = str(dspy.Tool(tool).format_as_litellm_function_call())

    for text in (request, schema, FORM_TOLD):
        assert "secondary" not in text.lower()
    assert "high_school" in schema
    assert "pass it as stage" in request.replace("\\n", " ")
