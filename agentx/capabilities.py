"""capabilities — سجل القدرات الآلي وبوابته (المهمة 2 من خطة البناء).

السجل يولد من الكود آلياً لا يدوياً: كل عائلة في DEFAULT_FAMILY_CLASSES
تدخل سجل capabilities.json ببياناتها وهاش ملف مصدرها، وكل ملف جديد في
agentx/families/ يعرّف عائلة (Family subclass) دون تسجيل في
families/__init__.py يفشل البوابة فشلاً نظيفاً — التوسعة تعني تسجيلاً
ولا تعني قدرة صامتة خارج السجل.
"""
from __future__ import annotations

import hashlib
import importlib
import inspect
import pkgutil
from pathlib import Path
from typing import Any, Dict, List, Tuple

from agentx.core.contracts import Family

CAPABILITIES_SCHEMA = "agentx-capabilities/1"
FAMILIES_PKG = "agentx.families"


def _module_source_sha256(module) -> str:
    file = getattr(module, "__file__", None)
    if not file or not Path(file).exists():
        return ""
    return hashlib.sha256(Path(file).read_bytes()).hexdigest()


def _family_classes_in_module(module) -> List[type]:
    """كل عائلة معرفة في الملف نفسه (لا الموروثة من ملف آخر)."""
    out = []
    for _, obj in inspect.getmembers(module, inspect.isclass):
        if issubclass(obj, Family) and obj is not Family \
                and obj.__module__ == module.__name__:
            out.append(obj)
    return out


def family_class_names() -> Tuple[Dict[str, type], List[str]]:
    """(الخريطة المسجلة: اسم العائلة → صنفها، قائمة أصناف العائلات المسجلة)."""
    from agentx.families import DEFAULT_FAMILY_CLASSES
    return ({cls.name: cls for cls in DEFAULT_FAMILY_CLASSES},
            list(DEFAULT_FAMILY_CLASSES))


def build_capabilities() -> Dict[str, Any]:
    """بناء السجل من الكود الحي — بلا ملف يدوي واحد."""
    from agentx.families import DEFAULT_FAMILY_CLASSES

    fams = []
    for cls in DEFAULT_FAMILY_CLASSES:
        inst = cls()
        fams.append({
            "name": cls.name,
            "title": cls.title,
            "description": (cls.description or "")[:160],
            "keywords_count": len(cls.keywords),
            "rules_count": len(inst.rules),
            "schemas_count": len(inst.schemas),
            "module": cls.__module__,
            "source_sha256": _module_source_sha256(
                importlib.import_module(cls.__module__)),
        })
    # ملفات العائلات التي تعرّف عائلات دون تسجيل (يجب أن تبقى فارغة)
    unregistered: List[str] = []
    pkg = importlib.import_module(FAMILIES_PKG)
    for m in pkgutil.iter_modules(pkg.__path__):
        mod = importlib.import_module(f"{FAMILIES_PKG}.{m.name}")
        for cls in _family_classes_in_module(mod):
            if cls.name not in {f["name"] for f in fams}:
                unregistered.append(f"{mod.__name__}:{cls.__name__}")
    return {
        "schema": CAPABILITIES_SCHEMA,
        "composition_root": f"{FAMILIES_PKG}.__init__.DEFAULT_FAMILY_CLASSES",
        "families_count": len(fams),
        "families": fams,
        "unregistered_family_modules": unregistered,
    }


def capability_gate(verbose: bool = False) -> Tuple[bool, Dict[str, Any]]:
    """بوابة القدرات: كل عائلة معرفة في families/ مسجلة، والسجل المكتوب
    مطابق لإعادة البناء الحية (لا انزياح يدوي)."""
    from agentx.reporting import read_report
    cap = build_capabilities()
    checks = {
        "no_unregistered": not cap["unregistered_family_modules"],
        "count_at_least_20": cap["families_count"] >= 20,
        "unique_names": (len({f["name"] for f in cap["families"]})
                         == cap["families_count"]),
    }
    live = cap
    try:
        env = read_report(Path(__file__).resolve().parents[0] / "report"
                          / "capabilities.json")
        checks["written_matches_live"] = (env["payload"].get("schema")
                                          == CAPABILITIES_SCHEMA
                                          and env["payload"]["families"]
                                          == live["families"])
    except Exception as exc:  # noqa: BLE001 — غلاف مفقود/تالف = فشل بوابة
        checks["written_matches_live"] = False
        checks["written_error"] = str(exc)[:120]
    ok = all(v is True for v in checks.values())
    if verbose:
        import json
        print(json.dumps({"ok": ok, "checks": checks, "count":
                          cap["families_count"]}, ensure_ascii=False,
                         indent=1))
    return ok, {"capabilities": cap, "checks": checks}


def write_capabilities() -> Dict[str, Any]:
    """توليد السجل وكتابته بغلاف agentx-report/1 — أمر التثبيت الوحيد."""
    from agentx.reporting import write_report
    cap = build_capabilities()
    report_dir = Path(__file__).resolve().parents[0] / "report"
    write_report(report_dir / "capabilities.json", "capabilities", cap,
                 meta={"generator": "agentx.capabilities.build_capabilities"})
    return cap


def main() -> int:
    write_capabilities()
    ok, details = capability_gate(verbose=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
