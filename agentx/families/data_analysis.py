"""data_analysis — إحصاءات وصفية حتمية لبيانات جدولية.

كل عمود رقمي → (عدد/متوسط/أدنى/أقصى) بأرقام مقربة لرقمين عشريين وموثقة،
وكل عمود فئوي → (فريد/الأكثر شيوعاً)؛ الحساب حتمي بنفس المدخل → نفس
الإجابة، والأعمدة غير الرقمية تُلخَّص فئوياً ولا تُسقط صامتاً.
"""
from __future__ import annotations

from statistics import fmean

from agentx.core.contracts import Family, Plan, Rule, Schema


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _num_summary(vals):
    return {"count": len(vals), "mean": round(fmean(vals), 2),
            "min": min(vals), "max": max(vals)}


def _cat_summary(vals):
    counts: dict = {}
    for v in vals:
        counts[str(v)] = counts.get(str(v), 0) + 1
    top = sorted(counts.items(), key=lambda t: (-t[1], t[0]))[0]
    return {"count": len(vals), "unique": len(counts),
            "top_value": top[0], "top_count": top[1]}


class DataAnalysisFamily(Family):
    name = "data_analysis"
    title = "تحليل البيانات الجدولية"
    description = ("Tabular descriptive statistics: per-column numeric "
                   "summaries (count/mean/min/max, rounded to 2 decimals) "
                   "and categorical summaries (unique/top value); fully "
                   "deterministic with documented rounding, no silent "
                   "column drops.")
    keywords = ("data analysis", "statistics", "descriptive stats",
                "average of", "mean of", "median of", "min and max",
                "summarize the table", "column summary",
                "تحليل البيانات", "إحصاءات", "المتوسط", "الوسيط",
                "الانحراف المعياري", "ملخص الجدول", "القيم الحدية",
                "الأدنى والأقصى", "وصف الجدول")

    def shape_hint(self, data) -> bool:
        if not isinstance(data, dict):
            return False
        cols, rows = data.get("columns"), data.get("rows")
        return (isinstance(cols, list) and isinstance(rows, list)
                and len(cols) > 0 and len(rows) > 0
                and all(isinstance(r, list) and len(r) == len(cols)
                        for r in rows))

    def install(self):
        self.rules = self._build_rules()
        self.schemas = [Schema("DA-DESC", "إحصاءات وصفية لكل عمود",
                               priority=1.0,
                               applicable=self._applicable,
                               build=self._build)]

    def _build_rules(self):
        R = []

        def da0(c):
            return self.shape_hint(c.data)

        R.append(Rule(
            "DA-0", "data_analysis",
            "جدول بأعمدة/صفوف → نمط الإحصاءات الوصفية لكل عمود.",
            da0,
            lambda c: c.add_fact("stats_mode", "per_column_descriptive",
                                 source=f"rule:{self.name}:DA-0")))

        R.append(Rule(
            "DA-1", "data_analysis",
            "القيم الرقمية تقرب إلى رقمين عشريين والتقريب معلن في الإجابة، "
            "لا أعداد مخفية.",
            da0,
            lambda c: c.add_fact("rounding", "2_decimals_documented",
                                 source=f"rule:{self.name}:DA-1")))

        R.append(Rule(
            "DA-2", "data_analysis",
            "العمود غير الرقمي يُلخَّص فئوياً (فريد/الأكثر شيوعاً) ولا يُسقط "
            "صامتاً من التحليل.",
            da0,
            lambda c: c.add_fact("non_numeric_policy", "categorical_summary",
                                 source=f"rule:{self.name}:DA-2")))
        return R

    def _applicable(self, ctx) -> bool:
        return self.shape_hint(ctx.data)

    def _build(self, ctx) -> Plan:
        return Plan("إحصاءات وصفية لكل عمود", "DA-DESC", self.name,
                    steps=[self._step])

    def _step(self, ctx, art) -> None:
        cols = list(ctx.data["columns"])
        rows = [list(r) for r in ctx.data["rows"]]
        per_column: dict = {}
        for j, col in enumerate(cols):
            vals = [r[j] for r in rows]
            nums = [v for v in vals if _is_num(v)]
            if len(nums) == len(vals) and vals:
                per_column[str(col)] = _num_summary(nums)
            else:
                per_column[str(col)] = _cat_summary(vals)
        art.answer = {
            "rows": len(rows),
            "columns": len(cols),
            "per_column": per_column,
            "rounding": "2_decimals",
        }
        art.ok = True
        ctx.add_fact("analyzed_rows", len(rows),
                     source=f"family:{self.name}:data")
        ctx.add_fact("analyzed_columns", [str(c) for c in cols],
                     source=f"family:{self.name}:data")
