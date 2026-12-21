"""A synthetic offline worker for contract tests. Use it as `--launcher fake:<path to this file>`.

Feature Flow starts it as `python worker.py <role> <model>` with the prompt on stdin and reads the reply
from stdout. It never calls a model or the network. CONTRACT_WORKER_MODE selects a behavior:
  (unset)      builders resolve the next open ticket (or edit notes/greeting.txt for a Quick task) and commit
  noop         builders change nothing, so verification cannot succeed
  review-fail  every reviewer answers REVIEW: FAIL
CONTRACT_WORKER_LOG, when set, names a file that receives one line per call (role and mode).
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

role = sys.argv[1] if len(sys.argv) > 1 else ""
prompt = sys.stdin.read()
mode = os.environ.get("CONTRACT_WORKER_MODE", "")
if os.environ.get("CONTRACT_WORKER_LOG"):
    with open(os.environ["CONTRACT_WORKER_LOG"], "a") as log:
        log.write("%s %s\n" % (role, mode))


def git(*args):
    subprocess.run(["git"] + list(args), check=True, stdout=subprocess.DEVNULL)


def next_open_ticket():
    for path in sorted(Path("plans").glob("*/tasks/*.md")):
        if "Status: resolved" not in path.read_text().splitlines()[:20]:
            return path
    return None


if role == "flow-scout":
    print(json.dumps(dict(route="quick", scope=["notes/greeting.txt"], risk="low", reason="one local note")))
elif role == "ticket-builder":
    ticket = next_open_ticket()
    if mode == "noop":
        print("changed nothing\nSTATUS: done")
    elif ticket is not None:
        ticket.write_text(re.sub(r"(?m)^Status: .*$", "Status: resolved", ticket.read_text()))
        Path("work-%s.txt" % ticket.stem).write_text("work\n")
        git("add", "-A")
        git("commit", "-qm", "feat: " + ticket.stem)
        print("built\nSTATUS: done")
    else:
        Path("notes").mkdir(exist_ok=True)
        Path("notes/greeting.txt").write_text("hello\n")
        git("add", "--", "notes/greeting.txt")
        git("commit", "-qm", "edit greeting")
        print("STATUS: done\nEVIDENCE: Edited the greeting")
elif role == "ticket-reviewer":
    print("not good\nREVIEW: FAIL" if mode == "review-fail" else "fine\nREVIEW: PASS")
elif role == "flow-tester":
    print("tests written\nSTATUS: done")
else:
    print("## Answer\n\nok\n\nANSWER: GIVEN")
