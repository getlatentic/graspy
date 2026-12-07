"""The form's answer as the three readers agree on it: the view that writes it, the server that
parses it, and the web chat that shows it as a line. They share tests/fixtures/form-answers.json."""

import json
from pathlib import Path

import pytest

from app.agent.app_written import ANSWER, is_form_answer

FIXTURE = json.loads(
    (Path(__file__).parents[3] / "tests/fixtures/form-answers.json").read_text()
)


@pytest.mark.parametrize("answer", FIXTURE["answers"], ids=lambda a: a["text"])
def test_the_server_reads_the_code_class_and_course(answer):
    match = ANSWER.fullmatch(answer["text"])

    assert match is not None
    assert match["code"] == answer["code"]
    assert match["class"] == answer["className"]
    assert (match["course"] or "") == answer["course"]
    assert (match["language"] or "") == answer.get("languageCode", "")
    assert (match["was"] or "") == answer.get("languageWas", "")


@pytest.mark.parametrize("text", FIXTURE["notAnswers"])
def test_the_server_does_not_take_other_text_for_the_answer(text):
    assert not is_form_answer(text)
