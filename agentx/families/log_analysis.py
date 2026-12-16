"""log_analysis — تحليل حتمي لسجلات بصيغة موثقة.

السطر: "LEVEL component message" والمستوى من {ERROR, WARN, INFO, DEBUG}.
الناتج: عدادات لكل مستوى ولكل مكوّن، وقائمة أخطاء حرفية بمكوّناتها،
وأكثر مكوّن ظهوراً (تعادل → أبجدي). الأسطر المخالفة للصيغة تُعلَن
malformed ولا تُسقط صامتاً.
"""
from __future__ import annotations

from agentx.core.contracts import Family, Plan, Rule, Schema

LEVELS = ("ERROR", "WARN", "INFO", "DEBUG")


class LogAnalysisFamily(Family):
    name = "log_analysis"
    title = "تحليل السجلات"
    description = ("Deterministic log parsing for the documented format "
                   "'LEVEL component message': counts per level and per "
                   "component, verbatim error list, busiest component "
                   "(alphabetical tie-break); malformed lines are reported, "
                   "never silently dropped.")
    keywords = ("analyze the logs", "analyse the logs", "log entries",
                "error count", "log levels", "parse the log", "log report",
                "حلل السجلات", "تحليل السجلات", "عدد الأخطاء",
                "سجلات النظام", "مستويات السجل", "راجع السجل")

    def shape_hint(self, data) -> bool:
        if not isinstance(data, dict):
            return False
        logs = data.get("logs")
        return (isinstance(logs, list) and len(logs) > 0
                and all(isinstance(x, str) for x in logs))

    def install(self):
        self.rules = self._build_rules()
        self.schemas = [Schema("LOG-PARSE", "عدادات وقوائم من السجل",
                               priority=1.0,
                               applicable=self._applicable,
                               build=self._build)]

    def _build_rules(self):
        R = []
        cond = lambda c: self.shape_hint(c.data)  # noqa: E731

        R.append(Rule(
            "LOG-0", "log_analysis",
            "سجلات بصيغة موثقة → عدادات حسب المستوى والمكوّن + قائمة أخطاء "
            "حرفية؛ الصيغة تُعلن ولا تُخمَّن.",
            cond,
            lambda c: c.add_fact("log_format", "LEVEL component message",
                                 source=f"rule:{self.name}:LOG-0")))

        R.append(Rule(
            "LOG-1", "log_analysis",
            "السطر المخالف للصيغة يُعلن في malformed بعدده وتفاصيله — "
            "لا إسقاط صامت يخفي مشكلة.",
            cond,
            lambda c: c.add_fact("malformed_reported", True,
                                 source=f"rule:{self.name}:LOG-1")))
        return R

    def _applicable(self, ctx) -> bool:
        return self.shape_hint(ctx.data)

    def _build(self, ctx) -> Plan:
        return Plan("تحليل سجل", "LOG-PARSE", self.name, steps=[self._step])

    def _step(self, ctx, art) -> None:
        logs = ctx.data["logs"]
        by_level: dict = {lv: 0 for lv in LEVELS}
        by_component: dict = {}
        errors: list = []
        malformed: list = []
        for i, line in enumerate(logs, start=1):
            parts = line.strip().split(" ", 2)
            if len(parts) == 3 and parts[0] in LEVELS:
                level, comp, msg = parts
                by_level[level] += 1
                by_component[comp] = by_component.get(comp, 0) + 1
                if level == "ERROR":
                    errors.append({"line": i, "component": comp,
                                   "message": msg})
            else:
                malformed.append({"line": i, "text": line})
        busiest = (sorted(by_component.items(),
                          key=lambda t: (-t[1], t[0]))[0][0]
                   if by_component else None)
        art.answer = {
            "total_lines": len(logs),
            "by_level": by_level,
            "by_component": dict(sorted(by_component.items())),
            "errors": errors,
            "malformed": malformed,
            "busiest_component": busiest,
        }
        art.ok = True
        ctx.add_fact("log_total_lines", len(logs),
                     source=f"family:{self.name}:data")
        ctx.add_fact("log_levels_seen",
                     [lv for lv in LEVELS if by_level[lv]],
                     source=f"family:{self.name}:data")
