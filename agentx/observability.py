"""observability — أثر تشغيلي مكشوف بصيغة موحدة (agentx-trace/1).

سجل لكل حل: ترتيب العائلات بدرجاته (يُعاد حسابه مستقلاً خارج المحرك)،
ترشيح الجسر إن وجد، المحاولات، النتيجة، عدد الأدلة، الزمن. الصيغة JSONL
موثقة الحقول في README وتصلح للتغذية لأنظمة مراقبة خارجية.

الحساب المستقل للترتيب لا يلمس المحرك المقفل: shim سياق مصغر يكفي
لمطابقة العائلات (keywords + shape_hint) بلا حقائق ولا قواعد.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from agentx.core.context import strip_diacritics

TRACE_SCHEMA = "agentx-trace/1"


class _RankShim:
    """سياق مصغر لاستدعاء Family.match خارج المحرك (لا حقائق ولا قواعد)."""

    def __init__(self, problem: dict) -> None:
        self.text = strip_diacritics(str(problem.get("text", "")))
        self.data = problem.get("data") or {}
        self._hits: dict = {}

    def note_family_hit(self, name, keywords, pos, positions=None) -> None:
        self._hits.setdefault(name, {"keywords": [], "positions": {}})
        self._hits[name]["keywords"] = sorted(
            set(self._hits[name]["keywords"]) | set(keywords or []))
        if positions:
            self._hits[name]["positions"].update(positions)


class TraceRecorder:
    """يغلف المحرك ويكتب سجلاً مكشوفاً لكل حل."""

    def __init__(self, engine, provider=None) -> None:
        self.engine = engine
        self.provider = provider
        self.records: list = []

    def observe(self, problem: dict) -> dict:
        shim = _RankShim(problem)
        ranking = []
        for fam in self.engine.registry.families:
            score = round(fam.match(shim), 2)
            if score > 0:
                ranking.append({"family": fam.name, "score": score})
        ranking.sort(key=lambda r: -r["score"])

        suggestion = None
        if self.provider is not None:
            cands = self.provider.suggest(shim.text, self.engine.registry)
            suggestion = {"provider": self.provider.name,
                          "candidates": [c.as_dict() for c in cands]}

        sol = self.engine.solve(problem)
        from agentx.core.context import detect_task_language
        rec = {
            "schema": TRACE_SCHEMA,
            "problem_id": problem.get("id", "?"),
            "task_language": detect_task_language(shim.text),
            "family_ranking": ranking,
            "suggestion": suggestion,
            "success": bool(sol.success),
            "family": sol.family,
            "schema_id": sol.schema,
            "rounds": sol.rounds,
            "attempts": len(sol.attempts),
            "evidence_count": len(sol.evidence),
            "elapsed_ms": round(1000 * sol.elapsed, 1),
            "engine_version": self.engine.VERSION,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(
                timespec="seconds"),
        }
        self.records.append(rec)
        return rec

    def write_jsonl(self, path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            for r in self.records:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        return p

    def summary(self) -> dict:
        n = len(self.records)
        ok = sum(1 for r in self.records if r["success"])
        return {
            "schema": TRACE_SCHEMA,
            "solves": n,
            "passed": ok,
            "avg_evidence": (round(sum(r["evidence_count"] for r
                                       in self.records) / n, 1) if n else 0.0),
            "avg_elapsed_ms": (round(sum(r["elapsed_ms"] for r
                                         in self.records) / n, 1) if n else 0.0),
            "records_file": "agentx/report/trace.jsonl",
        }
