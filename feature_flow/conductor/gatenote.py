"""The reviewer's note on what the conductor's gate proved at the reviewed commit (moved out of buildchecks.py)."""

from feature_flow.infra import git
from feature_flow.conductor import gateskip
from feature_flow.plan import tickets


def gate_note(c, sha):
    """One sentence for a reviewer: whether the conductor's gate passed the whole Test command at sha. It claims a
    pass only when the record says the whole Test command passed at exactly sha, so a later commit never counts."""
    if not c.gate_on:
        return ("the conductor's gate is off for this run, so nothing ran the whole Test command for you: run a Done "
                "when bullet that asks for it yourself")
    kind, _, at = c.get("gate_at", "").partition(" ")
    short = (sha or "")[:12]
    command = tickets.commands_value(c.at(c.commands), "Test").strip()
    if not command:
        return ("this plan's commands.md has no Test command, so the conductor's gate ran no test suite: a Done when "
                "bullet that asks for the tests to pass is NOT MET unless you run them yourself and they pass")
    folder = getattr(c, "folder", None)
    if (kind == "full" and sha and at == sha and git.head(cwd=folder) == sha
            and git.is_clean(cwd=folder) and gateskip.current(c)):
        if c.get("gate_reused", "") == sha:
            return ("the conductor reused the whole Test command (`%s`) that passed at commit %s because the clean "
                    "commit, commands and changed paths match. Count only this exact command and exit 0 as "
                    "MET (conductor). Verify subsets, other flags, additional output requirements or changed inputs "
                    "separately." % (command, short))
        return ("the conductor's gate ran the whole Test command (`%s`) at commit %s and it passed. "
                "Count only this exact command and exit 0 as MET (conductor). Verify subsets, other flags, "
                "additional output requirements or changed inputs separately." % (command, short))
    if kind == "full" and at == sha and c.get("gate_inputs") == "uncached":
        return "The full gate passed at %s. Local inputs could not be fingerprinted. Recheck before relying on it." % short
    return ("the conductor's gate did not pass the whole Test command at commit %s with verified current inputs. "
            "Check uncovered bullets yourself where this pass permits commands." % short)
