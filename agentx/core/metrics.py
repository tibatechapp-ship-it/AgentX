"""Metrics: speed (per-solve/per-family timing) and power (success rates)."""
from __future__ import annotations

import time
from typing import Any, Dict


class Metrics:
    def __init__(self) -> None:
        self.solves: list = []
        self.family_time: Dict[str, float] = {}
        self.family_ok: Dict[str, int] = {}
        self.family_n: Dict[str, int] = {}
        self.t0 = time.time()

    def record_solve(self, problem_id: str, family, schema, elapsed: float,
                     attempts: int, ok: bool) -> None:
        self.solves.append({"problem": problem_id, "family": family,
                            "schema": schema, "elapsed": elapsed,
                            "attempts": attempts, "ok": bool(ok)})
        if family:
            self.family_time[family] = self.family_time.get(family, 0.0) + elapsed
            self.family_n[family] = self.family_n.get(family, 0) + 1
            self.family_ok[family] = self.family_ok.get(family, 0) + (1 if ok else 0)

    def report(self) -> Dict[str, Any]:
        n = len(self.solves)
        return {
            "solves": n,
            "ok": sum(1 for s in self.solves if s["ok"]),
            "total_time_s": round(sum(s["elapsed"] for s in self.solves), 3),
            "avg_ms_per_solve": round(1000 * sum(s["elapsed"] for s in self.solves)
                                      / max(1, n), 1),
            "attempts": sum(s["attempts"] for s in self.solves),
            "by_family": {f: {"n": self.family_n[f], "ok": self.family_ok[f],
                              "time_s": round(self.family_time[f], 3)}
                          for f in sorted(self.family_time)},
            "uptime_s": round(time.time() - self.t0, 3),
        }
