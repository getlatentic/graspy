"""Whether the learner's current message asks for a language for themselves. Text cannot show whose
language it is, so this is a deliberately narrow reading: the message must name the language as the
one to be taught in, and say nothing of someone else. What it does not read is refused, and the
learner is asked to say it plainly."""

from __future__ import annotations

import re

from ..config.languages import LessonLanguage, unaccented

NOT_ASKED = (
    "The learner has not asked for that language to be the language of their lessons in this "
    "message. Ask which language they want their lessons in, without suggesting one"
)
SOMEONE_ELSE = (
    "The message that names that language is about someone else, and lessons follow the "
    "learner's own language. If it is for them, ask them to say so in their own words"
)

# What follows a language when it is a school subject: "Yoruba class", "English lessons".
SUBJECT_WORDS = (
    "class|classes|lesson|lessons|subject|subjects|course|courses|literature|grammar|exam|exams|"
    "test|tests|homework|studies|teacher|teachers|essay|composition"
)
ASKING = (
    "learn|teach|speak|write|explain|talk|reply|answer|respond|study|read|give|make|want|like|"
    "prefer|need|lessons?|classes|courses?|answers?|replies|everything"
)
NEGATION = r"not|no|never|dont|don't|do not|except|without|rather than|instead of|stop"

# "How do you say hello in Yoruba" asks for a word, not for lessons in the language.
WORD_QUESTION = r"\b(?:say|translate|translation|meaning|means?|called|word|spell)\b"

RELATIONS = (
    "cousins?|brothers?|sisters?|sons?|daughters?|child|children|kids?|friends?|nephews?|nieces?|"
    "pupils?|students?|learners?|classmates?|class|classes|mothers?|mum|mom|fathers?|dad|wife|"
    "husband|grandsons?|granddaughters?|grandchild|grandchildren|neighbou?rs?|boys?|girls?|baby|"
    "babies|people|team|group|siblings?|twins?|relatives?|family"
)
SOMEONE = re.compile(
    rf"\b(?:my|our|his|her|their|the|these|those)\s+"
    rf"(?:(?:little|younger|older|big|baby|young|other)\s+)?(?:{RELATIONS})\b"
    r"(?!\s+(?:tongue|language|school|teacher))"
    r"|\bfor\s+(?:the\s+|my\s+|our\s+)?(?:kids?|children|students?|pupils?|learners?|class|"
    r"classes|him|her|them|others?)\b"
    r"|\b(?:teach|tutor|help|show|train)\s+(?:him|her|them)\b"
    r"|\b(?:he|she|they)\s+(?:wants?|needs?|should|will|would|likes?|prefers?)\b"
)
# A name, as in "teach Ada in Yoruba": a capital after the verb that is not a subject or a language.
NAMED_PERSON = re.compile(
    r"\b(?i:teach|tutor|help|show|train)\s+"
    r"(?!(?:AI|Maths?|Mathematics|English|Physics|Chemistry|Biology|Science|Fractions?|Algebra|"
    r"History|Geography|Economics|Yoruba|Hausa|Igbo|Pidgin|Me|Us)\b)[A-Z][a-z]+\s+(?:in|to|how)\b"
)


def _spelled(language: LessonLanguage) -> str:
    spellings = sorted(
        {unaccented(s) for s in language.spellings()}, key=len, reverse=True
    )
    return "|".join(re.escape(s) for s in spellings)


def names(language: LessonLanguage, message: str) -> bool:
    """Whether the message holds the language, in any of its spellings, as whole words."""
    spelled = _spelled(language)
    return re.search(rf"(?<!\w)(?:{spelled})(?!\w)", unaccented(message)) is not None


def is_about_someone_else(message: str) -> bool:
    return bool(SOMEONE.search(unaccented(message)) or NAMED_PERSON.search(message))


def _refused_or_a_subject(language: LessonLanguage, text: str) -> bool:
    spelled = _spelled(language)
    after = SUBJECT_WORDS + ("|language" if language.code == "en" else "")
    refused = rf"\b(?:{NEGATION})\b[^.?!;,]{{0,30}}?(?<!\w)(?:{spelled})(?!\w)"
    subject = rf"(?<!\w)(?:{spelled})\s+(?:{after})\b"
    return bool(re.search(refused, text) or re.search(subject, text))


def _requested(language: LessonLanguage, text: str) -> bool:
    spelled = _spelled(language)
    in_it = rf"\b(?:{ASKING})\w*\b[^.?!;]{{0,40}}?\b(?:in|using)\s+(?:the\s+)?(?:{spelled})(?!\w)"
    switch = rf"\b(?:switch|change|go|back|move)\w*\s+(?:over\s+)?(?:back\s+)?to\s+(?:{spelled})(?!\w)"
    please = rf"(?<!\w)(?:{spelled})\s+(?:please|pls|instead|only|from now on|again)\b"
    bare = rf"\bin\s+(?:{spelled})(?!\w)"
    if re.search(WORD_QUESTION, text):
        return False
    return any(re.search(pattern, text) for pattern in (in_it, switch, please, bare))


def asked_for(language: LessonLanguage, message: str) -> str | None:
    """Why the message does not ask for the language for the learner, or None when it does: it names
    the language as the one to learn in, not as a subject or something they do not want, and is not
    about someone else."""
    if not names(language, message):
        return NOT_ASKED
    if is_about_someone_else(message):
        return SOMEONE_ELSE
    text = unaccented(message)
    if _refused_or_a_subject(language, text) or not _requested(language, text):
        return NOT_ASKED
    return None
