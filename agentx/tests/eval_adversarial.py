"""Adversarial evaluation: the engine vs the rules-less baseline.

Runs the same 13 visible + 6 unseen bilingual problems through both and
scores them with the SAME independent checkers. The engine pays for
verification, evidence citations, and self-review; the baseline shows
what raw ability looks like without contracts.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from agentx.core.contracts import Artifact
from agentx.core.engine import ReasoningEngine
from agentx.families import default_registry
from agentx.tests import baseline
from agentx.tests.problems import all_problems

REPORT_DIR = Path(__file__).resolve().parents[1] / "report"


def _run_baseline(problem):
    art = Artifact()
    try:
        art.answer = baseline.solve(problem)
        art.ok = True
    except Exception as exc:  # noqa: BLE001
        return False, f"baseline crashed: {exc}"
    try:
        ok, msg = problem["check"](art, None)
        return bool(ok), msg
    except Exception as exc:  # noqa: BLE001
        return False, f"checker error: {exc}"


def run_eval(verbose: bool = True) -> dict:
    engine = ReasoningEngine(registry=default_registry())
    problems = all_problems()
    rows = []
    for p in problems:
        t0 = time.time()
        sol = engine.solve(p)
        dt = time.time() - t0
        b_ok, b_msg = _run_baseline(p)
        rows.append({
            "id": p["id"],
            "engine": "PASS" if sol.success else "FAIL",
            "engine_family": sol.family or "",
            "engine_schema": sol.schema or "",
            "engine_rounds": sol.rounds,
            "engine_ms": round(1000 * dt, 1),
            "evidence_count": len(sol.evidence),
            "baseline": "PASS" if b_ok else "FAIL",
            "baseline_msg": b_msg[:90],
            "detail": (sol.error or b_msg if
                       (not sol.success or not b_ok) else "")[:120],
        })
    eng_ok = sum(1 for r in rows if r["engine"] == "PASS")
    base_ok = sum(1 for r in rows if r["baseline"] == "PASS")
    report = {
        "engine": {
            "pass": eng_ok, "total": len(rows),
            "pass_rate": round(100 * eng_ok / len(rows), 1),
            "avg_ms": round(sum(r["engine_ms"] for r in rows) / len(rows), 1),
            "max_rounds": max(r["engine_rounds"] for r in rows),
            "avg_evidence": round(sum(r["evidence_count"] for r in rows)
                                  / len(rows), 1),
        },
        "baseline": {
            "pass": base_ok, "total": len(rows),
            "pass_rate": round(100 * base_ok / len(rows), 1),
        },
        "rows": rows,
        "metrics": engine.metrics.report(),
        "memory": engine.memory.summary(),
    }
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    from agentx.reporting import write_report
    write_report(REPORT_DIR / "report.json", "eval_adversarial", report)
    if verbose:
        print(f"{'ID':6} {'ENGINE':7} {'family/schema':34} "
              f"{'ms':>7} {'rnd':>3} {'BASE':5}")
        for r in rows:
            fs = f"{r['engine_family']}/{r['engine_schema']}"
            print(f"{r['id']:6} {r['engine']:7} {fs:34} "
                  f"{r['engine_ms']:7.1f} {r['engine_rounds']:>3} "
                  f"{r['baseline']:5}")
        print(f"\nEngine  : {eng_ok}/{len(rows)} pass "
              f"(avg {report['engine']['avg_ms']} ms, "
              f"evidence {report['engine']['avg_evidence']}/solve)")
        print(f"Baseline: {base_ok}/{len(rows)} pass")
        for r in rows:
            if r["baseline"] == "FAIL":
                print(f"  baseline {r['id']} failed: {r['baseline_msg']}")
        print("report -> agentx/report/report.json")
    return report


def main() -> int:
    run_eval()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
