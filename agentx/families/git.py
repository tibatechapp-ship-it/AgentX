"""Git family — version-control workflow rules: branch -> edit -> stage ->
commit (atomic) -> merge; three-way conflict resolution; verify with log/status.
"""
from __future__ import annotations

import os
import re
import shlex

from agentx.core.contracts import Family, Plan, Rule, Schema


class GitFamily(Family):
    name = "git"
    title = "التحكم بالنسخ (Git)"
    description = ("Git workflow rules: atomic commits on a branch, merge "
                   "back (optionally --no-ff), resolve conflicts three-way "
                   "(theirs/ours) per instruction, verify via log + status.")
    keywords = ("git", "commit", "branch", "merge", "repository", "repo",
                "version control", "history", "conflict", "conflicts",
                "checkout", "feature", "main", "stash", "rebase", "push",
                "pull", "audit",
                "دمج", "فرع", "تعارض", "إرسال التغييرات",
                "سجل التعديلات", "نسخة الفرع")

    def install(self):
        self.rules = self._build_rules()
        self.schemas = [
            Schema("GIT-WF", "Branch/commit/merge workflow executor",
                   applicable=lambda c: (c.facts.get("git_goal")
                                         and (c.facts.get("branch_name")
                                              or c.facts.get("merge_branch")))
                   and bool((c.data or {}).get("fixture_root")),
                   build=self._build_workflow),
        ]

    def shape_hint(self, data):
        return isinstance(data, dict) and (
            {"branch", "commits"} <= set(data) or "merge_branch" in data)

    # ------------------------------------------------------------- rules
    def _build_rules(self):
        R = []

        def git0_eff(ctx):
            d = ctx.data or {}
            t = ctx.text.lower()
            if d.get("branch"):
                ctx.add_fact("branch_name", d["branch"])
            if d.get("create_branch") is False:
                ctx.add_fact("create_branch", False)
            else:
                ctx.add_fact("create_branch", True)
            if d.get("merge_branch"):
                ctx.add_fact("merge_branch", d["merge_branch"])
                ctx.add_fact("create_branch", False)
            if d.get("merge_to"):
                ctx.add_fact("merge_to", d["merge_to"])
            if d.get("conflict_strategy"):
                ctx.add_fact("conflict_strategy", d["conflict_strategy"])
            if "merge commit" in t or "no fast-forward" in t:
                ctx.add_fact("no_ff", True)
            if "conflict" in t:
                ctx.add_fact("expect_conflict", True)
                if not ctx.facts.get("conflict_strategy"):
                    bn = str(ctx.facts.get("branch_name")
                             or ctx.facts.get("merge_branch") or "")
                    if "theirs" in t or (bn and re.search(
                            r"from\s+'?" + re.escape(bn), t)):
                        ctx.add_fact("conflict_strategy", "theirs")
                    elif ("ours" in t or "keep the current" in t
                          or "main version" in t):
                        ctx.add_fact("conflict_strategy", "ours")
                    # no silent default: without an explicit strategy the
                    # conflict stays unresolved and gets declared (below).
            ctx.add_fact("git_goal", "workflow")

        R.append(Rule("GIT-0", "git",
                      "Goal parsing: branch to create/merge, target branch, "
                      "no-fast-forward, conflict strategy — from data + text.",
                      lambda c: self.shape_hint(c.data)
                      or "git" in c.text.lower() or "merge" in c.text.lower(),
                      git0_eff))

        def git1_eff(ctx):
            ctx.add_fact("workflow_order",
                         ["branch", "edit", "stage", "commit", "merge"])

        R.append(Rule("GIT-1", "git",
                      "Workflow order is mandatory: branch -> edit -> stage -> "
                      "commit (atomic, one unit per commit) -> merge.",
                      lambda c: c.facts.get("git_goal") is not None
                      and c.facts.get("workflow_order") is None,
                      git1_eff))

        def git2_eff(ctx):
            if ctx.facts.get("conflict_strategy"):
                ctx.add_fact("conflict_method",
                             f"checkout --{ctx.facts.get('conflict_strategy')} "
                             "per conflicted file, then add, then commit")
            else:
                ctx.add_fact("conflict_method",
                             "no strategy declared: list conflicted files, "
                             "abort the merge, declare unresolved — no "
                             "silent auto-resolution that could lose work")

        R.append(Rule("GIT-2", "git",
                      "Conflict resolution (three-way): for each UU file take "
                      "--theirs or --ours per instruction, stage, then commit "
                      "to complete the merge.",
                      lambda c: (c.facts.get("expect_conflict") is True
                                 and c.facts.get("conflict_method") is None),
                      git2_eff))

        R.append(Rule("GIT-3", "git",
                      "Verification: after operations, `git status` must be "
                      "clean and `git log` must show the expected history.",
                      lambda c: c.facts.get("git_goal") is not None
                      and c.facts.get("git_verify") is None,
                      lambda c: c.add_fact("git_verify", True)))
        return R

    # ------------------------------------------------------------ schema
    def _build_workflow(self, ctx):
        def step(ctx, art):
            root = ctx.data["fixture_root"]

            def sh(cmd):
                rc, out, err = ctx.run_shell(cmd, cwd=root, timeout=60)
                ctx.log(f"[git] $ {cmd} -> rc={rc}")
                return rc, out, err

            create = ctx.facts.get("create_branch", True)
            branch = ctx.facts.get("branch_name") or ctx.facts.get("merge_branch")
            target = ctx.facts.get("merge_to", "main")
            messages = (ctx.data or {}).get("commits") or []
            resolved = []
            commit_count = 0

            if create and ctx.facts.get("branch_name"):
                rc, out, err = sh(f"git checkout -B {shlex.quote(str(branch))}")
                if rc != 0:
                    raise RuntimeError(f"checkout -B failed: {err[-300:]}")

            for c in messages:
                for path, content in (c.get("files") or {}).items():
                    content = self._substitute(content, ctx)
                    full = os.path.join(root, path)
                    os.makedirs(os.path.dirname(full) or root, exist_ok=True)
                    with open(full, "w", encoding="utf-8") as f:
                        f.write(content)
                sh("git add -A")
                rc, out, err = sh(f"git commit -m {shlex.quote(c['message'])}")
                if rc != 0:
                    raise RuntimeError(f"commit failed: {err[-300:]}")
                commit_count += 1

            sh(f"git checkout {shlex.quote(str(target))}")
            merge_cmd = f"git merge {shlex.quote(str(branch))}"
            if ctx.facts.get("no_ff"):
                msg = f"Merge branch '{branch}'"
                merge_cmd = f"git merge --no-ff -m {shlex.quote(msg)} {shlex.quote(str(branch))}"
            rc, out, err = sh(merge_cmd)
            blob = out + err
            if rc != 0 and ("CONFLICT" in blob or "conflict" in blob):
                strategy = ctx.facts.get("conflict_strategy")
                rc2, st, _ = sh("git status --porcelain")
                conflicted = [ln[3:].strip() for ln in st.splitlines()
                              if ln.startswith("UU")]
                if strategy not in ("theirs", "ours"):
                    # no declared strategy: abort the merge and declare —
                    # never pick a side silently (that loses work).
                    sh("git merge --abort")
                    rc, st2, _ = sh("git status --porcelain")
                    art.code = merge_cmd + " (conflict, no strategy)"
                    art.answer = {
                        "branch": branch,
                        "create_branch": bool(create
                                              and ctx.facts.get("branch_name")),
                        "commits": commit_count,
                        "merged": False,
                        "conflicts_resolved": [],
                        "conflicts_left": conflicted,
                        "strategy": None,
                        "note": ("conflict without a declared strategy — "
                                 "merge aborted; nothing was lost"),
                        "log": [], "clean": not st2.strip(),
                    }
                    art.ok = True
                    return
                for path in conflicted:
                    sh(f"git checkout --{strategy} -- {shlex.quote(path)}")
                    resolved.append(path)
                sh("git add -A")
                msg = f"Merge branch '{branch}' (resolved: {strategy})"
                rc, out, err = sh(f"git commit -m {shlex.quote(msg)}")
                blob = out + err
            if rc != 0 and "Already up to date" not in blob and \
                    "Fast-forward" not in blob:
                raise RuntimeError(f"merge failed: {blob[-300:]}")

            rc, log_out, _ = sh(f"git log --format=%s -n 15 {shlex.quote(str(target))}")
            rc, status_out, _ = sh("git status --porcelain")
            art.code = "git checkout -B/-b + add/commit + merge (+ conflict resolution)"
            art.answer = {
                "branch": branch,
                "create_branch": bool(create and ctx.facts.get("branch_name")),
                "commits": commit_count,
                "merged": True,
                "conflicts_resolved": resolved,
                "strategy": ctx.facts.get("conflict_strategy"),
                "log": log_out.strip().splitlines(),
                "clean": not status_out.strip(),
            }
            art.ok = True
        return Plan("git_workflow", "GIT-WF", self.name, [step])

    def _substitute(self, content, ctx):
        """Context passing: replace {key} templates from chained facts."""
        out = str(content)
        for k, v in (ctx.facts or {}).items():
            if isinstance(v, (int, str, float)) and f"{{{k}}}" in out:
                out = out.replace(f"{{{k}}}", str(v))
        return out
