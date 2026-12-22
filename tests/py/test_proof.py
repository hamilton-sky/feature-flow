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
from skywrights.conductor import testfirst
from skywrights.verify import proof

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
    """Test first: yes tickets: a red call, the engine's own run of that test, then the fix call. The Test
    command passes only where code.txt exists, so a commit that holds tests/t.txt without code.txt is red."""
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

    def write(self, rel, message, text="x\n"):
        self.repo.path(rel).parent.mkdir(parents=True, exist_ok=True)
        self.repo.path(rel).write_text(text, encoding="utf-8")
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

    def red_call(self):
        """The builder's red call: the failing test alone, then `next`."""
        self.write("tests/t.txt", "test(f): 01 failing test")
        return self.repo.flow("next")

    def fix_call(self):
        rc, out = self.red_call()
        self.assertTrue(out.startswith("BUILD %s 01 " % T1), out)
        self.assertIn("TESTFIRST-RED", self.repo.log())
        self.assertNotIn("TESTFIRST-FAIL", self.repo.log())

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

    def test_red_then_green_reaches_review(self):
        self.prepare()
        branch = self.repo.git("symbolic-ref", "--short", "HEAD")
        self.assertEqual(self.repo.state().get("red"), "1")
        base = self.repo.head()
        self.fix_call()
        red = self.repo.head()
        self.assertEqual(self.repo.git("rev-parse", "HEAD^"), base)
        self.assertEqual(self.repo.state().get("red", ""), "")
        self.assertIn("The red commit is %s" % red[:10], self.repo.flow("prompt")[1])
        self.resolve_with("code.txt")
        rc, out = self.repo.flow("next")
        self.assertTrue(out.startswith("REVIEW %s 01 " % T1), out)
        self.assertIn("TESTFIRST-PASS", self.repo.log())
        self.assertIn("fail the Test command before the code", self.repo.flow("prompt")[1])
        self.assertEqual(self.repo.git("symbolic-ref", "--short", "HEAD"), branch)
        self.assertEqual(self.repo.porcelain(), "")
        self.assertEqual(self.repo.git("worktree", "list").count("\n"), 0)

    def test_the_red_prompt_asks_for_the_test_alone(self):
        self.prepare()
        self.assertIn("write and commit only the failing test", self.repo.flow("prompt")[1].lower())

    def test_a_red_commit_with_code_in_it_is_refused(self):
        self.prepare()
        self.write("tests/t.txt", "test(f): 01 failing test")
        self.repo.path("code.txt").write_text("x\n", encoding="utf-8")
        self.repo.git("add", "code.txt")
        self.repo.git("commit", "-q", "--amend", "--no-edit")
        rc, out = self.repo.flow("next")
        self.assertSentBack(out)
        self.assertIn("TESTFIRST-FAIL", self.repo.log())
        self.assertNotIn("TESTFIRST-RED", self.repo.log())
        self.assertIn("files that are not test files: code.txt", self.findings())

    def test_a_red_call_of_two_commits_is_refused(self):
        self.prepare()
        self.write("code.txt", "code")
        self.write("tests/t.txt", "test")
        rc, out = self.repo.flow("next")
        self.assertSentBack(out)
        self.assertIn("must make one new commit", self.findings())
        self.assertNotIn("TESTFIRST-RED", self.repo.log())

    def test_a_test_that_passes_at_the_red_commit_is_refused(self):
        self.prepare(test_cmd=py("pass"))
        rc, out = self.red_call()
        self.assertSentBack(out)
        self.assertIn("passes at the red commit", self.findings())
        self.assertIn("TESTFIRST-FAIL", self.repo.log())
        self.assertNotIn("TESTFIRST-RED", self.repo.log())

    def test_a_refused_red_can_be_put_right_with_a_correcting_commit(self):
        self.prepare()
        self.write("tests/t.txt", "test(f): 01 failing test")
        self.write("code.txt", "code")
        rc, out = self.repo.flow("next")
        self.assertSentBack(out)
        self.repo.git("rm", "-q", "code.txt")
        self.repo.commit("take the code out of the red call")
        rc, out = self.repo.flow("next")
        self.assertTrue(out.startswith("BUILD %s 01 " % T1), out)
        self.assertIn("TESTFIRST-RED", self.repo.log())

    def test_no_commit_in_the_red_call_does_not_run_the_check(self):
        self.prepare()
        rc, out = self.repo.flow("next")
        self.assertTrue(out.startswith("BUILD %s 01 " % T1), out)
        self.assertNotIn("TESTFIRST-", self.repo.log())
        self.assertEqual(self.repo.state().get("red"), "1")

    def test_a_test_file_changed_in_the_fix_is_refused(self):
        self.prepare()
        self.fix_call()
        self.write("tests/t.txt", "weaken the test", text="changed\n")
        self.resolve_with("code.txt")
        rc, out = self.repo.flow("next")
        self.assertSentBack(out)
        self.assertIn("test files of the red commit", self.findings())
        self.assertIn("TESTFIRST-FAIL", self.repo.log())

    def test_a_fix_that_goes_around_the_red_commit_is_refused(self):
        self.prepare()
        self.fix_call()
        self.repo.git("reset", "-q", "--hard", "HEAD^")
        self.resolve_with("tests/t.txt", "code.txt")
        rc, out = self.repo.flow("next")
        self.assertSentBack(out)
        self.assertIn("no longer in the history", self.findings())

    def test_a_rebuild_after_the_red_commit_skips_the_red_call(self):
        self.prepare()
        self.fix_call()
        rc, out = self.repo.flow("next")  # the fix call ended with the ticket still open
        self.assertTrue(out.startswith("BUILD %s 01 " % T1), out)
        self.assertEqual(self.repo.state().get("red", ""), "")
        self.assertEqual(self.repo.log().count("TESTFIRST-RED"), 1)
        self.assertIn("The red commit is", self.repo.flow("prompt")[1])
        self.resolve_with("code.txt")
        rc, out = self.repo.flow("next")
        self.assertTrue(out.startswith("REVIEW %s 01 " % T1), out)

    def test_a_missing_red_record_is_refused_after_the_fix(self):
        self.prepare()
        self.fix_call()
        state = self.repo.path(".skywrights/state/flow-f.state")
        state.write_text("".join(line for line in state.read_text(encoding="utf-8").splitlines(True)
                                 if not line.startswith("testfirst_red_01=")), encoding="utf-8")
        self.resolve_with("code.txt")
        rc, out = self.repo.flow("next")
        self.assertSentBack(out)
        self.assertIn("no red commit was recorded", self.findings())

    def test_a_red_that_only_failed_by_exit_needs_the_command_green_after_the_fix(self):
        self.prepare(test_cmd=py("import os,sys; sys.exit(0 if os.path.exists('code.txt') else 2)"))
        self.fix_call()
        record = self.repo.state()["testfirst_red_01"]
        self.assertIn('"control": "', record)
        self.resolve_with("code.txt")
        rc, out = self.repo.flow("next")
        self.assertTrue(out.startswith("REVIEW %s 01 " % T1), out)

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


class RedRun(unittest.TestCase):
    """What the red run counts as a failing test, run once in place."""
    def setUp(self):
        self.repo = helpers.Repo()

    def tearDown(self):
        self.repo.close()

    def red(self, command, timeout=1, **kw):
        return proof.red_run(command, timeout, cwd=str(self.repo.dir), **kw)

    def test_a_missing_runner_is_not_a_failing_test(self):
        kind, category, detail = self.red(".venv/bin/unavailable-python tests/t.txt")
        self.assertEqual((kind, category), ("", "setup or runner failure"))

    def test_setup_errors_and_a_passing_run_cannot_prove_red(self):
        for code in ("raise SystemExit(127)", "import sys; sys.exit('setup failed')", "pass"):
            with self.subTest(code=code):
                self.assertEqual(self.red(py(code))[0], "")

    def test_a_plain_failing_exit_is_red_only_after_the_green_control(self):
        for code in ("raise SystemExit(1)", "raise SystemExit(2)"):
            with self.subTest(code=code):
                self.assertEqual(self.red(py(code))[0], "unclassified")
        self.assertEqual(self.red(py("raise SystemExit(1)"), required=True)[0], "")

    def test_a_discovery_import_error_does_not_prove_red(self):
        self.repo.path("test_example.py").write_text(
            "import unittest\nimport module_added_by_implementation\nclass T(unittest.TestCase):\n"
            "    def test_value(self): self.assertEqual(module_added_by_implementation.value, 7)\n")
        self.repo.commit("test")
        kind, category, detail = self.red("%s -m unittest test_example" % PY)
        self.assertEqual((kind, category), ("", "setup or runner failure"))
        self.assertIn("ModuleNotFoundError", detail)

    def test_structured_red_is_evidence(self):
        report = ('FLOW-VERIFICATION {"status":"failed","failure_type":"product",'
                  '"executed":1,"passed":0,"failed":1,"skipped":0,"errors":0}')
        command = py("print(bytes.fromhex(%r).decode()); print('x' * 70000); raise SystemExit(1)"
                     % report.encode().hex())
        self.assertEqual(self.red(command)[:2], ("assertion", "assertion failure"))

    def test_an_assertion_failure_is_evidence(self):
        self.assertEqual(self.red(py("print('AssertionError: missing feature'); raise SystemExit(1)"))[0], "assertion")

    def test_setup_diagnostics_are_bounded_and_sanitized(self):
        code = "print('x' * 5000); print('setup failed password=secret-value'); raise SystemExit(1)"
        kind, category, detail = self.red(py(code))
        self.assertEqual((kind, category), ("", "setup or runner failure"))
        self.assertIn("password=[redacted]", detail)
        self.assertNotIn("secret-value", detail)
        self.assertLess(len(detail), 1600)

    def test_a_timed_out_red_run_does_not_count(self):
        kind, category, detail = self.red(py("import time; time.sleep(30)"), timeout=0.02)
        self.assertEqual((kind, category), ("", "timed out after 0.02 minutes"))

    def test_a_run_that_leaves_the_checkout_changed_does_not_count(self):
        kind, category, detail = self.red(py("open('left-over.txt', 'w').write('x'); raise SystemExit(1)"))
        self.assertEqual(kind, "")
        self.assertIn("changed HEAD or the working tree", detail)

    def test_the_digest_and_the_commit_count_work_from_a_folder_below_the_repo_top(self):
        base = self.repo.head()
        folder = self.repo.path("app")
        folder.mkdir()
        (folder / "t.txt").write_text("one\n")
        self.repo.commit("a")
        here = str(folder)
        first = proof.tests_digest("HEAD", ["app/t.txt"], here)
        (folder / "t.txt").write_text("two\n")
        self.repo.commit("b")
        self.assertNotEqual(proof.tests_digest("HEAD", ["app/t.txt"], here), first)
        self.repo.path("other.txt").write_text("x\n")
        self.repo.commit("c, outside the folder")
        self.repo.set_status(T1, "claimed")
        self.repo.commit("d, the plan only")
        self.assertEqual(testfirst.own_commits(base, "plans/f/", here), "3")

    def test_the_digest_follows_the_content_and_mode_of_the_files(self):
        self.repo.path("a.txt").write_text("one\n")
        self.repo.commit("a")
        first = proof.tests_digest("HEAD", ["a.txt"], str(self.repo.dir))
        self.repo.path("a.txt").write_text("two\n")
        self.repo.commit("b")
        self.assertNotEqual(proof.tests_digest("HEAD", ["a.txt"], str(self.repo.dir)), first)
        self.assertEqual(proof.tests_digest("HEAD^", ["a.txt"], str(self.repo.dir)), first)


class TicketAtBase(unittest.TestCase):
    def setUp(self):
        self.repo = helpers.Repo()
        self.base = self.repo.head()

    def tearDown(self):
        self.repo.close()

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


class chdir:
    def __init__(self, path):
        self.path = str(path)

    def __enter__(self):
        self.here = os.getcwd()
        os.chdir(self.path)

    def __exit__(self, *exc):
        os.chdir(self.here)


class CodeBeforeTest(unittest.TestCase):
    setUp = Conducted.setUp
    tearDown = Conducted.tearDown
    plan = Conducted.plan
    prepare = TestFirst.prepare
    write = TestFirst.write
    resolve_with = TestFirst.resolve_with
    findings = TestFirst.findings
    assertSentBack = TestFirst.assertSentBack

    """A red call that makes the code first and the test on top of it does not count."""
    def test_a_test_commit_on_top_of_code_is_sent_back(self):
        self.prepare()
        self.write("code.txt", "code")
        self.write("tests/t.txt", "test")
        rc, out = self.repo.flow("next")
        self.assertSentBack(out)
        self.assertIn("must make one new commit", self.findings())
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
