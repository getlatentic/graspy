"""The subjects listed for a class, kept so the class is listed once: D1 on a Worker, SQLite locally
(app/local_d1.py), and memory for a run with no binding."""

from __future__ import annotations

import json
from typing import Any, Protocol

from ...learner.time import now_ms

_GET = "SELECT subjects FROM class_subjects WHERE class_key = ?1"
# The first list kept for a class stays: a second learner's listing that finished later is dropped.
_KEEP = (
    "INSERT INTO class_subjects (class_key, subjects, created_at) VALUES (?1, ?2, ?3) "
    "ON CONFLICT (class_key) DO NOTHING"
)


class KeptSubjects(Protocol):
    async def get(self, class_key: str) -> list[str] | None: ...

    async def keep(self, class_key: str, subjects: list[str]) -> list[str]:
        """The list the class has once this one is offered to it: the first kept, which is this
        one only when none was."""
        ...


class InMemoryKeptSubjects:
    def __init__(self) -> None:
        self._lists: dict[str, list[str]] = {}

    async def get(self, class_key: str) -> list[str] | None:
        found = self._lists.get(class_key)
        return None if found is None else list(found)

    async def keep(self, class_key: str, subjects: list[str]) -> list[str]:
        return list(self._lists.setdefault(class_key, list(subjects)))


class D1KeptSubjects:
    def __init__(self, database: Any) -> None:
        self._db = database

    async def get(self, class_key: str) -> list[str] | None:
        row = await self._db.prepare(_GET).bind(class_key).first()
        if not row:
            return None
        row = row.to_py() if hasattr(row, "to_py") else dict(row)
        return list(json.loads(row["subjects"]))

    async def keep(self, class_key: str, subjects: list[str]) -> list[str]:
        await (
            self._db.prepare(_KEEP)
            .bind(class_key, json.dumps(subjects, ensure_ascii=False), now_ms())
            .run()
        )
        return await self.get(class_key) or list(subjects)
