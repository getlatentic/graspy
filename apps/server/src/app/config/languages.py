"""The models write markedly better English than Yoruba, Hausa, Igbo or
Nigerian Pidgin, so those are generated in English and translated.

Asked for Nigerian Pidgin directly, gpt-oss-120b wrote a fifth to a half of a
lesson's passages in it and the quizzes in English; translated, three quarters
and more, quizzes included (two Nigerian primary lessons each way)."""

import unicodedata
from dataclasses import dataclass

TRANSLATED_LANGUAGES = frozenset({"yoruba", "hausa", "igbo", "nigerian pidgin"})

GENERATION_LANGUAGE = "English"


def needs_translation(language: str) -> bool:
    return language.strip().lower() in TRANSLATED_LANGUAGES


def generation_language_for(language: str) -> str:
    return GENERATION_LANGUAGE if needs_translation(language) else language


DEFAULT_LANGUAGE = GENERATION_LANGUAGE


@dataclass(frozen=True)
class LessonLanguage:
    """A language a learner may ask their lessons in, by the code the apps keep and the English
    name they send the server, with the other ways a learner writes it."""

    code: str
    name: str
    aliases: tuple[str, ...] = ()

    def spellings(self) -> tuple[str, ...]:
        return (self.name, *self.aliases)


# The languages a lesson can be written in: English, and the translated ones above, whose lessons
# are written in English and translated sentence by sentence (domains/lesson/generator.py).
LESSON_LANGUAGES = (
    LessonLanguage("en", "English"),
    LessonLanguage("yo", "Yoruba", ("Yorùbá", "Èdè Yorùbá")),
    LessonLanguage("ha", "Hausa"),
    LessonLanguage("ig", "Igbo", ("Ibo",)),
    LessonLanguage("pcm", "Nigerian Pidgin", ("Pidgin", "Naija", "Naijá")),
)


def unaccented(text: str) -> str:
    """The text in lower case without accents or extra spaces, so that Yorùbá is Yoruba."""
    plain = unicodedata.normalize("NFKD", text)
    return " ".join(
        "".join(c for c in plain if not unicodedata.combining(c)).casefold().split()
    )


def lesson_language_named(text: str) -> LessonLanguage | None:
    """The language a learner's words or the model's name for it stand for, whatever the case or
    accents; None for a language lessons cannot be written in."""
    wanted = unaccented(text)
    return next(
        (
            language
            for language in LESSON_LANGUAGES
            if wanted in {unaccented(s) for s in language.spellings()}
        ),
        None,
    )
