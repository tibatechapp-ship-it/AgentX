"""reporting — تقارير وخطط مراجعة الأخطاء وإصلاحها.

من قائمة نتائج/أخطاء الفحص: يبني تقريراً منظماً (ملخص، خطة مراجعة، تفاصيل)
مع ترتيب حسب الخطورة وخطوات إصلاح قياسية تنتهي باختبار انحدار لكل إصلاح.
"""
from __future__ import annotations

from agentx.core.contracts import (Family, Plan, Rule, Schema,
                                   parse_answer_line, payload, render)

REPORT_TEMPLATE = r"""
import json
DATA = json.loads(r'''@@DATA@@''')
RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}
fails = list(DATA["failures"])

def sev(f):
    return RANK.get(str(f.get("severity", "medium")).lower(), 2)

fails_sorted = sorted(fails, key=lambda f: (sev(f), str(f.get("component", "")), str(f.get("id"))))
counts = {}
for f in fails:
    s = str(f.get("severity", "medium")).lower()
    counts[s] = counts.get(s, 0) + 1
ACTION = ("اعادة انتاج الخطأ {id} في {comp} -> تحديد السبب الجذري -> "
          "الاصلاح -> اضافة اختبار انحدار -> اعادة تشغيل الاختبارات "
          "والتحقق من النجاح")
review_plan = []
for f in fails_sorted:
    review_plan.append({
        "id": str(f.get("id")),
        "severity": str(f.get("severity", "medium")).lower(),
        "component": str(f.get("component", "")),
        "action": ACTION.format(id=f.get("id"),
                                comp=f.get("component", "المكون")),
    })
lines = ["# " + str(DATA.get("title", "تقرير")), "", "## الملخص", "",
         "اجمالي الاخطاء: %d - " % len(fails)
         + "، ".join("%s: %d" % (kv[0], kv[1])
                     for kv in sorted(counts.items(),
                                      key=lambda kv: RANK.get(kv[0], 2))),
         "", "## خطة مراجعة الاخطاء واصلاحها", ""]
for rp in review_plan:
    lines.append("- [%s] %s (%s): %s"
                 % (rp["severity"], rp["id"], rp["component"], rp["action"]))
lines += ["", "## التفاصيل", ""]
for f in fails_sorted:
    lines.append("- %s [%s] %s: %s"
                 % (f.get("id"), f.get("severity"), f.get("component"),
                    f.get("message", "")))
md = "\n".join(lines)
print("ANSWER: " + json.dumps(
    {"report_md": md, "review_plan": review_plan, "counts": counts,
     "total": len(fails),
     "process": ("تشغيل الاختبارات -> تصنيف حسب الخطورة -> الإصلاح "
                 "بالترتيب -> اختبار انحدار لكل إصلاح -> إعادة التشغيل "
                 "-> التوثيق")},
    ensure_ascii=False))
"""


class ReportingFamily(Family):
    name = "reporting"
    title = "التقارير وخطط المراجعة والإصلاح"
    description = ("تحويل نتائج الفحص إلى تقرير مرتب حسب الخطورة مع خطة "
                   "مراجعة أخطاء قابلة للتنفيذ، وكل خطوة إصلاح تُختَم "
                   "باختبار انحدار وإعادة تشغيل.")
    keywords = ("report", "reporting", "summarize", "summary", "write a report",
                "review the failures", "error review", "fix plan", "review plan",
                "تقرير", "اكتب تقرير", "لخص", "أخطاء الفحص", "مراجعة الأخطاء",
                "خطة مراجعة", "خطة إصلاح", "إصلاح الأخطاء", "راجع الأخطاء")

    def shape_hint(self, data) -> bool:
        return (isinstance(data, dict)
                and isinstance(data.get("failures"), list)
                and len(data["failures"]) > 0)

    # ------------------------------------------------------------- install
    def install(self):
        self.rules = self._build_rules()
        self.schemas = [Schema("RP-GEN", "تقرير + خطة مراجعة وإصلاح",
                               priority=1.0,
                               applicable=self._applicable,
                               build=self._build)]

    def _build_rules(self):
        R = []

        def has_failures(c):
            return self.shape_hint(c.data)

        R.append(Rule(
            "RP-0", "reporting",
            "المدخل نتائج فحص مهيكلة → تقرير مرتب بالخطورة، لا سرد حر.",
            has_failures,
            lambda c: c.add_fact(
                "report_input", {"failures": len(c.data["failures"])},
                source=f"data:{self.name}")))

        R.append(Rule(
            "RP-1", "reporting",
            "ترتيب الإصلاح: critical ثم high ثم medium ثم low — الأشد أولاً.",
            has_failures,
            lambda c: c.add_fact("severity_order",
                                 ["critical", "high", "medium", "low"],
                                 source=f"rule:{self.name}:RP-1")))

        R.append(Rule(
            "RP-2", "reporting",
            "الإصلاح غير مكتمل بلا اختبار انحدار يمنع تكرار الخطأ.",
            has_failures,
            lambda c: c.add_fact("fix_requires_regression_test", True,
                                 source=f"rule:{self.name}:RP-2")))
        return R

    # -------------------------------------------------------------- schema
    def _applicable(self, ctx) -> bool:
        return self.shape_hint(ctx.data)

    def _build(self, ctx) -> Plan:
        return Plan("تقرير نتائج الفحص وخطة الإصلاح", "RP-GEN",
                    self.name, steps=[self._step])

    def _step(self, ctx, art) -> None:
        data = {"failures": ctx.data["failures"],
                "title": ctx.data.get("title", "تقرير نتائج الفحص")}
        code = render(REPORT_TEMPLATE, DATA=payload(data))
        rc, out, err, _path = ctx.run_python(code, timeout=15)
        art.code = code
        ans = parse_answer_line(out)
        if ans is None:
            art.error = (f"report generator produced no ANSWER (rc={rc}): "
                         f"{err[-200:]}")
            return
        art.answer = ans
        art.ok = True
        ctx.add_fact("report_total", ans["total"],
                     source=f"family:{self.name}:code")
