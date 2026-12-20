"""Check a committed, scoped change against the project's configuration at its approved base."""

import os
from pathlib import Path

from feature_flow.infra import git
from feature_flow.plan import commands, tickets
from feature_flow.verify import checks, floorguard, gate


def clean(cwd=None):
    return git.tracked_clean(cwd) and all(
        path.startswith((".feature-flow/state/", ".feature-flow/reports/")) for path in git.changes(cwd)
    )


def verify(feature, base, scope, *, cwd=None, require_evidence=False):
    """GateResult codes: 0 verified, 1 repair, 2 blocked, 3 escalate for review."""
    outcomes = []

    def stop(reason, code=2):
        return checks.GateResult(code, reason, outcomes)

    try:
        root = Path(cwd or ".").resolve()
        top = git.toplevel(root)
        if not top or top.resolve() != root or not base or not git.is_ancestor(base, "HEAD", root):
            return stop("Direct verification requires a valid baseline in the project root.")
        if not clean(root):
            return stop("Commit the scoped change and leave the worktree clean.")
        head = git.head(root)
        paths = git.changed_paths(base, head, root)
        if not paths:
            return stop("No change to verify.")
        if not scope or isinstance(scope, str) or set(paths).difference(scope):
            return stop("Change exceeds the approved file list.", 3)
        config = commands.project(root)
        if config.is_symlink() or config.parent.is_symlink():
            return stop("Project commands must be a regular tracked file.")
        if any(path.startswith((".feature-flow/", ".github/", ".agents/", ".claude/")) for path in paths):
            return stop("Protected Feature Flow files changed.", 3)
        text = git.show_text("%s:%s" % (base, commands.project().as_posix()), root)
        if commands.read(config).text != text:
            return stop("Project commands differ from the approved baseline.")
        document = commands.parse(text)
        if document.errors:
            return stop(document.errors[0])
        if document.value("Acceptance"):
            return stop("Independent acceptance requires a planned run.", 3)
        protected = (tickets.sensitive_patterns(text) + tickets.rules_paths(text)
                     + commands.paths(document.value("Shared")) + [(os.environ.get("FLOW_DIR") or "plans").rstrip("/") + "/"])
        if any(tickets.matches_sensitive(path, protected) for path in paths):
            return stop("Sensitive, shared or protected paths require review.", 3)
        findings = floorguard.direct_findings(base, document, root)
        if findings:
            return stop(findings, 3)
        rules = git._git("config", "--get", "core.whitespace", cwd=root, check=False).stdout.strip()
        if "cr-at-eol" not in rules:
            rules = (rules + ",cr-at-eol").lstrip(",")
        whitespace = git._git("-c", "core.whitespace=" + rules, "diff", "--check", base, head, "--",
                              cwd=root, check=False)
        if whitespace.returncode:
            return stop(whitespace.stdout or whitespace.stderr, 1)
        chunks = []
        code = gate.run(feature, chunks.append, chunks.append, quick=True, cwd=root, changed=paths,
                        outcomes=outcomes, document=document, base=base, require_evidence=require_evidence)
        if git.head(root) != head or not clean(root):
            return stop("Workspace changed during verification. Verify a clean revision again.")
        if not code and not any(item.key in ("Quick", "Test") for item in outcomes):
            return stop("No required test command ran.")
        return checks.GateResult(code, "".join(chunks), outcomes)
    except (OSError, RuntimeError, ValueError) as problem:
        return stop(str(problem))
