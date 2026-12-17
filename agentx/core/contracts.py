"""Core contracts and interfaces — the ONLY extension surface.

Adding a capability = write a Family module (rules + schemas) and register
it in families/__init__.py. engine.py never changes for new capabilities
(proved by a hash test in tests/test_engine.py).
"""
from __future__ import annotations

import abc
import json
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

CTX = Any


# ---------------------------------------------------------------- primitives

@dataclass
class Artifact:
    """Result of executing a plan."""
    ok: bool = False
    answer: Any = None                # JSON-able machine-readable answer
    output: str = ""                  # raw stdout of generated code / analysis
    code: str = ""                    # generated code / commands
    error: str = ""
    detail: Dict[str, Any] = field(default_factory=dict)


class FactLedger:
    """Anti-hallucination ledger: every fact carries provenance.

    A fact without a source is REJECTED; the engine attaches the ledger's
    provenance to every successful answer as its evidence trail. Facts may
    only come from: task text, structured data, rule derivations (labeled),
    or executed code / tool output.
    """

    def __init__(self) -> None:
        self._facts: Dict[str, Dict[str, Any]] = {}

    def add(self, key: str, value: Any, source: str,
            evidence: Optional[str] = None) -> None:
        if not source:
            raise ValueError(f"fact '{key}' rejected: provenance required")
        prev = self._facts.get(key)
        if (prev is not None and isinstance(prev["value"], list)
                and isinstance(value, list)):
            merged = list(dict.fromkeys(prev["value"] + value))
            self._facts[key] = {"value": merged, "source": prev["source"],
                                "evidence": prev["evidence"]}
            return
        self._facts[key] = {"value": value, "source": source,
                            "evidence": evidence}

    def get(self, key: str, default: Any = None) -> Any:
        f = self._facts.get(key)
        return f["value"] if f is not None else default

    def __getitem__(self, key: str) -> Any:
        f = self._facts.get(key)
        if f is None:
            raise KeyError(key)
        return f["value"]

    def provenance(self) -> List[Dict[str, str]]:
        return [{"fact": k, "source": v["source"],
                 "evidence": v["evidence"] or ""}
                for k, v in sorted(self._facts.items())]

    def __contains__(self, key: str) -> bool:
        return key in self._facts

    def __iter__(self):
        return iter(self._facts)


def parse_answer_line(output: str) -> Any:
    """Extract the final parseable 'ANSWER: <json>' line produced by code."""
    result = None
    for line in (output or "").splitlines():
        s = line.strip()
        if s.startswith("ANSWER:"):
            try:
                result = json.loads(s[len("ANSWER:"):].strip())
            except Exception:
                continue
    return result


def payload(obj: Any) -> str:
    """JSON payload safe to embed inside r'''...''' code templates.

    Apostrophes become the JSON escape \\u0027 so the payload can never
    terminate the enclosing raw triple-quoted string; json.loads restores
    them transparently on the generated side.
    """
    return json.dumps(obj, default=str).replace("'", "\\u0027")


def render(template: str, **kw: str) -> str:
    """Replace @@KEY@@ tokens in a code template."""
    out = template
    for key, value in kw.items():
        out = out.replace("@@" + key + "@@", value)
    return out


@dataclass
class Rule:
    """A logical rule: condition -> effect (adds facts / derives strategy)."""
    id: str
    domain: str                       # 'logic' | 'math' | 'programming' | family
    statement: str                    # human-readable rule text
    condition: Callable[[CTX], bool]
    effect: Callable[[CTX], None]


class Plan:
    """Ordered sequence of steps produced by a schema."""

    def __init__(self, name: str, schema_id: str, family: str,
                 steps: List[Callable]):
        self.name = name
        self.schema_id = schema_id
        self.family = family
        self.steps = steps

    def execute(self, ctx: CTX) -> Artifact:
        art = Artifact()
        art.detail["plan"] = self.name
        for step in self.steps:
            try:
                step(ctx, art)
            except Exception as exc:  # noqa: BLE001 — engine stays generic
                art.ok = False
                art.error = (f"step '{getattr(step, '__name__', '?')}' "
                             f"failed: {exc}")
                ctx.log(f"[plan:{self.name}] {art.error}")
                return art
        return art


class CompositePlan(Plan):
    """Chains the first plan of each family, ordered by goal appearance.

    Stage answers are merged into context facts (chain_<key> and <key>) so
    downstream families can consume upstream results.
    """

    def __init__(self, families: List["Family"], name: str = "composite"):
        super().__init__(name=name, schema_id="composite",
                         family="composite", steps=[])
        self.families = families

    def execute(self, ctx: CTX) -> Artifact:
        art = Artifact()
        art.detail["composite"] = [f.name for f in self.families]
        chain: Dict[str, Any] = {}
        for fam in self.families:
            fam.apply_rules(ctx)
            plans = fam.plans(ctx)
            if not plans:
                art.error = f"composite stage '{fam.name}' produced no plan"
                ctx.log(art.error)
                return art
            sub = plans[0].execute(ctx)
            art.code += (sub.code or "") + "\n"
            art.output += (sub.output or "")
            if not sub.ok:
                art.error = (f"composite stage '{fam.name}' failed: "
                             f"{sub.error or 'unverified'}")
                ctx.log(art.error)
                return art
            chain[fam.name] = sub.answer
            if isinstance(sub.answer, dict):
                for k, v in sub.answer.items():
                    ctx.add_fact(f"chain_{k}", v,
                                 source=f"composite:{fam.name}")
                    ctx.add_fact(k, v, source=f"composite:{fam.name}")
        art.answer = chain
        art.ok = True
        return art


@dataclass
class Schema:
    """A plan template: applicable(ctx) -> build(ctx) -> Plan."""
    id: str
    name: str
    priority: float = 1.0
    applicable: Callable[[CTX], bool] = None
    build: Callable[[CTX], Plan] = None

    def __post_init__(self):
        if self.applicable is None:
            self.applicable = lambda ctx: True


class Family(abc.ABC):
    """One capability: bilingual keywords + rules + schemas."""

    name: str = ""
    title: str = ""
    description: str = ""
    keywords: tuple = ()

    def __init__(self):
        self.rules: List[Rule] = []
        self.schemas: List[Schema] = []
        self.install()

    @abc.abstractmethod
    def install(self) -> None: ...

    def shape_hint(self, data) -> bool:
        """Structured-input signature of this family."""
        return False

    # ------------------------------------------------------------ matching
    def match(self, ctx: CTX) -> float:
        t = ctx.text.lower()
        hits, positions = 0, {}
        for kw in self.keywords:
            pos = t.find(kw.lower())
            if pos >= 0:
                hits += 1
                positions[kw] = pos
        if self.shape_hint(ctx.data):
            hits += 2
        ctx.note_family_hit(self.name, list(positions), None, positions)
        return min(1.0, 0.22 * hits)

    # ------------------------------------------------------- rules / plans
    def apply_rules(self, ctx: CTX) -> None:
        for rule in self.rules:
            if rule.id in ctx.fired:
                continue
            try:
                if rule.condition(ctx):
                    ctx.log(f"[rule:{rule.id}] {rule.statement[:72]}")
                    rule.effect(ctx)
                    ctx.fired.add(rule.id)
            except Exception as exc:  # noqa: BLE001
                ctx.log(f"[rule:{rule.id}] error: {exc}")

    def plans(self, ctx: CTX) -> List[Plan]:
        """Applicable plans, ordered by static priority x memory prior.

        One broken schema build never kills the whole solve.
        """
        cands = []
        for s in self.schemas:
            try:
                ok = bool(s.applicable(ctx))
            except Exception as exc:  # noqa: BLE001 — يُسجَّل لا يُبتلع (C5)
                ctx.log(f"[schema:{s.id}] applicable check failed: {exc}")
                ok = False
            if not ok:
                continue
            prior = ctx.memory.schema_prior(self.name, s.id)
            cands.append((s.priority * (0.4 + prior), s))
        cands.sort(key=lambda t: -t[0])
        out: List[Plan] = []
        for _, s in cands:
            try:
                out.append(s.build(ctx))
            except Exception as exc:  # noqa: BLE001
                ctx.log(f"[schema:{s.id}] build failed: {exc}")
        return out


class FamilyRegistry:
    """Composition root: the single extension point of the engine."""

    def __init__(self) -> None:
        self.families: List[Family] = []

    def register(self, fam: Family) -> "FamilyRegistry":
        self.families.append(fam)
        return self

    def rank(self, ctx: CTX):
        return sorted(((f, f.match(ctx)) for f in self.families),
                      key=lambda t: -t[1])
