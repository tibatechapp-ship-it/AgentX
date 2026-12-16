"""Planning family — project ordering & scheduling from dependencies.

Rules: DAG-first (or declare CYCLE), earliest starts by forward pass,
critical path governs duration. Deterministic tie-breaks (priority, id).
"""
from __future__ import annotations

from agentx.core.contracts import (Family, Plan, Rule, Schema, parse_answer_line,
                                   payload, render)

PLAN_SCHED = '''
import json, math, heapq, collections
DATA = json.loads(r\'\'\'@@DATA@@\'\'\')
tasks = {t["id"]: t for t in DATA["tasks"]}
dur = {tid: int(t.get("hours", 0)) for tid, t in tasks.items()}
prio = {tid: int(t.get("priority", 0)) for tid, t in tasks.items()}
succ = collections.defaultdict(list)
indeg = {tid: 0 for tid in tasks}
for tid, t in tasks.items():
    for d in t.get("deps", []):
        succ[d].append(tid)
        indeg[tid] += 1
heap = [(-prio[t], t) for t in tasks if indeg[t] == 0]
heapq.heapify(heap)
order, es = [], {t: 0 for t in tasks}
while heap:
    _, tid = heapq.heappop(heap)
    order.append(tid)
    for s in sorted(succ[tid]):
        es[s] = max(es[s], es[tid] + dur[tid])
        indeg[s] -= 1
        if indeg[s] == 0:
            heapq.heappush(heap, (-prio[s], s))
cycle = len(order) != len(tasks)
result = {"cycle": cycle}
if not cycle:
    ef = {t: es[t] + dur[t] for t in tasks}
    finish = max(ef.values())
    ls = {}
    for t in reversed(order):
        ss = succ[t]
        ls[t] = (min(ls[s] for s in ss) - dur[t]) if ss else (finish - dur[t])
    critical = sorted(t for t in tasks if ls[t] - es[t] == 0)
    cap = int(DATA.get("capacity_hours_per_day") or 8)
    result.update({
        "order": order,
        "earliest_start": es,
        "earliest_finish": ef,
        "critical_path": critical,
        "total_hours": sum(dur.values()),
        "finish_hours": finish,
        "days": math.ceil(finish / cap) if cap > 0 else None,
        "method": "Kahn بترتيب (الأولوية ثم المعرف)؛ أقرب بدء بمرور أمامي؛ "
                  "المسار الحرج بمرور خلفي (slack = 0)",
    })
print("ANSWER: " + json.dumps(result, ensure_ascii=False))
'''


class PlanningFamily(Family):
    name = "planning"
    title = "ترتيب المشاريع والتخطيط"
    description = ("Project planning: decompose into a dependency DAG, "
                   "schedule earliest starts, find the critical path and "
                   "duration; deterministic tie-breaks; CYCLE is declared, "
                   "never silently broken.")
    keywords = ("plan", "schedule", "critical path", "milestone",
                "dependencies", "execution order", "organize the project",
                "خطط تنفيذ", "خطة تنفيذ", "جدولة المهام", "مسار حرج",
                "ترتيب المهام", "التبعيات", "مهام المشروع", "تنظيم المشروع")

    def install(self):
        self.rules = self._build_rules()
        self.schemas = [
            Schema("PLAN-CRITICAL", "DAG schedule + critical path + duration",
                   applicable=lambda c: self.shape_hint(c.data or {}),
                   build=self._build_sched),
        ]

    def shape_hint(self, data):
        return (isinstance(data, dict)
                and isinstance(data.get("tasks"), list)
                and len(data["tasks"]) > 0
                and all(isinstance(t, dict) and "id" in t for t in data["tasks"]))

    def _build_rules(self):
        R = []

        def pl0_eff(ctx):
            ctx.add_fact("plan_mode", "dag_critical_path", source="rule:PL-0")
            ctx.add_fact("tie_break", "priority_then_id", source="rule:PL-0")

        R.append(Rule("PL-0", "planning",
                      "هدف التخطيط من النص/البيانات → نمط جدولة DAG.",
                      lambda c: bool(c.facts.get("goal_plan"))
                      or self.shape_hint(c.data), pl0_eff))

        R.append(Rule("PL-1", "planning",
                      "التبعيات أولاً: DAG إلزامي؛ الدورة تُعلن CYCLE ولا "
                      "تُكسر بصمت.",
                      lambda c: bool(c.facts.get("goal_plan")),
                      lambda c: c.add_fact("dag_required", True,
                                           source="rule:PL-1")))

        R.append(Rule("PL-2", "planning",
                      "مدة المشروع تحكمها المهمات الحرجة (slack = 0) وليس "
                      "مجموع الساعات إلا في التنفيذ التسلسلي.",
                      lambda c: bool(c.facts.get("goal_plan")),
                      lambda c: c.add_fact("duration_source", "critical_path",
                                           source="rule:PL-2")))
        return R

    def _build_sched(self, ctx):
        def step(ctx, art):
            code = render(PLAN_SCHED, DATA=payload(ctx.data))
            rc, out, err, _ = ctx.run_python(code)
            art.code = code
            if rc == 0:
                ans = parse_answer_line(out)
                if ans is not None and not ans.get("cycle"):
                    art.answer = ans
                    art.ok = True
                    return
                if ans is not None and ans.get("cycle"):
                    art.answer = ans
                    art.error = "dependency cycle detected (CYCLE declared)"
                    return
            art.error = (err or out)[-300:]
        return Plan("dag_critical_schedule", "PLAN-CRITICAL", self.name, [step])
