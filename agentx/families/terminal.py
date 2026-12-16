"""Terminal family — rules for HOW to use the shell: decompose goals into
pipelines (filter early -> transform -> aggregate last), map each stage to a
concrete command, verify exit codes, fall back to a Python walker.
"""
from __future__ import annotations

import json
import re
import shlex

from agentx.core.contracts import (Family, Plan, Rule, Schema, parse_answer_line,
                                 render)

TERMINAL_WALKER = '''
import os, re, json, collections
ROOT = @@ROOT@@
EXTS = @@EXTS@@
PATTERN = @@PATTERN@@
FOLD = @@FOLD@@
TOPK = @@TOPK@@
def wanted(fn):
    return (not EXTS) or fn.endswith(tuple("." + e for e in EXTS))
if PATTERN is not None:
    total = 0
    for dirpath, _, files in os.walk(ROOT):
        for fn in sorted(files):
            if not wanted(fn):
                continue
            with open(os.path.join(dirpath, fn), errors="ignore") as f:
                total += f.read().count(PATTERN)
    print("ANSWER: " + json.dumps({"count": total}))
else:
    c = collections.Counter()
    for dirpath, _, files in os.walk(ROOT):
        for fn in sorted(files):
            if not wanted(fn):
                continue
            with open(os.path.join(dirpath, fn), errors="ignore") as f:
                text = f.read()
                if FOLD:
                    text = text.lower()
                for tok in re.findall(r"[A-Za-z0-9_]+", text):
                    c[tok] += 1
    top = [[w, n] for w, n in
           sorted(c.items(), key=lambda t: (-t[1], t[0]))[:TOPK]]
    print("ANSWER: " + json.dumps({"top": top}))
'''


class TerminalFamily(Family):
    name = "terminal"
    title = "الترمينال"
    description = ("Terminal usage rules: decompose the goal into stages "
                   "(scope -> extract -> normalize -> aggregate -> rank -> "
                   "limit), map stages to commands, verify exit codes, fall "
                   "back to a Python walker.")
    keywords = ("terminal", "shell", "command", "pipeline", "files", "file",
                "folder", "directory", "count", "how many", "logs", "log",
                "grep", "occurrences", "frequent", "frequency", "words",
                "lines", "extension", "appears", "across all", "search inside",
                "largest", "smallest",
                "كم مرة", "عدد مرات", "احسب عدد", "الأكثر تكرارا",
                "الملفات", "المجلد", "تظهر", "تكرار")

    def install(self):
        self.rules = self._build_rules()
        self.schemas = [
            Schema("TRM-PIPE", "Composed shell pipeline",
                   applicable=lambda c: bool(c.facts.get("pipeline_cmd"))
                   and bool((c.data or {}).get("fixture_root")),
                   build=self._build_pipeline),
            Schema("TRM-WALK", "Python walker fallback (robust)",
                   applicable=lambda c: bool((c.data or {}).get("fixture_root")),
                   build=self._build_walker),
        ]

    def shape_hint(self, data):
        return isinstance(data, dict) and "fixture_root" in data

    # ------------------------------------------------------------- rules
    def _build_rules(self):
        R = []

        def trm0_eff(ctx):
            t = ctx.text.lower()
            d = ctx.data or {}
            # structured input wins; fall back to parsing the text
            if d.get("pattern"):
                ctx.add_fact("pattern", d["pattern"])
            else:
                quotes = ctx.extract_quoted()
                if quotes:
                    ctx.add_fact("pattern", quotes[0])
            # extension only when it directly scopes the file set:
            # ".py files", ".log files", "extension py", "*.py"
            exts = {str(e).lstrip(".").lower() for e in (d.get("extensions")
                                                        or [])}
            exts |= set(re.findall(r"\.([a-z0-9]+)\s+files?\b", t))
            exts |= set(re.findall(r"\*\.([a-z0-9]+)\b", t))
            exts |= set(re.findall(r"extension\s+\.?([a-z0-9]+)\b", t))
            ctx.add_fact("extensions", sorted(exts))
            if d.get("top_k"):
                ctx.add_fact("top_k", int(d["top_k"]))
            else:
                m = re.search(r"top[- ]?(\d+)", t)
                if m:
                    ctx.add_fact("top_k", int(m.group(1)))
            if ("most frequent" in t or "frequency" in t
                    or ctx.facts.get("goal_topk") or d.get("top_k")):
                ctx.add_fact("goal_freq", True)
            if "count" in t or "how many" in t:
                ctx.add_fact("goal_count", True)
            if ("case-insensitive" in t or "case insensitive" in t
                    or d.get("fold")):
                ctx.add_fact("fold_case", True)

        R.append(Rule("TRM-0", "terminal",
                      "Goal parsing: quoted pattern, file extensions, top-k, "
                      "count vs frequency, case folding — all from the text.",
                      lambda c: self.shape_hint(c.data)
                      or "terminal" in c.text.lower(),
                      trm0_eff))

        def trm12_eff(ctx):
            exts = ctx.facts.get("extensions") or []
            # sanitize: plain lowercase alnum only, <=12 chars; the rest are
            # dropped AND declared — never interpolated raw into a command.
            clean, dropped = [], []
            for e in exts:
                e2 = str(e).lstrip(".").strip().lower()
                if re.fullmatch(r"[a-z0-9]{1,12}", e2):
                    clean.append(e2)
                elif e2:
                    dropped.append(str(e))
            if dropped:
                ctx.add_fact("extensions_dropped", dropped)
            exts = sorted(set(clean))
            inc = " ".join(f"--include={shlex.quote(f'*.{e}')}" for e in exts)
            names = " ".join(f"-name {shlex.quote(f'*.{e}')}" for e in exts)
            # multiple -name predicates are ANDed by find — they must be
            # ORed explicitly and grouped, or nothing matches.
            grouped = (f"\\( {names} \\)" if len(exts) > 1 else names)
            tk = ctx.facts.get('top_k', 3)
            try:
                tk = max(1, min(100, int(tk)))
            except (TypeError, ValueError):
                tk = 3
            if ctx.facts.get("goal_count") and ctx.facts.get("pattern"):
                pat = shlex.quote(str(ctx.facts["pattern"]))
                cmd = (f"grep -rhoF {inc} -e {pat} . | wc -l")
                ctx.add_fact("pipeline_cmd", cmd)
                ctx.add_fact("answer_kind", "int")
                return
            if ctx.facts.get("goal_freq") or ctx.facts.get("goal_topk"):
                parts = []
                if grouped:
                    parts.append(
                        f"find . -type f {grouped} -exec cat {{}} +")
                else:
                    parts.append("cat $(find . -type f)")
                if ctx.facts.get("fold_case"):
                    parts.append("tr '[:upper:]' '[:lower:]'")
                parts += ["grep -oE '[A-Za-z0-9_]+'", "sort", "uniq -c",
                          "LC_ALL=C sort -k1,1nr -k2,2",
                          f"head -{tk}"]
                ctx.add_fact("pipeline_cmd", " | ".join(parts))
                ctx.add_fact("answer_kind", "topk")

        R.append(Rule("TRM-1", "terminal",
                      "Pipeline decomposition: filter early, transform in the "
                      "middle, aggregate last (scope -> extract -> normalize "
                      "-> aggregate -> rank -> limit).",
                      lambda c: (c.facts.get("pipeline_cmd") is None
                                 and (c.facts.get("goal_count")
                                      or c.facts.get("goal_freq")
                                      or c.facts.get("goal_topk"))),
                      trm12_eff))

        def trm3_eff(ctx):
            ctx.add_fact("terminal_check_rc", True)

        R.append(Rule("TRM-3", "terminal",
                      "Safety: run in the given working directory, require "
                      "exit code 0; on failure fall back to a Python walker.",
                      lambda c: c.facts.get("pipeline_cmd") is not None
                      and c.facts.get("terminal_check_rc") is None,
                      trm3_eff))
        return R

    # ------------------------------------------------------------ schemas
    def _build_pipeline(self, ctx):
        def step(ctx, art):
            cmd = ctx.facts["pipeline_cmd"]
            root = ctx.data["fixture_root"]
            rc, out, err = ctx.run_shell(cmd, cwd=root)
            art.code = f"$ {cmd}"
            art.output = out
            ctx.log(f"[terminal] {cmd} -> rc={rc}")
            if rc != 0:
                art.error = f"pipeline failed rc={rc}: {err[-300:]}"
                return
            kind = ctx.facts.get("answer_kind")
            if kind == "int":
                art.answer = {"count": int(out.strip().split()[0])}
            else:
                rows = []
                for line in out.strip().splitlines():
                    m = re.match(r"\s*(\d+)\s+(.+)$", line)
                    if m:
                        rows.append([m.group(2), int(m.group(1))])
                art.answer = {"top": rows}
            art.ok = True
        return Plan("shell_pipeline", "TRM-PIPE", self.name, [step])

    def _build_walker(self, ctx):
        def step(ctx, art):
            exts = ctx.facts.get("extensions") or []
            pat = ctx.facts.get("pattern")
            code = render(TERMINAL_WALKER,
                          ROOT=repr(ctx.data["fixture_root"]),
                          EXTS=repr(exts),
                          PATTERN=repr(pat),
                          FOLD=repr(bool(ctx.facts.get("fold_case"))),
                          TOPK=repr(int(ctx.facts.get("top_k", 3))))
            rc, out, err, path = ctx.run_python(code, timeout=30)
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
        return Plan("python_walker", "TRM-WALK", self.name, [step])
