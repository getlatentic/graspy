"""The models write markedly better English than Yoruba, Hausa, Igbo or
Nigerian Pidgin, so those are generated in English and translated.

Asked for Nigerian Pidgin directly, gpt-oss-120b wrote a fifth to a half of a
lesson's passages in it and the quizzes in English; translated, three quarters
and more, quizzes included (two Nigerian primary lessons each way)."""

import re
import unicodedata
from dataclasses import dataclass

TRANSLATED_LANGUAGES = frozenset({"yoruba", "hausa", "igbo", "nigerian pidgin"})

GENERATION_LANGUAGE = "English"
DEFAULT_LANGUAGE = GENERATION_LANGUAGE

# A language as a plan or a request may carry it: "English (Nigeria)", "en-NG", "pt_BR".
MAX_NAME = 80
REGION = re.compile(r"\s*\(.*\)\s*$|[-_][a-z]{2,4}$")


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
    LessonLanguage("pcm", "Nigerian Pidgin", ("Pidgin", "Naija Pidgin")),
)


# Languages a plan can be written for, which lessons cannot be asked in: known only so that "es",
# "Spanish" and "Spanish (Mexico)" are filed as one language. The web keeps the same list.
OTHER_LANGUAGES = (
    LessonLanguage("es", "Spanish", ("Español",)),
    LessonLanguage("fr", "French", ("Français",)),
    LessonLanguage("ar", "Arabic", ("العربية",)),
    LessonLanguage("pt", "Portuguese", ("Português",)),
    LessonLanguage("de", "German", ("Deutsch",)),
    LessonLanguage("it", "Italian", ("Italiano",)),
    LessonLanguage("zh", "Chinese", ("Mandarin", "中文")),
    LessonLanguage("hi", "Hindi"),
    LessonLanguage("sw", "Swahili", ("Kiswahili",)),
    LessonLanguage("am", "Amharic"),
    LessonLanguage("ru", "Russian"),
    LessonLanguage("ja", "Japanese"),
    LessonLanguage("ko", "Korean"),
    LessonLanguage("tr", "Turkish"),
    LessonLanguage("nl", "Dutch"),
)
KNOWN_LANGUAGES = (*LESSON_LANGUAGES, *OTHER_LANGUAGES)


def unaccented(text: str) -> str:
    """The text in lower case without accents or extra spaces, so that Yorùbá is Yoruba."""
    plain = unicodedata.normalize("NFKD", text)
    return " ".join(
        "".join(c for c in plain if not unicodedata.combining(c)).casefold().split()
    )


def _matches(language: LessonLanguage, wanted: str) -> bool:
    return wanted == language.code or wanted in {
        unaccented(s) for s in language.spellings()
    }


def _named(text: object, pool: tuple[LessonLanguage, ...]) -> LessonLanguage | None:
    if not isinstance(text, str) or len(text) > MAX_NAME:
        return None
    wanted = unaccented(text)
    for candidate in (wanted, REGION.sub("", wanted).strip()):
        for language in pool:
            if _matches(language, candidate):
                return language
    return None


def lesson_language_named(text: str | None) -> LessonLanguage | None:
    """The language a name, a code or a learner's words stand for, whatever the case, accents or
    region ("English", "en", "English (Nigeria)", "yorùbá"); None for a language lessons cannot be
    written in, and for anything that is not a short name."""
    return _named(text, LESSON_LANGUAGES)


def known_language_named(text: object) -> LessonLanguage | None:
    """Any language this app knows by name, whether or not lessons can be asked in it."""
    return _named(text, KNOWN_LANGUAGES)


def canonical_language(text: str | None) -> str | None:
    """The English name lessons are made with for a language as any caller writes it, or None."""
    found = lesson_language_named(text)
    return found.name if found else None


def cleaned_language(text: object) -> str | None:
    """A language a learner's plan or profile names, as it is passed on: any short single-line
    name, supported or not, since lessons and courses were always written in the plan's own
    language. None for anything else."""
    if not isinstance(text, str):
        return None
    name = text.strip()
    if not name or len(name) > MAX_NAME or not name.isprintable():
        return None
    return name


def language_key(text: str | None) -> str:
    """What one language is called wherever lessons are filed by it: its code when lessons can be
    written in it, else its name folded to plain lower case. Without one it is English."""
    found = _named(text, KNOWN_LANGUAGES)
    if found:
        return found.code
    return REGION.sub("", unaccented(cleaned_language(text) or "")).strip() or "en"


def same_language(a: str | None, b: str | None) -> bool:
    """Whether two writings of a language are one, through the one rule that reads them all."""
    return language_key(a) == language_key(b)


def lesson_language_or_default(text: object) -> str:
    """The language lessons are written in for a plan: the name as the plan holds it, English
    when it holds none. Only a language asked for in the chat is held to LESSON_LANGUAGES."""
    return cleaned_language(text) or DEFAULT_LANGUAGE


def needs_translation(language: str) -> bool:
    found = lesson_language_named(language)
    return found is not None and unaccented(found.name) in TRANSLATED_LANGUAGES


def generation_language_for(language: str) -> str:
    if needs_translation(language):
        return GENERATION_LANGUAGE
    return canonical_language(language) or language
