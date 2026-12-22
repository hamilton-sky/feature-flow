"""Exercise the public entry point in a disposable repository with no interactive terminal."""

import hashlib
import json
import os
import subprocess
import sys
import time
import unittest

import helpers


FAKE = r'''
import json
from pathlib import Path
import subprocess
import sys

role = sys.argv[1]
prompt = sys.stdin.read()
if role == "flow-scout":
    print(json.dumps(dict(route="quick", scope=["ui/button label"], risk="low", reason="local copy")))
elif role == "ticket-builder":
    if "need design" in prompt and "ANSWER: GIVEN" not in prompt:
        print("STATUS: ask\nASK: designer\nEVIDENCE: Which alignment?")
    elif 'Task data: "decision"' in prompt:
        print("STATUS: ask\nASK: user\nEVIDENCE: Can the contract change?")
    else:
        file = "outside" if "too large" in prompt else "ui/button label"
        Path("ui").mkdir(exist_ok=True)
        Path(file).write_text("corrected\n" if "Repair this" in prompt else "changed\n")
        subprocess.run(["git", "add", "--", file], check=True)
        subprocess.run(["git", "commit", "-qm", "edit"], check=True)
        print("STATUS: done\nEVIDENCE: Edited the button")
elif role == "flow-designer":
    print("Align left as in the neighboring section.\nANSWER: GIVEN")
else:
    sys.exit(3)
'''


class Entry(unittest.TestCase):
    def setUp(self):
        self.repo = helpers.Repo(local=False)
        self.addCleanup(self.repo.close)
        self.root = self.repo.dir
        self.config = self.root / ".skywrights/commands.md"
        self.config.parent.mkdir()
        (self.root / "check.py").write_text("assert 1 + 1 == 2\nprint('TAP version 13\\nok 1\\n1..1')\n")
        self.config.write_text(f"Test: \"{sys.executable}\" check.py\nLint: echo lint\nSensitive: billing/\nShared: shared/\n")
        (self.root / "agent.py").write_text(FAKE)
        self.repo.commit("project defaults")

    def invoke(self, *args, expected=0, models="", mode="--non-interactive", launcher="", **private):
        env = helpers.clean_environ()
        env.update(private)
        env.update(SKYWRIGHTS_MODELS=models, PYTHONPATH=str(helpers.ROOT), session="never-echo-this")
        env["SKYWRIGHTS_LAUNCHER"] = launcher
        p = subprocess.run([sys.executable, "-B", "-m", "skywrights", "run", *args, *([mode] if mode else [])],
                           stdin=subprocess.DEVNULL, cwd=self.root, env=helpers.pack(env), capture_output=True, timeout=35,
                           text=True, encoding="utf-8")
        self.assertEqual(p.returncode, expected, p.stdout + p.stderr)
        self.assertNotIn("never-echo-this", p.stdout + p.stderr)
        result = json.loads(p.stdout)
        self.assertEqual(result["exit_code"], expected)
        return result

    def test_a_read_only_scout_that_writes_a_file_blocks_the_run_and_the_file_stays(self):
        scout = 'if role == "flow-scout":\n'
        (self.root / "agent.py").write_text(FAKE.replace(scout, scout + '    Path("stray.txt").write_text("x")\n'))
        self.repo.commit("a scout that writes")
        result = self.invoke("--task", "edit button", "--launcher", "fake:agent.py", expected=12)
        self.assertEqual(result["status"], "blocked")
        self.assertIn("flow-scout is read only but changed the workspace (stray.txt)", result["reason"])
        self.assertTrue((self.root / "stray.txt").is_file())

    def test_an_agent_past_its_time_limit_is_killed_and_the_run_pauses_with_exit_14(self):
        (self.root / "agent.py").write_text("import os, sys, time\nopen('pid.txt', 'w').write(str(os.getpid()))\ntime.sleep(60)\n")
        self.repo.commit("a slow agent")
        result = self.invoke("--task", "edit button", "--launcher", "fake:agent.py", expected=14, agent_timeout="2")
        self.assertEqual(result["status"], "paused")
        self.assertIn("agent timed out", result["reason"])
        pid = int((self.root / "pid.txt").read_text())
        for _ in range(50):
            try:
                os.kill(pid, 0)
            except OSError:
                break
            time.sleep(0.1)
        else:
            self.fail("the agent is still running")

    def test_run_uses_environment_launcher_when_option_is_empty(self):
        result = self.invoke("--task", "edit button", "--launcher", "", launcher="fake:agent.py")
        self.assertEqual(result["status"], "completed")

    def test_run_option_overrides_environment_launcher(self):
        result = self.invoke("--task", "edit button", "--launcher", "fake:agent.py", launcher="subagent")
        self.assertEqual(result["status"], "completed")

    def test_ci_alias_and_question_survive_without_launcher(self):
        path = self.root / "decision.json"
        path.write_text(json.dumps(dict(route="feature", consult="user", question="Which API version?")))
        result = self.invoke("--task", "export", "--assessment", str(path), "--dry-run", mode="--ci", expected=10)
        self.assertEqual(result["execution_mode"], "ci")
        self.assertEqual(result["reason"], "Which API version?")

    def test_direct_delivery_and_strict_retro_track_the_verified_revision(self):
        result = self.invoke("--task", "edit button", "--launcher", "fake:agent.py")
        self.assertTrue(result["outcome"]["scoped_success"])
        saved = json.loads((self.root / ".skywrights/state" /
                            ("delivery-" + result["feature"] + ".json")).read_text(encoding="utf-8"))
        self.assertEqual(result["delivery_id"], saved["delivery_id"])
        self.assertEqual(result["outcome"], saved["latest"]["outcome"])
        (self.root / "ui/button label").write_text("new change", encoding="utf-8")
        self.repo.commit("change after verification")
        proc = subprocess.run([sys.executable, "-m", "skywrights", "retro", result["feature"], "--strict",
                               "--format", "json"], cwd=self.root, capture_output=True, text=True, timeout=30,
                              env=dict(os.environ, PYTHONPATH=str(helpers.ROOT)))
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["status"], "stale")

    def test_auto_consults_designer_and_reuses_verification(self):
        result = self.invoke("--task", "need design", "--launcher", "fake:agent.py")
        self.assertEqual(result["selected_route"], "quick")
        self.assertEqual(result["consultations"], ["designer"])
        self.assertEqual(result["verification"]["checks"], ["Test", "Lint"])
        self.assertEqual(result["status"], "completed")
        report = self.root / ".skywrights/state/reports" / (result["feature"] + ".json")
        self.assertEqual(json.loads(report.read_text())["agent_calls"], 4)
        self.assertEqual(self.repo.porcelain(), "")

    def test_no_agent_pauses_and_human_question_does_not_hang(self):
        self.assertEqual(self.invoke("--task", "unknown", expected=12)["status"], "planning_required")
        result = self.invoke("--task", "decision", "--launcher", "fake:agent.py", expected=10)
        self.assertEqual(result["status"], "clarification_required")

    def test_corrupt_saved_consultation_blocks_before_launch(self):
        state = self.root / ".skywrights/state"
        state.mkdir(exist_ok=True)
        context = dict(task=hashlib.sha256(b"work").hexdigest(), mode="ci", head=self.repo.head())
        (state / "consult-example.json").write_text(json.dumps(dict(context=context, answers=[{}])))
        result = self.invoke("--task", "work", "--feature", "example", "--launcher", "fake:agent.py", expected=12)
        self.assertIn("consultation checkpoint", result["reason"])
        self.assertEqual(result["agent_calls"], 0)

    def test_dry_run_never_invokes_launcher_or_writes_state(self):
        result = self.invoke("--ticket", "agent.py", "--route", "small", "--launcher", "fake:bad", "--dry-run")
        self.assertEqual(result["selected_route"], "small")
        self.assertFalse((self.root / ".skywrights/state").exists())

    def test_forced_quick_cannot_override_risk(self):
        for path, route in [("billing/a", "careful"), ("shared/a", "feature")]:
            r = self.invoke("--task", "change", "--scope", path, "--route", "quick", "--dry-run", expected=11)
            self.assertEqual(r["selected_route"], route)

    def test_invalid_paths_and_saved_state_block(self):
        for path in ("../other", "/etc/test", "."):
            self.invoke("--task", "demo", "--route", "quick", "--scope", path, "--dry-run", expected=12)
        state = self.root / ".skywrights/state"
        state.mkdir(exist_ok=True)
        (state / "flow-test.state").write_text("owner=old")
        self.invoke("--task", "test", "--feature", "test", "--route", "small", expected=12)
        self.invoke("--resume", "test", expected=12)

    def test_repair_uses_same_builder_and_rechecks(self):
        self.config.write_text('Test: "' + sys.executable + '" -c "assert \'corrected\' in open(\'ui/button label\').read();print(\'TAP version 13\\nok 1\\n1..1\')"\n')
        self.repo.commit("test command")
        result = self.invoke("--task", "fix", "--launcher", "fake:agent.py")
        self.assertEqual(result["repair_attempts"], 1)
        self.assertEqual(result["agent_calls"], 3)

    def test_all_skipped_quick_suite_blocks_without_product_repair(self):
        (self.root / "suite.py").write_text(
            "import unittest\n"
            "class Suite(unittest.TestCase):\n"
            "    @unittest.skip('disabled')\n"
            "    def test_behavior(self): pass\n"
            "unittest.main()\n"
        )
        self.config.write_text(f'Quick: "{sys.executable}" -B suite.py\nTest: exit 1\n')
        self.repo.commit("approved check")
        result = self.invoke("--task", "fix", "--launcher", "fake:agent.py", expected=12)
        self.assertEqual(result["status"], "blocked")
        self.assertIn("no checks executed", result["reason"])
        self.assertEqual(result["repair_attempts"], 0)
        self.assertEqual(result["verification"]["passed"], 0)
        self.assertEqual(result["verification"]["inconclusive"], 1)

    def _unittest_suite(self, body):
        (self.root / "suite.py").write_text(
            "import unittest\n"
            "class Suite(unittest.TestCase):\n" + body + "unittest.main()\n")
        self.config.write_text(f'Test: "{sys.executable}" -B suite.py\n')
        self.repo.commit("approved check")

    def test_a_suite_whose_only_test_is_an_expected_failure_is_not_accepted(self):
        # Promise: a delivery completes only when at least one test really passed.
        # unittest exits 0 with "OK (expected failures=1)", which looks like success.
        self._unittest_suite("    @unittest.expectedFailure\n    def test_behavior(self): self.fail('broken')\n")
        result = self.invoke("--task", "fix", "--launcher", "fake:agent.py", mode="", expected=12)
        self.assertEqual(result["execution_mode"], "interactive")
        self.assertEqual(result["status"], "blocked")
        self.assertIn("no checks executed", result["reason"])
        self.assertFalse(result["outcome"]["scoped_success"])
        self.assertEqual(result["repair_attempts"], 0)

    def test_control_a_suite_with_one_passing_test_beside_an_expected_failure_completes(self):
        self._unittest_suite("    @unittest.expectedFailure\n    def test_known(self): self.fail('broken')\n"
                             "    def test_behavior(self): pass\n")
        result = self.invoke("--task", "fix", "--launcher", "fake:agent.py", mode="")
        self.assertEqual(result["status"], "completed")
        self.assertTrue(result["outcome"]["scoped_success"])

    def test_structured_zero_execution_in_test_fallback_blocks(self):
        evidence = dict(status="passed", failure_type=None, executed=0, passed=0, failed=0, skipped=1, errors=0)
        self.config.write_text("Test: printf '%s\\n' 'FLOW-VERIFICATION " + json.dumps(evidence) + "'\n")
        self.repo.commit("approved check")
        result = self.invoke("--task", "fix", "--launcher", "fake:agent.py", expected=12)
        self.assertEqual(result["status"], "blocked")
        self.assertIn("no checks executed", result["reason"])
        self.assertEqual(result["repair_attempts"], 0)

    def test_scope_expansion_preserves_work(self):
        result = self.invoke("--task", "too large", "--launcher", "fake:agent.py", expected=11)
        self.assertEqual(result["status"], "escalation_required")
        self.assertTrue((self.root / "outside").is_file())
        self.assertNotEqual(result["base"], result["head"])
        self.assertEqual(self.invoke("--task", "another change", "--route", "small", expected=12)["status"], "blocked")
        again = self.invoke("--resume", result["feature"], expected=11)
        self.assertEqual(again["base"], result["base"])

    def test_recovery_rejects_widened_or_missing_quick_checkpoint(self):
        first = self.invoke("--task", "too large", "--launcher", "fake:agent.py", expected=11)
        marker = self.root / ".skywrights/state" / ("direct-" + first["feature"] + ".json")
        original = json.loads(marker.read_text())
        for key, value in (("scope", ["outside"]), ("base", self.repo.head())):
            with self.subTest(key=key):
                marker.write_text(json.dumps(dict(original, **{key: value})))
                result = self.invoke("--resume", first["feature"], expected=12)
                self.assertIn("original Quick", result["reason"])
                self.assertEqual(result["agent_calls"], 0)
        marker.unlink()
        result = self.invoke("--task", "too large", "--launcher", "fake:agent.py", expected=12)
        self.assertIn("missing Quick checkpoint", result["reason"])
        self.assertEqual(result["agent_calls"], 0)

    def test_explicit_discovery_cannot_resume_as_a_direct_edit(self):
        self.invoke("--task", "choose layout", "--route", "explore", expected=10)
        result = self.invoke("--task", "choose layout", "--route", "quick", "--scope", "ui/title", "--dry-run",
                             expected=11)
        self.assertEqual(result["selected_route"], "feature")

    def test_malformed_consultation_cannot_launch_an_agent(self):
        first = self.invoke("--task", "choose layout", "--route", "explore", expected=10)
        path = self.root / ".skywrights/state" / ("routing-" + first["feature"] + ".json")
        saved = json.loads(path.read_text())
        saved["facts"]["consult"] = "user"
        path.write_text(json.dumps(saved))
        result = self.invoke("--task", "choose layout", "--launcher", "fake:agent.py", expected=12)
        self.assertEqual(result["agent_calls"], 0)
        self.assertIn("pending consultation", result["reason"])

    def test_direct_resume_verifies_the_original_baseline(self):
        self.config.write_text('Test: "' + sys.executable + '" -c "assert \'verified\' in open(\'ui/button label\').read();print(\'TAP version 13\\nok 1\\n1..1\')"\n')
        self.repo.commit("verification")
        first = self.invoke("--task", "fix", "--launcher", "fake:agent.py", expected=12)
        self.assertEqual(first["status"], "failed")
        self.assertEqual(first["gate_failures"], 2)
        (self.root / "ui/button label").write_text("verified\n")
        self.repo.commit("resolve issue")
        wrong = self.invoke("--resume", first["feature"], mode="--dry-run", expected=12)
        self.assertIn("original execution mode", wrong["reason"])
        final = self.invoke("--resume", first["feature"])
        self.assertEqual(final["status"], "completed")
        self.assertEqual(final["base"], first["base"])
        self.assertEqual(final["agent_calls"], 0)

    def test_interrupted_repair_cannot_complete(self):
        marker = self.root / ".skywrights/state/direct-example.json"
        marker.parent.mkdir()
        marker.write_text(json.dumps(dict(base=self.repo.head(), scope=["a.txt"], ready=False)))
        (self.root / "a.txt").write_text("partial\n")
        self.repo.commit("partial")
        self.assertEqual(self.invoke("--resume", "example", expected=12)["status"], "blocked")
        self.assertTrue(marker.exists())

    def test_external_assessment_and_role_limits(self):
        request = self.root / "facts.json"
        request.write_text(json.dumps(dict(route="quick", scope=["ui/button label"], risk="low")))
        self.repo.commit("assessment")
        result = self.invoke("--task", "button", "--assessment", "facts.json", "--dry-run")
        self.assertEqual(result["selected_route"], "quick")
        self.invoke("--task", "button", "--scope", "other", "--assessment", "facts.json", "--dry-run", expected=12)
        request.write_text(json.dumps(dict(route="quick", scope=["billing/price"], risk="low")))
        result = self.invoke("--task", "billing", "--assessment", "facts.json", "--dry-run")
        self.assertEqual(result["selected_route"], "careful")

        request.write_text(json.dumps(dict(route="explore", scope=["billing/price"], risk="high")))
        unclear = self.invoke("--task", "options", "--assessment", "facts.json", "--dry-run")
        self.assertEqual(unclear["selected_route"], "explore")

    def test_repeated_questions_stop_the_agent_loop(self):
        (self.root / "agent.py").write_text(FAKE.replace('and "ANSWER: GIVEN" not in prompt', ""))
        self.repo.commit("repeat question")
        result = self.invoke("--task", "need design", "--launcher", "fake:agent.py", expected=10)
        self.assertEqual(result["status"], "clarification_required")
        self.assertEqual(result["consultations"], ["designer"])
        self.assertEqual(result["agent_calls"], 4)

    def test_review_obligation_survives_assessment_pausing_for_user(self):
        agent = self.root / "agent.py"
        agent.write_text(FAKE.replace('route="quick", scope=["ui/button label"], risk="low", reason="local copy"',
                                      'route="careful", scope=["ui/button label"], risk="low", '
                                      'consult="user", question="Which alignment?"'))
        self.repo.commit("assessment requires clarification")
        first = self.invoke("--task", "edit", "--launcher", "fake:agent.py", expected=10)
        self.assertEqual(first["status"], "clarification_required")
        facts = self.root / "facts.json"
        facts.write_text(json.dumps(dict(route="quick", risk="low")))
        exploring = self.invoke("--task", "edit", "--assessment", str(facts), "--route", "explore", expected=10)
        self.assertEqual(exploring["selected_route"], "explore")
        resumed = self.invoke("--task", "edit", "--assessment", str(facts), "--dry-run")
        self.assertEqual((resumed["selected_route"], resumed["scope"]), ("careful", ["ui/button label"]))

    def test_invalid_launcher_settings_do_not_strand_a_clean_tree(self):
        result = self.invoke("--task", "edit", "--route", "quick", "--scope", "label",
                             "--launcher", "fake:agent.py", expected=12, models="bad")
        self.assertEqual(result["status"], "blocked")
        self.assertFalse(list((self.root / ".skywrights/state").glob("direct-*.json")))
        self.assertEqual(self.invoke("--task", "edit", "--launcher", "fake:agent.py")["status"], "completed")

    def test_failed_preflight_stops_before_assessment(self):
        self.config.write_text(f'Test: echo ok\nPreflight: "{sys.executable}" -c "raise SystemExit(7)"\n')
        self.repo.commit("project readiness")
        result = self.invoke("--task", "edit", "--launcher", "fake:agent.py", expected=12)
        self.assertEqual((result["preflight"], result["agent_calls"]), ("failed", 0))
        self.assertIn("exited 7", result["reason"])
        report = self.root / ".skywrights/state/reports" / (result["feature"] + ".json")
        self.assertEqual(json.loads(report.read_text())["terminal_reason"], "preflight_failed")

    def test_preflight_never_executes_in_preview_or_from_dirty_config(self):
        self.config.write_text(f'Test: echo ok\nPreflight: "{sys.executable}" -c "open(\'probe\', \'w\').close()"\n')
        args = ("--task", "edit", "--route", "quick", "--scope", "x", "--launcher", "fake:agent.py")
        self.invoke(*args, expected=12)
        self.assertFalse((self.root / "probe").exists())
        self.repo.commit("non-readonly probe")
        self.invoke(*args, "--dry-run")
        self.assertFalse((self.root / "probe").exists())
        failure = self.invoke(*args, expected=12)
        self.assertIn("changed the checkout", failure["reason"])
        self.assertEqual(failure["agent_calls"], 0)

    def test_declared_requirement_never_uses_quick(self):
        result = self.invoke("--task", "Requirement: city Display city", "--route", "quick",
                             "--scope", "x", "--dry-run", expected=11)
        self.assertEqual(result["selected_route"], "feature")

    def test_missing_project_executable_blocks_before_routing(self):
        self.config.write_text("Test: no-such-runner-ff-927 check\n")
        self.repo.commit("unavailable test runner")
        result = self.invoke("--task", "edit", "--launcher", "fake:agent.py", expected=12)
        self.assertEqual(result["agent_calls"], 0)
        self.assertIn("Test executable unavailable", result["reason"])
