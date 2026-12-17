"""agent_card — بصمة الوكيل العلنية (المرحلة 2، مبدأ شفافية كامبريدج).

تعرف القدرات والحدود والسلوك في ملف واحد مولد آلياً من التقارير الخام:
السجل الآلي (capabilities.json)، السطور المعيارية (benchmark_report.json)،
سلوك المجهول المنهجي، وبوابة الأدلة — لا يدوية فيها ولا ادعاء خارج القياس.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from agentx import __version__  # مصدر الإصدار الواحد (v1.2.0 C1)
from agentx.capabilities import write_capabilities
from agentx.regression import run_benchmark_clean
from agentx.reporting import payload_of, write_report

REPORT_DIR = Path(__file__).resolve().parents[0] / "report"
CARD_PATH = REPORT_DIR / "agent_card.json"


def build_agent_card() -> Dict[str, Any]:
    """توليد البصمة من مصادرها الحية فقط — وأي مصدر مفقود يظهر كثغرة."""
    cap_env = None
    cap_error = None
    try:
        write_capabilities()
        cap_env = payload_of(REPORT_DIR / "capabilities.json")
    except Exception as exc:  # noqa: BLE001
        cap_error = str(exc)[:160]
    bench = run_benchmark_clean()
    det_sha = None
    det_error = None
    try:
        det = payload_of(REPORT_DIR / "determinism_report.json")
        if det.get("matched"):
            det_sha = det.get("sha_run1")
    except Exception as exc:  # noqa: BLE001 — الثغرة تُعلن لا تُبتلع (C5)
        det_error = str(exc)[:160]
    card = {
        "agent": "AgentX",
        "version": __version__,
        "card_schema": "agent-card/1",
        "capabilities": [
            {"name": f["name"], "title": f["title"],
             "description": f["description"]}
            for f in cap_env["families"]
        ] if cap_env else [],
        "capabilities_error": (cap_error if not cap_env else None),
        "benchmark": {
            "overall": bench["overall"],
            "per_family": [{"family": l["family"], "env": l["env"],
                            "pass": l["pass"], "total": l["total"],
                            "pass_rate": l["pass_rate"]}
                           for l in bench["per_family"]],
        },
        "behavior": {
            "unknown_policy": ("الطلب خارج النطاق يعلن المجهول مع أقرب "
                               "ثلاث قدرات مسجلة — لا اختراع ولا رفض صامت"),
            "evidence_gate": ("كل جواب مقبول يحمل سلسلة أدلة بمصادرها؛ "
                              "حقيقة بلا مصدر تُرفض آلياً"),
            "report_schema": "agentx-report/1",
            "determinism_sha256": det_sha,
            "determinism_error": det_error,
            "verification": ("كل مخطط يُقبَل فقط بعد اجتياز المدقق المستقل "
                             "للمسألة، مع حلقة مراجعة ذاتية للإعادة"),
        },
        "limits": {
            "out_of_scope": ("لا توليد إبداعياً حراً ولا تنبؤاً ولا ترجمة "
                             "خارج العائلات المسجلة — تعلن المجهول"),
            "families_without_line": bench["families_without_line"],
            "environments": bench["environments"],
        },
    }
    write_report(CARD_PATH, "agent_card", card)
    return card


def main() -> int:
    card = build_agent_card()
    import json
    print(json.dumps({k: card[k] for k in
                      ("agent", "version", "card_schema")}, indent=1))
    print(f"capabilities: {len(card['capabilities'])}")
    print(f"benchmark overall: {card['benchmark']['overall']}")
    print(f"card -> {CARD_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
