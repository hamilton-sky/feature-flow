"""Shared driver for the dynamic-flow acceptance tests: a throwaway git repo with a plan and a scripted session.

Everything here calls the system from outside: the conductor through scripts/flow-trust.py (the runner the skill
uses), `python -m feature_flow blocks ...` for the CLI, and the MCP server over stdio. Builds and reviews are
scripted: the driver commits a ticket's files and writes the reviewer's reply. No model runs.
"""

import copy
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tests" / "py"))

from helpers import Repo, ticket_text  # the project's own test helper

PY = '"%s"' % sys.executable
PASS = "fine\nREVIEW: PASS\n"
FAIL = "SPEC\n\n1. blocker work-01-a.txt: the work is wrong - write it again\n\nREVIEW: FAIL\n"
HAS_JSONSCHEMA = True
try:
    import jsonschema  # noqa: F401
except ImportError:  # pragma: no cover
    HAS_JSONSCHEMA = False
requires_blocks = unittest.skipUnless(HAS_JSONSCHEMA, "install the blocks extra (jsonschema)")

TRUST_RE = re.compile(r"^TRUST ([0-9a-f]{16}\.[0-9a-f]{16})$")


def cli(cwd, *args, stdin=None, env=None):
    """`python -m feature_flow <args>` run in cwd. Returns (exit code, stdout, stderr) as text."""
    full = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}
    full.update(PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1")
    full.update(env or {})
    run = subprocess.run([sys.executable, "-m", "feature_flow", *args], cwd=str(cwd), env=full, input=stdin,
                         capture_output=True, text=True, timeout=120)
    return run.returncode, run.stdout, run.stderr


def mode_flow(mode="careful", version=2, **extra):
    """The built-in template of a mode from `blocks mode`, written as a flow of the given version."""
    code, out, err = cli(ROOT, "blocks", "mode", mode)
    assert code == 0, err
    flow = json.loads(out)
    flow["version"] = version
    flow.update(extra)
    return flow


def step_of(flow, step_id):
    return next(step for step in flow["steps"] if step["id"] == step_id)


def append_step(flow, step):
    """Append a step the way a flow lists it: a root step (one with `at`) is also named in the template's
    container; a step reached only through a route is just added to the list."""
    if "at" in step:
        if step["at"] == "after_tickets":
            step_of(flow, "build-approved")["inputs"]["then"].append(step["id"])
        else:
            step_of(flow, "tickets")["inputs"]["steps"].append(step["id"])
    flow["steps"].append(step)
    return flow


def flow_with(steps, mode="careful", **extra):
    flow = mode_flow(mode, **extra)
    for step in steps:
        append_step(flow, copy.deepcopy(step))
    return flow


# The example of the spec (Interfaces), appended to `blocks mode careful`.
AUTH_TOUCH = {"id": "auth-touch", "type": "when", "version": 2, "at": "after_review",
              "inputs": {"condition": {"touches": "src/auth/"}, "then": ["security-review"]},
              "reason": "Sign-in code gets a security review even at level 2."}
SECURITY_REVIEW = {"id": "security-review", "type": "review", "version": 2,
                   "inputs": {"reviewers": 1, "rounds": 2, "on_fail": "build", "scope": "ticket",
                              "specialty": "security"},
                   "reason": "Probe the sign-in change as a hostile caller."}
TWICE_FAILED = {"id": "twice-failed", "type": "when", "version": 2, "at": "on_fail",
                "inputs": {"condition": {"failures": {"at_least": 2}}, "then": ["next-move"]},
                "reason": "Two failed rounds usually mean the plan, not the code."}
NEXT_MOVE = {"id": "next-move", "type": "decide", "version": 2,
             "inputs": {"by": "flow-architect", "question": "This ticket failed twice. What next?",
                        "options": [{"id": "rebuild", "label": "Build again with the findings", "then": ["build"]},
                                    {"id": "consult", "label": "Ask the product owner first",
                                     "then": ["ask-po", "build"]},
                                    {"id": "halt", "label": "Stop for the user", "then": ["stop"]}],
                        "default": "halt", "max": 1},
            "reason": "A fresh architect reads the findings and picks the cheapest way on."}
ASK_PO = {"id": "ask-po", "type": "agent", "version": 1, "inputs": {"role": "flow-po", "access": "read"},
          "reason": "Ask the product owner whether the ticket's behaviour is what the spec means."}
EXAMPLE_STEPS = [AUTH_TOUCH, SECURITY_REVIEW, TWICE_FAILED, NEXT_MOVE, ASK_PO]


def example_flow(**extra):
    return flow_with(EXAMPLE_STEPS, **extra)


def confirm_step(at="before_build"):
    """An ask_human step with a default, hung at a boundary."""
    return {"id": "confirm", "type": "ask_human", "version": 2, "at": at,
            "inputs": {"question": "Build this ticket now?",
                       "options": [{"id": "go", "label": "Go on", "then": []},
                                   {"id": "hold", "label": "Hold the run", "then": ["stop"]}],
                       "default": "go", "max": 1},
            "reason": "A person may want to look before the build starts."}


def check_step(check_id="migration", at="after_build", step_id=None):
    return {"id": step_id or ("%s-check" % check_id), "type": "run_check", "version": 1, "at": at,
            "inputs": {"check_id": check_id}, "reason": "Verify the %s behaviour of the ticket." % check_id}


VERIFY_SCRIPT = (
    "import sys\nfrom pathlib import Path\n"
    "state = Path('.feature-flow/state')\n"
    "if state.is_dir():\n"
    "    with (state / 'ran').open('a') as history:\n"
    "        print(sys.argv[1], file=history)\n"
    "print('stdout from ' + sys.argv[1])\n")


class Run:
    """A repo, a plan, and a session driven through the trusted runner."""

    def __init__(self, test, tickets=(("01-a", "A", "—", ()), ("02-b", "B", "01", ())), flow=None, mode="careful",
                 checks=(), commands_extra=""):
        self.test = test
        self.repo = Repo(tickets=())
        test.addCleanup(self.repo.close)
        self.dir = self.repo.dir.resolve()
        self.repo.dir = self.dir
        self.homes = {}
        for name in ("CLAUDE_HOME", "AGENTS_HOME", "FEATURE_FLOW_HOME"):
            holder = tempfile.TemporaryDirectory()
            test.addCleanup(holder.cleanup)
            self.homes[name] = holder.name
        for folder in ("agents", "guides"):
            shutil.copytree(ROOT / folder, self.dir / folder)
        shutil.copy(ROOT / "scripts" / "flow-trust.py", self.dir / "scripts")
        self.write("verify_feature.py", VERIFY_SCRIPT)
        lines = ["# Commands: f", "", "Mode: %s" % mode, "Setup: `%s -c pass`" % PY, "Smoke: `%s -c pass`" % PY,
                 "Test: `%s -c pass`" % PY]
        for check in checks:
            lines.append("Block check %s: `%s verify_feature.py %s`" % (check, PY, check))
        self.write("plans/f/commands.md", "\n".join(lines) + "\n" + commands_extra)
        for slug, title, blocked, headers in tickets:
            self.write("plans/f/tasks/%s.md" % slug, self.ticket(title, blocked, headers))
        if flow is not None:
            self.write_flow(flow)
        self.repo.commit("plan")
        self.trust = "new"
        self.token = None
        self.nexts = []
        self.counter = 0
        self.lookahead = None
        self.reply_dir = tempfile.TemporaryDirectory()
        test.addCleanup(self.reply_dir.cleanup)

    @staticmethod
    def ticket(title, blocked, headers=()):
        text = ticket_text(title, "open", blocked)
        if headers:
            text = text.replace("Test first: no\n", "Test first: no\n" + "\n".join(headers) + "\n", 1)
        return text

    # files
    def write(self, rel, text):
        path = self.dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def write_flow(self, flow, rel="plans/f/flow.json"):
        self.write(rel, json.dumps(flow, indent=2) + "\n")

    def read_flow(self):
        return json.loads((self.dir / "plans/f/flow.json").read_text(encoding="utf-8"))

    def tmp_file(self, name, text):
        path = Path(self.reply_dir.name) / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    # conductor
    def env(self, **extra):
        env = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}
        env.update(self.homes)
        env.update(FLOW_TRUST=self.trust, FLOW_CODEINTEL="off", FLOW_SCOUTS="off")
        if self.token:
            env["FLOW_SESSION"] = self.token
        env.update(extra)
        return env

    def call(self, command, *args, **env):
        """One conductor command through scripts/flow-trust.py. Returns (exit code, output without TRUST line)."""
        run = subprocess.run([sys.executable, "-I", "scripts/flow-trust.py", "f", command, *map(str, args)],
                             cwd=str(self.dir), env=self.env(**env), capture_output=True, text=True, timeout=120)
        lines = run.stdout.strip().splitlines()
        if lines and TRUST_RE.match(lines[0]):
            self.trust = TRUST_RE.match(lines.pop(0))[1]
        return run.returncode, "\n".join(lines).strip()

    def start(self, auto=False, **env):
        if auto:
            env["FLOW_AUTO"] = "1"
        self.token = None
        code, out = self.call("start", **env)
        self.test.assertEqual(code, 0, out)
        self.test.assertTrue(out.startswith("OK "), out)
        self.token = out.split()[1]
        return out

    def next(self, want=None):
        code, out = self.call("next")
        self.nexts.append(out)
        if want is not None:
            self.test.assertEqual(code, want, out)
        return code, out

    def build(self, rel, files=None, status="resolved"):
        """The builder writes files (path: text), sets the ticket's status and commits."""
        self.counter += 1
        files = files or {"work-%s-%d.txt" % (Path(rel).stem, self.counter): "work\n"}
        for path, text in files.items():
            self.write(path, text)
        self.repo.set_status(rel, status)
        self.repo.commit("feat: %s %d" % (Path(rel).stem, self.counter))

    def verdict(self, text=PASS):
        return self.call("verdict", self.tmp_file("reply.txt", text))

    def decide(self, step, reply, *lane):
        """`decide <step> <file>` with the reply text, or `decide <step> prompt`."""
        if reply == "prompt":
            return self.call("decide", step, "prompt", *lane)
        return self.call("decide", step, self.tmp_file("decide.txt", reply), *lane)

    def propose(self, proposal):
        return self.call("propose", self.tmp_file("proposal.json", json.dumps(proposal)))

    def prompt(self):
        return self.call("prompt")

    def log(self):
        path = self.dir / ".feature-flow/state/flow-f.log"
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def log_events(self):
        """The log's events as (ticket, text) pairs, in order."""
        events = []
        for line in self.log().splitlines():
            parts = line.split(",", 2)
            if len(parts) == 3:
                events.append((parts[1], parts[2]))
        return events

    def has_event(self, text, ticket=None):
        return any(t == text and (ticket is None or who == ticket) for who, t in self.log_events())

    def marks(self):
        path = self.dir / ".feature-flow/state/ran"
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []

    # driving
    def pass_ticket(self, rel, files=None):
        """BUILD, then every REVIEW of the ticket passed. Returns the `next` lines handed out for the ticket."""
        if self.lookahead is not None and self.lookahead.startswith("BUILD %s " % rel):
            out = self.lookahead  # handed out by the previous call, not yet consumed
        else:
            code, out = self.next(0)
        self.lookahead = None
        self.test.assertTrue(out.startswith("BUILD %s " % rel), out)
        self.build(rel, files)
        lines = []
        for _ in range(8):
            code, out = self.next()
            if code != 0 or not out.startswith("REVIEW %s " % rel):
                break
            lines.append(out)
            self.test.assertEqual(self.verdict(PASS)[0], 0)
        self.lookahead = out
        return lines, out

    def drive_to_end(self, answers=None, limit=60):
        """Build every ticket and pass every review, answering decisions from `answers` {step: reply}. Returns
        the last `next` output."""
        answers = answers or {}
        out = ""
        for _ in range(limit):
            code, out = self.next()
            word = out.split(" ", 1)[0]
            if word == "BUILD":
                self.build(out.split()[1])
            elif word == "REVIEW":
                self.verdict(PASS)
            elif word in ("DECIDE", "ASK-HUMAN"):
                step = out.split()[3] if word == "DECIDE" else out.split()[2]
                self.test.assertIn(step, answers, out)
                self.test.assertEqual(self.decide(step, answers[step])[0], 0)
            else:
                break
        return out

    # blocks CLI
    def blocks(self, *args, stdin=None, session=False):
        env = {}
        if session:
            env.update(self.homes)
            env.update(FLOW_TRUST=self.trust, FLOW_SESSION=self.token or "")
        code, out, err = cli(self.dir, "blocks", *args, stdin=stdin, env=env)
        if session:
            for line in out.splitlines():
                found = re.search(r"\bTRUST ([0-9a-f]{16}\.[0-9a-f]{16})$", line)
                if found:
                    self.trust = found[1]
        return code, out, err

    def progress(self):
        code, out, err = self.blocks("progress", "f")
        self.test.assertEqual(code, 0, err)
        return json.loads(out)


def digest_of(out):
    """The 64-hex digest on the first CHANGE line of a `propose` output."""
    found = re.search(r"^CHANGE (\w+) ([0-9a-f]{64})$", out, re.MULTILINE)
    return (found[1], found[2]) if found else (None, None)


def validate(flow):
    """`feature-flow blocks validate -` on a flow. Returns (exit code, parsed JSON or None)."""
    code, out, err = cli(ROOT, "blocks", "validate", "-", stdin=json.dumps(flow))
    try:
        return code, json.loads(out)
    except ValueError:
        return code, None
