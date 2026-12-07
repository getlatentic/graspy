"""Whether the learner's current message asks for a language for themselves.

Text cannot show whose language it is, so the reading is narrow and works clause by clause. A clause
asks when it names the language as the one to be taught in (an asking verb then "in <language>", a
switch "to <language>", "<language> please", or "in <language>" ending it), is not a question about
a word, does not refuse the language, and is not about someone else. Someone else is told by
structure, not by capitals: a possessive or relation word, a pronoun or a person after "teach",
"for" or "to", or a third person who wants something. A message that no clause satisfies is not
read, and the learner is asked to say it plainly."""

from __future__ import annotations

import re
from collections.abc import Iterable

from ..config.languages import LessonLanguage, unaccented

NOT_ASKED = (
    "The learner has not asked for that language to be the language of their lessons in this "
    "message. Ask which language they want their lessons in, without suggesting one"
)
SOMEONE_ELSE = (
    "The message that names that language is about someone else, and lessons follow the "
    "learner's own language. If it is for them, ask them to say so in their own words"
)

CLAUSES = re.compile(r"[.?!;,\n]+|\bbut\b")
QUESTION = re.compile(r"^(?:what|whats|how|who|where|why|when|which)\b")
ABOUT_A_WORD = re.compile(
    r"\b(?:say|says|saying|translate|translation|meaning|means?|called|spell)\b"
)

# The ways a request ends: "in Yoruba please".
SOFTENERS = (
    r"(?:\s+(?:please|pls|thanks|thank you|now|only|instead|again|always|too|myself|for me|for myself|"
    r"from now on|from here|from today))*\s*$"
)
ASKING = (
    "teach|tutor|explain|speak|talk|write|reply|answer|respond|learn|study|read|give|show|make|"
    "switch|change|go|use|do|continue|chat|work|lessons?|explanations?|answers?|replies|everything"
)
ASKS = rf"\b(?:{ASKING})(?:s|es|ing|ed)?\b"
NEGATION = (
    r"(?:not|no|never|without|except|stop|instead of|rather than|dont want|don't want|"
    r"do not want|dont need|don't need|no longer)"
)

RELATIONS = (
    "cousins?|brothers?|sisters?|sons?|daughters?|child|children|kids?|friends?|nephews?|nieces?|"
    "pupils?|students?|learners?|classmates?|class|classes|mothers?|mum|mom|fathers?|dad|wife|"
    "husband|grandsons?|granddaughters?|grandchild|grandchildren|neighbou?rs?|boys?|girls?|baby|"
    "babies|people|team|group|siblings?|twins?|relatives?|family|parents?|uncle|aunt|aunty|"
    "grandmother|grandfather|colleagues?|staff|employees?|customers?|clients?"
)
POSSESSIVE = re.compile(
    rf"\b(?:my|our|his|her|their)\s+(?:(?:little|younger|older|big|baby|young|other)\s+)?"
    rf"(?:{RELATIONS})\b"
)
# "teach the kids", "for the children", "to my class": a relation a request is aimed at.
AIMED_AT = re.compile(
    rf"\b(?:teach|tutor|help|show|train|for|to)\s+(?:the|these|those)\s+"
    rf"(?:(?:little|younger|older|big|young|other)\s+)?(?:{RELATIONS})\b"
)
PRONOUN_AIMED_AT = re.compile(
    r"\b(?:teach|tutor|help|show|train|for|to)\s+(?:him|her|them|others?)\b"
)
# "Ada wants lessons in Yoruba": a third person who wants something.
THIRD_PERSON_WANTS = re.compile(
    r"\b(?!i\b|we\b|you\b|what\b|who\b|how\b|which\b|that\b|it\b)\w+\s+"
    r"(?:wants|needs|likes|prefers|should|must)\b"
)

TEACHING = ("teach", "tutor", "show", "train", "help")
# What can follow "teach" other than a person: the learner, a subject or a connecting word.
NOT_A_PERSON = frozenset(
    [
        "me",
        "us",
        "myself",
        "ourselves",
        "about",
        "how",
        "to",
        "in",
        "the",
        "a",
        "an",
        "some",
        "any",
        "all",
        "this",
        "that",
        "these",
        "those",
        "my",
        "our",
        "everything",
        "anything",
        "something",
        "it",
        "and",
        "also",
        "more",
        "again",
    ]
)
SUBJECTS = frozenset(
    [
        "maths",
        "math",
        "mathematics",
        "arithmetic",
        "algebra",
        "geometry",
        "trigonometry",
        "calculus",
        "statistics",
        "fractions",
        "decimals",
        "numbers",
        "science",
        "sciences",
        "physics",
        "chemistry",
        "biology",
        "english",
        "literature",
        "grammar",
        "writing",
        "reading",
        "spelling",
        "history",
        "geography",
        "economics",
        "government",
        "civic",
        "civics",
        "commerce",
        "accounting",
        "agriculture",
        "coding",
        "programming",
        "computing",
        "computer",
        "ict",
        "ai",
        "art",
        "music",
        "drama",
        "religion",
        "french",
        "yoruba",
        "hausa",
        "igbo",
        "pidgin",
        "phonics",
        "comprehension",
        "vocabulary",
    ]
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


def _is_a_request(language: LessonLanguage, clause: str) -> bool:
    if ABOUT_A_WORD.search(clause):
        return False
    spelled = _spelled(language)
    ends = rf"(?:{spelled}){SOFTENERS}"
    asks_in = rf"{ASKS}.*?\b(?:in|using|with|to)\s+(?:the\s+)?{ends}"
    switches = (
        rf"\b(?:switch|change|go|move|back)\w*\s+(?:over\s+)?(?:back\s+)?to\s+{ends}"
    )
    lone = rf"^(?:(?:but|only|just)\s+)?(?:in\s+)?{ends}"
    please = rf"(?<!\w)(?:{spelled})\s+(?:please|pls|from now on)\b"
    ends_in = rf"\bin\s+{ends}"
    if re.search(please, clause) or re.search(lone, clause.strip()):
        return True
    if re.search(switches, clause) or re.search(asks_in, clause):
        return True
    return re.search(ends_in, clause) is not None and not QUESTION.match(clause.strip())


def _is_refused(language: LessonLanguage, clause: str) -> bool:
    spelled = _spelled(language)
    return (
        re.search(
            rf"\b{NEGATION}\s+(?:(?:in|using|the|to|speaking|use)\s+){{0,2}}(?:{spelled})(?!\w)",
            clause,
        )
        is not None
    )


def _person_after_teach(clause: str, known: frozenset[str]) -> bool:
    """A word after "teach" that is not the learner, a subject or a connecting word is a person."""
    for verb in TEACHING:
        for found in re.finditer(rf"\b{verb}\s+(\w+)", clause):
            word = found.group(1)
            if word in ("him", "her", "them"):
                return True
            if word not in NOT_A_PERSON and word not in SUBJECTS and word not in known:
                return True
    return False


def _person_after_to_or_for(language: LessonLanguage, clause: str) -> bool:
    spelled = _spelled(language)
    spoken_to = r"\b(?:explain|speak|talk|write|reply|say|read)\s+to\s+(?!(?:me|us|myself)\b)(\w+)"
    wanted_for = rf"\bfor\s+(?!(?:me|us|myself|now|today|school|exams?|beginners?)\b)(\w+)\s+(?:to\s+learn|in\s+(?:{spelled}))"
    wants_it = r"\bwant\s+(?!(?:me|us|to|it|lessons?|everything)\b)(\w+)\s+to\b"
    if re.search(spoken_to, clause) and not re.search(
        rf"\bto\s+(?:{spelled})\b", clause
    ):
        return True
    return bool(re.search(wanted_for, clause) or re.search(wants_it, clause))


def is_about_someone_else(
    language: LessonLanguage, clause: str, known: Iterable[str] = ()
) -> bool:
    words = frozenset(known)
    return bool(
        POSSESSIVE.search(clause)
        or AIMED_AT.search(clause)
        or PRONOUN_AIMED_AT.search(clause)
        or THIRD_PERSON_WANTS.search(clause)
        or _person_after_teach(clause, words)
        or _person_after_to_or_for(language, clause)
    )


def subject_words(names: Iterable[str]) -> frozenset[str]:
    """The words of the learner's own subjects, so what they are taught is never taken for a person."""
    return frozenset(word for name in names for word in unaccented(name).split())


def asked_for(
    language: LessonLanguage, message: str, known: Iterable[str] = ()
) -> str | None:
    """Why the message does not ask for the language for the learner, or None when it does."""
    text = unaccented(message)
    clauses = [clause.strip() for clause in CLAUSES.split(text)]
    naming = [
        (before, clause)
        for before, clause in zip(["", *clauses], clauses, strict=False)
        if names(language, clause)
    ]
    if not naming:
        return NOT_ASKED
    aimed_elsewhere = False
    for before, clause in naming:
        if not _is_a_request(language, clause) or _is_refused(language, clause):
            continue
        # A fragment such as "in Yoruba" takes its meaning from the clause before it.
        scope = clause if re.search(ASKS, clause) else f"{before} {clause}"
        if is_about_someone_else(language, scope, known):
            aimed_elsewhere = True
            continue
        return None
    return SOMEONE_ELSE if aimed_elsewhere else NOT_ASKED
