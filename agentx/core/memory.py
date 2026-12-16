"""Memory system: episodic records, per-schema success priors, lessons.

Priors re-order schemas inside families (learning which strategy works).
Lessons store self-review diagnoses and learned concepts — recallable later.
In-process only by design (documented limitation).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional


class MemorySystem:
    def __init__(self) -> None:
        self.episodes: List[Dict[str, Any]] = []
        self.schema_stats: Dict[str, Dict[str, int]] = {}
        self.lessons: List[Dict[str, Any]] = []

    def schema_prior(self, family: str, schema: str) -> float:
        st = self.schema_stats.get(f"{family}.{schema}")
        if not st or (st["ok"] + st["fail"]) == 0:
            return 0.5
        return max(0.05, min(0.95, st["ok"] / (st["ok"] + st["fail"])))

    def record(self, episode: Dict[str, Any]) -> None:
        self.episodes.append(episode)
        key = f"{episode.get('family')}.{episode.get('schema')}"
        st = self.schema_stats.setdefault(key, {"ok": 0, "fail": 0})
        st["ok" if episode.get("success") else "fail"] += 1

    # ------------------------------------------------------------- lessons
    def add_lesson(self, lesson: Dict[str, Any]) -> None:
        self.lessons.append(lesson)

    def recall_lessons(self, error_type: Optional[str] = None,
                       limit: int = 3) -> List[Dict[str, Any]]:
        ls = self.lessons
        if error_type:
            ls = [l for l in ls if l.get("error_type") == error_type]
        return ls[-limit:]

    def recall_lesson_by_term(self, term: str) -> Optional[Dict[str, Any]]:
        for l in self.lessons:
            if l.get("term") == term:
                return l
        return None

    def summary(self) -> Dict[str, Any]:
        return {"episodes": len(self.episodes),
                "lessons": len(self.lessons),
                "schema_stats": {k: dict(v)
                                 for k, v in self.schema_stats.items()}}
