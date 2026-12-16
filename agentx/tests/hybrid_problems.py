"""Hybrid two-stage problems: paraphrased free text → bridge route →
scoped locked-engine solve → independent checker.

The 15 texts deliberately AVOID every family keyword (verified against
each family's keyword tuple) so routing is carried by the bridge lexicon,
not by the engine's own matching — the honest two-stage pattern: propose,
then verify. Every checker recomputes ground truth independently.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from agentx.bridge import HeuristicProvider
from agentx.core.engine import ReasoningEngine
from agentx.core.memory import MemorySystem
from agentx.families import default_registry
from agentx.hybrid import HybridSolver
from agentx.tests.problems_expansion import (_da_gt, _cr_scan, _sched_lpt,
                                             _log_gt, _tm_gt, _dc_gt,
                                             _sc_gt)

REPORT_DIR = Path(__file__).resolve().parents[1] / "report"


class _AnsBox:
    def __init__(self, answer) -> None:
        self.answer = answer


def _rep_severity_gt(failures):
    rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    order = [f["id"] for f in
             sorted(failures, key=lambda f: (rank[f["severity"]],
                                             f["component"]))]
    counts = {}
    for f in failures:
        counts[f["severity"]] = counts.get(f["severity"], 0) + 1
    return order, counts


def build_h01():
    gt = _da_gt(["name", "salary"],
                [["a", 100], ["b", 200], ["c", 300]])

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("per_column") != gt:
            return False, f"per_column {ans.get('per_column')} != {gt}"
        return True, "H01 hybrid data_analysis verified"

    return {"id": "H01",
            "text": "احسب المؤشرات الوصفية لعمود الراتب من الجدول المرفق.",
            "data": {"columns": ["name", "salary"],
                     "rows": [["a", 100], ["b", 200], ["c", 300]]},
            "check": check}


def build_h02():
    gt = _da_gt(["item", "qty"], [["x", 4], ["y", 6]])

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("per_column") != gt:
            return False, f"per_column {ans.get('per_column')} != {gt}"
        return True, "H02 hybrid data_analysis verified"

    return {"id": "H02",
            "text": "Build a statistical profile of the numbers table below.",
            "data": {"columns": ["item", "qty"],
                     "rows": [["x", 4], ["y", 6]]},
            "check": check}


def build_h03():
    code = "def f(a=[]):\n    print(a)\n    return a\n"
    gt = _cr_scan(code)

    def check(art, ctx):
        ans = art.answer or {}
        got = [(f["check"], f["line"]) for f in ans.get("findings", [])]
        if got != gt:
            return False, f"findings {got} != {gt}"
        return True, "H03 hybrid code_review verified"

    return {"id": "H03",
            "text": "دقق في المقتطف البرمجي التالي واذكر ملاحظاتك قبل التنفيذ.",
            "data": {"code": code},
            "check": check}


def build_h04():
    code = "def g(items=[]):\n    items.append(1)\n    return items\n"
    gt = _cr_scan(code)

    def check(art, ctx):
        ans = art.answer or {}
        got = [(f["check"], f["line"]) for f in ans.get("findings", [])]
        if got != gt:
            return False, f"findings {got} != {gt}"
        return True, "H04 hybrid code_review verified"

    return {"id": "H04",
            "text": ("Look over the code snippet and note anything "
                     "questionable before running it."),
            "data": {"code": code},
            "check": check}


def build_h05():
    tasks = [{"id": "a", "hours": 7}, {"id": "b", "hours": 3},
             {"id": "c", "hours": 5}]
    assign, loads = _sched_lpt(tasks, 3)

    def check(art, ctx):
        ans = art.answer or {}
        flat = [t for ids in (ans.get("assignment") or {}).values()
                for t in ids]
        if sorted(flat) != ["a", "b", "c"]:
            return False, f"assignment {ans.get('assignment')}"
        if ans.get("makespan") != max(loads):
            return False, f"makespan {ans.get('makespan')} != {max(loads)}"
        return True, "H05 hybrid scheduling verified"

    return {"id": "H05",
            "text": ("Hand out the tasks below across three machines, "
                     "keeping loads even, and tell me the final "
                     "completion time."),
            "data": {"workers": 3, "tasks": tasks},
            "check": check}


def build_h06():
    tasks = [{"id": "p", "hours": 8}, {"id": "q", "hours": 2}]
    assign, loads = _sched_lpt(tasks, 3)

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("makespan") != max(loads):
            return False, f"makespan {ans.get('makespan')} != {max(loads)}"
        return True, "H06 hybrid scheduling verified"

    return {"id": "H06",
            "text": ("قسّم العمل بين ثلاثة منفذين وأخبرني كم ساعة حتى "
                     "انتهاء آخر مهمة."),
            "data": {"workers": 3, "tasks": tasks},
            "check": check}


def build_h07():
    logs = ["ERROR db dropped", "INFO api ok", "WARN api slow"]
    by_level, by_comp, errors, malformed, busiest = _log_gt(logs)

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("by_level") != by_level:
            return False, f"by_level {ans.get('by_level')}"
        if ans.get("busiest_component") != busiest:
            return False, f"busiest {ans.get('busiest_component')}"
        return True, "H07 hybrid log_analysis verified"

    return {"id": "H07",
            "text": "دوّن ما جرى في ملف السجل المرفق: مستوياته وأخطاؤه.",
            "data": {"logs": logs},
            "check": check}


def build_h08():
    logs = ["ERROR web 500", "INFO web ok", "DEBUG db vacuum"]
    by_level, by_comp, errors, malformed, busiest = _log_gt(logs)

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("by_level") != by_level:
            return False, f"by_level {ans.get('by_level')}"
        return True, "H08 hybrid log_analysis verified"

    return {"id": "H08",
            "text": ("Go through the events file below and summarize "
                     "severity counts."),
            "data": {"logs": logs},
            "check": check}


def build_h09():
    passage = "Evidence first. Invention never!"
    words, unique, sentences, chars, avg = _tm_gt(passage)

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("words") != words or ans.get("sentences") != sentences:
            return False, (f"words/sentences {ans.get('words')}/"
                           f"{ans.get('sentences')} != {words}/{sentences}")
        return True, "H09 hybrid text_metrics verified"

    return {"id": "H09",
            "text": ("For the passage below, tell me the number of words "
                     "and sentences."),
            "data": {"text": passage},
            "check": check}


def build_h10():
    passage = "أدلة أولاً. الاختراع أبداً!"
    words, unique, sentences, chars, avg = _tm_gt(passage)

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("words") != words or ans.get("sentences") != sentences:
            return False, (f"words/sentences {ans.get('words')}/"
                           f"{ans.get('sentences')}")
        return True, "H10 hybrid text_metrics verified"

    return {"id": "H10",
            "text": "الفقرة التالية تحتاج قياساً دقيقاً لأعداد الكلمات والجمل.",
            "data": {"text": passage},
            "check": check}


def build_h11():
    a = {"host": "a", "tls": False}
    b = {"host": "b", "tls": False, "timeout": 5}
    added, removed, changed = _dc_gt(a, b)

    def check(art, ctx):
        ans = art.answer or {}
        if (ans.get("added"), ans.get("removed"),
                ans.get("changed")) != (added, removed, changed):
            return False, f"diff {ans.get('added')}/{ans.get('changed')}"
        return True, "H11 hybrid doc_compare verified"

    return {"id": "H11",
            "text": ("أوجه الاختلاف بين النسختين المرفقتين: ما تغير وما "
                     "أضيف وما حذف؟"),
            "data": {"doc_a": a, "doc_b": b},
            "check": check}


def build_h12():
    a = {"limit": 10, "debug": False}
    b = {"limit": 20, "debug": False}
    added, removed, changed = _dc_gt(a, b)

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("changed") != changed:
            return False, f"changed {ans.get('changed')} != {changed}"
        return True, "H12 hybrid doc_compare verified"

    return {"id": "H12",
            "text": "Spot the differences in the two configurations attached.",
            "data": {"doc_a": a, "doc_b": b},
            "check": check}


def build_h13():
    schema = {"fields": [{"name": "id", "type": "int"},
                         {"name": "secret", "type": "str"}]}
    out, dropped, renamed, retyped = _sc_gt(schema["fields"], None, None,
                                            ["secret"])

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("fields") != out or ans.get("dropped") != dropped:
            return False, f"fields {ans.get('fields')} dropped {dropped}"
        return True, "H13 hybrid schema_copy verified"

    return {"id": "H13",
            "text": ("Restructure the fields below into the output "
                     "contract: rename per mapping, drop the private "
                     "field."),
            "data": {"schema": schema, "drop": ["secret"]},
            "check": check}


def build_h14():
    schema = {"fields": [{"name": "user", "type": "str"}]}
    out, dropped, renamed, retyped = _sc_gt(schema["fields"],
                                            {"user": "username"}, None, None)

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("fields") != out:
            return False, f"fields {ans.get('fields')} != {out}"
        return True, "H14 hybrid schema_copy verified"

    return {"id": "H14",
            "text": "أعد بناء الحقول حسب القواعد المرفقة مع الحفاظ على الترتيب.",
            "data": {"schema": schema, "renames": {"user": "username"}},
            "check": check}


def build_h15():
    failures = [
        {"id": "X-1", "component": "api", "severity": "high",
         "message": "token not rotated"},
        {"id": "X-2", "component": "db", "severity": "critical",
         "message": "pool leak"},
    ]
    order, counts = _rep_severity_gt(failures)

    def check(art, ctx):
        ans = art.answer or {}
        plan = ans.get("review_plan") or []
        ids = [r.get("id") for r in plan]
        if ids != order:
            return False, f"review order {ids} != {order}"
        if ans.get("counts") != counts:
            return False, f"counts {ans.get('counts')}"
        for r in plan:
            if "اختبار انحدار" not in (r.get("action") or ""):
                return False, "regression step missing"
        return True, "H15 hybrid reporting verified"

    return {"id": "H15",
            "text": ("أخطاء التشغيل الأخيرة تحتاج ترتيباً وخطة، رتبها حسب "
                     "الخطورة مع خطوة تحقق بعد كل إصلاح."),
            "data": {"failures": failures,
                     "title": "تقرير تشغيلي"},
            "check": check}


def hybrid_problems() -> list:
    return [build_h01(), build_h02(), build_h03(), build_h04(), build_h05(),
            build_h06(), build_h07(), build_h08(), build_h09(), build_h10(),
            build_h11(), build_h12(), build_h13(), build_h14(), build_h15()]


def run_hybrid_eval(verbose: bool = True) -> dict:
    engine = ReasoningEngine(registry=default_registry(),
                             memory=MemorySystem())
    solver = HybridSolver(engine, provider=HeuristicProvider())
    rows = []
    for p in hybrid_problems():
        t0 = time.time()
        sol, record = solver.solve(p)
        ms = round(1000 * (time.time() - t0), 1)
        ok, msg = (False, "no candidate solved")
        if sol is not None:
            ok, msg = p["check"](_AnsBox(sol.answer), None)
        rows.append({
            "id": p["id"],
            "hybrid": "PASS" if (sol is not None and ok) else "FAIL",
            "provider": record["provider"],
            "candidates": [c["family"] for c in record["candidates"]],
            "family_used": record["tried"][0]["family_used"]
            if record["tried"] else "",
            "attempts": sum(t["attempts"] for t in record["tried"]),
            "evidence": len(sol.evidence) if sol is not None else 0,
            "ms": ms,
            "msg": msg[:90],
        })
    passed = sum(1 for r in rows if r["hybrid"] == "PASS")
    report = {
        "solver": "hybrid_two_stage",
        "provider": "heuristic",
        "pass": passed, "total": len(rows),
        "pass_rate": round(100 * passed / len(rows), 1),
        "avg_ms": round(sum(r["ms"] for r in rows) / len(rows), 1),
        "avg_evidence": round(sum(r["evidence"] for r in rows)
                              / len(rows), 1),
        "rows": rows,
    }
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    from agentx.reporting import write_report
    write_report(REPORT_DIR / "hybrid_report.json", "hybrid_eval", report)
    if verbose:
        for r in rows:
            print(f"{r['id']:5} {r['hybrid']:5} used={r['family_used']:16} "
                  f"cands={r['candidates']} {r['ms']:7.1f}ms "
                  f"ev={r['evidence']:>2}  {r['msg']}")
        print(f"\nHybrid: {passed}/{len(rows)} pass "
              f"(avg {report['avg_ms']} ms, evidence "
              f"{report['avg_evidence']}/solve)")
        print("report -> agentx/report/hybrid_report.json")
    return report


def main() -> int:
    run_hybrid_eval()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
