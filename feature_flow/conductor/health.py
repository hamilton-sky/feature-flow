"""Code health: what pyrepnix (https://github.com/hamilton-sky/pyrepnix) says about the repository, at the start of a
run and at its end, so eval shows whether the run left the repo with fewer checks or new findings.

feature-flow never imports or installs pyrepnix (`pip install feature-flow-cli[health]` does). When `pyrepnix` is on
PATH and commands.md has no `Health: off` line, the first start of a run keeps `pyrepnix audit` (which checks the repo
has: tests, lint, types, coverage...) in the state folder. At the end, before DONE, a second audit is compared with
it, and `pyrepnix check <category> --changed <start>` runs each check the repo has on the files the run changed (not
tests and coverage: the gate already ran the suite), within CHECK_SECONDS in all. The report goes to
flow-<feature>.health; eval and the unattended result file read it.

A category the repo had at the start and lost by the end (a lint step or a coverage threshold removed) stops a careful
run, unless commands.md's `Floor: allow config, reason: ...` line allows config changes; other modes log it as a
warning. Nothing else here ever stops a run: a missing tool, an error or a timeout is a line in the report.
"""

import json
import os
import shutil
import subprocess
import time

from feature_flow.conductor.errors import Stop
from feature_flow.infra import git, state
from feature_flow.plan import tickets
from feature_flow.verify import floorguard

RANK = {"missing": 0, "partial": 1, "covered": 2}
SLOW = ("tests", "coverage", "property-testing")  # run the suite: the gate already did
AUDIT_SECONDS = 60
CHECK_SECONDS = 300  # for every category together


def exe(c):
    """The pyrepnix command when health is on for this run, else None."""
    if os.environ.get("FLOW_HEALTH", "auto") == "off":  # the test suites' switch: fixtures never run a real pyrepnix
        return None
    if tickets.commands_text_value(c.show_head(c.commands), "Health").strip().lower() == "off":
        return None
    return shutil.which("pyrepnix")


def _path(c, kind):
    return state.file_path(c.state_file.parent, c.feature, kind)


def audit(cmd, top):
    """{category: "covered" | "partial" | "missing"} from `pyrepnix audit --format json`, or None."""
    try:
        out = subprocess.run([cmd, "audit", "--format", "json"], cwd=str(top), stdin=subprocess.DEVNULL,
                             capture_output=True, text=True, timeout=AUDIT_SECONDS)
        rows = json.loads(out.stdout).get("categories") or []
        return {r["category"]: r["coverage"] for r in rows if r.get("coverage") in RANK}
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError, KeyError, TypeError):
        return None


def start(c):
    """Keep the audit at the run's first start. A later start (a resume, a takeover) keeps the first one."""
    cmd = exe(c)
    path = _path(c, "health-start")
    if cmd is None or path.is_file():
        return
    found = audit(cmd, c.top)
    if found is None:
        c.log("HEALTH-SKIP audit failed")
        return
    path.write_text(json.dumps({"sha": git.head(cwd=str(c.top)), "categories": found}, sort_keys=True) + "\n", encoding="utf-8")
    c.log("HEALTH-START %d covered" % sum(1 for v in found.values() if v == "covered"))


def compare(before, after):
    """(gained, lost): the categories whose coverage went up, and down, from before to after."""
    gained = sorted(k for k, v in after.items() if RANK[v] > RANK.get(before.get(k, "missing"), 0))
    lost = sorted(k for k, v in before.items() if RANK[v] > RANK.get(after.get(k, "missing"), 0))
    return gained, lost


def check(cmd, top, base, categories, changed, seconds=CHECK_SECONDS):
    """{"new": {category: n}, "elsewhere": n, "errors": [...], "skipped": [...]}: findings of each category's checks
    in the changed files (new), and outside them (elsewhere: whole-program tools report every file)."""
    out = {"new": {}, "elsewhere": 0, "errors": [], "skipped": []}
    deadline = time.monotonic() + seconds
    for category in categories:
        left, run = deadline - time.monotonic(), None
        if left < 5:
            out["skipped"].append(category)
            continue
        try:
            run = subprocess.run([cmd, "check", category, "--changed", base, "--format", "json", "--no-baseline"],
                                 cwd=str(top), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=left)
            results = json.loads(run.stdout).get("results") or []
        except subprocess.TimeoutExpired:
            out["errors"].append("%s: timed out" % category)
            continue
        except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
            out["errors"].append("%s: no report (exit %s)" % (category, getattr(run, "returncode", "?")))
            continue
        for result in results:
            if result.get("status") == "error":
                out["errors"].append("%s: %s could not run" % (category, result.get("provider", "?")))
            for finding in result.get("findings") or []:
                if finding.get("file") in changed:
                    out["new"][category] = out["new"].get(category, 0) + 1
                else:
                    out["elsewhere"] += 1
    return out


def end(c):
    """Every ticket is done: audit again, check the changed files, write the report. A careful run stops when a
    category was lost and commands.md does not allow config changes."""
    cmd = exe(c)
    first = state.read_text(_path(c, "health-start"))
    if cmd is None or first is None:
        return
    try:
        begun = json.loads(first)
        base, before = begun["sha"], begun["categories"]
    except (ValueError, KeyError, TypeError):
        return
    after = audit(cmd, c.top)
    if after is None:
        c.log("HEALTH-SKIP audit failed")
        return
    gained, lost = compare(before, after)
    head = git.head(cwd=str(c.top))
    try:
        changed = set(git.changed_paths(base, head, cwd=str(c.top)))
    except RuntimeError:
        changed = None
    ran = sorted(k for k, v in after.items() if v != "missing" and k not in SLOW)
    found = check(cmd, c.top, base, ran, changed) if changed else {"new": {}, "elsewhere": 0, "errors": [], "skipped": []}
    if changed is None:
        found["errors"].append("git diff failed")
    report = {"base": base, "head": head, "before": before, "after": after, "gained": gained, "lost": lost,
              "checked": ran, **found}
    _path(c, "health").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    c.log("HEALTH-END " + line(report))
    if lost and careful_stop(c):
        raise Stop("code health went down in %s: the repo no longer has %s (pyrepnix audit, start %s against HEAD). "
                   "put the check back, or allow it in commands.md with `Floor: allow config, reason: <why>`"
                   % (c.feature, ", ".join(lost), base[:12]))
    _path(c, "health-start").unlink()


def careful_stop(c):
    """True when a lost category stops this run: careful mode, and no `Floor: allow config` in commands.md."""
    if (c.settings.mode or "") != "careful":
        c.log("HEALTH-LOST warning only, mode %s" % (c.settings.mode or "none"))
        return False
    allowed, _, _ = floorguard.plan_allow(c.show_head(c.commands))
    return "config" not in allowed.split()


# ---- what eval and the result file show ----------------------------------------------

def read(folder, feature):
    """The report end() wrote, or None."""
    try:
        return json.loads(state.read_text(state.file_path(folder, feature, "health")) or "null")
    except ValueError:
        return None


def line(report):
    """One line: covered before -> after, gained and lost, new findings in the changed files."""
    if not report:
        return ""
    covered = [sum(1 for v in report[k].values() if v == "covered") for k in ("before", "after")]
    text = "%d -> %d covered" % tuple(covered)
    if report.get("gained"):
        text += " (+%s)" % ", +".join(report["gained"])
    if report.get("lost"):
        text += " (lost %s)" % ", ".join(report["lost"])
    new = report.get("new") or {}
    text += "; %d new finding(s) in changed files%s" % (
        sum(new.values()), " (%s)" % ", ".join("%s %d" % kv for kv in sorted(new.items())) if new else "")
    if report.get("errors") or report.get("skipped"):
        text += "; not checked: %s" % ", ".join(report.get("errors", []) + report.get("skipped", []))
    return text
