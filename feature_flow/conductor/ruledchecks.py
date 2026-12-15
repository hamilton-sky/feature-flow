"""Done when checks that run the feature's acceptance suite while the product owner has ruled some of its tests
wrong. The tester changes those tests only at the end of the run, so until then such a check cannot pass, and failing
it would send a finished ticket back to a builder who may not touch the tests. It is run and reported instead, and
the conductor's own acceptance run at the end judges the suite."""

from feature_flow.plan import tickets
from feature_flow.verify import proof


def split(c, found):
    """(checks to judge, checks to run but not judge): the second are the checks whose command starts with the
    commands.md `Acceptance:` command, and only while the run holds a ruling (accept_rulings) the tester still owes."""
    owed = getattr(c, "all", {}).get("accept_rulings", "").strip()
    command = tickets.commands_value(c.at(c.commands), "Acceptance") if owed else ""
    if not command:
        return found, []
    ruled = [x for x in found if x.command.strip().startswith(command.strip())]
    return [x for x in found if x not in ruled], ruled


def run(c, ruled, cwd=None):
    """Run the ruled checks and return notes for the reviewer; a failure is logged, never returned as a failure."""
    if not ruled:
        return []
    ok, report = proof.run_checks(ruled, c.gate_timeout, cwd=cwd)
    c.log("DONEWHEN-REFERRED %d" % len(ruled) if not ok else "DONEWHEN-PASS")
    if ok:
        return ["the conductor ran %d acceptance check(s) of this ticket and they pass" % len(ruled)]
    return ["%d Done when check(s) run the acceptance suite, which still fails while the tester owes the product "
            "owner's TEST WRONG ruling(s); the conductor's acceptance run at the end judges it, so count them as "
            "REFERRED (conductor), not NOT MET. what it printed: %s" % (len(ruled), " ".join(report.split())[:1200])]
