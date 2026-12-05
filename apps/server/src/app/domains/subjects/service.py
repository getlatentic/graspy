from __future__ import annotations

import json
from collections.abc import AsyncIterator

import dspy

from .prompts import GenerateSubjects, SubjectItem


class SubjectService:
    def __init__(self):
        self.module = dspy.ChainOfThought(GenerateSubjects)

    async def subjects_for(
        self, country: str, language: str, grade_level: str
    ) -> list[SubjectItem]:
        """The subjects a learner of this class studies."""
        prediction = await self.module.acall(
            country=country, language=language, grade_level=grade_level
        )
        return list(prediction.subjects)

    async def generate_stream(
        self, country: str, language: str, grade_level: str
    ) -> AsyncIterator[str]:
        yield json.dumps(
            {"type": "status", "message": "Analyzing curriculum standards..."}
        )

        subjects = await self.subjects_for(country, language, grade_level)
        yield json.dumps(
            {"type": "subjects", "subjects": [s.model_dump() for s in subjects]}
        )
