"""The tutor's tool for the language a learner asks to learn in. The app keeps it on their plan, and
the lessons and courses made for them after it are written in it. The model decides that the learner
asked for it for themselves, and quotes their words; the tool checks the words are theirs, from this
message, and name the language."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..config.languages import (
    LessonLanguage,
    cleaned_language,
    known_language_named,
    language_key,
    lesson_language_named,
    same_language,
)
from .app_written import is_form_answer, is_path_answer
from .context import LearnerContext
from .details import one_line
from .language_said import names, quoted_from
from .refusal import refusal
from .reply import Outcome, SetLanguage

NOT_WRITTEN = (
    "Lessons cannot be written in that language, so they stay in {current}. Tell the learner so "
    "plainly in one short line, and never offer another language"
)
NOT_SAID = (
    "`said` must be the learner's own words from their message in this turn that ask for the "
    "language, copied exactly, and must name the language. Nothing was saved. If they did not ask "
    "for it for themselves, do not call set_language; tell them their lessons stay as they are "
    "only if they asked"
)
ALREADY_IN = {
    "note": "Their lessons are already in that language: nothing more is needed."
}
SAVED = (
    "The app is saving {name} as the language of their lessons from now on. Say so in {name}, "
    "in your short reply, and carry on with what they came to learn."
)
UNSETTLED = (
    "set_language did not save a language in this turn, so the language of their lessons is "
    "not settled. Do not start a lesson now: tell the learner their lessons stay as they are, "
    "and ask them to say again what they want"
)
AFTER_COURSE = (
    "A course or subject was already offered in this turn in the old language. Tell the learner "
    "their language is not changed yet, and ask them to say it again in their next message"
)


@dataclass
class LanguageNow:
    """What set_language did in this turn, which the tools that write in the learner's language
    read, since the app has not kept the language yet."""

    asked: str | None = None
    # Called in this turn and did not save a language.
    unsettled: bool = False

    def of(self, context: LearnerContext) -> LearnerContext:
        if self.asked is None:
            return context
        return context.model_copy(
            update={"language": self.asked, "form_language": self.asked}
        )


def _allowed(context: LearnerContext, text: str | None) -> LessonLanguage | None:
    """A language lessons can be asked in, or the plan's own, which a learner may ask for back."""
    named = lesson_language_named(text)
    if named:
        return named
    own = cleaned_language(context.plan_language)
    if own and same_language(text, own):
        known = known_language_named(own)
        return known or LessonLanguage(language_key(own), own)
    return None


def set_language_tool(
    context: LearnerContext, now: LanguageNow, message: str
) -> Callable[..., dict | Outcome]:
    def set_language(language: str, said: str) -> dict | Outcome:
        """Save the language the learner asked to have their lessons in, and nothing else. Call it
        when the learner's message in this turn asks for a language for their own lessons, such as
        "teach me in Yoruba", "I will like to learn in Yoruba", "please switch to Hausa" or "back to
        English", and call it first, before anything else you do for them in the same turn.

        Do NOT call it when the message:
        - refuses the language: "don't teach me in Yoruba", "not in Hausa", "I don't want Igbo";
        - is for someone else: "teach my daughter in Yoruba", "this is for my class", "Ada
          struggles, use Hausa for her";
        - names the language as a subject to study or a thing: "I want to learn Yoruba", "my
          Yoruba class", "my mother tongue is Yoruba", "I live in Yoruba land";
        - asks about a word or a fact: "how do you say hello in Yoruba", "what is AI in Yoruba".
        Do not call it for a guess from the language they write in or their country. Then say in
        one short line, in that language, that their lessons are in it.

        Args:
            language: The language by its English name, e.g. "Yoruba" or "English".
            said: The words of the learner's message in this turn that ask for the language,
                copied exactly as they wrote them, e.g. "teach me in Yoruba".
        """
        if is_form_answer(message) or is_path_answer(message):
            return refusal(NOT_SAID)
        named = _allowed(context, one_line(language))
        if named is None:
            return refusal(NOT_WRITTEN.format(current=context.lesson_language()))
        if not (
            quoted_from(one_line(said), message)
            and names(named.spellings(), one_line(said))
        ):
            now.unsettled = now.asked is None
            return refusal(NOT_SAID)
        if same_language(context.lesson_language(), named.name) and now.asked is None:
            now.unsettled = False
            return ALREADY_IN
        now.asked = named.name
        now.unsettled = False
        return Outcome(
            told={"done": SAVED.format(name=named.name)},
            actions=(SetLanguage(language=named.name, language_code=named.code),),
        )

    return set_language
