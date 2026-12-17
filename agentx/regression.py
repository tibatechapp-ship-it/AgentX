"""regression — بوابة الانحدار المعياري (المرحلة 2).

وفق الخطة: «بوابة انحدار آلية تقارن كل تشغيل باللقطة المرجعية وتمنع أي
تراجع يتجاوز عتبة معلنة (1% افتراضياً) قبل الدمج»، ومعيار القبول: «تحجب
دمجاً يجتاز الاختبارات لكنه يخفض معيارياً — وهي الحالة التي لا تلتقطها
اختبارات الوحدات وحدها».

قواعد الحجب:
1. أي عائلة انخفض معدل نجاحها عن اللقطة المرجعية بأكثر من العتبة.
2. أي عائلة كان لها سطر معياري في اللقطة وفقدت سطرها (صفر حالة).
3. أي عائلة مسجلة بلا سطر معياري في التشغيل الحالي.
4. المعدل الإجمالي انخفض عن اللقطة بأكثر من العتبة.
اللقطة تُجمَّد بوضع freeze، والبوابة تقرأها في كل تشغيل regression —
الفشل يعني حجب الدمج (رمز خروج 1).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Tuple

from agentx.reporting import payload_of, payload_sha256, write_report

REPORT_DIR = Path(__file__).resolve().parents[0] / "report"
ROOT = Path(__file__).resolve().parents[1]
REFERENCE_PATH = REPORT_DIR / "reference_benchmark.json"
TOLERANCE_POINTS = 1.0   # العتبة المعلنة في الخطة: 1% افتراضياً


def run_benchmark_clean() -> Dict[str, Any]:
    """تشغيل البنشفارك في عملية نظيفة كاملة.

    العتاد الثابت (مستودع git، مجلدات terminal) مخزّن لكل عملية ويُبدَّل
    بالحل — فالتشغيلان المتتاليان داخل عملية واحدة يفشلان ظلماً. نمط
    المعمارية نفسها في fullcheck: كل مرحلة بعملية مستقلة من نقطة الصفر.
    """
    import subprocess
    import sys
    p = subprocess.run([sys.executable, "-m", "agentx.benchmark"],
                       capture_output=True, text=True, check=False,
                       cwd=ROOT)
    if p.returncode != 0:
        raise RuntimeError("benchmark subprocess failed: "
                           + (p.stdout + p.stderr)[-300:])
    return payload_of(REPORT_DIR / "benchmark_report.json")


def freeze_reference(path: Path = REFERENCE_PATH,
                     verbose: bool = True) -> Dict[str, Any]:
    """تجميد اللقطة المرجعية: سطر معياري لكل عائلة + هاش الحمولة الكاملة.

    v1.2.0 C7: المسار قابل للحقن — الاختبارات تجمّد في ملف مؤقت فلا
    يعيد selftest تدوير المرجع الحقيقي أبداً (كان يعيد، فتفقد بوابة
    الانحدار في fullcheck معناها بنيوياً لأنها تقارن بلقطة عمرها ثوانٍ).
    """
    bench = run_benchmark_clean()
    ref = {
        "tolerance_points": TOLERANCE_POINTS,
        "overall": bench["overall"],
        "per_family": {line["family"]: {"pass": line["pass"],
                                        "total": line["total"],
                                        "pass_rate": line["pass_rate"]}
                       for line in bench["per_family"]},
        "families_with_line": bench["families_with_line"],
        "benchmark_sha256": payload_sha256(bench),
    }
    write_report(path, "benchmark_reference", ref,
                 meta={"command": "python3 main.py freeze — يجب إعادة "
                                  "التجميد الصريح عند أي توسعة مقصودة "
                                  "للمعيار"})
    if verbose:
        print(f"reference frozen -> {Path(path).name}: "
              f"{ref['families_with_line']} family lines, "
              f"overall {ref['overall']['pass']}/{ref['overall']['total']} "
              f"({ref['overall']['pass_rate']}%)")
    return ref


def compare(reference: Dict[str, Any], current: Dict[str, Any],
            tolerance: float = TOLERANCE_POINTS) -> Tuple[bool, List[dict]]:
    """المقارنة النقية (قابلة للاختبار بلا ملفات): تُرجع (محوَب؟، فروق)."""
    diffs: List[dict] = []
    ref_fams: Dict[str, dict] = reference.get("per_family", {})
    cur_fams = {line["family"]: line for line in current["per_family"]}
    for fam in sorted(set(ref_fams) | set(cur_fams)):
        ref = ref_fams.get(fam)
        cur = cur_fams.get(fam)
        ref_rate = ref["pass_rate"] if ref else None
        cur_rate = cur["pass_rate"] if cur else None
        if cur is None:
            diffs.append({"family": fam, "kind": "line_lost",
                          "ref": ref_rate, "current": None})
            continue
        if ref is None:
            diffs.append({"family": fam, "kind": "line_added",
                          "ref": None, "current": cur_rate})
            continue
        if cur_rate < ref_rate - tolerance:
            diffs.append({"family": fam, "kind": "rate_drop",
                          "ref": ref_rate, "current": cur_rate})
    missing_lines = current.get("families_without_line") or []
    for fam in missing_lines:
        diffs.append({"family": fam, "kind": "no_benchmark_line",
                      "ref": "registered", "current": None})
    ref_overall = reference.get("overall", {})
    cur_overall = current.get("overall", {})
    if (ref_overall and cur_overall
            and cur_overall["pass_rate"]
            < ref_overall["pass_rate"] - tolerance):
        diffs.append({"family": "(overall)", "kind": "overall_drop",
                      "ref": ref_overall["pass_rate"],
                      "current": cur_overall["pass_rate"]})
    return bool(diffs), diffs


def regression_gate(reference_path: Path = REFERENCE_PATH,
                    verbose: bool = True) -> Dict[str, Any]:
    """تشغيل البنشفارك والمقارنة باللقطة — التقرير يوثق كل فرق وقراره.

    v1.2.0 C7: مسار اللقطة قابل للحقن للاختبار بملف مؤقت؛ الافتراضي هو
    المرجع المجمد الحقيقي الذي لا يلمسه selftest بعد الإصلاح.
    """
    current = run_benchmark_clean()
    try:
        ref_env = payload_of(reference_path)
        reference = ref_env
        missing = False
    except Exception as exc:  # noqa: BLE001 — لقطة مفقودة = حجب بلا مجاملة
        reference = {}
        missing = True
        error = str(exc)[:160]
    if missing:
        blocked, diffs = True, [{"family": "(all)",
                                 "kind": "missing_reference",
                                 "ref": None, "current": error}]
    else:
        blocked, diffs = compare(reference, current)
    payload = {
        "gate": "regression",
        "tolerance_points": TOLERANCE_POINTS,
        "blocked": blocked,
        "diffs": diffs,
        "reference_sha256": reference.get("benchmark_sha256"),
        "current_overall": current["overall"],
    }
    write_report(REPORT_DIR / "regression_report.json", "regression_gate",
                 payload, meta={"rule": "any metric regression beyond the "
                                        "declared tolerance blocks merge "
                                        "even if unit tests pass"})
    if verbose:
        if blocked:
            print("=== regression gate: BLOCKED ===")
            for d in diffs:
                print(f"- {d['family']}: {d['kind']} "
                      f"ref={d['ref']} current={d['current']}")
        else:
            print(f"=== regression gate: GREEN === "
                  f"overall {payload['current_overall']['pass']}/"
                  f"{payload['current_overall']['total']} "
                  f"(tolerance {TOLERANCE_POINTS}%)")
        print("report -> agentx/report/regression_report.json")
    return payload


def main() -> int:
    return 1 if regression_gate()["blocked"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
