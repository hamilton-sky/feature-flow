"""Terminal decisions for run. CI and redirected input always return control to the caller."""

from enum import Enum
import sys

from skywrights.infra import exits


class Mode(str, Enum):
    INTERACTIVE = "interactive"
    CI = "ci"

    @property
    def driver(self):
        return "agent" if self is Mode.CI else "person"

    def require_match(self, saved):
        if saved != self:
            raise Stop("blocked", "resume with the original execution mode (%s)" % saved)



class Stop(Exception):
    def __init__(self, status, reason, code=exits.STOP):
        super().__init__(reason)
        self.status, self.code = status, code


def ask(mode, question, why):
    if mode != "interactive" or not sys.stdin.isatty() or not sys.stderr.isatty():
        return ""
    print(why, question, sep="\n", file=sys.stderr, flush=True)
    return sys.stdin.readline().strip()


def approve(mode, supplied, digest, folder, route):
    if supplied == digest:
        return
    if not supplied:
        answer = ask(mode, "Approve this exact plan and its commands? Type yes to continue.",
                     f"Review {folder} ({route}, digest {digest}). Approval allows builders to edit files, "
                     "run project commands and commit changes.")
        if answer.lower() == "yes":
            return
    raise Stop("approval_required", "review the plan and project commands, then supply their digest with --approve", exits.ASK_USER)


def clarify(mode, question):
    answer = ask(mode, question, "The task leaves this decision open. Answer to continue or press Enter to pause.")
    if not answer:
        raise Stop("clarification_required", question, exits.ASK_USER)
    return answer
