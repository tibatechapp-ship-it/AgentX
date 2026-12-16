"""Graph family — model entities+relations as a graph, pick algorithm by rules."""
from __future__ import annotations

import json
import re

from agentx.core.contracts import (Family, Plan, Rule, Schema, parse_answer_line,
                                 payload, render)

GRAPH_BFS = '''
import json, collections
DATA = json.loads(r\'\'\'@@DATA@@\'\'\')
adj = collections.defaultdict(list)
for e in DATA["edges"]:
    u, v = e[0], e[1]
    if DATA.get("directed"):
        adj[u].append(v)
    else:
        adj[u].append(v); adj[v].append(u)
def bfs(src):
    dist = {src: 0}; q = collections.deque([src])
    while q:
        u = q.popleft()
        for w in adj[u]:
            if w not in dist:
                dist[w] = dist[u] + 1; q.append(w)
    return dist
res = {}
for qq in DATA.get("queries", []):
    d = bfs(qq["src"])
    res[str(qq["src"]) + "->" + str(qq["dst"])] = d.get(qq["dst"], -1)
print("ANSWER: " + json.dumps(res))
'''

GRAPH_DIJKSTRA = '''
import json, heapq
DATA = json.loads(r\'\'\'@@DATA@@\'\'\')
adj = {n: [] for n in DATA["nodes"]}
for e in DATA["edges"]:
    u, v, w = e[0], e[1], e[2]
    adj[u].append((v, w))
    if not DATA.get("directed"):
        adj[v].append((u, w))
res = {}
for qq in DATA.get("queries", []):
    src, dst = qq["src"], qq["dst"]
    dist = {n: float("inf") for n in DATA["nodes"]}
    dist[src] = 0
    pq = [(0, src)]; done = set()
    while pq:
        d, u = heapq.heappop(pq)
        if u in done:
            continue
        done.add(u)
        for v, w in adj.get(u, []):
            nd = d + w
            if nd < dist.get(v, float("inf")):
                dist[v] = nd; heapq.heappush(pq, (nd, v))
    r = dist.get(dst, float("inf"))
    res[str(src) + "->" + str(dst)] = -1 if r == float("inf") else r
print("ANSWER: " + json.dumps(res))
'''

GRAPH_TOPO = '''
import json, collections
DATA = json.loads(r\'\'\'@@DATA@@\'\'\')
nodes = DATA["nodes"]
indeg = {n: 0 for n in nodes}
adj = collections.defaultdict(list)
for u, v in DATA["edges"]:
    adj[u].append(v); indeg[v] += 1
q = collections.deque(sorted([n for n in nodes if indeg[n] == 0]))
order = []
while q:
    u = q.popleft(); order.append(u)
    for v in sorted(adj[u]):
        indeg[v] -= 1
        if indeg[v] == 0:
            q.append(v)
ok = len(order) == len(nodes)
print("ANSWER: " + json.dumps({"order": order if ok else "CYCLE"}))
'''

GRAPH_CYCLE_UF = '''
import json
DATA = json.loads(r\'\'\'@@DATA@@\'\'\')
idx = {n: i for i, n in enumerate(DATA["nodes"])}
parent = list(range(len(idx)))
def find(x):
    while parent[x] != x:
        parent[x] = parent[parent[x]]; x = parent[x]
    return x
has_cycle = False
for e in DATA["edges"]:
    a, b = find(idx[e[0]]), find(idx[e[1]])
    if a == b:
        has_cycle = True; break
    parent[a] = b
print("ANSWER: " + json.dumps({"has_cycle": has_cycle}))
'''

GRAPH_CYCLE_DIR = '''
import json, collections, sys
DATA = json.loads(r\'\'\'@@DATA@@\'\'\')
adj = collections.defaultdict(list)
for u, v in DATA["edges"]:
    adj[u].append(v)
WHITE, GRAY, BLACK = 0, 1, 2
color = {n: WHITE for n in DATA["nodes"]}
found = [False]
def dfs(u):
    color[u] = GRAY
    for v in adj[u]:
        if color[v] == GRAY:
            found[0] = True
        elif color[v] == WHITE:
            dfs(v)
    color[u] = BLACK
for n in DATA["nodes"]:
    if color[n] == WHITE and not found[0]:
        dfs(n)
print("ANSWER: " + json.dumps({"has_cycle": bool(found[0])}))
'''


GRAPH_BF = '''
import json
DATA = json.loads(r\'\'\'@@DATA@@\'\'\')
adj = {n: [] for n in DATA["nodes"]}
for e in DATA["edges"]:
    u, v, w = e[0], e[1], e[2]
    adj[u].append((v, w))
    if not DATA.get("directed"):
        adj[v].append((u, w))
res = {}
for qq in DATA.get("queries", []):
    src, dst = qq["src"], qq["dst"]
    dist = {n: float("inf") for n in DATA["nodes"]}
    dist[src] = 0
    for _ in range(max(1, len(DATA["nodes"]) - 1)):
        changed = False
        for u in DATA["nodes"]:
            du = dist[u]
            if du == float("inf"):
                continue
            for v, w in adj[u]:
                if du + w < dist[v]:
                    dist[v] = du + w
                    changed = True
        if not changed:
            break
    r = dist.get(dst, float("inf"))
    res[str(src) + "->" + str(dst)] = -1 if r == float("inf") else r
print("ANSWER: " + json.dumps(res))
'''


class GraphFamily(Family):
    name = "graph"
    title = "الرسوم البيانية"
    description = ("Model entities + relations as G=(V,E); select algorithm "
                   "by rules: BFS for unweighted shortest, Dijkstra for "
                   "non-negative weights, Kahn for ordering, union-find/DFS "
                   "for cycles.")
    keywords = ("graph", "node", "vertex", "edge", "shortest", "path",
                "connected", "cycle", "topological", "prerequisite",
                "course", "dependency", "network", "route", "adjacent",
                "neighbor", "weighted", "bfs", "dfs", "dijkstra",
                "reachable", "undirected", "directed", "distance",
                "fewest", "tasks",
                "أقصر مسار", "أقصر طريق", "أقل تكلفة",
                "الرسم البياني", "الشبكة", "دورة", "الترتيب الصحيح",
                "التبعيات", "المهام", "جيران", "متصل")

    def install(self):
        self.rules = self._build_rules()
        self.schemas = [
            Schema("GRAPH-BFS", "BFS shortest path (unweighted)",
                   applicable=lambda c: c.facts.get("algo") == "bfs",
                   build=self._build_bfs),
            Schema("GRAPH-DIJKSTRA", "Dijkstra shortest path (non-negative weights)",
                   priority=1.05,
                   applicable=lambda c: c.facts.get("algo") == "dijkstra",
                   build=self._build_dijkstra),
            Schema("GRAPH-BF", "Bellman-Ford shortest path (negative weights)",
                   applicable=lambda c: c.facts.get("algo") == "bellman_ford",
                   build=self._build_bf),
            Schema("GRAPH-TOPO", "Kahn topological order",
                   applicable=lambda c: c.facts.get("algo") == "kahn",
                   build=self._build_topo),
            Schema("GRAPH-CYCLE-UF", "Union-find cycle detection (undirected)",
                   applicable=lambda c: (c.facts.get("algo") == "union_find"
                                         and not c.facts.get("directed")),
                   build=self._build_cycle_uf),
            Schema("GRAPH-CYCLE-DFS", "DFS colors cycle detection (directed)",
                   applicable=lambda c: (c.facts.get("algo") == "dfs_colors"
                                         and c.facts.get("directed")),
                   build=self._build_cycle_dir),
        ]

    def shape_hint(self, data):
        return isinstance(data, dict) and "edges" in data and "nodes" in data

    # ------------------------------------------------------------- rules
    def _build_rules(self):
        R = []

        def _cycle_goal(t):
            """A 'cycle' mention only makes cycle-detection the goal when it
            is not inside a negation ("no negative cycles", "cycle-free",
            "without cycles")."""
            for m in re.finditer(r"\bcycles?\b", t):
                before = t[max(0, m.start() - 24):m.start()]
                after = t[m.end():m.end() + 8]
                if re.search(r"\b(no|without|not|negative)\s[a-z ]{0,14}$",
                             before):
                    continue
                if after.startswith("-free") or before.rstrip().endswith("-free"):
                    continue
                return True
            return False

        def gr0_eff(ctx):
            t = ctx.text.lower()
            if ("shortest" in t or "fewest" in t
                    or "minimum number of" in t
                    or "cheapest" in t or "lowest cost" in t
                    or ("cost" in t and ("route" in t or "path" in t
                                         or "network" in t))
                    or ("route" in t and "travel" in t)):
                ctx.add_fact("goal_shortest", True)
            if ("topological" in t or "valid order" in t
                    or "can finish" in t or "prerequisite" in t
                    or ("depend" in t and "order" in t)
                    or "run before" in t or "execution order" in t
                    or "build order" in t):
                ctx.add_fact("goal_topo", True)
            if _cycle_goal(t):
                ctx.add_fact("goal_cycle", True)
            edges = (ctx.data or {}).get("edges") or []
            if any(len(e) >= 3 for e in edges):
                ctx.add_fact("weighted", True)
            ctx.add_fact("directed", bool((ctx.data or {}).get("directed")))

        R.append(Rule("GR-0", "graph",
                      "Problem mapping: entities+relations -> graph G=(V,E); "
                      "read the goal (shortest/order/cycle) from the text.",
                      lambda c: self.shape_hint(c.data) or "graph" in c.text.lower(),
                      gr0_eff))

        def gr2_cond(ctx):
            if ctx.facts.get("algo") is not None:
                return False
            if (ctx.facts.get("goal_topo")
                    or ctx.facts.get("goal_cycle")):
                return True
            if not ctx.facts.get("goal_shortest"):
                return False
            if not ctx.facts.get("weighted"):
                return True  # unweighted -> BFS immediately
            # weighted: wait until the weight-sign verdict (M3/M5) settles
            return (ctx.facts.get("weights_nonneg") is not None
                    or ctx.facts.get("weights_neg") is not None)

        def gr2_eff(ctx):
            if ctx.facts.get("goal_topo"):
                # ordering solves both goals: Kahn reports CYCLE when impossible
                ctx.add_fact("algo", "kahn")
                return
            if ctx.facts.get("goal_cycle"):
                ctx.add_fact("algo",
                             "dfs_colors" if ctx.facts.get("directed")
                             else "union_find")
                return
            if ctx.facts.get("goal_shortest"):
                if ctx.facts.get("weighted"):
                    if ctx.facts.get("weights_nonneg"):
                        ctx.add_fact("algo", "dijkstra")
                    else:
                        ctx.add_fact("algo", "bellman_ford")
                else:
                    ctx.add_fact("algo", "bfs")

        R.append(Rule("GR-2", "graph",
                      "Algorithm selection: ordering -> Kahn (reports CYCLE "
                      "itself); unweighted shortest -> BFS; weighted shortest "
                      "-> Dijkstra when all weights >= 0, else Bellman-Ford; "
                      "pure cycle -> union-find (undirected) / DFS colors "
                      "(directed).",
                      gr2_cond, gr2_eff))

        def gr1_eff(ctx):
            ctx.add_fact("repr", "adjacency_list")

        R.append(Rule("GR-1", "graph",
                      "Representation: default adjacency list (edge count "
                      "unknown or sparse).",
                      lambda c: c.facts.get("repr") is None, gr1_eff))
        return R

    # ------------------------------------------------------------ schemas
    def _step_from_template(self, template, name, schema_id):
        def step(ctx, art):
            code = render(template, DATA=payload(ctx.data))
            rc, out, err, path = ctx.run_python(code)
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
        return Plan(name, schema_id, self.name, [step])

    def _build_bfs(self, ctx):
        return self._step_from_template(GRAPH_BFS, "bfs_shortest", "GRAPH-BFS")

    def _build_dijkstra(self, ctx):
        return self._step_from_template(GRAPH_DIJKSTRA, "dijkstra_shortest",
                                        "GRAPH-DIJKSTRA")

    def _build_bf(self, ctx):
        return self._step_from_template(GRAPH_BF, "bellman_ford_shortest",
                                        "GRAPH-BF")

    def _build_topo(self, ctx):
        return self._step_from_template(GRAPH_TOPO, "kahn_topo", "GRAPH-TOPO")

    def _build_cycle_uf(self, ctx):
        return self._step_from_template(GRAPH_CYCLE_UF, "union_find_cycle",
                                        "GRAPH-CYCLE-UF")

    def _build_cycle_dir(self, ctx):
        return self._step_from_template(GRAPH_CYCLE_DIR, "dfs_cycle",
                                        "GRAPH-CYCLE-DFS")
