import contextlib
import io
import os
import shutil
import sys
import unittest
from unittest import mock

import helpers

sys.path.insert(0, str(helpers.ROOT))
from skywrights import cli, conductor  # the package under test, from this checkout
from skywrights.verify import proof
from skywrights.infra import git

FENCE = "```"


def ticket(done_when, after="## Answer\n"):
    return "# T\n\nType: task\nStatus: open\n\n## Done when\n\n- prose\n\n" + done_when + "\n" + after


def block(*lines, tag="check"):
    return FENCE + tag + "\n" + "".join(line + "\n" for line in lines) + FENCE + "\n"


class ChecksIn(unittest.TestCase):
    def test_default_exit_is_zero(self):
        checks = proof.checks_in(ticket(block("$ python3 -m unittest")))
        self.assertEqual(len(checks), 1)
        self.assertEqual(checks[0].command, "python3 -m unittest")
        self.assertEqual(checks[0].exit, 0)
        self.assertEqual(list(checks[0].prints), [])

    def test_exit_whole_number(self):
        checks = proof.checks_in(ticket(block("$ false", "exit 3")))
        self.assertEqual(checks[0].exit, 3)

    def test_exit_nonzero(self):
        checks = proof.checks_in(ticket(block("$ false", "exit nonzero")))
        self.assertEqual(checks[0].exit, "nonzero")

    def test_two_prints_lines(self):
        checks = proof.checks_in(ticket(block("$ python3 hello.py Ada", "prints Hello, Ada!", "prints done")))
        self.assertEqual(list(checks[0].prints), ["Hello, Ada!", "done"])

    def test_comment_and_blank_line_are_ignored(self):
        checks = proof.checks_in(ticket(block("# the greeting", "", "$ a", "", "# then b", "$ b", "exit 1")))
        self.assertEqual([(c.command, c.exit) for c in checks], [("a", 0), ("b", 1)])

    def test_several_blocks_in_order(self):
        text = ticket(block("$ a") + "\n- more prose\n\n" + block("$ b"))
        self.assertEqual([c.command for c in proof.checks_in(text)], ["a", "b"])

    def test_block_outside_done_when_is_ignored(self):
        text = "# T\n\n" + block("$ before") + "\n## Done when\n\n" + block("$ inside") + "\n## Answer\n\n" + block("$ after")
        self.assertEqual([c.command for c in proof.checks_in(text)], ["inside"])

    def test_bash_block_is_ignored(self):
        text = ticket(block("$ not a check", "whatever", tag="bash") + "\n" + block("$ real"))
        self.assertEqual([c.command for c in proof.checks_in(text)], ["real"])

    def test_crlf_text_reads_the_same(self):
        text = ticket(block("$ python3 hello.py Ada", "exit 2", "prints Hello, Ada!"))
        lf = proof.checks_in(text)
        crlf = proof.checks_in(text.replace("\n", "\r\n"))
        self.assertEqual(crlf, lf)
        self.assertEqual(crlf[0].command, "python3 hello.py Ada")
        self.assertEqual(list(crlf[0].prints), ["Hello, Ada!"])

    def test_no_block_returns_empty_list(self):
        self.assertEqual(proof.checks_in(ticket("")), [])
        self.assertEqual(proof.checks_in("# T\n\nno sections at all\n"), [])


class TemplateExample(unittest.TestCase):
    def test_the_ticket_template_block_parses(self):
        for name in ("guides/templates/ticket.md", "guides/plan.md"):
            with open(os.path.join(str(helpers.ROOT), name), encoding="utf-8") as f:
                text = f.read()
            if name.endswith("plan.md"):
                text = "## Done when\n" + text[text.index(FENCE + "check"):]
            checks = proof.checks_in(text)
            self.assertGreaterEqual(len(checks), 1, name)
            self.assertTrue(all(c.command for c in checks), name)


class ParseErrors(unittest.TestCase):
    def assertParseError(self, text, quoted):
        with self.assertRaises(proof.ParseError) as caught:
            proof.checks_in(text)
        self.assertIsInstance(caught.exception, ValueError)
        self.assertIn(quoted, str(caught.exception))

    def test_unknown_line(self):
        self.assertParseError(ticket(block("$ a", "expect ok")), "expect ok")

    def test_exit_not_a_whole_number(self):
        self.assertParseError(ticket(block("$ a", "exit x")), "exit x")

    def test_prints_before_first_command(self):
        self.assertParseError(ticket(block("prints hi", "$ a")), "prints hi")

    def test_exit_before_first_command(self):
        self.assertParseError(ticket(block("exit 1", "$ a")), "exit 1")

    def test_second_exit_for_one_command(self):
        self.assertParseError(ticket(block("$ a", "exit 1", "exit 2")), "exit 2")

    def test_unclosed_fence(self):
        text = "# T\n\n## Done when\n\n" + FENCE + "check\n$ a\n\n## Answer\n"
        self.assertParseError(text, FENCE + "check")

    def test_unclosed_fence_at_end_of_text(self):
        self.assertParseError("# T\n\n## Done when\n\n" + FENCE + "check\n$ a\n", FENCE + "check")


T1 = "plans/f/tasks/01-a.md"
PY = '"%s"' % sys.executable


def py(code):
    return '%s -c "%s"' % (PY, code)


class RunChecks(unittest.TestCase):
    def test_a_zero_execution_check_is_inconclusive(self):
        check = proof.Check(py("print('Ran 0 tests in 0.001s')"))
        with self.assertRaisesRegex(ValueError, "no checks executed"):
            proof.run_checks([check], 1)

    def test_a_check_that_sleeps_past_the_timeout_is_reported_as_timed_out(self):
        ok, report = proof.run_checks([proof.Check(py("import time; time.sleep(30)"))], 0.02)
        self.assertFalse(ok)
        self.assertIn("timed out after 0.02 minutes", report)

    def test_every_failure_is_reported_with_want_and_got(self):
        found = [proof.Check(py("print('hi'); raise SystemExit(1)"), 0, ("zzz",)),
                 proof.Check(py("pass"), "nonzero"),
                 proof.Check(py("print('ok')"), 0, ("ok",))]
        ok, report = proof.run_checks(found, 1)
        self.assertFalse(ok)
        self.assertIn("raise SystemExit(1)", report)
        self.assertIn("exit 1", report)
        self.assertIn("zzz", report)
        self.assertIn("hi", report)
        self.assertEqual(report.count("$ "), 2)

    def test_passing_checks(self):
        found = [proof.Check(py("raise SystemExit(3)"), 3), proof.Check(py("raise SystemExit(2)"), "nonzero"),
                 proof.Check(py("print('a')"), 0, ("a",))]
        self.assertEqual(proof.run_checks(found, 1), (True, ""))


class Conducted(unittest.TestCase):
    def setUp(self):
        self.repo = helpers.Repo()
        for folder in ("agents", "guides"):
            shutil.copytree(str(helpers.ROOT / folder), str(self.repo.path(folder)))
        self.repo.path("plans/f/commands.md").write_text(
            "# Commands: f\n\nTest: `%s`\nSmoke: `<the quickest command>`\n" % py("pass"), encoding="utf-8")
        self.repo.commit("setup")

    def gate_off(self):
        commands = self.repo.path("plans/f/commands.md")
        commands.write_text(commands.read_text(encoding="utf-8") + "Gate: off unsafe\n", encoding="utf-8")
        self.repo.commit("gate off")

    def tearDown(self):
        self.repo.close()

    def plan(self, done_when=""):
        path = self.repo.path(T1)
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("- x\n", "- x\n\n" + done_when), encoding="utf-8")
        self.repo.commit("plan")

    def build(self, **env):
        rc, out = self.repo.flow("next", **env)
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("BUILD %s 01 " % T1), out)
        self.repo.resolve(T1)
        return self.repo.flow("next", **env)

    def test_a_failing_check_is_sent_back_before_review(self):
        self.plan(block("$ " + py("raise SystemExit(1)")))
        rc, out = self.build()
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith("BUILD %s 01 " % T1), out)
        self.assertIn("## Review findings (round 1, done when)", self.repo.path(T1).read_text(encoding="utf-8"))
        self.assertIn("raise SystemExit(1)", self.repo.path(T1).read_text(encoding="utf-8"))
        self.assertIn("DONEWHEN-FAIL", self.repo.log())
        self.assertNotIn("REVIEW", self.repo.log())

    def test_a_passing_check_reaches_review(self):
        self.plan(block("$ " + py("print('hello')"), "prints hello"))
        rc, out = self.build()
        self.assertTrue(out.startswith("REVIEW %s 01 " % T1), out)
        self.assertIn("DONEWHEN-PASS", self.repo.log())
        self.assertIn("The conductor notes: the conductor ran 1 Done when check(s) and all passed",
                      self.repo.flow("prompt")[1])

    def test_no_block_reaches_review_with_a_note(self):
        rc, out = self.build()
        self.assertTrue(out.startswith("REVIEW %s 01 " % T1), out)
        self.assertIn("DONEWHEN-SKIP", self.repo.log())
        self.assertIn("ran no Done when checks", self.repo.flow("prompt")[1])

    def test_a_block_the_parser_rejects_is_a_single_stop_line(self):
        self.plan(block("$ " + py("pass"), "exit x"))
        rc, out = self.build()
        self.assertEqual(rc, 1)
        self.assertEqual(len(out.splitlines()), 1, out)
        self.assertTrue(out.startswith("STOP "), out)
        self.assertIn("cannot read", out)

    def test_a_check_that_writes_a_file_is_a_stop_naming_it(self):
        self.plan(block("$ " + py("open('made-by-check.txt', 'w').write('x')")))
        rc, out = self.build()
        self.assertEqual(rc, 1)
        self.assertTrue(out.startswith("STOP "), out)
        self.assertIn("made-by-check.txt", out)

    def test_gate_off_skips_the_checks(self):
        self.plan(block("$ " + py("raise SystemExit(1)")))
        self.gate_off()
        rc, out = self.build()
        self.assertTrue(out.startswith("REVIEW %s 01 " % T1), out)
        self.assertNotIn("DONEWHEN-", self.repo.log())


TEST_CMD = py("import os,sys; sys.exit(0 if os.path.exists('code.txt') else 1)")


class TestFirst(unittest.TestCase):
    """Test first: yes tickets. The Test command passes only where code.txt exists, so a commit that
    holds tests/t.txt without code.txt is red."""
    setUp = Conducted.setUp
    gate_off = Conducted.gate_off
    tearDown = Conducted.tearDown
    plan = Conducted.plan

    def prepare(self, yes=True, test_cmd=TEST_CMD, extra=""):
        path = self.repo.path(T1)
        text = path.read_text(encoding="utf-8")
        if yes:
            text = text.replace("Test first: no", "Test first: yes")
        path.write_text(text, encoding="utf-8")
        commands = self.repo.path("plans/f/commands.md")
        commands.write_text("# Commands: f\n\n%sSmoke: `<the quickest command>`\n%s"
                            % ("Test: `%s`\n" % test_cmd if test_cmd else "", extra), encoding="utf-8")
        self.repo.commit("plan")
        rc, out = self.repo.flow("next")
        self.assertTrue(out.startswith("BUILD %s 01 " % T1), out)

    def write(self, rel, message):
        self.repo.path(rel).parent.mkdir(parents=True, exist_ok=True)
        self.repo.path(rel).write_text("x\n", encoding="utf-8")
        self.repo.commit(message)

    def resolve_with(self, *files):
        for rel in files:
            self.repo.path(rel).parent.mkdir(parents=True, exist_ok=True)
            self.repo.path(rel).write_text("x\n", encoding="utf-8")
        self.repo.set_status(T1, "resolved")
        self.repo.commit("work")

    def findings(self):
        return self.repo.path(T1).read_text(encoding="utf-8")

    def assertSentBack(self, out):
        self.assertTrue(out.startswith("BUILD %s 01 " % T1), out)
        self.assertIn("## Review findings (round 1, test first)", self.findings())

    def inproc(self, *args, patches=()):
        env = helpers.clean_environ()
        env["trusted"] = "1"
        out = io.StringIO()
        here = os.getcwd()
        os.chdir(str(self.repo.dir))
        try:
            with mock.patch.dict(os.environ, helpers.pack(env), clear=True), contextlib.redirect_stdout(out), \
                    contextlib.ExitStack() as stack:
                # this process runs the checkout's skywrights, not the copy in the repo that was hashed
                stack.enter_context(mock.patch.object(conductor.Conductor, "check_code", lambda *a, **k: None))
                for patch in patches:
                    stack.enter_context(patch)
                rc = cli.main(["f"] + list(args), scripts=self.repo.path("scripts"))
        finally:
            os.chdir(here)
        return rc, out.getvalue().strip()

    def test_test_and_code_in_one_commit_is_sent_back(self):
        self.prepare()
        self.resolve_with("tests/t.txt", "code.txt")
        rc, out = self.repo.flow("next")
        self.assertSentBack(out)
        self.assertIn("TESTFIRST-FAIL", self.repo.log())
        self.assertIn("revert that commit, commit the test files alone", self.findings())

    def test_a_test_only_commit_that_passes_is_sent_back(self):
        self.prepare()
        self.write("code.txt", "code")
        self.write("tests/t.txt", "test")
        self.resolve_with("work.txt")
        rc, out = self.repo.flow("next")
        self.assertSentBack(out)
        self.assertIn("earlier commits already changed production files", self.findings())
        self.assertIn("TESTFIRST-FAIL", self.repo.log())

    def test_no_test_only_commit_is_sent_back(self):
        self.prepare()
        self.resolve_with("code.txt")
        rc, out = self.repo.flow("next")
        self.assertSentBack(out)
        self.assertIn("no commit between base and HEAD changes only test files", self.findings())

    def test_a_failing_test_commit_then_code_reaches_review(self):
        self.prepare()
        branch = self.repo.git("symbolic-ref", "--short", "HEAD")
        self.write("tests/t.txt", "test")
        self.resolve_with("code.txt")
        rc, out = self.repo.flow("next")
        self.assertTrue(out.startswith("REVIEW %s 01 " % T1), out)
        self.assertIn("TESTFIRST-PASS", self.repo.log())
        self.assertIn("fail the Test command before the code", self.repo.flow("prompt")[1])
        self.assertEqual(self.repo.git("symbolic-ref", "--short", "HEAD"), branch)
        self.assertEqual(self.repo.porcelain(), "")
        self.assertEqual(self.repo.state().get("restore", ""), "")

    def fill_run(self, fill, command=None):
        self.prepare()
        base = self.repo.git("rev-parse", "HEAD")
        self.write("tests/t.txt", "test")
        self.write("code.txt", "code")
        seen = []
        with chdir(self.repo.dir):
            ok, text = proof.test_first(base, command or TEST_CMD, "plans/f", 1, seen.append,
                                        fill=lambda sha: fill(sha, seen))
        return ok, text, seen

    def test_fill_red_at_a_candidate_passes(self):
        ok, text, seen = self.fill_run(lambda sha, seen: TEST_CMD)
        self.assertTrue(ok, text)
        self.assertIn("fail", text)

    def test_a_missing_runner_is_not_a_failing_test(self):
        ok, text, seen = self.fill_run(lambda sha, seen: ".venv/bin/unavailable-python tests/t.txt")
        self.assertFalse(ok)
        self.assertIn("inconclusive", text)
        self.assertIn("missing runner", text)
        self.assertEqual(seen[-1], "")
        self.assertNotIn("skywrights-red-", self.repo.git("worktree", "list"))

    def test_setup_errors_and_unexplained_exits_cannot_prove_red(self):
        self.prepare()
        base = self.repo.head()
        self.write("tests/t.txt", "test")
        self.write("code.txt", "code")
        for code in ("raise SystemExit(1)", "raise SystemExit(2)", "raise SystemExit(127)",
                     "import os; os.path.exists('code.txt') or exit('setup failed')"):
            with self.subTest(code=code):
                ok, text = proof.test_first(base, py(code), self.repo.path("plans/f"), 1, lambda _: None)
                self.assertFalse(ok)
                self.assertIn("inconclusive", text)

    def test_a_discovery_import_error_does_not_prove_red_even_when_head_is_green(self):
        self.prepare()
        base = self.repo.head()
        self.repo.path("test_example.py").write_text("import unittest\nimport module_added_by_implementation\n"
                   "class T(unittest.TestCase):\n"
                   "    def test_value(self): self.assertEqual(module_added_by_implementation.value, 7)\n")
        self.repo.commit("test")
        self.repo.path("module_added_by_implementation.py").write_text("value = 7\n")
        self.repo.commit("implementation")
        command = "%s -m unittest test_example" % PY
        ok, text = proof.test_first(base, command, self.repo.path("plans/f"), 1, lambda _: None)
        self.assertFalse(ok)
        self.assertIn("setup or runner failure", text)
        self.assertIn("ModuleNotFoundError", text)

    def test_structured_red_is_evidence(self):
        report = ('FLOW-VERIFICATION {"status":"failed","failure_type":"product",'
                  '"executed":1,"passed":0,"failed":1,"skipped":0,"errors":0}')
        with mock.patch.object(proof, "_replay", wraps=proof._replay) as replay:
            command = py("print(bytes.fromhex(%r).decode()); print('x' * 70000); raise SystemExit(1)"
                         % report.encode().hex())
            ok, text, _ = self.fill_run(lambda sha, seen: command)
        self.assertTrue(ok, text)
        self.assertEqual(replay.call_count, 1)

    def test_setup_diagnostics_are_bounded_and_sanitized(self):
        output = "x" * 5000 + "\nsetup failed password=secret-value\n"
        with mock.patch.object(proof, "_replay", return_value=(1, output, False, "")):
            ok, text, _ = self.fill_run(lambda sha, seen: TEST_CMD)
        self.assertFalse(ok)
        self.assertIn("setup or runner failure", text)
        self.assertIn("password=[redacted]", text)
        self.assertNotIn("secret-value", text)
        self.assertLess(len(text), 1600)

    def test_an_assertion_failure_is_evidence_without_a_second_replay(self):
        with mock.patch.object(proof, "_replay", return_value=(1, "AssertionError: missing feature\n", False, "")) as replay:
            ok, text, _ = self.fill_run(lambda sha, seen: TEST_CMD)
        self.assertTrue(ok, text)
        self.assertEqual(replay.call_count, 1)

    def test_fill_green_at_every_candidate_fails_with_no_test_command_note(self):
        ok, text, seen = self.fill_run(lambda sha, seen: py("pass"))
        self.assertFalse(ok)
        self.assertIsNot(text, proof.SKIPPED)
        self.assertIn("passes without the production change", text)

    def test_fill_none_everywhere_is_skipped(self):
        ok, text, seen = self.fill_run(lambda sha, seen: None)
        self.assertFalse(ok)
        self.assertIs(text, proof.SKIPPED)
        self.assertEqual(seen, [])  # no commit was checked out

    def test_a_timed_out_red_run_does_not_count(self):
        self.prepare(test_cmd=py("import os,sys,time; os.path.exists('code.txt') or time.sleep(30)"))
        self.write("tests/t.txt", "test")
        self.resolve_with("code.txt")
        real = proof.test_first
        quick = mock.patch.object(proof, "test_first", lambda b, c, d, t, r, **kw: real(b, c, d, 0.02, r, **kw))
        rc, out = self.inproc("next", patches=[quick])
        self.assertSentBack(out)
        self.assertIn("timed out after 0.02 minutes", self.findings())
        self.assertIn("TESTFIRST-FAIL", self.repo.log())

    def test_a_rebuild_keeps_the_earlier_test_only_commit(self):
        self.prepare()
        self.write("tests/t.txt", "test")
        self.repo.set_status(T1, "resolved")
        self.repo.commit("work")
        rc, out = self.repo.flow("next")  # the Test command fails at HEAD: the gate sends it back
        self.assertTrue(out.startswith("BUILD %s 01 " % T1), out)
        self.assertIn("round 1, gate", self.findings())
        self.resolve_with("code.txt")
        rc, out = self.repo.flow("next")
        self.assertTrue(out.startswith("REVIEW %s 01 " % T1), out)
        self.assertIn("TESTFIRST-PASS", self.repo.log())

    def test_a_combined_commit_recovers_on_the_next_build(self):
        self.prepare()
        self.resolve_with("tests/t.txt", "code.txt")
        combined = self.repo.head()
        rc, out = self.repo.flow("next")
        self.assertSentBack(out)
        self.repo.git("rm", "-q", "tests/t.txt", "code.txt")
        self.repo.commit("revert the combined commit")
        self.repo.git("checkout", combined, "--", "tests/t.txt")
        self.repo.commit("the test alone")
        self.repo.git("checkout", combined, "--", "code.txt")
        self.repo.set_status(T1, "resolved")
        self.repo.commit("the code")
        rc, out = self.repo.flow("next")
        self.assertTrue(out.startswith("REVIEW %s 01 " % T1), out)
        self.assertIn("TESTFIRST-PASS", self.repo.log())

    def test_gate_off_skips_test_first(self):
        self.prepare(extra="Gate: off unsafe\n")
        self.resolve_with("tests/t.txt", "code.txt")
        rc, out = self.repo.flow("next")
        self.assertTrue(out.startswith("REVIEW %s 01 " % T1), out)
        self.assertNotIn("TESTFIRST-", self.repo.log())

    def test_test_first_no_is_not_checked(self):
        self.prepare(yes=False)
        self.resolve_with("tests/t.txt", "code.txt")
        rc, out = self.repo.flow("next")
        self.assertTrue(out.startswith("REVIEW %s 01 " % T1), out)
        self.assertNotIn("TESTFIRST-", self.repo.log())

    def test_no_test_command_skips_with_a_note(self):
        self.prepare(test_cmd="")
        self.resolve_with("tests/t.txt", "code.txt")
        rc, out = self.repo.flow("next")
        self.assertTrue(out.startswith("REVIEW %s 01 " % T1), out)
        self.assertIn("TESTFIRST-SKIP", self.repo.log())
        self.assertIn("did not check test first", self.repo.flow("prompt")[1])

    def test_a_left_over_restore_is_undone_before_anything_else(self):
        self.prepare()
        branch = self.repo.git("symbolic-ref", "--short", "HEAD")
        self.write("tests/t.txt", "test")
        self.repo.git("checkout", "-q", "--detach", "HEAD")
        state = self.repo.path(".skywrights/state/flow-f.state")
        state.write_text(state.read_text(encoding="utf-8") + "restore=%s\n" % branch, encoding="utf-8")
        rc, out = self.repo.flow("next")  # the ticket is still claimed, so this builds again
        self.assertTrue(out.startswith("BUILD %s 01 " % T1), out)
        self.assertEqual(self.repo.git("symbolic-ref", "--short", "HEAD"), branch)
        self.assertEqual(self.repo.state().get("restore", ""), "")

    def stop_on(self, wanted):
        real = git._git

        def fail(*args, **kw):
            if wanted(args):
                raise RuntimeError("git %s failed: boom" % " ".join(args))
            return real(*args, **kw)
        return mock.patch.object(git, "_git", fail)

    def test_a_failed_switch_is_a_single_stop_line(self):
        self.prepare()
        self.write("tests/t.txt", "test")
        self.resolve_with("code.txt")
        rc, out = self.inproc("next", patches=[self.stop_on(lambda a: "--detach" in a)])
        self.assertEqual(rc, 1)
        self.assertEqual(len(out.splitlines()), 1, out)
        self.assertTrue(out.startswith("STOP "), out)
        self.assertIn("boom", out)

    def test_the_red_run_leaves_the_branch_and_its_restore_record_alone(self):
        self.prepare()
        branch = self.repo.git("symbolic-ref", "--short", "HEAD")
        self.write("tests/t.txt", "test")
        self.resolve_with("code.txt")
        rc, out = self.inproc("next")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.repo.git("symbolic-ref", "--short", "HEAD"), branch)
        self.assertEqual(self.repo.state().get("restore", ""), "")
        self.assertNotIn("skywrights-red-", self.repo.git("worktree", "list"))


class chdir:
    def __init__(self, path):
        self.path = str(path)

    def __enter__(self):
        self.here = os.getcwd()
        os.chdir(self.path)

    def __exit__(self, *exc):
        os.chdir(self.here)


class ReviewFixes(unittest.TestCase):
    def setUp(self):
        self.repo = helpers.Repo()
        self.base = self.repo.head()

    def tearDown(self):
        self.repo.close()

    def test_red_revision_includes_the_new_test_but_not_the_implementation(self):
        test = "tests/test_output.py"
        path = self.repo.path(test)
        path.parent.mkdir(exist_ok=True)
        path.write_text("from pathlib import Path\n"
                        "assert Path('output').exists(), 'missing output'\n"
                        "print('TAP version 13\\nok 1 - output exists\\n1..1')\n", encoding="utf-8")
        self.repo.commit("test(f): 01 failing test")
        red = self.repo.head()
        self.repo.path("output").write_text("ready", encoding="utf-8")
        self.repo.commit("implement output")
        command = '"%s" %s' % (sys.executable, test)
        observed = []
        ok, detail = proof.test_first(self.base, command, "plans/f", 1, lambda _: None,
                                      cwd=self.repo.dir, required=True,
                                      on_red=lambda revision, _: observed.append(revision))
        self.assertTrue(ok, detail)
        self.assertEqual(observed, [red])
        paths = self.repo.git("diff-tree", "--no-commit-id", "--name-only", "--no-renames", "-r", red)
        self.assertEqual(paths.splitlines(), [test])
        ok, detail = proof.current_green(command, 1, cwd=self.repo.dir, required=True)
        self.assertTrue(ok, detail)
        self.assertEqual(self.repo.porcelain(), "")

    def test_project_test_patterns_and_unicode_use_the_approved_revision(self):
        self.repo.git("config", "core.quotePath", "true")
        self.repo.path("plans/f/commands.md").write_text("Floorguard: patterns.json\n", encoding="utf-8")
        patterns = self.repo.path("patterns.json")
        patterns.write_text('{"DELETED_TEST": ["[.]check$"]}', encoding="utf-8")
        self.repo.commit("project conventions")
        base = self.repo.head()
        test = self.repo.path("café.check")
        test.write_text("expect feature", encoding="utf-8")
        self.repo.commit("test")
        sha = self.repo.head()
        patterns.write_text("{}", encoding="utf-8")
        self.assertEqual(proof._candidates(base, "plans/f", self.repo.dir), [sha])
        test.unlink()
        self.repo.commit("remove test")
        lines = []
        code = proof.floorguard.run(["f", "01", sha], lines.append, lines.append, cwd=self.repo.dir)
        self.assertEqual(code, 1)
        self.assertIn("test-delete:", "".join(lines))

    def test_same_test_through_a_wrapper_with_nonstandard_failure_status(self):
        self.repo.path("tests").mkdir()
        self.repo.path("tests/example.txt").write_text("require output", encoding="utf-8")
        self.repo.commit("test")
        self.repo.path("output").touch()
        self.repo.commit("implementation")
        command = py("import os,sys; sys.exit(0 if os.path.exists('output') else 2)")
        ok, text = proof.test_first(self.base, command, self.repo.path("plans/f"), 1, lambda _: None)
        self.assertTrue(ok, text)

    def test_correcting_the_test_itself_is_not_a_green_control(self):
        self.repo.path("tests").mkdir()
        case = self.repo.path("tests/example.txt")
        case.write_text("broken", encoding="utf-8")
        self.repo.commit("invalid test")
        case.write_text("fixed", encoding="utf-8")
        self.repo.path("readme.txt").touch()
        self.repo.commit("correct the test")
        for command in (py("import sys; sys.exit(0 if open('tests/example.txt').read() == 'fixed' else 1)"),
                        py("assert open('tests/example.txt').read() == 'fixed'")):
            with self.subTest(command=command):
                ok, text = proof.test_first(self.base, command, self.repo.path("plans/f"), 1, lambda _: None)
                self.assertFalse(ok, text)
                self.assertIn("inconclusive", text)

    def test_nested_replay_uses_its_project_directory_and_private_dependencies(self):
        project = self.repo.path("nested")
        project.mkdir()
        (project / ".gitignore").write_text("vendor/\n", encoding="utf-8")
        self.repo.commit("nested project")
        base = self.repo.head()
        (project / "tests").mkdir()
        (project / "tests" / "sample").touch()
        self.repo.commit("test")
        (project / "output").touch()
        self.repo.commit("implementation")
        (project / "vendor").mkdir()
        dep = project / "vendor" / "dependency"
        dep.write_text("original", encoding="utf-8")
        cmd = py("import os,sys; open('vendor/dependency','r+').write('copy'); sys.exit(0 if os.path.isfile('output') else 2)")
        ok, text = proof.test_first(base, cmd, "plans/f", 1, lambda _: None, cwd=project)
        self.assertTrue(ok, text)
        self.assertEqual(dep.read_text(encoding="utf-8"), "original")

    def test_an_absolute_plan_dir_still_filters_the_plan_files(self):
        self.repo.path("tests").mkdir()
        self.repo.path("tests/t.txt").write_text("x\n", encoding="utf-8")
        self.repo.set_status(T1, "resolved")
        self.repo.commit("test plus ticket status")
        sha = self.repo.head()
        with chdir(self.repo.dir):
            found = proof._candidates(self.base, self.repo.path("plans/f").resolve())
        self.assertEqual(found, [sha])

    def conductor(self):
        c = conductor.Conductor.__new__(conductor.Conductor)
        c.st = {"base": self.base, "ticket": str(self.repo.path(T1).resolve())}
        return c

    def test_ticket_at_base_with_an_absolute_path_reads_the_base_blob(self):
        original = self.repo.path(T1).read_text(encoding="utf-8")
        self.repo.path(T1).write_text(original.replace("- x\n", "- y\n"), encoding="utf-8")
        with chdir(self.repo.dir):
            self.assertEqual(self.conductor().ticket_at_base(), original)

    def test_ticket_at_base_falls_back_only_when_the_blob_is_absent(self):
        new = self.repo.path("plans/f/tasks/09-new.md")
        new.write_text("# N\n\n## Done when\n\n- z\n\n## Answer\nbuilt\n", encoding="utf-8")
        c = self.conductor()
        c.st["ticket"] = str(new.resolve())
        with chdir(self.repo.dir):
            self.assertEqual(c.ticket_at_base(), "# N\n\n## Done when\n\n- z\n")
            c.st["base"] = "no-such-revision"
            with self.assertRaises(conductor.Stop):
                c.ticket_at_base()

    def test_only_ignored_roots_are_shared_with_the_historical_checkout(self):
        self.repo.path(".gitignore").write_text("__pycache__/\n.venv/\n", encoding="utf-8")
        self.repo.path("new/__pycache__").mkdir(parents=True)
        self.repo.path("new/code.py").write_text("built = True", encoding="utf-8")
        self.repo.commit("implementation after the test")
        self.repo.path("new/__pycache__/code.pyc").touch()
        self.repo.path(".venv").mkdir()
        self.repo.path(".venv/installed").touch()
        ignored = proof._top_ignored(self.repo.dir)
        self.assertIn(".venv", ignored)
        self.assertNotIn("new", ignored)

    def test_the_red_run_leaves_a_clean_tree_and_the_branch(self):
        self.repo.path("tests").mkdir()
        self.repo.path("tests/t.txt").write_text("x\n", encoding="utf-8")
        self.repo.commit("test")
        sha = self.repo.head()
        branch = self.repo.git("symbolic-ref", "--short", "HEAD")
        cmd = py("open('junk.txt','w').write('j'); open('plans/f/spec.md','a').write('more'); raise SystemExit(1)")
        with chdir(self.repo.dir):
            self.assertTrue(proof._red(sha, cmd, 1, lambda v: None))
        self.assertEqual(self.repo.porcelain(), "")
        self.assertEqual(self.repo.git("symbolic-ref", "--short", "HEAD"), branch)

    def test_the_red_run_removes_ignored_files_it_created_and_keeps_old_ones(self):
        self.repo.path(".gitignore").write_text("*.cache\ncachedir/\n", encoding="utf-8")
        self.repo.path("tests").mkdir()
        self.repo.path("tests/t.txt").write_text("x\n", encoding="utf-8")
        self.repo.commit("test and ignore rules")
        sha = self.repo.head()
        branch = self.repo.git("symbolic-ref", "--short", "HEAD")
        self.repo.path("old.cache").write_text("keep", encoding="utf-8")
        cmd = py("import os; open('new.cache','w').write('n'); os.mkdir('cachedir'); "
                 "open('cachedir/x','w').write('n'); raise SystemExit(1)")
        with chdir(self.repo.dir):
            self.assertTrue(proof._red(sha, cmd, 1, lambda v: None))
        self.assertFalse(self.repo.path("new.cache").exists())
        self.assertFalse(self.repo.path("cachedir").exists())
        self.assertTrue(self.repo.path("old.cache").exists())
        self.assertEqual(self.repo.porcelain(), "")
        self.assertEqual(self.repo.git("symbolic-ref", "--short", "HEAD"), branch)

    def test_the_red_run_leaves_a_dirty_tree_as_it_is(self):
        self.repo.path("tests").mkdir()
        self.repo.path("tests/t.txt").write_text("x\n", encoding="utf-8")
        self.repo.commit("test")
        self.repo.path("plans/f/spec.md").write_text("dirty\n", encoding="utf-8")
        with chdir(self.repo.dir):
            self.assertTrue(proof._red(self.repo.head(), py("raise SystemExit(1)"), 1, lambda v: None))
        self.assertEqual(self.repo.path("plans/f/spec.md").read_text(encoding="utf-8"), "dirty\n")

    def test_a_check_runs_from_the_repo_root(self):
        self.repo.path("rootfile.txt").write_text("x", encoding="utf-8")
        self.repo.path("sub").mkdir()
        with chdir(self.repo.path("sub")):
            ok, report = proof.run_checks([proof.Check(py("import os; raise SystemExit(0 if os.path.exists('rootfile.txt') else 1)"))], 1)
            self.assertEqual(os.path.realpath(os.getcwd()), os.path.realpath(str(self.repo.path("sub"))))
        self.assertEqual((ok, report), (True, ""))

    def test_non_utf8_output_gives_a_report_that_can_be_written(self):
        ok, report = proof.run_checks(
            [proof.Check(py("import sys; sys.stdout.buffer.write(bytes([255, 254])); raise SystemExit(1)"))], 1)
        self.assertFalse(ok)
        report.encode("utf-8")
        self.assertIn("exit 1", report)


class CodeBeforeTest(unittest.TestCase):
    setUp = Conducted.setUp
    tearDown = Conducted.tearDown
    plan = Conducted.plan
    prepare = TestFirst.prepare
    write = TestFirst.write
    resolve_with = TestFirst.resolve_with
    findings = TestFirst.findings
    assertSentBack = TestFirst.assertSentBack

    """A test-only commit that sits on top of production changes does not count."""
    def test_a_test_commit_on_top_of_code_is_sent_back(self):
        self.prepare(test_cmd=py("import os,sys; sys.exit(0 if os.path.exists('code.txt') and os.path.exists('code2.txt') else 1)"))
        self.write("code.txt", "code")
        self.write("tests/t.txt", "test")
        self.resolve_with("code2.txt")
        rc, out = self.repo.flow("next")
        self.assertSentBack(out)
        self.assertIn("earlier commits already changed production files", self.findings())
        self.assertIn("TESTFIRST-FAIL", self.repo.log())


class CodexAdapterNames(unittest.TestCase):
    def test_each_codex_spawn_has_a_unique_task_name(self):
        for rel in ("adapters/codex/skywrights/SKILL.md", ".agents/skills/skywrights/SKILL.md"):
            text = (helpers.ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn('task_name="ticket_reviewer"', text)
            self.assertNotIn('task_name="ticket_builder"', text)
            self.assertIn("ticket_builder_<NN>_<k>", text)
            self.assertIn("ticket_reviewer_<NN>_<pass>_<k>", text)
            self.assertNotIn("_<round>", text)


if __name__ == "__main__":
    unittest.main()
