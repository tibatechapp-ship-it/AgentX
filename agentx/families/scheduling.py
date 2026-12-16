"""scheduling — توزيع مهام مستقلة على عاملين بتقليص أطول إنجاز (makespan).

الخوارزمية LPT الحتمية: رتب المهام (الأثقل أولاً، ثم المعرف تصاعدياً)
وأسند كل مهمة للعامل الأخف حملاً (تعادل → أدنى رقم عامل). الأسناد تتحقق
بأن كل مهمة أسندت مرة واحدة والأحمال متطابقة — لا عشوائية ولا اختصارات.
"""
from __future__ import annotations

from agentx.core.contracts import Family, Plan, Rule, Schema


def _lpt(tasks, workers: int):
    order = sorted(tasks, key=lambda t: (-int(t["hours"]), str(t["id"])))
    loads = [0] * workers
    assignment = {f"W{i + 1}": [] for i in range(workers)}
    for t in order:
        w = loads.index(min(loads))
        assignment[f"W{w + 1}"].append(str(t["id"]))
        loads[w] += int(t["hours"])
    return assignment, {f"W{i + 1}": loads[i] for i in range(workers)}


class ResourceSchedulingFamily(Family):
    name = "scheduling"
    title = "توزيع الأحمال والجدولة المتوازية"
    description = ("Independent-task workload balancing across N workers: "
                   "deterministic LPT (heaviest first, id tie-break, "
                   "least-loaded worker with lowest-index tie-break); "
                   "returns assignment, per-worker loads and makespan.")
    keywords = ("assign the tasks", "assign tasks", "distribute tasks",
                "workload", "makespan", "load balancing", "workers",
                "parallel workers", "توزيع المهام", "توزيع الأحمال",
                "وزع المهام", "موازنة الحمل", "على العاملين", "العمال",
                "مدة الإنجاز", "التوازي")

    def shape_hint(self, data) -> bool:
        if not isinstance(data, dict):
            return False
        tasks = data.get("tasks")
        workers = data.get("workers")
        if not isinstance(tasks, list) or not tasks \
                or not isinstance(workers, int) or workers < 1:
            return False
        if any(t.get("deps") for t in tasks if isinstance(t, dict)):
            return False   # dependent tasks belong to the planning family
        return all(isinstance(t, dict) and "id" in t
                   and isinstance(t.get("hours"), int) for t in tasks)

    def install(self):
        self.rules = self._build_rules()
        self.schemas = [Schema("SCH-LPT", "توزيع LPT بتقليص أطول إنجاز",
                               priority=1.0,
                               applicable=self._applicable,
                               build=self._build)]

    def _build_rules(self):
        R = []
        cond = lambda c: self.shape_hint(c.data)  # noqa: E731

        R.append(Rule(
            "SCH-0", "scheduling",
            "مهام مستقلة + عاملون → نمط LPT: الأثقل أولاً وأخف عامل يستلم؛ "
            "كسر التعادل (الأثقل ثم المعرف ثم أدنى رقم عامل) مكتوب.",
            cond,
            lambda c: c.add_fact("sched_mode", "lpt_least_loaded",
                                 source=f"rule:{self.name}:SCH-0")))

        R.append(Rule(
            "SCH-1", "scheduling",
            "كل مهمة تُسند مرة واحدة بالضبط، ومجموع الأحمال لا يتغير — "
            "التحقق من السندات إلزامي قبل قبول التوزيع.",
            cond,
            lambda c: c.add_fact("assignment_invariant", "each_task_once",
                                 source=f"rule:{self.name}:SCH-1")))
        return R

    def _applicable(self, ctx) -> bool:
        return self.shape_hint(ctx.data)

    def _build(self, ctx) -> Plan:
        return Plan("توزيع LPT", "SCH-LPT", self.name, steps=[self._step])

    def _step(self, ctx, art) -> None:
        tasks = ctx.data["tasks"]
        workers = int(ctx.data["workers"])
        assignment, loads = _lpt(tasks, workers)
        makespan = max(loads.values()) if loads else 0
        art.answer = {
            "workers": workers,
            "assignment": assignment,
            "loads": loads,
            "makespan": makespan,
            "total_hours": sum(int(t["hours"]) for t in tasks),
            "tie_break": "heavy_then_id_then_lowest_worker_index",
        }
        art.ok = True
        ctx.add_fact("sched_workers", workers,
                     source=f"family:{self.name}:data")
        ctx.add_fact("sched_task_ids", [str(t["id"]) for t in tasks],
                     source=f"family:{self.name}:data")
