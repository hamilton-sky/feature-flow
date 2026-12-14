"""The checks a story's tickets get one by one after their builder is done: Smoke, then the cheap checks of a
checkpointed ticket. The full Test command and the Done when checks run once, at the story's end (checkpoint)."""

from feature_flow.verify import checks, gate
from feature_flow.conductor import buildchecks, guards


class Smoke:
    """The plan's Smoke command, run in the ticket's folder at the ticket's last commit."""

    def run(self, c):
        command = guards.smoke_command(c)
        if not command:
            return None, "", []
        result = checks.smoke(command, c.gate_timeout, cwd=getattr(c, "folder", None))
        if result.ok:
            return None, "", []
        text = result.out + ("\nsmoke test timed out after %d minutes\n" % c.gate_timeout if result.timed_out else "")
        return "smoke", "the smoke test fails with this ticket's commits. command: %s\n\n%s" % (
            command, gate.tail(text)), []


def ticket_checks(c):
    """The checks of one ticket of a story, in order. Quick runs only with a Quick command."""
    quick = [buildchecks.Gate(quick=True)] if c.has_quick() else []
    return [Smoke()] + quick + [buildchecks.FloorGuard(), buildchecks.Footprint(), buildchecks.TestFirst()]
