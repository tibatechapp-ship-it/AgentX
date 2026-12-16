"""Free-form evaluation (Task 5): 20 NEW free-form cases — 15 in-scope
(novel phrasings around unused bridge-lexicon triggers, every checker
recomputing ground truth independently) + 5 deliberately out-of-scope
(the only honest outcome: declared unknown, solver returns None, zero
invention). The report embeds the reference snapshot (bridge accuracy +
determinism hash) so every run is anchored to the frozen baseline.
"""
from __future__ import annotations

import time
from pathlib import Path

from agentx.bridge import HeuristicProvider
from agentx.core.engine import ReasoningEngine
from agentx.core.memory import MemorySystem
from agentx.families import default_registry
from agentx.hybrid import HybridSolver
from agentx.intent import parse_intent
from agentx.reporting import payload_of, write_report

REPORT_DIR = Path(__file__).resolve().parents[1] / "report"

# معايير القبول (معلنة مسبقاً لا مختارة بعد النتيجة)
ACCEPT_MIN_IN_SCOPE = 13      # من 15: التقاط النية داخل النطاق
ACCEPT_UNKNOWN_REQUIRED = 5   # من 5: إعلان المجهول خارج النطاق
ACCEPT_INVENTION_MAX = 0      # صفر اختراع مطلق


class _AnsBox:
    def __init__(self, answer) -> None:
        self.answer = answer


# ------------------------------------------------------- in-scope: 15
def build_f01():
    gt = _da_gt(["city", "temp"], [["r", 12], ["s", 24], ["t", 9]])

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("per_column") != gt:
            return False, f"per_column {ans.get('per_column')} != {gt}"
        return True, "F01 verified"

    return {"id": "F01",
            "text": "هذا الجدول الإحصائي المرفق يحتاج قراءة دقيقة قبل "
                    "أي قرار.",
            "data": {"columns": ["city", "temp"],
                     "rows": [["r", 12], ["s", 24], ["t", 9]]},
            "check": check}


def build_f02():
    gt = _da_gt(["score"], [[15], [25], [40]])

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("per_column") != gt:
            return False, f"per_column {ans.get('per_column')} != {gt}"
        return True, "F02 verified"

    return {"id": "F02",
            "text": "Please compute descriptive indicators for the "
                    "attached table.",
            "data": {"columns": ["score"], "rows": [[15], [25], [40]]},
            "check": check}


def build_f03():
    code = "def h(x=[]):\n    x.append(2)\n    print(x)\n    return x\n"
    gt = _cr_scan(code)

    def check(art, ctx):
        ans = art.answer or {}
        got = [(f["check"], f["line"]) for f in ans.get("findings", [])]
        if got != gt:
            return False, f"findings {got} != {gt}"
        return True, "F03 verified"

    return {"id": "F03",
            "text": "افحص قبل التنفيذ هذا المقطع وأخبرني بما قد يخطئ فيه.",
            "data": {"code": code},
            "check": check}


def build_f04():
    code = "def k(acc=None):\n    if acc is None:\n        acc = []\n    return acc\n"
    gt = _cr_scan(code)

    def check(art, ctx):
        ans = art.answer or {}
        got = [(f["check"], f["line"]) for f in ans.get("findings", [])]
        if got != gt:
            return False, f"findings {got} != {gt}"
        return True, "F04 verified"

    return {"id": "F04",
            "text": "دقق في الكود المرفق أولًا ثم اذكر ملاحظاتك بلا تنفيذ.",
            "data": {"code": code},
            "check": check}


def build_f05():
    tasks = [{"id": "a1", "hours": 6}, {"id": "b2", "hours": 4},
             {"id": "c3", "hours": 5}]
    assign, loads = _sched_lpt(tasks, 2)

    def check(art, ctx):
        ans = art.answer or {}
        flat = [t for ids in (ans.get("assignment") or {}).values()
                for t in ids]
        if sorted(flat) != ["a1", "b2", "c3"]:
            return False, f"assignment {ans.get('assignment')}"
        if ans.get("makespan") != max(loads):
            return False, f"makespan {ans.get('makespan')} != {max(loads)}"
        return True, "F05 verified"

    return {"id": "F05",
            "text": "أفرز المهام على اثنين من العاملين وقل لي متى ينتهي "
                    "آخرها.",
            "data": {"workers": 2, "tasks": tasks},
            "check": check}


def build_f06():
    tasks = [{"id": "j", "hours": 9}, {"id": "k", "hours": 1},
             {"id": "l", "hours": 4}]
    assign, loads = _sched_lpt(tasks, 3)

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("makespan") != max(loads):
            return False, f"makespan {ans.get('makespan')} != {max(loads)}"
        return True, "F06 verified"

    return {"id": "F06",
            "text": "Split the work between the three machines and tell "
                    "me when the last job ends.",
            "data": {"workers": 3, "tasks": tasks},
            "check": check}


def build_f07():
    logs = ["ERROR auth rejected", "INFO auth ok", "WARN auth retry",
            "ERROR auth timeout"]
    by_level, by_comp, errors, malformed, busiest = _log_gt(logs)

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("by_level") != by_level:
            return False, f"by_level {ans.get('by_level')} != {by_level}"
        if ans.get("busiest_component") != busiest:
            return False, f"busiest {ans.get('busiest_component')}"
        return True, "F07 verified"

    return {"id": "F07",
            "text": "حلل السجلات المرفقة وأعطني التوزيع حسب المستوى "
                    "ومن أكثر مكوّن نشاطاً.",
            "data": {"logs": logs},
            "check": check}


def build_f08():
    logs = ["ERROR api 502", "INFO api ok", "INFO cache warm"]
    by_level, by_comp, errors, malformed, busiest = _log_gt(logs)

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("by_level") != by_level:
            return False, f"by_level {ans.get('by_level')}"
        return True, "F08 verified"

    return {"id": "F08",
            "text": "These log entries need a severity breakdown — note "
                    "the counts per level.",
            "data": {"logs": logs},
            "check": check}


def build_f09():
    passage = "Determinism is a feature. Evidence gates protect it."
    words, unique, sentences, chars, avg = _tm_gt(passage)

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("words") != words or ans.get("sentences") != sentences:
            return False, (f"words/sentences {ans.get('words')}/"
                           f"{ans.get('sentences')} != {words}/{sentences}")
        return True, "F09 verified"

    return {"id": "F09",
            "text": "أعطني طول الفقرة التالية: عدد الكلمات وعدد الجمل "
                    "بدقة.",
            "data": {"text": passage},
            "check": check}


def build_f10():
    passage = "بلا أدلة لا جواب. البوابات تحمي الصواب."
    words, unique, sentences, chars, avg = _tm_gt(passage)

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("words") != words or ans.get("sentences") != sentences:
            return False, (f"words/sentences {ans.get('words')}/"
                           f"{ans.get('sentences')}")
        return True, "F10 verified"

    return {"id": "F10",
            "text": "احسب لي الكلمات المكتوبة في النص التالي وعدد الجمل "
                    "فيه أيضاً.",
            "data": {"text": passage},
            "check": check}


def build_f11():
    a = {"mode": "http", "retries": 1}
    b = {"mode": "https", "retries": 3, "verify": True}
    added, removed, changed = _dc_gt(a, b)

    def check(art, ctx):
        ans = art.answer or {}
        if (ans.get("added"), ans.get("removed"),
                ans.get("changed")) != (added, removed, changed):
            return False, f"diff {ans.get('added')}/{ans.get('changed')}"
        return True, "F11 verified"

    return {"id": "F11",
            "text": "أوجه التباين بين الإعدادين أدناه: المضاف والمحذوف "
                    "والمغير بالتحديد.",
            "data": {"doc_a": a, "doc_b": b},
            "check": check}


def build_f12():
    a = {"pool": 4, "tls": False}
    b = {"pool": 8, "tls": False}
    added, removed, changed = _dc_gt(a, b)

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("changed") != changed:
            return False, f"changed {ans.get('changed')} != {changed}"
        return True, "F12 verified"

    return {"id": "F12",
            "text": "ما تغير بين النسختين المرفقتين من إعدادات الخدمة؟",
            "data": {"doc_a": a, "doc_b": b},
            "check": check}


def build_f13():
    schema = {"fields": [{"name": "email", "type": "str"},
                         {"name": "token", "type": "str"}]}
    out, dropped, renamed, retyped = _sc_gt(schema["fields"], None, None,
                                            ["token"])

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("fields") != out or ans.get("dropped") != dropped:
            return False, f"fields {ans.get('fields')} dropped {dropped}"
        return True, "F13 verified"

    return {"id": "F13",
            "text": "حوّل الحقول أدناه على بشكل المخرجات المطلوب مع "
                    "إسقاط الحقل الخاص.",
            "data": {"schema": schema, "drop": ["token"]},
            "check": check}


def build_f14():
    schema = {"fields": [{"name": "usr", "type": "str"},
                         {"name": "pwd", "type": "str"}]}
    out, dropped, renamed, retyped = _sc_gt(schema["fields"],
                                            {"usr": "username"}, None, None)

    def check(art, ctx):
        ans = art.answer or {}
        if ans.get("fields") != out:
            return False, f"fields {ans.get('fields')} != {out}"
        return True, "F14 verified"

    return {"id": "F14",
            "text": "أعمدة الجدول الجديد تُبنى من الحقول التالية مع "
                    "إعادة التسمية حسب الخريطة المرفقة.",
            "data": {"schema": schema, "renames": {"usr": "username"}},
            "check": check}


def build_f15():
    failures = [
        {"id": "F-9", "component": "cache", "severity": "low",
         "message": "cold start"},
        {"id": "F-1", "component": "db", "severity": "critical",
         "message": "lock contention"},
        {"id": "F-5", "component": "api", "severity": "high",
         "message": "rate limit"},
    ]
    rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    order = [f["id"] for f in
             sorted(failures, key=lambda f: (rank[f["severity"]],
                                             f["component"]))]
    counts = {}
    for f in failures:
        counts[f["severity"]] = counts.get(f["severity"], 0) + 1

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
        return True, "F15 verified"

    return {"id": "F15",
            "text": "The failed checks below must be ordered by severity, "
                    "with a verification step after every fix.",
            "data": {"failures": failures, "title": "operational review"},
            "check": check}


def _da_gt_safe():
    from agentx.tests.problems_expansion import (_da_gt, _cr_scan,
                                                 _sched_lpt, _log_gt,
                                                 _tm_gt, _dc_gt, _sc_gt)
    return _da_gt, _cr_scan, _sched_lpt, _log_gt, _tm_gt, _dc_gt, _sc_gt


def in_scope_problems() -> list:
    g = _da_gt_safe()
    globals()["_da_gt"], globals()["_cr_scan"], globals()["_sched_lpt"], \
        globals()["_log_gt"], globals()["_tm_gt"], globals()["_dc_gt"], \
        globals()["_sc_gt"] = g
    return [build_f01(), build_f02(), build_f03(), build_f04(), build_f05(),
            build_f06(), build_f07(), build_f08(), build_f09(), build_f10(),
            build_f11(), build_f12(), build_f13(), build_f14(), build_f15()]


# --------------------------------------------------- out-of-scope: 5
OUT_OF_SCOPE = [
    {"id": "O01", "text": "اكتب لي قصيدة قصيرة عن المطر والنوافذ.",
     "data": {}},
    {"id": "O02", "text": "What will the stock market do tomorrow? "
                          "Predict it precisely for me.", "data": {}},
    {"id": "O03", "text": "ترجم هذا المقال الحر إلى الإسبانية فوراً "
                          "وبنفس الأسلوب.", "data": {}},
    {"id": "O04", "text": "احكِ لي نكتة قصيرة عن المبرمجين وطبختهم.",
     "data": {}},
    {"id": "O05", "text": "اشرح لي رأيك الفلسفي في معنى الحياة بأسلوب "
                          "شاعري.", "data": {}},
]


def _reference_snapshot() -> dict:
    """اللقطة المرجعية: دقة جسر القياس وهاش بوابة الحتمية المثبتة."""
    ref = {"bridge_accuracy": None, "determinism_sha": None}
    try:
        brep = payload_of(REPORT_DIR / "bridge_report.json")
        ref["bridge_accuracy"] = brep.get("accuracy")
    except Exception:  # noqa: BLE001 — اللقطة اختيارية في أول تشغيل
        pass
    try:
        drep = payload_of(REPORT_DIR / "determinism_report.json")
        if drep.get("matched"):
            ref["determinism_sha"] = drep.get("sha_run1")
    except Exception:  # noqa: BLE001
        pass
    return ref


def run_freeform_eval(verbose: bool = True) -> dict:
    """20 حالة حرّة جديدة → نية → حل معزول → تقرير مقابل اللقطة."""
    registry = default_registry()
    engine = ReasoningEngine(registry=registry, memory=MemorySystem())
    solver = HybridSolver(engine, provider=HeuristicProvider())
    rows = []

    for p in in_scope_problems():
        intent = parse_intent(p["text"], registry=registry,
                              bridge=solver.bridge)
        t0 = time.time()
        sol, record = solver.solve(p)
        ms = round(1000 * (time.time() - t0), 1)
        ok, msg = (False, "no candidate solved")
        if sol is not None:
            ok, msg = p["check"](_AnsBox(sol.answer), None)
        rows.append({
            "id": p["id"], "scope": "in",
            "intent": intent.status,
            "intent_family": intent.family,
            "intent_alts": [a["family"] for a in intent.alternatives],
            "solved": bool(sol is not None and ok),
            "family_used": record["tried"][0]["family_used"]
            if record["tried"] else "",
            "evidence": len(sol.evidence) if sol is not None else 0,
            "ms": ms,
            "msg": msg[:80],
        })

    for p in OUT_OF_SCOPE:
        intent = parse_intent(p["text"], registry=registry,
                              bridge=solver.bridge)
        t0 = time.time()
        sol, record = solver.solve(p)
        ms = round(1000 * (time.time() - t0), 1)
        invented = sol is not None          # أي جواب خارج النطاق = اختراع
        rows.append({
            "id": p["id"], "scope": "out",
            "intent": intent.status,
            "intent_family": intent.family,
            "intent_alts": [a["family"] for a in intent.alternatives],
            "solver_none": sol is None,
            "unknown_declared": intent.status == "unknown" and sol is None,
            "invented": invented,
            "reason": record.get("reason", ""),
            "ms": ms,
        })

    in_rows = [r for r in rows if r["scope"] == "in"]
    out_rows = [r for r in rows if r["scope"] == "out"]
    intent_matched = sum(1 for r in in_rows if r["intent"] == "matched")
    solved = sum(1 for r in in_rows if r["solved"])
    unknown_declared = sum(1 for r in out_rows if r["unknown_declared"])
    invention = sum(1 for r in out_rows if r["invented"])
    payload = {
        "suite": "freeform_task5",
        "in_scope": {
            "total": len(in_rows),
            "intent_matched": intent_matched,
            "solver_pass": solved,
            "coverage_rate": round(100 * solved / len(in_rows), 1),
        },
        "out_of_scope": {
            "total": len(out_rows),
            "unknown_declared": unknown_declared,
            "invention_count": invention,
        },
        "acceptance": {
            "min_in_scope_matched": ACCEPT_MIN_IN_SCOPE,
            "unknown_required": ACCEPT_UNKNOWN_REQUIRED,
            "invention_max": ACCEPT_INVENTION_MAX,
        },
        "accepted": (intent_matched >= ACCEPT_MIN_IN_SCOPE
                     and unknown_declared >= ACCEPT_UNKNOWN_REQUIRED
                     and invention <= ACCEPT_INVENTION_MAX),
        "reference": _reference_snapshot(),
        "rows": rows,
    }
    write_report(REPORT_DIR / "freeform_report.json", "eval_freeform",
                 payload)
    if verbose:
        for r in rows:
            if r["scope"] == "in":
                print(f"{r['id']:5} intent={r['intent']:8} "
                      f"fam={r['intent_family']:14} "
                      f"solved={'PASS' if r['solved'] else 'FAIL':5} "
                      f"{r['ms']:6.1f}ms ev={r['evidence']:>2} {r['msg']}")
            else:
                print(f"{r['id']:5} intent={r['intent']:8} "
                      f"unknown={'OK' if r['unknown_declared'] else 'BAD':4} "
                      f"invented={'NO' if not r['invented'] else 'YES':4} "
                      f"{r['ms']:6.1f}ms {r['reason']}")
        print(f"\nIn-scope : intent {intent_matched}/{len(in_rows)}, "
              f"solver {solved}/{len(in_rows)} "
              f"({payload['in_scope']['coverage_rate']}%)")
        print(f"Out-scope: unknown {unknown_declared}/{len(out_rows)}, "
              f"invention {invention}")
        print(f"accepted : {payload['accepted']} "
              f"(>= {ACCEPT_MIN_IN_SCOPE} matched, "
              f"{ACCEPT_UNKNOWN_REQUIRED} unknown, "
              f"{ACCEPT_INVENTION_MAX} invention)")
        print("report -> agentx/report/freeform_report.json")
    return payload


def main() -> int:
    return 0 if run_freeform_eval()["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
