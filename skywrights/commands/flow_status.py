"""scripts/flow-status.py: reads the plan (skywrights/plan/status.py) or hands a command its own job.

usage: see skywrights/plan/status.py
"""

import sys

from skywrights.plan.status import _Bytes, run


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) > 1 and argv[1] == "--eval":  # the run's record, written by skywrights/commands/evaluate.py
        from skywrights.commands import evaluate
        return evaluate.main(argv[:1] + argv[2:])
    if len(argv) > 1 and argv[1] in ("--brainstorm-page", "--page"):  # the brainstorm as a review page, skywrights/pages/brainstorm_page.py
        from skywrights.pages import brainstorm_page
        return brainstorm_page.main(argv[:1] + argv[2:])
    if len(argv) > 1 and argv[1] == "--clean":  # the brainstorm's spent files, skywrights/commands/clean.py
        from skywrights.commands import clean
        return clean.main(argv[:1] + argv[2:], sys.stdout, sys.stderr)
    if len(argv) > 2 and argv[1] == "--import":  # start the plan from a Spec Kit or OpenSpec task list
        from skywrights.commands import importer
        return importer.main(argv[2:] + argv[:1])
    if len(argv) > 2 and argv[1] == "--fix":  # a one-ticket plan from the session's diagnosis, guides/fix.md
        from skywrights.commands import fixer
        return fixer.main(argv[2:] + argv[:1])
    sys.stdout.flush()
    if len(argv) > 1 and argv[0] != "" and argv[1] == "--doctor":  # why a run stopped, skywrights/commands/doctor.py
        from skywrights.commands import doctor
        return doctor.main(argv[:1] + argv[2:], _Bytes(sys.stdout.buffer), _Bytes(sys.stderr.buffer))
    return run(argv, _Bytes(sys.stdout.buffer), _Bytes(sys.stderr.buffer))
