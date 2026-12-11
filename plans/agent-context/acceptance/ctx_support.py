"""Shared helpers of the agent-context acceptance tests. Not a test file.

Everything here calls the system from outside: a scripted conductor session (the project's own `Session` of
tests/py/test_golden.py, which runs scripts/flow.py as the skill does), `python -m feature_flow blocks ...` for the
CLI, and `scripts/flow-status.py <feature> --lint`. No model runs: the builder's files and the reviewer's replies
are written by the tests.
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

from test_golden import ACCEPT, PASS, PASSES_WHEN_BUILT, PYTHON, SPEC, Session  # noqa: E402  (the project's own helper)

FAIL = "SPEC\n\n1. blocker work-01-a.txt: the work is wrong - write it again\n\nREVIEW: FAIL\n"
HEADING = "## Context from the flow for this step"
LIMIT = 2000
T1, T2 = "plans/f/tasks/01-a.md", "plans/f/tasks/02-b.md"
ONE = (("01-a", "A", "—", ["Level: 2"]),)
TWO = (("01-a", "A", "—", ["Level: 2"]), ("02-b", "B", "01", ["Level: 2"]))
BUILD_TEXT = "Use the retry helper in util/net.py."

# the steps of the careful template, by the kind of prompt they feed
GROUPS = {
    "BUILD": ["build"],
    "REVIEW": ["ticket-review", "feature-review"],
    "ASK": ["ticket-ask"],
    "TEST": ["tester"],
    "SCOUT": ["build-scouts", "review-scouts"],
}


def mode_flow_v3(mode="careful"):
    from feature_flow.plan.block_modes_v3 import mode_flow_v3 as make
    return make(mode)


def mode_flow_v2(mode="careful"):
    from feature_flow.plan.block_modes import mode_flow
    flow = mode_flow(mode)
    flow["version"] = 2
    return flow


def deep(value):
    return copy.deepcopy(value)


def step(flow, ident):
    return next((s for s in flow["steps"] if s["id"] == ident), None)


def index(flow, ident):
    return next(i for i, s in enumerate(flow["steps"]) if s["id"] == ident)


def ticket_steps(flow):
    return step(flow, "tickets")["inputs"]["steps"]


def put(flow, ident, text):
    """The flow with `inputs.context` of step `ident` set to `text` (changed in place, returned)."""
    step(flow, ident)["inputs"]["context"] = text
    return flow


def with_contexts(contexts, mode="careful"):
    """A version 3 flow of the mode with {step id: text}."""
    flow = mode_flow_v3(mode)
    for ident, text in contexts.items():
        put(flow, ident, text)
    return flow


def add_ticket_step(flow, new, before=None):
    """`new` appended to the ticket steps, or put before ticket step `before`, which then needs it."""
    flow = deep(flow)
    names = ticket_steps(flow)
    new = deep(new)
    if before:
        target = step(flow, before)
        new["needs"] = list(target.get("needs", []))
        target["needs"] = [new["id"]]
        names.insert(names.index(before), new["id"])
    else:
        new["needs"] = [names[-1]]
        names.append(new["id"])
    flow["steps"].append(new)
    return flow


def scaffold(name):
    code, out, err = cli("blocks", "get", name, "--version", "3")
    assert code == 0, (out, err)
    return deep(json.loads(out)["scaffold"])


def named(new, ident, **inputs):
    new = deep(new)
    new["id"] = ident
    new["inputs"].update(inputs)
    return new


# ---- the CLI --------------------------------------------------------------------------------------------------

def cli(*args, stdin=None, cwd=None):
    """`python -m feature_flow <args>`: (exit code, stdout text, stderr text)."""
    env = dict((k, v) for k, v in os.environ.items() if not k.startswith("FLOW_"))
    env.update(PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1")
    with tempfile.TemporaryDirectory(prefix="ff-ctx-") as tmp:
        run = subprocess.run([sys.executable, "-m", "feature_flow", *args], cwd=str(cwd or tmp), env=env,
                             input=stdin, capture_output=True, text=True, timeout=120)
    return run.returncode, run.stdout, run.stderr


def blocks_json(test, *args, stdin=None, code=0):
    rc, out, err = cli("blocks", *args, stdin=stdin)
    test.assertEqual(rc, code, (out, err))
    try:
        return json.loads(out)
    except ValueError:
        test.fail("blocks %s printed no JSON: %r %r" % (" ".join(args), out[:200], err[:200]))


def validate(test, flow):
    """(exit code, the JSON `blocks validate -` printed)."""
    rc, out, err = cli("blocks", "validate", "-", stdin=json.dumps(flow))
    try:
        return rc, json.loads(out)
    except ValueError:
        test.fail("blocks validate printed no JSON: %r %r" % (out[:200], err[:200]))


def assert_valid(test, flow, why=""):
    rc, result = validate(test, flow)
    test.assertEqual(rc, 0, (why, result))
    test.assertTrue(result["valid"], (why, result))


def assert_refused(test, flow, ident, why=""):
    """validate refuses the flow, with an issue under the path of step `ident`."""
    rc, result = validate(test, flow)
    test.assertNotEqual(rc, 0, (why, result))
    test.assertFalse(result["valid"], (why, result))
    path = "$.steps[%d]" % index(flow, ident)
    found = [i for i in result["issues"] if i["path"].startswith(path)]
    test.assertTrue(found, "no issue names %s: %s" % (path, result["issues"]))
    test.assertTrue(any("context" in (i["path"] + i["message"]) for i in found), found)


def classify(old, new):
    from feature_flow.plan.block_ratchet import classify as run
    return run(old, new)


# ---- a scripted session ---------------------------------------------------------------------------------------

def session(test, flow=None, plan=TWO, accept=False, scouts=False, mode="careful", **env):
    """A scripted session of `mode`; flow: a document committed as plans/f/flow.json (None: no flow.json)."""
    commands = "Mode: %s\n" % mode
    if accept:
        commands += "Acceptance: `%s %s`\n" % (PYTHON, ACCEPT)
    env = dict({"FLOW_TICKETS_PER_SESSION": "99"}, **env)
    if not scouts:
        env["FLOW_SCOUTS"] = "off"
    s = Session(test, plan, commands=commands, spec=SPEC, **env)
    if flow is not None:
        s.write("plans/f/flow.json", json.dumps(flow, indent=2) + "\n")
        s.repo.commit("plan(f): approve flow")
    return s


def started(test, flow=None, **kwargs):
    """A session whose `start` was admitted ("OK <token>"); the assertion is the admission of the flow."""
    s = session(test, flow, **kwargs)
    rc, out = s.call("start")
    test.assertEqual(rc, 0, out)
    test.assertTrue(out.startswith("OK "), out)
    return s


def first_line(out):
    return out.splitlines()[0] if out else ""


def work(s, line, text="work\n"):
    """The builder of a BUILD line writes its files and resolves the ticket."""
    rel, num = line.split()[1], line.split()[2]
    s.build(rel, {"work-%s.txt" % num: text, "feature.txt": "done\n"})


def reply_to(s, line):
    """The reviewer's PASS for a REVIEW line (a pair review's file holds both replies)."""
    s.verdict(PASS * 2 if line.endswith(" pair") else PASS)


def tests_written(s):
    s.write(ACCEPT, PASSES_WHEN_BUILT)
    s.repo.commit("test(f): acceptance tests")


def reach(s, want, limit=30):
    """Drive the session (builds done, reviews passed, tests written, asks answered) until `next` prints a line
    that starts with `want`; return that line without acting on it."""
    for _ in range(limit):
        rc, out = s.call("next")
        line = first_line(out)
        if line.startswith(want):
            return line
        kind = line.split()[0] if line.split() else ""
        if kind == "BUILD":
            work(s, line)
        elif kind == "REVIEW":
            reply_to(s, line)
        elif kind == "TEST":
            tests_written(s)
        elif kind == "ASK":
            s.verdict("## Answer\n\nKeep it as it is.\n\nANSWER: GIVEN\n")
        else:
            s.test.fail("driving to %r the session printed %r" % (want, out[:300]))
    s.test.fail("never reached %r" % want)


def scout_prompts(s, *lane):
    """The prompt of every scout the phase handed out last lists, with its reply written."""
    rc, out = s.call("scouts", *lane)
    prompts = []
    if out.startswith("SCOUT"):
        for line in out.splitlines():
            k, reply = line.split()[1], line.split(" ", 3)[3]
            prompts.append(s.call("scout-prompt", k, *lane)[1])
            Path(reply).write_text("the scout found the code in src/\n", encoding="utf-8")
    return prompts


def transcript(s):
    """Play a whole session of two tickets and return [(kind, cleaned prompt)] for every prompt the conductor wrote:
    TEST, the scouts, BUILD, an ASK the builder raises, REVIEW (a pair), the feature review."""
    seen = []
    asked = False
    for _ in range(40):
        rc, out = s.call("next")
        line = first_line(out)
        kind = line.split()[0] if line.split() else ""
        if kind in ("DONE", "STOP", ""):
            s.test.assertEqual(kind, "DONE", out)
            return seen
        for text in scout_prompts(s):
            seen.append(("SCOUT", s.clean(text)))
        seen.append((kind, s.clean(s.call("prompt")[1])))
        if kind == "TEST":
            tests_written(s)
        elif kind == "BUILD" and not asked:
            asked = True
            s.append(line.split()[1], "\n## Ask: architect\n\nShould it be a or b?\n")
        elif kind == "BUILD":
            work(s, line)
        elif kind == "REVIEW":
            reply_to(s, line)
        elif kind == "ASK":
            s.verdict("## Answer\n\nKeep it as it is.\n\nANSWER: GIVEN\n")
        else:
            s.test.fail("unexpected line %r" % line)
    s.test.fail("the session did not end")


_BASE = {}


def baseline(test):
    """The transcript of the same session without flow.json, played once per process."""
    if "t" not in _BASE:
        s = session(test, None, accept=True, scouts=True)
        s.start()
        _BASE["t"] = transcript(s)
    return _BASE["t"]


def of_kind(items, kind):
    return [text for k, text in items if k == kind]


def assert_same_without_context(test, kind):
    """A flow whose steps all carry a context except those that feed `kind` prompts gives those prompts byte for
    byte as the same session without flow.json."""
    contexts = {}
    for group, ids in GROUPS.items():
        if group != kind:
            for ident in ids:
                contexts[ident] = "NOTE-%s-%s" % (group, ident)
    s = started(test, with_contexts(contexts), accept=True, scouts=True)
    mine = of_kind(transcript(s), kind)
    plain = of_kind(baseline(test), kind)
    test.assertTrue(plain, "the plain session printed no %s prompt" % kind)
    test.assertEqual(len(mine), len(plain), kind)
    for got, want in zip(mine, plain):
        test.assertEqual(got, want)
    test.assertNotIn(HEADING, "".join(mine))


# ---- the section ----------------------------------------------------------------------------------------------

def assert_section(test, prompt, text, count=1):
    """The heading, then a sentence about whose note it is and that the guide wins, then the text, `count` times."""
    test.assertEqual(prompt.count(HEADING), count, prompt[:1500])
    at = 0
    for _ in range(count):
        head = prompt.index(HEADING, at)
        body = prompt.index(text, head)
        between = prompt[head + len(HEADING):body].lower()
        test.assertIn("author", between, between)
        test.assertIn("guide", between, between)
        test.assertIn("win", between, between)
        at = body + len(text)
    test.assertEqual(prompt.count(text), count, prompt[:1500])
