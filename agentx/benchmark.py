"""benchmark — البنشفارك المعياري الموحد متعدد البيئات (المرحلة 2).

وفق الخطة: «بنشفارك داخلي موحد يشغل كل عائلة على بيئاتها الأربع (ملفات،
مستودع git، جداول بيانات، سجلات تشغيل) بمخطط نتيجة واحد»، ومعيار القبول:
كل عائلة مسجلة لها سطر معياري واحد على الأقل، وبوابة الانحدار تحجب أي
تشغيل يخفض المعيار حتى لو اجتاز اختبارات الوحدات.

البيئات الأربع (تصنيف الخطة): files ملفات، git_repo مستودع git،
data_tables جداول بيانات، ops_logs سجلات تشغيل. كل عائلة تُنسب إلى بيئتها
المقررة في جدول التصميم (مثلما يعلن SWE-bench مستودعاته)، والسطر المعياري
يجمع ما حلّ فعلاً باسم العائلة — فأي انزلاق في التوجيه يُسقط سطر العائلة
وتحجبه بوابة الانحدار.
"""
from __future__ import annotations

import shutil
import time
from pathlib import Path

from agentx.core.engine import ReasoningEngine
from agentx.core.memory import MemorySystem
from agentx.families import default_registry
from agentx.reporting import write_report

REPORT_DIR = Path(__file__).resolve().parents[0] / "report"

# البيئات الأربع من الخطة
ENVIRONMENTS = ("files", "git_repo", "data_tables", "ops_logs")

# جدول التصميم: البيئة المقررة لكل عائلة (إعلان تصميم معلن، مثل مستودعات
# SWE-bench — أما التسجيل نفسه فيبقى آلياً في capabilities.json)
FAMILY_ENV = {
    "terminal": "files", "reverse_engineering": "files",
    "multilang": "files", "search": "files", "learning": "files",
    "text_metrics": "files", "code_review": "files", "formula": "files",
    "git": "git_repo", "repository": "git_repo", "integrations": "git_repo",
    "data_analysis": "data_tables", "doc_compare": "data_tables",
    "schema_copy": "data_tables", "scheduling": "data_tables",
    "graph": "data_tables", "threads": "data_tables",
    "planning": "data_tables",
    "log_analysis": "ops_logs", "reporting": "ops_logs",
}


class _AnsBox:
    def __init__(self, answer) -> None:
        self.answer = answer


# ---------------------------------------------------- السطر المفقود الوحيد
def build_integrations_case() -> dict:
    """حالة بنشفارك جديدة لعائلة integrations (كانت خارج المجموعات السابقة).

    المدقق المستقل يعيد اشتقاق الصواب من شكل العقد نفسه: الموائم الوحيد
    المطلوب، كل خطوة بأمر وسبب، والتوفر المطابق لفحص which الحقيقي.
    """
    targets = ["github"]

    def check(art, ctx):
        ans = art.answer or {}
        adapters = ans.get("adapters") or []
        names = [a.get("name") for a in adapters]
        if names != targets:
            return False, f"adapters {names} != {targets}"
        gh = adapters[0]
        if not gh.get("actions"):
            return False, "empty action plan"
        for act in gh["actions"]:
            if not act.get("cmd") or not act.get("why"):
                return False, f"action missing cmd/why: {act}"
        expected_avail = shutil.which("gh") is not None
        if bool(gh.get("available")) != expected_avail:
            return False, (f"availability {gh.get('available')} != "
                           f"{expected_avail}")
        if not ans.get("policy"):
            return False, "missing execution policy statement"
        return True, "B-integrations verified"

    return {"id": "B-INT",
            "text": "اربط المشروع بـ github وانشر نسخة أولية للمستودع.",
            "data": {"targets": targets, "task_name": "agentx-benchmark"},
            "check": check}


def benchmark_cases() -> list:
    """مجموعة البنشفارك: المجموعة المرجعية الكاملة + سطر integrations."""
    from agentx.tests.problems import all_problems
    return list(all_problems()) + [build_integrations_case()]


def run_benchmark(verbose: bool = True) -> dict:
    """تشغيل موحد: كل حالة → المحرك المقفل → المدقق المستقل → سطر معياري.

    السطر يجمع ما حلّ باسم العائلة فعلاً؛ بيئة السطر = البيئة المقررة
    للعائلة في جدول التصميم، وأي عائلة بلا سطر تظهر في
    families_without_line لتحجبها بوابة الانحدار.
    """
    registry = default_registry()
    engine = ReasoningEngine(registry=registry, memory=MemorySystem())
    rows = []
    for p in benchmark_cases():
        t0 = time.time()
        sol = engine.solve(p)
        ms = round(1000 * (time.time() - t0), 1)
        fam = sol.family or "unrouted"
        env = FAMILY_ENV.get(fam, "multi" if fam == "composite" else "none")
        rows.append({
            "case_id": p["id"],
            "family": fam,
            "env": env,
            "pass": bool(sol.success),
            "rounds": sol.rounds,
            "evidence": len(sol.evidence),
            "ms": ms,
        })

    registered = [f.name for f in registry.families]
    per_family = {}
    for r in rows:
        per_family.setdefault(r["family"], []).append(r)
    family_lines = []
    for fam in sorted(per_family):
        cases = per_family[fam]
        passed = sum(1 for c in cases if c["pass"])
        family_lines.append({
            "family": fam,
            "env": FAMILY_ENV.get(fam, "multi" if fam == "composite"
                                  else "none"),
            "pass": passed,
            "total": len(cases),
            "pass_rate": round(100 * passed / len(cases), 1),
        })
    families_without_line = [f for f in registered
                             if f not in per_family]
    per_env = []
    for env in ENVIRONMENTS:
        env_rows = [r for r in rows if r["env"] == env]
        passed = sum(1 for r in env_rows if r["pass"])
        per_env.append({
            "env": env,
            "pass": passed,
            "total": len(env_rows),
            "pass_rate": round(100 * passed / len(env_rows), 1)
            if env_rows else None,
        })
    multi_rows = [r for r in rows if r["env"] == "multi"]
    overall_pass = sum(1 for r in rows if r["pass"])
    payload = {
        "suite": "unified_benchmark",
        "environments": list(ENVIRONMENTS),
        "overall": {
            "pass": overall_pass,
            "total": len(rows),
            "pass_rate": round(100 * overall_pass / len(rows), 1),
        },
        "families_with_line": len(family_lines),
        "families_without_line": families_without_line,
        "per_family": family_lines,
        "per_env": per_env,
        "multi_env_chains": [
            {"case_id": r["case_id"], "pass": r["pass"]}
            for r in multi_rows
        ],
        "rows": rows,
    }
    write_report(REPORT_DIR / "benchmark_report.json", "benchmark", payload)
    if verbose:
        print(f"{'family':22} {'env':12} {'pass':>6} {'rate':>7}")
        for line in family_lines:
            print(f"{line['family']:22} {line['env']:12} "
                  f"{line['pass']:>3}/{line['total']:<3} "
                  f"{line['pass_rate']:>6}%")
        print()
        for e in per_env:
            print(f"env {e['env']:12} {e['pass']}/{e['total']}")
        if families_without_line:
            print("!! families without benchmark line:",
                  families_without_line)
        print(f"\nOverall: {overall_pass}/{len(rows)} "
              f"({payload['overall']['pass_rate']}%)")
        print("report -> agentx/report/benchmark_report.json")
    return payload


def main() -> int:
    run_benchmark()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
