"""schema_copy — تحويل مخطط بيانات بقواعد معلنة (إعادة تسمية/نوع/حذف).

الترتيب محفوظ كالترتيب الأصلي، وقواعد التحويل (renames/type_map/drop)
تُطبق بالأولوية المعلنة: الحذف أولاً، ثم إعادة التسمية، ثم تحويل النوع.
كل حقل يتحول بمدخلات مسندة فقط — حقل بلا قاعدة يبقى كما هو ولا يُخترع له اسم.
"""
from __future__ import annotations

from agentx.core.contracts import Family, Plan, Rule, Schema


class SchemaCopyFamily(Family):
    name = "schema_copy"
    title = "تحويل مخططات البيانات"
    description = ("Deterministic schema transformation with declared "
                   "rules: drop first, then rename, then type-map; field "
                   "order preserved; fields without a rule pass through "
                   "unchanged (nothing invented).")
    keywords = ("transform the schema", "transform this schema",
                "rename fields", "rename the fields", "copy the schema",
                "map the schema", "field mapping", "new schema",
                "حوّل المخطط", "أعد تسمية الحقول", "انسخ المخطط",
                "مخطط البيانات الجديد", "مخطط جديد", "حوّل الحقول")

    def shape_hint(self, data) -> bool:
        if not isinstance(data, dict):
            return False
        schema = data.get("schema")
        if not isinstance(schema, dict):
            return False
        fields = schema.get("fields")
        return (isinstance(fields, list) and len(fields) > 0
                and all(isinstance(f, dict) and "name" in f
                        for f in fields))

    def install(self):
        self.rules = self._build_rules()
        self.schemas = [Schema("SC-TRANS", "تحويل مخطط بقواعد معلنة",
                               priority=1.0,
                               applicable=self._applicable,
                               build=self._build)]

    def _build_rules(self):
        R = []
        cond = lambda c: self.shape_hint(c.data)  # noqa: E731

        R.append(Rule(
            "SC-0", "schema_copy",
            "مخطط + قواعد معلنة → تحويل بالأولوية (حذف ثم تسمية ثم نوع) "
            "مع حفظ الترتيب الأصلي.",
            cond,
            lambda c: c.add_fact("transform_priority",
                                 "drop_then_rename_then_type",
                                 source=f"rule:{self.name}:SC-0")))

        R.append(Rule(
            "SC-1", "schema_copy",
            "الحقل بلا قاعدة تحويل يبقى كما هو بالاسم والنوع — لا اسمرار "
            "ولا اسم مخترع.",
            cond,
            lambda c: c.add_fact("passthrough_fields", True,
                                 source=f"rule:{self.name}:SC-1")))
        return R

    def _applicable(self, ctx) -> bool:
        return self.shape_hint(ctx.data)

    def _build(self, ctx) -> Plan:
        return Plan("تحويل المخطط", "SC-TRANS", self.name, steps=[self._step])

    def _step(self, ctx, art) -> None:
        d = ctx.data
        fields = d["schema"]["fields"]
        renames: dict = d.get("renames") or {}
        type_map: dict = d.get("type_map") or {}
        drop: set = set(d.get("drop") or [])
        out: list = []
        dropped: list = []
        renamed = 0
        retyped = 0
        for f in fields:
            name = str(f["name"])
            if name in drop:
                dropped.append(name)
                continue
            new_name = str(renames.get(name, name))
            new_type = str(type_map.get(str(f.get("type", "")),
                                        f.get("type", "")))
            renamed += new_name != name
            retyped += new_type != f.get("type", "")
            out.append({"name": new_name, "type": new_type})
        art.answer = {
            "fields": out,
            "dropped": dropped,
            "renamed_count": renamed,
            "retyped_count": retyped,
            "rule_order": "drop_then_rename_then_type",
        }
        art.ok = True
        ctx.add_fact("schema_in_fields", len(fields),
                     source=f"family:{self.name}:data")
        ctx.add_fact("schema_out_fields", len(out),
                     source=f"family:{self.name}:derived")
