"""dsl — لغة تعريف عائلات قواعدية بالمواصفة (agentx-family-spec/1).

إضافة عائلة تحويلية بسيطة بلا ملف بايثون: مواصفة JSON تشرح (الاسم،
الكلمات المفتاحية ثنائية اللغة، مفتاح الإدخال ونوعه، سلسلة عمليات حتمية،
مفتاح الإجابة). العمليات المتاحة مقفلة ومعرفة هنا، وكل عائلة من المواصفة
تحمل قاعدة مسقط وقاعدة حتمية مثله يدوي المكتوبين.

العمليات (الكل حتمي): lines / nonempty / unique / lower / upper /
count / sum / sort. السلسلة تطبق بالترتيب والناتج رقم أو قائمة موثقة.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List

from agentx.core.contracts import Family, Plan, Rule, Schema

SPEC_SCHEMA = "agentx-family-spec/1"

_OPS: Dict[str, Callable[[Any], Any]] = {
    "lines": lambda v: str(v).splitlines(),
    "nonempty": lambda v: [x for x in v if str(x).strip()],
    "unique": lambda v: sorted({str(x) for x in v}),
    "lower": lambda v: [str(x).lower() for x in v],
    "upper": lambda v: [str(x).upper() for x in v],
    "count": lambda v: len(v),
    "sum": lambda v: sum(v),
    "sort": lambda v: sorted(v),
}

_INPUT_TYPES = {"str": str, "list": list, "dict": dict}

# تدفق الأنواع عبر السلسلة: كل عملية تستهلك نوعاً محدداً وتنتج نوعاً محدداً —
# سلسلة غير متسقة (مثل sum بعد lines) ترفض في التحقق لا تفشل وقت التشغيل.
_CONSUMES = {"lines": "str", "nonempty": "list", "unique": "list",
             "lower": "list", "upper": "list", "sort": "list",
             "count": "list", "sum": "list"}
_PRODUCES = {"lines": "list", "nonempty": "list", "unique": "list",
             "lower": "list", "upper": "list", "sort": "list",
             "count": "int", "sum": "int"}


def validate_spec(spec: dict) -> list:
    """يعيد قائمة أخطاء المواصفة (فارغة = صالحة) — لا يبني شيئاً صامتاً."""
    errs: List[str] = []
    if spec.get("schema") != SPEC_SCHEMA:
        errs.append(f"schema must be {SPEC_SCHEMA}")
    if not spec.get("name"):
        errs.append("name required")
    kws = spec.get("keywords") or {}
    if not (isinstance(kws, dict) and (kws.get("en") or kws.get("ar"))):
        errs.append("keywords need en or ar lists")
    inp = spec.get("input") or {}
    if inp.get("type") not in _INPUT_TYPES:
        errs.append(f"input.type must be one of {sorted(_INPUT_TYPES)}")
    pipe = spec.get("pipeline") or []
    if not isinstance(pipe, list) or not pipe:
        errs.append("pipeline must be a non-empty list")
    state = inp.get("type")
    for op in pipe:
        if op not in _OPS:
            errs.append(f"unknown op: {op}")
            continue
        if state is not None and _CONSUMES[op] != state:
            errs.append(f"op '{op}' expects {_CONSUMES[op]} "
                        f"but pipeline state is {state}")
            state = None   # لا نكدّس أخطاء متتالية من نفس الخلل
            continue
        state = _PRODUCES[op]
    if not spec.get("answer_key"):
        errs.append("answer_key required")
    return errs


def family_from_spec(spec: dict) -> Family:
    """يبني عائلة من مواصفة صالحة؛ المواصفة الخاطئة ترفض صراحة."""
    errs = validate_spec(spec)
    if errs:
        raise ValueError("invalid family spec: " + "; ".join(errs))

    name = str(spec["name"])
    title = str(spec.get("title") or name)
    keywords = (tuple(spec["keywords"].get("en") or [])
                + tuple(spec["keywords"].get("ar") or []))
    key = str(spec["input"]["key"])
    typ = _INPUT_TYPES[spec["input"]["type"]]
    pipeline: List[str] = list(spec["pipeline"])
    answer_key = str(spec["answer_key"])

    class SpecFamily(Family):
        pass

    def shape_hint(self, data) -> bool:
        return isinstance(data, dict) and isinstance(data.get(key), typ)

    def step(ctx, art) -> None:
        value = ctx.data[key]
        for op in pipeline:
            value = _OPS[op](value)
        art.answer = {answer_key: value,
                      "spec": {"pipeline": pipeline, "input_key": key}}
        art.ok = True
        ctx.add_fact(f"{answer_key}_computed", True,
                     source=f"family:{name}:dsl")

    def install(self) -> None:
        self.rules = [
            Rule("DSL-0", name,
                 "مواصفة معلنة → عمليات حتمية مقفلة بالترتيب المكتوب.",
                 lambda c: self.shape_hint(c.data),
                 lambda c: c.add_fact(
                     "spec_pipeline", pipeline,
                     source=f"rule:{name}:DSL-0")),
        ]
        self.schemas = [Schema(f"DSL-{name.upper()}", title,
                               priority=1.0,
                               applicable=lambda c: self.shape_hint(c.data),
                               build=lambda c: Plan(title,
                                                    f"DSL-{name.upper()}",
                                                    self.name, [step]))]

    attrs = {
        "name": name,
        "title": title,
        "description": (f"Spec-driven family from {SPEC_SCHEMA}: "
                        f"pipeline={pipeline} over input '{key}'."),
        "keywords": keywords,
        "shape_hint": shape_hint,
        "install": install,
    }
    return type("Spec_" + name, (Family,), attrs)()
