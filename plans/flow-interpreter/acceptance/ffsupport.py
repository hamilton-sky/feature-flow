"""Shared helpers of the flow-interpreter acceptance tests: a scripted conductor session, a driver that plays the
session the way the skill does, the editing of a version 3 flow document and the blocks CLI. Not a test file.

Nothing here knows how the interpreter is built. A session is played through scripts/flow.py (FLOW_TRUSTED=1, as
tests/py/test_golden.py does); a flow document is committed as plans/f/flow.json before `start`.
"""

import copy
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tests" / "py"))
sys.path.insert(0, str(ROOT))

from test_golden import ACCEPT, PASS, PYTHON, SPEC, Session  # noqa: E402  (the repo's own scripted-session helper)

T = "plans/f/tasks/%s.md"
MODES = ("fix", "small", "feature", "careful", "explore")
# passes once feature.txt says done, as the work of a ticket makes it
PASSES_WHEN_BUILT = ("import sys\ntry:\n    text = open('feature.txt').read().strip()\nexcept OSError:\n"
                     "    text = ''\nsys.exit(0 if text == 'done' else 1)\n")
ALWAYS_PASSES = "import sys\nsys.exit(0)\n"


def mode_flow_v3(test, mode):
    try:
        from feature_flow.plan.block_modes_v3 import mode_flow_v3 as make
    except ImportError as err:
        test.fail("feature_flow.plan.block_modes_v3.mode_flow_v3 does not exist yet: %s" % err)
    return make(mode)


def deep(value):
    return copy.deepcopy(value)


def step(flow, ident):
    return next((s for s in flow["steps"] if s["id"] == ident), None)


def ticket_steps(flow):
    return step(flow, "tickets")["inputs"]["steps"]


def drop_step(flow, ident):
    """The flow without the step, and without any link to it."""
    flow = deep(flow)
    flow["steps"] = [s for s in flow["steps"] if s["id"] != ident]
    for s in flow["steps"]:
        if "needs" in s:
            s["needs"] = [n for n in s["needs"] if n != ident]
        for key in ("steps", "then", "otherwise"):
            if isinstance(s.get("inputs", {}).get(key), list):
                s["inputs"][key] = [n for n in s["inputs"][key] if n != ident]
    return flow


def blocks(*args, stdin=b""):
    """feature-flow blocks ... run from outside, like a user: (exit code, stdout text, stderr text)."""
    env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1")
    with tempfile.TemporaryDirectory(prefix="ff-accept-") as cwd:
        run = subprocess.run([sys.executable, "-m", "feature_flow", "blocks", *args], cwd=cwd, env=env,
                             input=stdin, capture_output=True, timeout=120)
    return run.returncode, run.stdout.decode("utf-8"), run.stderr.decode("utf-8")


def blocks_json(test, *args, stdin=b"", code=0):
    rc, out, err = blocks(*args, stdin=stdin)
    test.assertEqual(rc, code, (out, err))
    try:
        return json.loads(out)
    except ValueError:
        test.fail("blocks %s printed no JSON: %r %r" % (" ".join(args), out[:200], err[:200]))


def scaffold(test, name):
    """The scaffold step `blocks get <name> --version 3` gives, as a step a planner fills in."""
    got = blocks_json(test, "get", name, "--version", "3")
    test.assertIn("scaffold", got)
    return deep(got["scaffold"])


def validate(test, flow, code=None):
    """(exit code, validation result) of `blocks validate -` for a flow document."""
    rc, out, err = blocks("validate", "-", stdin=json.dumps(flow).encode("utf-8"))
    try:
        result = json.loads(out)
    except ValueError:
        test.fail("blocks validate printed no JSON: %r %r" % (out[:200], err[:200]))
    if code is not None:
        test.assertEqual(rc, code, (out, err))
    return rc, result


def issues_text(result):
    return json.dumps(result.get("issues", []))


def classify(test, flow):
    """The class `blocks diff` gives a flow against its mode's template."""
    return blocks_json(test, "diff", "-", stdin=json.dumps(flow).encode("utf-8"))


def new_session(test, mode, flow=None, plan=None, acceptance=True, **env):
    """A scripted session of `mode`. flow: a document committed as plans/f/flow.json (None: no flow.json)."""
    plan = plan or (("01-a", "A", "—", ["Level: 2"]), ("02-b", "B", "01", ["Level: 2"]))
    commands = "Mode: %s\n" % mode
    if acceptance:
        commands += "Acceptance: `%s %s`\n" % (PYTHON, ACCEPT)
    env = dict({"FLOW_TICKETS_PER_SESSION": "99", "FLOW_SCOUTS": "off"}, **env)
    s = Session(test, plan, commands=commands, spec=SPEC, **env)
    if flow is not None:
        s.write("plans/f/flow.json", json.dumps(flow, indent=2) + "\n")
        s.repo.commit("plan(f): approve flow")
    return s


def log_events(s):
    """[(ticket column, event text)] of the run log."""
    out = []
    for line in s.repo.log().splitlines():
        parts = line.split(",", 2)
        if len(parts) == 3:
            out.append((parts[1], parts[2]))
    return out


class Played:
    """What a driven session printed (`lines`, in order) and what it logged, interleaved (`timeline`)."""

    def __init__(self):
        self.lines = []
        self.timeline = []
        self.seen = 0
        self.last = ""

    def kinds(self):
        return [line.split()[0] if line.strip() else "" for line in self.lines]

    def index(self, entry, start=0):
        for i in range(start, len(self.timeline)):
            if self.timeline[i] == entry or (entry.endswith("*") and self.timeline[i].startswith(entry[:-1])):
                return i
        return -1


def drive(s, tests=PASSES_WHEN_BUILT, answer="Use the existing module.", limit=40, done_from=2, lone=True,
          until=None):
    """Play a session until DONE, a STOP, or a line it does not know. The builder writes feature.txt in tickets
    from number done_from on, and in the plan's only ticket when `lone`; the reviewer passes; the tester writes
    `tests`; a consultant answers. With `until` (a line prefix) it returns, without acting, at the first line that
    starts with it. Returns Played."""
    played = Played()

    def note():
        events = log_events(s)
        for column, text in events[played.seen:]:
            played.timeline.append("LOG " + text + ("" if column in ("-", "") else " [%s]" % column))
        played.seen = len(events)

    for _ in range(limit):
        rc, out = s.call("next")
        note()
        first = out.splitlines()[0] if out else ""
        kind = first.split()[0] if first.split() else ""
        played.lines.append(first)
        played.timeline.append("LINE " + first)
        played.last = out
        if until and first.startswith(until):
            break
        if kind == "BUILD":
            rel, num = first.split()[1], first.split()[2]
            files = {"work-%s.txt" % num: "work\n"}
            if int(num) >= done_from or (lone and len(list((s.dir / "plans/f/tasks").glob("*.md"))) == 1):
                files["feature.txt"] = "done\n"
            s.build(rel, files)
        elif kind == "REVIEW":
            s.verdict(PASS * 2 if first.endswith(" pair") else PASS)  # a pair review's file holds both replies
        elif kind == "TEST":
            s.write(ACCEPT, tests)
            s.repo.commit("test(f): acceptance tests")
        elif kind == "ASK":
            s.verdict("## Answer\n\n%s\n\nANSWER: GIVEN\n" % answer)
        else:
            break
        note()
    return played


def detach(flow, ident):
    """Take a ticket step out of the chain: the steps that needed it need what it needed. Returns the step."""
    mover = step(flow, ident)
    for other in flow["steps"]:
        if other is not mover and ident in other.get("needs", []):
            other["needs"] = [n for n in other["needs"] if n != ident] + [
                n for n in mover.get("needs", []) if n not in other["needs"]]
    ticket_steps(flow).remove(ident)
    return mover


def move_ticket_step(flow, ident, after=None, before=None):
    """The flow with ticket step `ident` placed after (or before) another ticket step, its needs rewired."""
    flow = deep(flow)
    mover = detach(flow, ident)
    names = ticket_steps(flow)
    if after:
        for other in flow["steps"]:
            if other is not mover and after in other.get("needs", []) and other["id"] in names:
                other["needs"] = [ident if n == after else n for n in other["needs"]]
        mover["needs"] = [after]
        names.insert(names.index(after) + 1, ident)
    else:
        target = step(flow, before)
        mover["needs"] = list(target.get("needs", []))
        target["needs"] = [ident]
        names.insert(names.index(before), ident)
    return flow


def add_ticket_step(flow, new, before=None, needs=None):
    """The flow with `new` appended to the ticket steps (or put before ticket step `before`, which then needs it)."""
    flow = deep(flow)
    names = ticket_steps(flow)
    new = deep(new)
    if before:
        target = step(flow, before)
        new["needs"] = list(needs if needs is not None else target.get("needs", []))
        target["needs"] = [new["id"]]
        names.insert(names.index(before), new["id"])
    else:
        if needs is not None or names:
            new["needs"] = list(needs if needs is not None else [names[-1]])
        names.append(new["id"])
    flow["steps"].append(new)
    return flow


def named(new, ident, **inputs):
    new = deep(new)
    new["id"] = ident
    new["inputs"].update(inputs)
    return new
