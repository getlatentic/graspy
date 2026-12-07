"""A card's answer as the app sends it with the learner's next message: the view's tools/call,
read back as the turn reads it."""

from app.agent.app_tools import AppCall, app_calls
from app.agent.details_answer import ANSWER_DETAILS
from app.agent.path_answer import ANSWER_PATH


def view_call(name: str, arguments: dict) -> dict:
    return {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    }


def calls_of(*requests: dict) -> list[AppCall]:
    return app_calls([{"data": {"appCalls": list(requests)}}])


def details_arguments(
    country: str,
    class_name: str,
    course: str = "",
    language: tuple[str, str] | None = None,
    started_on: str | None = None,
) -> dict:
    """What the form's view sends: the language as the option chosen, (code, name)."""
    return {
        "country": country,
        "className": class_name,
        "course": course,
        **(
            {"language": {"code": language[0], "name": language[1]}} if language else {}
        ),
        **({"startedOn": started_on} if started_on else {}),
    }


def form_answer(country: str, class_name: str, **rest) -> list[AppCall]:
    return calls_of(
        view_call(ANSWER_DETAILS, details_arguments(country, class_name, **rest))
    )


def path_arguments(courses: dict[str, list[tuple[str, str]]]) -> dict:
    return {
        "courses": [
            {
                "subject": subject,
                "steps": [{"title": title, "level": level} for title, level in steps],
            }
            for subject, steps in courses.items()
        ]
    }


def path_choice(courses: dict[str, list[tuple[str, str]]]) -> list[AppCall]:
    return calls_of(view_call(ANSWER_PATH, path_arguments(courses)))
