"""Ticket 02 of thin-orchestrator: `feature-flow drive` runs the routine loop itself and wakes the
orchestrator with one WAKE line. A fixture repo as test_trust_drive.py builds one, a run started through
the pinned loader, then drive with a fake launcher script that acts per agent name."""

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

import helpers
from helpers import Repo

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.commands import blocks

T1 = "plans/f/tasks/01-a.md"
T2 = "plans/f/tasks/02-b.md"
HANDOFF = ".feature-flow/state/handoff-f.md"
LOG = ".feature-flow/state/flow-f.log"
TRUST = re.compile(r"^TRUST ([0-9a-f]{16}\.[0-9a-f]{16})$")
PYTHON = '"%s"' % sys.executable
COMMANDS = ("# Commands: f\n\n"
            "Build: `%s -c \"pass\"`\n"
            "Smoke: `%s -c \"pass\"`\n"
            "Test: `%s t.py`\n") % ((PYTHON,) * 3)

# The fake agent: started as `<python> <script> <agent> <model>` with the prompt on stdin, its stdout is the reply.
FAKE = r'''
import json, os, re, subprocess, sys
from pathlib import Path
BASE = Path(__file__).resolve().parent
agent, model = sys.argv[1], sys.argv[2]
prompt = sys.stdin.read()
scenario = json.loads((BASE / "scenario.json").read_text())
counts_path = BASE / "counts.json"
counts = json.loads(counts_path.read_text()) if counts_path.exists() else {}
def bump(key):
    counts[key] = counts.get(key, 0) + 1
    counts_path.write_text(json.dumps(counts))
    return counts[key]
bump(agent)
with open(str(BASE / "calls.jsonl"), "a") as handle:
    handle.write(json.dumps({"agent": agent, "prompt": prompt, "has_session": "FLOW_SESSION" in os.environ,
                             "has_trust": "FLOW_TRUST" in os.environ}) + "\n")
def git(*a):
    subprocess.run(["git"] + list(a), check=True, stdout=subprocess.DEVNULL)
def open_ticket():
    for p in sorted(Path("plans/f/tasks").glob("*.md")):
        if "Status: resolved" not in p.read_text().splitlines()[:20]:
            return p
if agent == "ticket-builder":
    p = open_ticket()
    nth = bump("build:" + p.name)
    if scenario.get("builder_noop"):
        print("did nothing\nSTATUS: done")
    elif nth == 1 and p.name in scenario.get("builder_asks", {}):
        with open(str(p), "a") as handle:
            handle.write("\n## Ask: %s\n\nWhich way should this go?\n" % scenario["builder_asks"][p.name])
        git("add", "-A"); git("commit", "-qm", "ask")
        print("asking\nSTATUS: ask")
    else:
        if p.name == "01-a.md" and nth <= scenario.get("wrong_status", 0):
            p.write_text(re.sub(r"(?m)^Status: .*$", "Status: submitted", p.read_text()))
        else:
            p.write_text(re.sub(r"(?m)^Status: .*$", "Status: resolved", p.read_text()))
        Path("work-%s.txt" % p.stem).write_text("work\n")
        git("add", "-A"); git("commit", "-qm", "feat: " + p.stem)
        print("built\nSTATUS: done")
elif agent == "ticket-reviewer":
    if bump("review") in scenario.get("review_fails", []):
        print("not good\nREVIEW: FAIL")
    else:
        print("fine\nREVIEW: PASS")
elif agent == "flow-po":
    print("## Answer\n\n%s\n\n%s" % (scenario.get("po_answer", "Go ahead."), scenario.get("po_last", "ANSWER: GIVEN")))
elif agent == "flow-tester":
    print("tests written\nSTATUS: done")
else:
    print("## Answer\n\nok\n\nANSWER: GIVEN")
'''


class Failures(unittest.TestCase):
    """Review findings of round 2: any failure still ends in one WAKE line and a handoff, and every wait is bounded."""

    def driver(self, top, **kw):
        from feature_flow.commands import drive

        return drive.Driver("f", top, kw.get("runner"), kw.get("launcher"), {"FLOW_TRUST": "a.b", "FLOW_SESSION": "s"})

    def run_quiet(self, driver):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = driver.run()
        return code, out.getvalue().splitlines()

    def test_an_unexpected_error_still_gives_one_stop_wake_and_a_handoff(self):
        with tempfile.TemporaryDirectory() as outer:
            driver = self.driver(Path(outer).resolve())
            driver.stands = lambda: "table"

            def boom():
                raise RuntimeError("disk on fire")

            driver.loop = boom
            code, lines = self.run_quiet(driver)
            self.assertEqual(code, 0)
            found = [line for line in lines if line.startswith("WAKE ")]
            self.assertEqual(len(found), 1)
            self.assertTrue(found[0].startswith("WAKE stop: drive failed: RuntimeError: disk on fire"), found)
            self.assertIn("drive failed", driver.handoff.read_text(encoding="utf-8"))

    def test_an_interrupt_gives_a_stop_wake(self):
        with tempfile.TemporaryDirectory() as outer:
            driver = self.driver(Path(outer).resolve())
            driver.stands = lambda: "table"

            def stop():
                raise KeyboardInterrupt()

            driver.loop = stop
            code, lines = self.run_quiet(driver)
            self.assertEqual(code, 0)
            self.assertEqual(len([line for line in lines if line.startswith("WAKE stop: drive failed")]), 1)

    def test_a_handoff_that_cannot_be_written_still_prints_trust_and_the_wake(self):
        with tempfile.TemporaryDirectory() as outer:
            driver = self.driver(Path(outer).resolve())

            def nothing():
                raise OSError("read-only")

            driver.write_handoff = nothing
            driver.loop = lambda: (_ for _ in ()).throw(RuntimeError("x"))
            code, lines = self.run_quiet(driver)
            self.assertEqual(code, 0)
            self.assertEqual(lines[0], "TRUST a.b")
            self.assertEqual(len([line for line in lines if line.startswith("WAKE ")]), 1)
            self.assertIn("handoff not written", lines[-1])

    def test_a_short_scout_line_is_an_unknown_wake(self):
        from feature_flow.commands import drive

        with tempfile.TemporaryDirectory() as outer:
            driver = self.driver(Path(outer).resolve())
            driver.call = lambda *args, **kw: ["SCOUT 1 flow-scout"]
            with self.assertRaises(drive.Wake) as caught:
                driver.scouts()
            self.assertEqual(caught.exception.reason, "unknown")

    def test_a_scout_target_outside_the_repo_is_refused(self):
        from feature_flow.commands import drive

        with tempfile.TemporaryDirectory() as outer:
            top = Path(outer).resolve() / "top"
            top.mkdir()
            driver = self.driver(top)
            target = Path(outer).resolve() / "evil.txt"
            driver.call = lambda *args, **kw: ["SCOUT 1 flow-scout %s" % target] if args == ("scouts",) else ["p"]
            driver.start_all = lambda jobs: ["reply"]
            with self.assertRaises(drive.Wake) as caught:
                driver.scouts()
            self.assertEqual(caught.exception.reason, "stop")
            self.assertFalse(target.exists())

    def test_a_hung_conductor_call_ends_in_a_stop_wake(self):
        from feature_flow.commands import drive

        with tempfile.TemporaryDirectory() as outer:
            top = Path(outer).resolve()
            hung = top / "hung.py"
            hung.write_text("import time\ntime.sleep(60)\n", encoding="utf-8")
            driver = self.driver(top, runner=hung)
            driver.call_timeout = 1
            with self.assertRaises(drive.Wake) as caught:
                driver.call("next")
            self.assertEqual(caught.exception.reason, "stop")
            self.assertEqual(caught.exception.reason, "stop")

    def test_a_call_slower_than_the_old_1800_seconds_share_waits_inside_the_gate_timeout(self):
        from feature_flow.commands import drive

        with tempfile.TemporaryDirectory() as outer:
            top = Path(outer).resolve()
            driver = self.driver(top, runner=top / "none.py")
            self.assertEqual(driver.call_timeout, 5700)  # the default is above the old 1800
            waits = []

            def patient(wait, seconds):  # the conductor answers after 3000 seconds: past 1800, inside 5700
                waits.append(seconds)
                if seconds < 3000:
                    raise subprocess.TimeoutExpired("flow-trust.py", seconds)
                return "TRUST 0123456789abcdef.0123456789abcdef\nDONE x\n", ""

            driver.patient = patient
            driver.stands = lambda: "table"
            with unittest.mock.patch.object(drive.subprocess, "Popen"):
                self.assertEqual(driver.call("next"), ["DONE x"])
            driver.call_timeout = 2100
            with self.assertRaises(drive.Wake) as caught:
                driver.call("next")
            self.assertEqual(waits, [5700, 2100])
            self.assertEqual(caught.exception.reason, "stop")
            self.assertIn("did not answer in 2100 seconds", caught.exception.text)

    def test_call_timeout_is_three_gate_timeouts_and_five_minutes(self):
        from feature_flow.commands import drive

        self.assertEqual(drive.call_timeout({}), 5700)
        self.assertEqual(drive.call_timeout({"FLOW_GATE_TIMEOUT": "10"}), 2100)
        self.assertEqual(drive.call_timeout({"FLOW_GATE_TIMEOUT": "0"}), 5700)
        for bad in ("abc", "1.5"):
            with self.assertRaises(ValueError, msg=bad):
                drive.call_timeout({"FLOW_GATE_TIMEOUT": bad})

    def run_main(self, argv, **env):
        from feature_flow.commands import drive

        out, err = io.StringIO(), io.StringIO()
        with unittest.mock.patch.dict(os.environ, env, clear=False), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            for key in [k for k in os.environ if k.startswith("FLOW_") and k not in env]:
                del os.environ[key]
            code = drive.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_print_timeout_prints_the_number_and_exits_0_without_a_call(self):
        self.assertEqual(self.run_main(["f", "--print-timeout"]), (0, "CALL-TIMEOUT 5700\n", ""))
        self.assertEqual(self.run_main(["f", "--print-timeout"], FLOW_GATE_TIMEOUT="10")[:2],
                         (0, "CALL-TIMEOUT 2100\n"))
        code, out, err = self.run_main(["f", "--print-timeout"], FLOW_GATE_TIMEOUT="soon")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("FLOW_GATE_TIMEOUT", err)

    def test_depth_option_is_repeatable_and_needs_a_value(self):
        from feature_flow.commands import drive

        parsed = drive._parse(["f", "--depth", "s1 lighten one", "--depth", "s2 add second-reviewer two"])
        self.assertEqual(parsed[2], ["s1 lighten one", "s2 add second-reviewer two"])
        for bad in (["f", "--depth"], ["f", "--depth", "  "]):
            with self.assertRaises(drive.Usage):
                drive._parse(bad)

    def test_each_depth_option_makes_a_depth_call_before_the_loop_and_a_refusal_does_not_end_the_run(self):
        from feature_flow.commands import drive

        with tempfile.TemporaryDirectory() as outer:
            driver = drive.Driver("f", Path(outer).resolve(), None, None, {"FLOW_TRUST": "a.b", "FLOW_SESSION": "s"},
                                  depths=["s1 lighten one reason", "s2 remove second-reviewer two"])
            driver.stands = lambda: "table"
            calls = []
            answers = iter(["DEPTH s1 strict->light one reason", "DEPTH-REFUSED s2 strict->strict floor x: two"])
            driver.call = lambda *args, **kw: calls.append(args) or [next(answers)]
            driver.loop = lambda: calls.append("loop") or (_ for _ in ()).throw(drive.Wake("done", "end", "DONE"))
            code, lines = self.run_quiet(driver)
            self.assertEqual(calls, [("depth", "s1", "lighten", "one", "reason"),
                                     ("depth", "s2", "remove", "second-reviewer", "two"), "loop"])
            self.assertIn("DEPTH s1 strict->light one reason", lines)
            self.assertIn("DEPTH-REFUSED s2 strict->strict floor x: two", lines)
            self.assertEqual(len([l for l in lines if l.startswith("WAKE done")]), 1)

    def test_a_stop_from_a_depth_call_is_a_wake(self):
        from feature_flow.commands import drive

        with tempfile.TemporaryDirectory() as outer:
            driver = drive.Driver("f", Path(outer).resolve(), None, None, {"FLOW_TRUST": "a.b", "FLOW_SESSION": "s"},
                                  depths=["nosuch lighten why"])
            driver.stands = lambda: "table"
            driver.call = lambda *args, **kw: ["STOP usage: depth ..."]
            driver.loop = lambda: self.fail("the loop must not start")
            code, lines = self.run_quiet(driver)
            self.assertTrue([l for l in lines if l.startswith("WAKE stop:")], lines)

    def test_agents_of_one_step_share_one_deadline(self):
        from feature_flow.commands import drive

        class Slow:
            name = "slow"

            def command(self, agent, prompt, top, reply):
                return [sys.executable, "-c", "import time; time.sleep(2)"]

            def reply(self, done, reply):
                return done.stdout

        with tempfile.TemporaryDirectory() as outer:
            driver = drive.Driver("f", Path(outer).resolve(), None, Slow(), {"FLOW_TRUST": "a.b", "FLOW_SESSION": "s"})
            old, drive.AGENT_TIMEOUT = getattr(drive, "AGENT_TIMEOUT", None), 3
            try:
                self.assertEqual(len(driver.start_all([("a", "x")] * 2)), 2)
            finally:
                drive.AGENT_TIMEOUT = old

    def test_the_loop_has_a_ceiling_on_conductor_calls(self):
        from feature_flow.commands import drive

        with tempfile.TemporaryDirectory() as outer:
            driver = self.driver(Path(outer).resolve())
            driver.call = lambda *args, **kw: ["TEST 1 a"]
            driver.agent_step = lambda *args, **kw: None
            old, drive.MAX_CALLS = getattr(drive, "MAX_CALLS", None), 5
            try:
                with self.assertRaises(drive.Wake) as caught:
                    driver.loop()
            finally:
                drive.MAX_CALLS = old
            self.assertEqual(caught.exception.reason, "stop")


class Fixture:
    def __init__(self, test, scenario=None, **extra):
        self.test = test
        self.extra = extra
        self.repo = Repo()
        test.addCleanup(self.repo.close)
        self.runner = self.repo.path("scripts/flow-trust.py")
        shutil.copy(str(helpers.ROOT / "scripts" / "flow-trust.py"), str(self.runner))
        for folder in ("guides", "agents"):
            shutil.copytree(str(helpers.ROOT / folder), str(self.repo.path(".feature-flow/" + folder)))
        self.repo.path(".claude/agents").mkdir(parents=True)
        for role in sorted((helpers.ROOT / "agents").glob("*.md")):
            shutil.copy(str(role), str(self.repo.path(".claude/agents/" + role.name)))
        shutil.copytree(str(helpers.ROOT / "skills" / "feature-flow"), str(self.repo.path(".claude/skills/feature-flow")))
        self.repo.path("plans/f/commands.md").write_text(COMMANDS, encoding="utf-8")
        self.repo.path("t.py").write_text("assert 1 + 1 == 2\nprint('TAP version 13\\nok 1\\n1..1')\n", encoding="utf-8")
        self.repo.path(".gitignore").write_text(".feature-flow/state/\n__pycache__/\n", encoding="utf-8")
        self.fake_dir = Path(tempfile.mkdtemp(prefix="fake-agent-"))
        test.addCleanup(shutil.rmtree, str(self.fake_dir), True)
        self.script = self.fake_dir / "fake_agent.py"
        self.script.write_text(FAKE, encoding="utf-8")
        self.scenario(**(scenario or {}))
        self.homes = {}
        for name in ("CLAUDE_HOME", "AGENTS_HOME", "FEATURE_FLOW_HOME"):
            folder = tempfile.TemporaryDirectory()
            test.addCleanup(folder.cleanup)
            self.homes[name] = folder.name
        self.repo.commit("layout")
        self.digest = "new"
        self.token = None

    def scenario(self, **values):
        (self.fake_dir / "scenario.json").write_text(json.dumps(values), encoding="utf-8")

    def counts(self):
        path = self.fake_dir / "counts.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def calls(self):
        path = self.fake_dir / "calls.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def env(self, **extra):
        env = {k: v for k, v in os.environ.items() if not k.startswith("FLOW_")}
        env.update(self.homes)
        env["FLOW_INVOKE"] = "/feature-flow"
        env.update(self.extra)
        env.update(extra)
        return env

    def start(self):
        env = self.env(FLOW_TRUST="new")
        done = subprocess.run([sys.executable, "-I", "-c", blocks._RUNNER_LOADER, str(self.runner.resolve()),
                               blocks._RUNNER_PIN, "f", "start"], cwd=str(self.repo.dir), env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        lines = done.stdout.splitlines()
        self.test.assertTrue(lines and TRUST.match(lines[0]), (lines, done.stderr))
        self.digest = TRUST.match(lines[0]).group(1)
        self.test.assertTrue(lines[1].startswith("OK "), lines)
        self.token = lines[1].split()[1]

    def drive(self, *args, remove=(), **env):
        full = self.env(FLOW_TRUST=self.digest, FLOW_SESSION=self.token, **env)
        for key in remove:
            full.pop(key, None)
        return subprocess.run([sys.executable, "-m", "feature_flow", "drive", "f"] + list(args),
                              cwd=str(self.repo.dir), env=full, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, timeout=300)

    def fake(self):
        return "fake:%s" % self.script

    def read(self, rel):
        return self.repo.path(rel).read_text(encoding="utf-8")


def wakes(done):
    return [line for line in done.stdout.splitlines() if line.startswith("WAKE ")]


def brief(done):
    return "exit %s\nstdout tail: %s\nstderr head: %s" % (done.returncode, done.stdout[-900:], done.stderr[:400])


class Runs(unittest.TestCase):
    def run_drive(self, scenario=None, **env):
        fx = Fixture(self, scenario)
        fx.start()
        return fx, fx.drive("--launcher", fx.fake(), **env)

    def one_wake(self, fx, done, reason):
        """Exactly one WAKE line, of this reason, last, right after a TRUST line; the handoff file holds both."""
        self.assertEqual(done.returncode, 0, brief(done))
        found = wakes(done)
        self.assertEqual(len(found), 1, brief(done))
        self.assertTrue(found[0].startswith("WAKE %s: " % reason), found)
        lines = done.stdout.rstrip("\n").splitlines()
        self.assertEqual(lines[-1], found[0])
        match = TRUST.match(lines[-2])
        self.assertIsNotNone(match, lines[-3:])
        text = fx.read(HANDOFF)
        self.assertIn(found[0], text)
        self.assertIn("FLOW_TRUST=%s FLOW_SESSION=%s feature-flow drive f" % (match.group(1), fx.token), text)
        return found[0]

    def test_done_gives_one_wake_and_resolves_both_tickets(self):
        fx, done = self.run_drive()
        self.one_wake(fx, done, "done")
        for ticket in (T1, T2):
            self.assertIn("Status: resolved", fx.read(ticket))
        self.assertEqual(fx.counts().get("ticket-builder"), 2, fx.counts())
        self.assertGreaterEqual(fx.counts().get("ticket-reviewer", 0), 2, fx.counts())
        reply = fx.repo.path(".feature-flow/state/flow-review-f.txt")
        self.assertIn("REVIEW: PASS", reply.read_text(encoding="utf-8"))
        if os.name != "nt":
            self.assertEqual(reply.stat().st_mode & 0o077, 0)

    def test_a_reviewer_fail_is_rebuilt_and_still_one_wake(self):
        fx, done = self.run_drive({"review_fails": [1]})
        self.one_wake(fx, done, "done")
        self.assertEqual(fx.counts().get("build:01-a.md"), 2, fx.counts())

    def test_a_po_question_is_answered_without_a_wake(self):
        fx, done = self.run_drive({"builder_asks": {"01-a.md": "po"}, "po_answer": "Use the cache module."})
        self.one_wake(fx, done, "done")
        self.assertEqual(fx.counts().get("flow-po"), 1, fx.counts())
        self.assertEqual(fx.counts().get("build:01-a.md"), 2, fx.counts())
        self.assertIn("Use the cache module.", fx.read(T1))

    def test_a_user_question_gives_one_ask_user_wake(self):
        fx, done = self.run_drive({"builder_asks": {"01-a.md": "user"}, "po_last": "ANSWER: USER"})
        self.one_wake(fx, done, "ask-user")

    def test_a_builder_that_never_resolves_gives_one_stop_wake_with_the_reason(self):
        fx, done = self.run_drive({"builder_noop": True}, FLOW_MAX_RETRIES="1")
        wake = self.one_wake(fx, done, "stop")
        self.assertIn("01-a is still unresolved", wake)
        self.assertIn("STOP 01-a is still unresolved", fx.read(HANDOFF))

    def test_agents_have_no_session_and_no_trust_in_their_environment(self):
        fx, done = self.run_drive()
        self.one_wake(fx, done, "done")
        self.assertTrue(fx.calls())
        for call in fx.calls():
            self.assertFalse(call["has_session"] or call["has_trust"], call["agent"])

    def test_every_role_but_a_scout_gets_only_a_prompt_file_and_its_sha256(self):
        fx, done = self.run_drive()
        self.one_wake(fx, done, "done")
        for call in fx.calls():
            if call["agent"] != "flow-scout":
                self.assertRegex(call["prompt"], r"^Read \S+\.md in full \(its sha256 is [0-9a-f]{64}\) and follow it "
                                                 r"as your whole prompt\.\s*$")


class Hardening(unittest.TestCase):
    """Review findings of round 1: what drive runs or reads outside the pinned runner, and what it waits for."""

    def test_the_status_table_script_runs_isolated_without_the_session_or_trust(self):
        fx = Fixture(self)
        fx.start()
        seen = fx.fake_dir / "status-env.json"
        fx.repo.path("scripts/flow-status.py").write_text(
            "import json, os, sys\nopen(%r, 'w').write(json.dumps({'env': sorted(os.environ), "
            "'isolated': sys.flags.isolated}))\nprint('table')\n" % str(seen), encoding="utf-8")
        fx.repo.commit("plant flow-status")
        done = fx.drive("--launcher", fx.fake())
        self.assertEqual(done.returncode, 0, brief(done))
        found = json.loads(seen.read_text(encoding="utf-8"))
        self.assertNotIn("FLOW_SESSION", found["env"])
        self.assertNotIn("FLOW_TRUST", found["env"])
        self.assertEqual(found["isolated"], 1)

    def test_followups_outside_the_repo_are_not_read(self):
        from feature_flow.commands import drive

        with tempfile.TemporaryDirectory() as outer:
            top = Path(outer) / "top"
            (top / "plans" / "f").mkdir(parents=True)
            (Path(outer) / "plans" / "f").mkdir(parents=True)
            (Path(outer) / "plans" / "f" / "followups.md").write_text("SECRET", encoding="utf-8")
            (Path(outer) / "real.md").write_text("SECRET", encoding="utf-8")
            (top / "plans" / "f" / "followups.md").symlink_to(Path(outer) / "real.md")
            for environ in ({"FLOW_DIR": "../plans"}, {"FLOW_DIR": str(Path(outer) / "plans")}, {}):
                env = dict(environ, FLOW_TRUST="a.b", FLOW_SESSION="s")
                self.assertEqual(drive.Driver("f", top.resolve(), None, None, env).followups(), "none", environ)

    def test_a_damaged_resume_section_is_rebuilt(self):
        from feature_flow.commands import drive

        with tempfile.TemporaryDirectory() as outer:
            top = Path(outer).resolve()
            driver = drive.Driver("f", top, None, None, {"FLOW_TRUST": "old", "FLOW_SESSION": "s"})
            driver.stands = lambda: "table"
            driver.write_resume()
            driver.handoff.write_text("# Handoff: f\n\nedited by hand\n", encoding="utf-8")
            driver.digest = "new"
            driver.write_resume()
            self.assertIn("FLOW_TRUST=new FLOW_SESSION=s feature-flow drive f", driver.handoff.read_text(encoding="utf-8"))

    def test_a_hung_agent_ends_in_a_launcher_wake_and_is_killed(self):
        from feature_flow.commands import drive

        class Hung:
            name = "hung"

            def command(self, agent, prompt, top, reply):
                return [sys.executable, "-c", "import time; time.sleep(60)"]

            def reply(self, done, reply):
                return done.stdout

        with tempfile.TemporaryDirectory() as outer:
            top = Path(outer).resolve()
            driver = drive.Driver("f", top, None, Hung(), {"FLOW_TRUST": "a.b", "FLOW_SESSION": "s"})
            old, drive.AGENT_TIMEOUT = getattr(drive, "AGENT_TIMEOUT", None), 1
            try:
                with self.assertRaises(drive.Wake) as caught:
                    driver.start_all([("ticket-builder", "x")])
            finally:
                drive.AGENT_TIMEOUT = old
            self.assertEqual(caught.exception.reason, "launcher")


class UsageErrors(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture(self)
        self.fx.start()
        self.before = self.fx.read(LOG)

    def refused(self, done, naming):
        self.assertEqual(done.returncode, 2, brief(done))
        for word in naming:
            self.assertIn(word, done.stderr, brief(done))
        self.assertEqual(wakes(done), [], brief(done))
        self.assertEqual(self.fx.read(LOG), self.before, "a conductor call was made")

    def test_a_missing_session_exits_2(self):
        self.refused(self.fx.drive("--launcher", self.fx.fake(), remove=("FLOW_SESSION",)), ["FLOW_SESSION"])

    def test_a_missing_trust_exits_2(self):
        self.refused(self.fx.drive("--launcher", self.fx.fake(), remove=("FLOW_TRUST",)), ["FLOW_TRUST"])

    def test_flow_trusted_exits_2(self):
        self.refused(self.fx.drive("--launcher", self.fx.fake(), FLOW_TRUSTED="1"), ["flow-trust.py"])

    def test_a_bad_launcher_exits_2_naming_it(self):
        self.refused(self.fx.drive("--launcher", "bogus-launcher"), ["bogus-launcher"])

    def test_a_bad_launcher_diagnostic_redacts_credentials(self):
        secret = "ghp_syntheticCredential123"
        done = self.fx.drive("--launcher", secret)
        self.refused(done, ["unknown launcher", "[redacted]"])
        self.assertNotIn(secret, done.stderr + done.stdout)

    def test_a_missing_agent_cli_wakes_launcher_before_any_conductor_call(self):
        # git's own folder: a copied git.exe does not run on Windows, where it looks for its other files
        bare = os.path.dirname(shutil.which("git"))
        if os.name != "nt" and shutil.which("claude", path=bare):
            (self.fx.fake_dir / "git").symlink_to(shutil.which("git"))
            bare = str(self.fx.fake_dir)
        log = self.fx.repo.path(LOG)
        before = log.read_text(encoding="utf-8")
        done = self.fx.drive("--launcher", "claude", PATH=bare)
        self.assertEqual(done.returncode, 0, brief(done))
        found = wakes(done)
        self.assertEqual(len(found), 1, brief(done))
        self.assertTrue(found[0].startswith("WAKE launcher: "), found)
        self.assertIn("claude", found[0])
        self.assertEqual(log.read_text(encoding="utf-8"), before, "a conductor call ran")

    def test_a_bad_flow_models_exits_2_naming_the_part(self):
        self.refused(self.fx.drive("--launcher", self.fx.fake(), FLOW_MODELS="bogusrole=opus"), ["bogusrole"])

    def test_a_feature_that_is_not_plain_exits_2(self):
        env = self.fx.env(FLOW_TRUST=self.fx.digest, FLOW_SESSION=self.fx.token)
        done = subprocess.run([sys.executable, "-m", "feature_flow", "drive", "../x", "--launcher", self.fx.fake()],
                              cwd=str(self.fx.repo.dir), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, timeout=60)
        self.refused(done, ["../x"])

    def test_help_lists_the_command(self):
        done = subprocess.run([sys.executable, "-m", "feature_flow", "--help"], cwd=str(self.fx.repo.dir),
                              env=self.fx.env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, timeout=60)
        self.assertIn("feature-flow drive <feature>", done.stdout)


class Classify(unittest.TestCase):
    """The function that turns a conductor line into a wake reason, or None for a routine step."""

    def reason(self, line):
        from feature_flow.commands import drive

        found = drive.wake_for(line, "f")
        return found[0] if found else None

    def test_routine_lines_do_not_wake(self):
        for line in ("BUILD plans/f/tasks/01-a.md 01 abc", "REVIEW plans/f/tasks/01-a.md 01 abc",
                     "REVIEW plans/f/tasks/01-a.md 01 abc pair", "REVIEW plans/f all abc",
                     "ASK po plans/f/tasks/01-a.md 01 abc", "TEST plans/f abc", "DECIDE flow-po plans/f/tasks/01-a.md s1"):
            self.assertIsNone(self.reason(line), line)

    def test_done_handoff_and_ask_human(self):
        self.assertEqual(self.reason("DONE f is complete: 2 ticket(s)"), "done")
        self.assertEqual(self.reason("HANDOFF /feature-flow f 1234.5678"), "handoff")
        self.assertEqual(self.reason("ASK-HUMAN plans/f/tasks/01-a.md s1"), "ask-user")

    def test_stops_by_their_text(self):
        self.assertEqual(self.reason("STOP 01-a is still unresolved"), "stop")
        self.assertEqual(self.reason("STOP 01-a asks you: which way. answer it at the end"), "ask-user")
        self.assertEqual(self.reason("STOP fix the plan (replan-prompt repair), not the build"), "replan")

    def test_lane_words_and_wait(self):
        self.assertEqual(self.reason("WAIT 1,2"), "waiting")
        self.assertEqual(self.reason("BUILD plans/f/tasks/01-a.md 01 abc 1"), "lanes")
        self.assertEqual(self.reason("REVIEW plans/f/tasks/01-a.md 01 abc 2"), "lanes")
        self.assertEqual(self.reason("ASK po plans/f/tasks/01-a.md 01 abc 1"), "lanes")

    def test_anything_else_is_unknown(self):
        self.assertEqual(self.reason("BANANA 1 2"), "unknown")
        self.assertEqual(self.reason(""), "unknown")


if __name__ == "__main__":
    unittest.main()
