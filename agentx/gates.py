"""gates — بوابة الحتمية القابلة لإعادة الاستخدام (المهمة 3 من خطة البناء).

العقد: مجموعة مرجعية تُشغَّل مرتين بحالة نظيفة، وتُقارن الحمولتان بعد
نزع المفاتيح المتطايرة (أزمنة قياس) بالصيغة القانونية الموحدة — التطابق
التام يثبت الحتمية، وأي فرق يفشل البوابة بسبب موثق بالهاشين.

المفاتيح المتطايرة تعيش في التقارير كأزمنة قياس فقط (engine_ms، ms،
avg_ms، elapsed) — قرار الحل نفسه (نجاح/فشل/عائلة/مخطط/أدلة) لا يحتويها.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, List

from agentx.reporting import payload_of, payload_sha256, write_report

VOLATILE_KEYS = {
    # ساعات القياس المعلنة — قرار الحل لا يسكن فيها أبداً
    "engine_ms", "ms", "avg_ms", "elapsed", "created_utc", "duration_ms",
    "avg_ms_per_solve", "time_s", "total_time_s", "uptime_s",
}

REPORT_DIR = Path(__file__).resolve().parents[0] / "report"


def strip_volatile(obj: Any) -> Any:
    """نزع تلقائي وعميق لمفاتيح القياس الزمني من كل مستويات الشجرة."""
    if isinstance(obj, dict):
        return {k: strip_volatile(v) for k, v in sorted(obj.items())
                if k not in VOLATILE_KEYS}
    if isinstance(obj, (list, tuple)):
        return [strip_volatile(v) for v in obj]
    return obj


def determinism_gate(run_once: Callable[[], Dict[str, Any]], label: str,
                     meta: Dict[str, Any] = None) -> Dict[str, Any]:
    """تشغيل مرجعي مرتين → مقارنة قانونية → تقرير موثق بالهاشين.

    run_once يجب أن يبني حالته بنفسه (محرك وذاكرة جديدان) — البوابة لا
    تعرف شيئاً عن داخلها، فتصلح لأي مجموعة مرجعية: eval، هجين، حرّ.
    """
    a = strip_volatile(run_once())
    b = strip_volatile(run_once())
    sha_a, sha_b = payload_sha256(a), payload_sha256(b)
    matched = sha_a == sha_b
    diff_keys: List[str] = []
    if not matched:
        diff_keys = _diff_paths(a, b, limit=8)
    return {
        "gate": "determinism",
        "label": label,
        "runs": 2,
        "matched": matched,
        "sha_run1": sha_a,
        "sha_run2": sha_b,
        "diff_paths": diff_keys,
    }


def _diff_paths(a: Any, b: Any, prefix: str = "",
                limit: int = 8) -> List[str]:
    """أول المسارات المختلفة — تشخيص سريع عند الفشل."""
    out: List[str] = []
    if len(out) >= limit:
        return out
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if len(out) >= limit:
                break
            if k not in a or k not in b:
                out.append(f"{prefix}.{k}: missing-side")
            else:
                out.extend(_diff_paths(a[k], b[k], f"{prefix}.{k}", limit))
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append(f"{prefix}: length {len(a)} != {len(b)}")
        for i, (x, y) in enumerate(zip(a, b)):
            if len(out) >= limit:
                break
            out.extend(_diff_paths(x, y, f"{prefix}[{i}]", limit))
    elif a != b:
        out.append(f"{prefix}: {str(a)[:60]!r} != {str(b)[:60]!r}")
    return out


def run_determinism_report(label: str, run_once: Callable[[], Dict],
                           meta: Dict = None) -> Dict[str, Any]:
    """البوابة + كتابة التقرير بغلاف موحد — أمر التشغيل القياسي."""
    result = determinism_gate(run_once, label, meta)
    write_report(REPORT_DIR / "determinism_report.json", "determinism_gate",
                 result, meta={"standard": "two clean runs, canonical "
                                          "comparison after volatile "
                                          "stripping"})
    return result


def subprocess_determinism(label: str, args: List[str],
                           report_names: List[str],
                           runs: int = 2) -> Dict[str, Any]:
    """بوابة الحتمية عبر عمليات نظيفة كاملة — للمجموعات ذات عتاد محلي
    بالعملية (مستودع git، مجلد terminal): كل تكرار عملية جديدة من نقطة
    الصفر، فتُقارن الحالة النظيفة بالحالة النظيفة — وهو نمط المعمارية
    نفسها في fullcheck (كل مرحلة بعملية مستقلة)."""
    import subprocess
    import sys

    shas: List[str] = []
    failed = ""
    for _ in range(runs):
        p = subprocess.run([sys.executable, *args], capture_output=True,
                           text=True, check=False)
        if p.returncode != 0:
            failed = (p.stdout + p.stderr)[-300:]
            break
        payload = {name: payload_of(REPORT_DIR / name)
                   for name in report_names}
        shas.append(payload_sha256(strip_volatile(payload)))
    matched = (not failed) and len(set(shas)) == 1
    return {
        "gate": "determinism",
        "label": label,
        "runs": runs,
        "mode": "subprocess_clean",
        "matched": matched,
        "sha_run1": shas[0] if shas else "",
        "sha_run2": shas[1] if len(shas) > 1 else "",
        "stage_failure": failed,
    }


def run_subprocess_determinism_report(label: str, args: List[str],
                                      report_names: List[str]) -> Dict:
    """بوابة العمليات النظيفة + كتابة التقرير بغلاف موحد."""
    result = subprocess_determinism(label, args, report_names)
    write_report(REPORT_DIR / "determinism_report.json", "determinism_gate",
                 result, meta={"standard": "two clean subprocess runs "
                                          "(process-local fixtures reset), "
                                          "canonical comparison after "
                                          "volatile stripping"})
    return result


def dump_canonical(obj: Any) -> str:
    return json.dumps(strip_volatile(obj), ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), default=str)
