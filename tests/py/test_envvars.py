"""The settings an install reads: eight SKYWRIGHTS_* variables, one private channel, and an error for any FLOW_*."""

import io
import json
import re
import subprocess
import sys
import unittest

import helpers

sys.path.insert(0, str(helpers.ROOT))
from skywrights.infra import envvars

DOC = (helpers.ROOT / "docs" / "commands-and-settings.md").read_text(encoding="utf-8")

# every name 0.75 read or set, each of which the "From 0.75 settings" table must place
OLD = ("FLOW_AUTO FLOW_AVAILABLE_MODELS FLOW_BASE_GATE FLOW_BATCH FLOW_BUDGET FLOW_CHECK_BASE FLOW_CLAUDE_STRUCTURED "
       "FLOW_DEPTH_LOCK FLOW_DIR FLOW_DRIVER FLOW_DRIVE_MINUTES FLOW_FAST FLOW_GATE FLOW_GATE_FULL "
       "FLOW_GATE_INPUTS FLOW_GATE_TIMEOUT FLOW_HEALTH FLOW_INTERNAL FLOW_INVOKE FLOW_LANES FLOW_LAUNCHER "
       "FLOW_MAX_RETRIES FLOW_MAX_REVIEW_ROUNDS FLOW_MODE FLOW_MODELS FLOW_MODEL_ESCALATION FLOW_MODEL_POLICY "
       "FLOW_MODEL_PROVIDER FLOW_MODEL_TIERS FLOW_ON_ASK_USER FLOW_ON_REPAIR FLOW_ON_REPLAN FLOW_PLAN_CHECKLIST "
       "FLOW_PLAN_DOCS_FIX FLOW_PLAN_REVISIONS FLOW_PRIVATE_DIAGNOSTICS FLOW_PROFILE FLOW_PROGRESS FLOW_RELAY "
       "FLOW_REPAIR_MAX FLOW_REVIEWERS FLOW_ROLE_DISPATCH FLOW_ROUND_REVIEW FLOW_SCOUTS FLOW_SESSION "
       "FLOW_SMALL_FILES FLOW_SMALL_LINES FLOW_SMOKE FLOW_TAKEOVER FLOW_TICKETS FLOW_TICKETS_PER_SESSION "
       "FLOW_TRUST FLOW_TRUSTED FLOW_TRUST_ACCEPT FLOW_TRUST_STEP FLOW_TRUST_STEP_STATE FLOW_UNATTENDED").split()


def table():
    return DOC.split("## From 0.75 settings", 1)[1]


class Names(unittest.TestCase):
    def test_the_user_settings_are_exactly_eight_documented_names(self):
        self.assertEqual(len(envvars.USER), 8)
        for name in envvars.USER:
            self.assertTrue(name.startswith("SKYWRIGHTS_"), name)
            self.assertIn("| `%s` |" % name, DOC)

    def test_the_table_places_every_old_name(self):
        text = table()
        for name in OLD:
            self.assertIn("`%s`" % name, text, name)

    def test_no_source_file_reads_a_flow_variable(self):
        skip = {"envvars.py", "flow-trust.py", "migrate.py", "migrate_policy.py"}  # migrate translates the old names
        found = []
        for folder in ("skywrights", "scripts"):
            for path in (helpers.ROOT / folder).rglob("*.py"):
                if path.name in skip:
                    continue
                if re.search(r"\bFLOW_[A-Z]", path.read_text(encoding="utf-8")):
                    found.append(str(path.relative_to(helpers.ROOT)))
        self.assertEqual(found, [])


    def test_the_slow_group_switch_is_a_test_only_variable_no_product_file_reads(self):
        """SKYWRIGHTS_SLOW_TESTS turns on helpers.slow in tests/ and CI. It is allowed there and nowhere else: not a user
        setting, and no file of the product names it."""
        self.assertNotIn("SKYWRIGHTS_SLOW_TESTS", envvars.USER)
        found = [str(path.relative_to(helpers.ROOT)) for folder in ("skywrights", "scripts")
                 for path in (helpers.ROOT / folder).rglob("*.py")
                 if "SKYWRIGHTS_SLOW_TESTS" in path.read_text(encoding="utf-8")]
        self.assertEqual(found, [])


class Channel(unittest.TestCase):
    def test_put_get_and_drop_round_trip_text(self):
        env = {}
        envvars.put("lanes", 2, env)
        envvars.put("dir", "plans", env)
        self.assertEqual(envvars.get("lanes", environ=env), "2")
        self.assertEqual(json.loads(env[envvars.CHANNEL]), {"dir": "plans", "lanes": "2"})
        envvars.drop("lanes", env)
        self.assertEqual(envvars.get("lanes", environ=env), "")
        envvars.drop("dir", env)
        self.assertNotIn(envvars.CHANNEL, env)

    def test_a_channel_that_is_not_a_json_object_reads_as_empty(self):
        for raw in ("not json", "[1]", '"x"'):
            self.assertEqual(envvars.private({envvars.CHANNEL: raw}), {})

    def test_without_removes_the_session_keys_and_leaves_the_rest(self):
        env = {}
        for key, value in (("session", "tok"), ("trust", "a.b"), ("takeover", "1"), ("lanes", "2")):
            envvars.put(key, value, env)
        env["PATH"] = "/bin"
        clean = envvars.without(env)
        self.assertEqual(envvars.private(clean), {"lanes": "2"})
        self.assertEqual(clean["PATH"], "/bin")
        self.assertEqual(envvars.get("session", environ=env), "tok")


class Legacy(unittest.TestCase):
    def test_refuse_names_every_variable_and_the_table(self):
        err = io.StringIO()
        code = envvars.refuse_legacy({"FLOW_LANES": "2", "FLOW_TRUST": "x", "PATH": "/bin"}, err)
        self.assertEqual(code, 2)
        for text in ("FLOW_LANES", "FLOW_TRUST", "from-075-settings"):
            self.assertIn(text, err.getvalue())
        self.assertNotIn("PATH", err.getvalue())

    def test_a_clean_environment_passes(self):
        self.assertEqual(envvars.refuse_legacy({"SKYWRIGHTS_MODE": "small"}, io.StringIO()), 0)

    def run_script(self, *argv):
        env = helpers.clean_environ()
        env["FLOW_LANES"] = "2"
        done = subprocess.run([sys.executable] + list(argv), cwd=str(helpers.ROOT), env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        return done.returncode, done.stdout, done.stderr

    def test_every_entry_point_stops_with_exit_2(self):
        for argv in (("-m", "skywrights", "--version"), ("-m", "skywrights", "config", "f"),
                     ("scripts/flow-trust.py", "f", "next"), ("scripts/flow-status.py", "f"),
                     ("scripts/gate.py", "f"), ("scripts/floor-guard.py", "f", "01")):
            with self.subTest(argv=argv):
                code, out, err = self.run_script(*argv)
                self.assertEqual(code, 2, (out, err))
                self.assertIn("FLOW_LANES", out + err)
                self.assertIn("from-075-settings", out + err)


if __name__ == "__main__":
    unittest.main()
