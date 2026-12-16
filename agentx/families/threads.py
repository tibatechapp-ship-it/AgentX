"""Threads family — concurrency strategies derived from synchronization rules."""
from __future__ import annotations

import json

from agentx.core.contracts import (Family, Plan, Rule, Schema, parse_answer_line,
                                 payload, render)

THREAD_COUNTER = '''
import threading, json
DATA = json.loads(r\'\'\'@@DATA@@\'\'\')
count = 0
lock = threading.Lock()
def worker():
    global count
    for _ in range(DATA["increments"]):
        with lock:
            count += 1
ts = [threading.Thread(target=worker) for _ in range(DATA["threads"])]
for t in ts: t.start()
for t in ts: t.join()
print("ANSWER: " + json.dumps({"final_count": count,
                               "expected": DATA["threads"] * DATA["increments"],
                               "sync": "threading.Lock"}))
'''

THREAD_PC = '''
import threading, queue, json
DATA = json.loads(r\'\'\'@@DATA@@\'\'\')
q = queue.Queue(maxsize=DATA["capacity"])
consumed = []
clock = threading.Lock()
def producer(pid):
    for seq in range(DATA["items"]):
        q.put((pid, seq))
prods = [threading.Thread(target=producer, args=(p,))
         for p in range(DATA["producers"])]
def consumer():
    while True:
        item = q.get()
        if item is None:
            break
        with clock:
            consumed.append(item)
cons = [threading.Thread(target=consumer) for _ in range(DATA["consumers"])]
for t in prods: t.start()
for t in cons: t.start()
for t in prods: t.join()
for _ in range(DATA["consumers"]):
    q.put(None)
for t in cons: t.join()
print("ANSWER: " + json.dumps({"consumed": consumed}))
'''


class ThreadsFamily(Family):
    name = "threads"
    title = "الخيوط والتزامن"
    description = ("Shared state + multiple executors -> mandatory "
                   "synchronization: lock for counters, bounded queue with "
                   "sentinel shutdown for producer-consumer, pool for "
                   "independent work.")
    keywords = ("thread", "threads", "concurrent", "concurrency", "race",
                "shared", "counter", "increment", "producer", "consumer",
                "queue", "parallel", "worker", "synchronize", "synchronization",
                "lock", "mutex", "deadlock", "simultaneously", "atomic",
                "at the same time",
                "خيوط", "التزامن", "قفل", "منتج ومستهلك",
                "بالتوازي", "عدّاد مشترك", "تنافس")

    def install(self):
        self.rules = self._build_rules()
        self.schemas = [
            Schema("THR-LOCK", "Locked shared counter",
                   applicable=lambda c: c.facts.get("shape") == "counter",
                   build=self._build_counter),
            Schema("THR-QUEUE", "Bounded producer-consumer queue + sentinels",
                   applicable=lambda c: c.facts.get("shape") == "pc",
                   build=self._build_pc),
        ]

    def shape_hint(self, data):
        if not isinstance(data, dict):
            return False
        return ({"threads", "increments"} <= set(data)
                or {"producers", "consumers", "items", "capacity"} <= set(data))

    # ------------------------------------------------------------- rules
    def _build_rules(self):
        R = []

        def th0_eff(ctx):
            d = ctx.data or {}
            if {"threads", "increments"} <= set(d):
                ctx.add_fact("shape", "counter")
            elif {"producers", "consumers", "items", "capacity"} <= set(d):
                ctx.add_fact("shape", "pc")

        R.append(Rule("TH-0", "threads",
                      "Shape detection: shared accumulator vs handoff "
                      "pipeline, read from the structured input.",
                      lambda c: self.shape_hint(c.data) or "thread" in c.text.lower(),
                      th0_eff))

        def th1_eff(ctx):
            shape = ctx.facts.get("shape")
            if shape == "counter":
                ctx.add_fact("sync_kind", "lock")
            elif shape == "pc":
                ctx.add_fact("sync_kind", "queue+sentinel")

        R.append(Rule("TH-1", "threads",
                      "Synchronization mapping: accumulator -> Lock; "
                      "producer-consumer -> bounded Queue with sentinel "
                      "shutdown; independent tasks -> pool, no lock.",
                      lambda c: (c.facts.get("sync_kind") is None
                                 and c.facts.get("shape") is not None),
                      th1_eff))
        return R

    # ------------------------------------------------------------ schemas
    def _build_counter(self, ctx):
        def step(ctx, art):
            code = render(THREAD_COUNTER, DATA=payload(ctx.data))
            rc, out, err, path = ctx.run_python(code, timeout=40)
            art.code = code
            art.detail["code_path"] = path
            art.output = out
            if rc == 0:
                ans = parse_answer_line(out)
                if ans is not None:
                    art.answer = ans
                    art.ok = True
                    return
            art.error = (err or out or "no ANSWER line")[-400:]
        return Plan("locked_counter", "THR-LOCK", self.name, [step])

    def _build_pc(self, ctx):
        def step(ctx, art):
            code = render(THREAD_PC, DATA=payload(ctx.data))
            rc, out, err, path = ctx.run_python(code, timeout=40)
            art.code = code
            art.detail["code_path"] = path
            art.output = out
            if rc == 0:
                ans = parse_answer_line(out)
                if ans is not None:
                    art.answer = ans
                    art.ok = True
                    return
            art.error = (err or out or "no ANSWER line")[-400:]
        return Plan("bounded_pc_queue", "THR-QUEUE", self.name, [step])
