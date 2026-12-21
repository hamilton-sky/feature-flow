"""Regression coverage for routing, proof isolation and verification evidence."""
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from helpers import Repo, ROOT
import test_gate_skip as cache_fixture
import test_direct_verify as direct_fixture
import test_run_planning as planner_fixture

sys.path.insert(0, str(ROOT))
from feature_flow.verify import acceptance, checks, proof
from feature_flow.conductor.schedulers.end import EndOfRun
from feature_flow.conductor.errors import Stop
from feature_flow.conductor import completion, gatenote

class AcceptanceAudit(unittest.TestCase):
    def setUp(self):
        # an inconclusive acceptance keeps a private log under the working directory: make that a temp folder
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)

    def suite(self, case, named=False):
        code = """import unittest
class Invoice(unittest.TestCase):
    def setUp(self):
        self.assertNotEqual(%r,'setup')
    def test_total(self):
        if %r=='skip': self.skipTest('offline')
        print('BODY_EXECUTED',flush=True)
        self.assertNotEqual(%r,'red')
tests=unittest.TestSuite()
if %r!='empty': tests.addTest(Invoice('test_total'))
r=unittest.TextTestRunner().run(tests)
if %r: print('FLOW-ACCEPTANCE {"failed":[],"passed":["total"]}')
sys_exit=0 if r.wasSuccessful() else 1
raise SystemExit(sys_exit)
""" % (case,case,case,case,named)
        p = subprocess.run([sys.executable, '-I', '-c', code], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=10)
        self.assertEqual(p.returncode, int(case in ('setup', 'red')), p.stdout)
        self.assertEqual('BODY_EXECUTED' in p.stdout, case in ('green', 'red'))
        return checks.Result(p.returncode, p.stdout)

    def final(self, case, named):
        result = self.suite(case, named)
        c = Mock()
        c.all = {}
        c.num_all.return_value = 0
        c.show_head.return_value = 'Acceptance: `python total.py`\n' + ('Acceptance criteria: total' if named else '')
        end = EndOfRun(c, None)
        end.run_acceptance = Mock(return_value=result)
        module = EndOfRun.__module__
        with patch(module + '.git.head', return_value='abc123'), patch(module + '.depth.retighten_all'), patch(module + '.interpreter.walk', return_value=Mock(line='retry')):
            if case == "green":
                end.check_acceptance()
            else:
                with self.assertRaisesRegex(Stop, "inconclusive"):
                    end.check_acceptance()
        end.run_acceptance.assert_called_once()
        self.assertEqual(c.all.get('accept_sha'), 'abc123' if case == 'green' else None, result.out)

    def test_fresh_acceptance_after_runtime_change_never_creates_a_harness_ticket(self):
        c = Mock()
        c.all = {}
        c.num_all.return_value = 0
        c.show_head.return_value = 'Acceptance: check'
        end = EndOfRun(c, None)
        def run():
            if os.environ["SERVICE"] == "online":
                return checks.Result(0, "FLOW-ACCEPTANCE: PASS")
            return checks.Result(1, 'FLOW-ACCEPTANCE {"errors":["startup"]}')
        end.run_acceptance = Mock(side_effect=run)
        with patch(EndOfRun.__module__ + ".git.head", return_value="same"), patch.dict(os.environ, SERVICE="online"), \
                patch.object(end, "fix_acceptance") as ticket:
            end.check_acceptance()
            os.environ["SERVICE"] = "offline"
            with self.assertRaisesRegex(Stop, "startup"):
                end.check_acceptance()
            ticket.assert_not_called()
            self.assertFalse(c.all.get("accept_sha"))

    def test_approved_product_failure_requires_review_before_creating_a_ticket(self):
        c = Mock()
        c.all = {"approved_inputs": "digest"}
        c.show_head.return_value = 'Acceptance: check\nAcceptance criteria: a b'
        end = EndOfRun(c, None)
        result = checks.Result(1, 'FLOW-ACCEPTANCE {"passed":["a"],"failed":["b"]}')
        end.run_acceptance = Mock(return_value=result)
        with patch(EndOfRun.__module__ + ".git.head", return_value="same"), \
                patch(EndOfRun.__module__ + "._attempt_log", return_value="private.log"), \
                patch.object(end, "acceptance_ticket") as ticket:
            with self.assertRaisesRegex(Stop, "approval required"):
                end.check_acceptance()
            ticket.assert_not_called()

    def test_final_controls(self):
        for named in (False, True):
            self.final('green', named)

    def test_empty_unnamed(self):
        self.final('empty', False)

    def test_empty_named_control(self):
        self.final('empty', True)

    def test_skip_named(self):
        self.final('skip', True)

    def test_skip_unnamed(self):
        self.final('skip', False)

    def test_real_red_control(self):
        self.assertFalse(acceptance.initial_problem(self.suite('red'), ''))

    def test_setup_red(self):
        result = self.suite('setup')
        self.assertTrue(acceptance.initial_problem(result, ''), result.out)


class VerificationEvidence(unittest.TestCase):

    def setUp(self):
        f = self.f = cache_fixture.GateSkip()
        f.setUp()
        self.addCleanup(f.doCleanups)
        self.addCleanup(f.tearDown)

    def test_dirty_success_must_not_certify_clean_revision(self):
        f = self.f
        f.commands("assert __import__('pathlib').Path('override.txt').exists()")
        f.repo.commit('requires override')
        p = f.repo.path('override.txt')
        p.write_text('local only')
        self.assertIsNone(f.full()[0])
        p.unlink()
        note = gatenote.gate_note(f.c, f.repo.head())
        f.c.all = f.c.st
        with self.assertRaises(Stop):
            completion.verify(f.c, [])
        self.assertEqual(f.full()[0], 'gate (full)')
        self.assertNotIn('MET (conductor)', note)

    def test_unchanged_ignored_dependency_reuses_only_matching_evidence(self):
        f = self.f
        f.repo.path(".gitignore").write_text("node_modules/\n")
        f.repo.commit("dependencies")
        path = f.repo.path("node_modules/test/foo.js")
        path.parent.mkdir(parents=True)
        path.write_text("one")
        self.assertIsNone(f.full()[0])
        self.assertIsNone(f.full()[0])
        self.assertEqual(f.runs(), 1)
        self.assertIn("MET (conductor)", gatenote.gate_note(f.c, f.repo.head()))
        path.write_text("two")
        self.assertNotIn("MET (conductor)", gatenote.gate_note(f.c, f.repo.head()))
        self.assertIsNone(f.full()[0])
        self.assertEqual(f.runs(), 2)

    def test_large_ignored_files_keep_the_pass_but_disable_reuse(self):
        f = self.f
        f.repo.path(".gitignore").write_text("large.bin\n")
        f.repo.commit("local data")
        with f.repo.path("large.bin").open("wb") as output:
            output.truncate(9 * 1024 * 1024)
        self.assertIsNone(f.full()[0])
        self.assertEqual(f.c.st["gate_at"], "full " + f.repo.head())
        self.assertFalse(f.c.get("gate_green"))
        self.assertIsNone(f.full()[0])
        self.assertEqual(f.runs(), 2)

    def test_ignored_input_cache_boundary(self):
        f = self.f
        f.repo.path('.gitignore').write_text('runtime.cfg\n')
        f.commands("assert __import__('pathlib').Path('runtime.cfg').read_text() == 'ok'")
        f.repo.commit('reads ignored local config')
        p = f.repo.path('runtime.cfg')
        p.write_text('ok')
        self.assertIsNone(f.full()[0])
        p.write_text('bad')
        result = f.full()[0]
        f.c.st['gate_green'] = ''
        self.assertEqual(f.full()[0], 'gate (full)')
        self.assertEqual(result, 'gate (full)')


class GitReview(unittest.TestCase):

    def setUp(self):
        if any((os.environ.get(k) for k in ('GIT_DIR', 'GIT_COMMON_DIR', 'GIT_INDEX_FILE', 'GIT_WORK_TREE'))):
            self.skipTest('Requires isolated Git environment')

    def disposable(self):
        repo = Repo()
        self.addCleanup(repo.close)
        return repo

    def replay_output(self, linked):
        r = self.disposable()
        live = r.path('notes')
        live.write_text('keep')
        if linked:
            try:
                r.path('result').symlink_to(live)
            except OSError:
                self.skipTest('Symlinks unavailable')
        else:
            r.path('result').write_text('file')
        r.commit('historical output')
        old = r.head()
        r.path('result').unlink()
        r.commit('remove output')
        live.write_text('unsaved')
        code, log, _, _ = proof._replay(r.dir, old, '"%s" -c "open(\'result\',\'w\').write(\'changed\')"' % sys.executable, 15)
        self.assertIn(code, (0, None) if linked else (0,), log)
        self.assertEqual(live.read_text(), 'unsaved')

    def test_circular_link_is_inconclusive(self):
        repo = self.disposable()
        try:
            repo.path("loop").symlink_to("loop")
        except OSError:
            self.skipTest("Symlinks unavailable")
        repo.commit("loop")
        code, message, _, _ = proof._replay(repo.dir, repo.head(), "exit 0", 1)
        self.assertIsNone(code)
        self.assertIn("cannot be resolved", message)

    def test_private_regular_output(self):
        self.replay_output(False)

    def test_private_linked_output(self):
        self.replay_output(True)


class ReviewPolicy(unittest.TestCase):

    def fixture_policy(self, kind):
        obj = kind()
        self.addCleanup(obj.doCleanups)
        obj.setUp()
        self.addCleanup(obj.tearDown)
        return obj

    def policy_code(self, lines):
        obj = self.fixture_policy(direct_fixture.DirectVerification)
        obj.start('Test: echo ok\n' + lines + '\n')
        obj.change('pay roll')
        return obj.verify('pay roll').code

    def test_policy_control(self):
        self.assertEqual(self.policy_code("Sensitive: 'pay roll'"), 3)
        self.assertEqual(self.policy_code('Sensitive: unrelated'), 0)

    def test_policy_duplicate(self):
        self.assertNotEqual(self.policy_code("Sensitive: unrelated\nSensitive: 'pay roll'"), 0)

    def test_policy_quote(self):
        self.assertNotEqual(self.policy_code("Sensitive: 'pay roll"), 0)

    def test_policy_receipts(self):
        for verdict, expected in [('FAIL', False), ('PASS', True), ('FAIL\\nexplanation\\nPLAN-REVIEW: PASS', False)]:
            with self.subTest(verdict=verdict):
                obj = self.fixture_policy(planner_fixture.HeadlessPlanning)
                obj.fx.script.write_text(planner_fixture.PREPARE.replace('REVIEW: PASS', 'REVIEW: ' + verdict) + planner_fixture.FAKE)
                try:
                    obj.request(10 if expected else 12)
                finally:
                    self.assertEqual(obj.fx.repo.path('.feature-flow/state/reviewed-f.json').exists(), expected)

class RoutingConflict(unittest.TestCase):
    def test_conflicting_assessments(self):
        from feature_flow.commands.routing import assessment
        low = '{"route":"quick","risk":"low"}'
        for text in [low + '\n{"route":"careful"}', '{"route":"quick","risk":"high","risk":"low"}']:
            with self.assertRaises(ValueError):
                assessment(text)
