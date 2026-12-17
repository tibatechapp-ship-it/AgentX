"""base_agent — النمط الموحد لأي وكيل ضمن منظومة AgentX.

BaseAgent = واجهة موحدة (اسم/إصدار/قدرات/صحة) تُغلف أي Family قائمة
بلمس صفر للمحرك المقفل، مع فحص صحة حتمي (HealthReport) قابل للتجميع
في تقرير JSON مرتّب قابل للهاش — المدخل الرسمي لوكلاء المنظومة
القادمين (تنسيق متعدد الوكلاء) دون أي وعد بسلوك غير حتمي.

الصحة حتمية: كل فحص دالة نتمية على بنية الكائن نفسها، والتقرير
مفاتيحه مرتبة → نفس الحالة تنتج نفس البايتات دائماً.
"""
from __future__ import annotations

import abc
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Tuple

from agentx import __version__ as VERSION  # مصدر الإصدار الواحد (v1.2.0 C1)

HEALTH_SCHEMA = "agentx-health/1"
STATUSES = ("ok", "degraded", "down")
_STATUS_RANK = {"ok": 0, "degraded": 1, "down": 2}


@dataclass
class CheckResult:
    ok: bool
    detail: str = ""


@dataclass
class HealthReport:
    agent: str
    status: str
    version: str
    checks: Dict[str, CheckResult] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        return {"agent": self.agent, "status": self.status,
                "version": self.version,
                "checks": {k: {"ok": v.ok, "detail": v.detail}
                           for k, v in sorted(self.checks.items())}}


class BaseAgent(abc.ABC):
    """الواجهة الموحدة — أي وكيل جديد في المنظومة يرثها."""

    name: str = "agent"
    version: str = VERSION

    @abc.abstractmethod
    def capabilities(self) -> Tuple[str, ...]:
        """معرفات القدرات التي يقدمها هذا الوكيل."""

    def health_checks(self) -> Dict[str, Tuple[bool, str]]:
        """الفحوص الحتمية القياسية — الأنماط تتجاوزها لتضيف فحوصها."""
        return {}

    def health(self) -> HealthReport:
        checks = {k: CheckResult(ok, detail)
                  for k, (ok, detail)
                  in sorted(self.health_checks().items())}
        failed = sum(1 for c in checks.values() if not c.ok)
        if not failed:
            status = "ok"
        elif failed == len(checks) and checks:
            status = "down"      # كل الفحوص فاشلة — العامل لا يخدم أصلاً
        else:
            status = "degraded"  # فشل جزئي — يخدم بقدرات ناقصة
        return HealthReport(self.name, status, self.version, checks)

    def describe(self) -> Dict[str, Any]:
        return {"name": self.name, "version": self.version,
                "capabilities": list(self.capabilities()),
                "status": self.health().status}


class FamilyAgentAdapter(BaseAgent):
    """مهايئ: أي Family قائمة يصبح وكيلاً بواجهة موحدة وفحص صحة."""

    def __init__(self, family: Any) -> None:
        self._f = family
        self.name = getattr(family, "name", "family")
        self.version = VERSION

    def capabilities(self) -> Tuple[str, ...]:
        return tuple(getattr(s, "id", "?")
                     for s in getattr(self._f, "schemas", []))

    def health_checks(self) -> Dict[str, Tuple[bool, str]]:
        f = self._f
        rules = len(getattr(f, "rules", []) or [])
        schemas = len(getattr(f, "schemas", []) or [])
        keywords = len(getattr(f, "keywords", ()) or ())
        title = bool(getattr(f, "title", ""))
        return {
            "rules_present": (rules > 0, f"rules={rules}"),
            "schemas_present": (schemas > 0, f"schemas={schemas}"),
            "keywords_present": (keywords > 0, f"keywords={keywords}"),
            "title_present": (title, str(getattr(f, "title", ""))[:60]),
        }


class HealthChecker:
    """يجمّع صحة كل الوكلاء في تقرير واحد مرتب قابل للهاش والكتابة."""

    def __init__(self, agents: List[BaseAgent]) -> None:
        self.agents = sorted(agents, key=lambda a: a.name)

    def run(self) -> Dict[str, Any]:
        reports = [a.health().as_dict() for a in self.agents]
        # الإجمالي أسوأ حالة وكلاء (v1.2.0 C2): down يسحب الإجمالي إلى down
        overall = "ok"
        for r in reports:
            if _STATUS_RANK[r["status"]] > _STATUS_RANK[overall]:
                overall = r["status"]
        return {"schema": HEALTH_SCHEMA, "version": VERSION,
                "overall": overall, "agents_count": len(reports),
                "agents": reports}

    def write(self, path: str = "agentx/report/health_report.json") -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.run(), ensure_ascii=False,
                                indent=1, sort_keys=True),
                     encoding="utf-8")
        return p


def build_default_agents(registry: Any = None) -> List[BaseAgent]:
    """كل عائلات السجل الافتراضي كوكلاء بواجهة موحدة."""
    if registry is None:
        from agentx.families import default_registry
        registry = default_registry()
    return [FamilyAgentAdapter(f) for f in registry.families]
