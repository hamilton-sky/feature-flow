"""A synthetic offline worker for contract tests. Use it as `--launcher fake:<path to this file>`.

Feature Flow starts it as `python worker.py <role> <model>` with the prompt on stdin and reads the reply
from stdout. It never calls a model or the network. CONTRACT_WORKER_MODE selects a behavior:
  (unset)      builders resolve the next open ticket (or edit notes/greeting.txt for a Quick task) and commit
  noop         builders change nothing, so verification cannot succeed
  limit        builders fail the way a provider usage limit does (exit 1, message on stderr)
  ask          builders stop with a question for the user (a clarification, not an approval)
CONTRACT_WORKER_ROUTE selects what the routing scout answers (default quick; "feature" makes a planless
task draft a plan, which the planner and plan reviewer roles below then supply).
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
if mode == "limit" and role == "ticket-builder":
    sys.stderr.write("Claude usage limit reached. Your limit will reset at 3pm (UTC).\n")
    sys.exit(1)
if os.environ.get("CONTRACT_WORKER_LOG"):
    with open(os.environ["CONTRACT_WORKER_LOG"], "a") as log:
        log.write("%s %s\n" % (role, mode))


def git(*args):
    subprocess.run(["git"] + list(args), check=True, stdout=subprocess.DEVNULL)


def next_open_ticket():
    for path in sorted(Path("plans").glob("*/tasks/*.md")):
        if not re.search(r"(?m)^Status: (resolved|submitted)$", "\n".join(path.read_text().splitlines()[:20])):
            return path
    return None


if role == "flow-scout":
    route = os.environ.get("CONTRACT_WORKER_ROUTE", "quick")
    print(json.dumps(dict(route=route, scope=["notes/greeting.txt"] if route == "quick" else [],
                          risk="low", reason="one local note")))
elif role == "feature-planner":
    drafts = sorted(Path(".feature-flow/state/draft").iterdir())
    root = drafts[0]
    (root / "tasks").mkdir(parents=True, exist_ok=True)
    (root / "spec.md").write_text("# Spec\nMode: feature\n")
    (root / "map.md").write_text("# Map: %s\n" % root.name)
    (root / "learnings.md").write_text("# Learnings: %s\n" % root.name)
    (root / "tasks" / "01-note.md").write_text(
        "# Note\n\nType: task\nStatus: open\nBlocked by: -\nTest first: no\nCheck: none a synthetic fixture\n\n"
        "body\n\n## Done when\n\n- x\n\n## Answer\n")
    print("PLAN: READY")
elif role == "plan-reviewer":
    print("PLAN-REVIEW: PASS")
elif role == "ticket-builder":
    ticket = next_open_ticket()
    if mode == "ask":
        print("STATUS: ask\nASK: user\nEVIDENCE: Which greeting should it be?")
    elif mode == "noop":
        print("changed nothing\nSTATUS: done")
    elif ticket is not None:
        text = ticket.read_text()
        status = "submitted" if re.search(r"(?m)^Story: ", text) else "resolved"  # the conductor resolves story tickets
        ticket.write_text(re.sub(r"(?m)^Status: .*$", "Status: " + status, text))
        Path("work-%s.txt" % ticket.stem).write_text("work\n")
        git("add", "-A")
        git("commit", "-qm", "feat: " + ticket.stem)
        print("built\nSTATUS: done")
    else:
        Path("notes").mkdir(exist_ok=True)
        note = Path("notes/greeting.txt")
        note.write_text((note.read_text() if note.exists() else "") + "hello\n")  # every call changes the file
        git("add", "--", "notes/greeting.txt")
        git("commit", "-qm", "edit greeting")
        print("STATUS: done\nEVIDENCE: Edited the greeting")
elif role == "ticket-reviewer":
    print("fine\nREVIEW: PASS")
elif role == "flow-tester":
    print("tests written\nSTATUS: done")
else:
    print("## Answer\n\nok\n\nANSWER: GIVEN")
