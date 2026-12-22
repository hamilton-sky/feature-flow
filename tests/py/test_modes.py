"""Modes: one word in SKYWRIGHTS_MODE or commands.md that fills several run settings, never over one given."""

import shutil
import sys
import unittest

import helpers
from helpers import ROOT, Repo

sys.path.insert(0, str(helpers.ROOT))
from skywrights.infra import envvars
from skywrights.plan import modes  # the package under test, from this checkout

PYTHON = '"%s"' % sys.executable


class ResolveTests(unittest.TestCase):
    def test_the_environment_wins_over_the_plan(self):
        self.assertEqual(modes.resolve({"SKYWRIGHTS_MODE": "Small"}, "careful"), "small")
        self.assertEqual(modes.resolve({}, "careful"), "careful")
        self.assertEqual(modes.resolve({}, "`Small`"), "small")
        self.assertEqual(modes.resolve({}, ""), "")

    def test_an_unknown_name_is_refused(self):
        with self.assertRaises(modes.UnknownMode):
            modes.resolve({"SKYWRIGHTS_MODE": "turbo"}, "")

    def test_an_old_profile_name_is_refused_with_the_mode_to_use(self):
        for old, mode in (("fast", "small"), ("standard", "feature"), ("normal", "fix")):
            with self.assertRaises(modes.UnknownMode) as caught:
                modes.resolve({}, old)
            self.assertIn("use %s" % mode, str(caught.exception))
            with self.assertRaises(modes.UnknownMode) as caught:
                modes.resolve({"SKYWRIGHTS_MODE": old})
            self.assertIn("use %s" % mode, str(caught.exception))

    def test_a_profile_line_is_refused_with_the_mode_to_use(self):
        for old, mode in (("fast", "small"), ("`standard`", "feature"), ("careful", "careful")):
            with self.assertRaises(modes.UnknownMode) as caught:
                modes.resolve({}, "", old)
            self.assertEqual(str(caught.exception), "commands.md's Profile: line is gone: use `Mode: %s`" % mode)

    def test_it_fills_only_what_is_not_set(self):
        env = {}
        envvars.put("tickets_per_session", "9", env)
        filled = modes.apply(env, "careful")
        self.assertEqual(envvars.get("tickets_per_session", environ=env), "9")
        self.assertEqual(envvars.get("gate_full", environ=env), "1")
        self.assertNotIn("tickets_per_session", filled)
        self.assertEqual(modes.apply({}, "fix"), ["review"])
        self.assertEqual(modes.apply({}, ""), [])

    def test_every_mode_sets_only_known_settings(self):
        # every setting a mode sets is in the settings table of docs/commands-and-settings.md
        doc = (ROOT / "docs" / "commands-and-settings.md").read_text(encoding="utf-8")
        for name, values in modes.MODES.items():
            for key in values:
                self.assertIn("`%s`" % key, doc, "%s in %s" % (key, name))

    def test_one_table_names_the_five_modes(self):
        self.assertEqual(tuple(modes.MODES), modes.ORDER)
        self.assertEqual(modes.MODES["feature"], modes.MODES["explore"])
        self.assertEqual(set(modes.AGENT_MINUTES), set(modes.ORDER))
        self.assertFalse(hasattr(modes, "PROFILES"))
        self.assertFalse(hasattr(modes, "OLD_NAMES"))

    def test_an_unknown_mode_names_the_five(self):
        with self.assertRaises(modes.UnknownMode) as caught:
            modes.resolve({"SKYWRIGHTS_MODE": "turbo"})
        self.assertEqual(str(caught.exception), "the mode must be fix, small, feature, careful, explore, not turbo")

    def test_env_mode_reads_the_mode_variable(self):
        self.assertEqual(modes.env_mode({"SKYWRIGHTS_MODE": "careful"}), "careful")
        self.assertEqual(modes.env_mode({"SKYWRIGHTS_MODE": "turbo"}), "")
        self.assertEqual(modes.env_mode({}), "")


class ModeDriveTests(unittest.TestCase):
    def setup(self, mode_line="", **env):
        repo = Repo(tickets=(("01-a", "A", "—"),))
        self.addCleanup(repo.close)
        for folder in ("agents", "guides"):
            shutil.copytree(str(ROOT / folder), str(repo.path(folder)))
        repo.path("plans/f/commands.md").write_text(
            "# Commands: f\n\nSmoke: `%s -c \"pass\"`\nTest: `%s -c \"pass\"`\n%s" % (PYTHON, PYTHON, mode_line),
            encoding="utf-8")
        repo.commit("plan")
        return repo, repo.flow("start", **env)

    def test_a_profile_line_in_the_plan_stops_the_run_naming_the_mode(self):
        repo, (rc, out) = self.setup("Profile: `fast`\n")
        self.assertEqual(rc, 1, out)
        self.assertIn("commands.md's Profile: line is gone: use `Mode: small`", out)

    def test_a_setting_given_wins_over_the_mode(self):
        repo, (rc, out) = self.setup("Mode: small\n", fast="0")
        self.assertEqual(rc, 0, out)
        self.assertNotEqual(repo.state().get("fast"), "1")

    def test_the_plans_mode_is_logged_and_sets_its_settings(self):
        repo, (rc, out) = self.setup("Mode: `small`\n")
        self.assertEqual(rc, 0, out)
        self.assertIn("MODE-SMALL", repo.log())
        self.assertEqual(repo.state().get("fast"), "1")

    def test_flow_mode_wins_over_the_plans_mode(self):
        repo, (rc, out) = self.setup("Mode: `small`\n", SKYWRIGHTS_MODE="careful")
        self.assertEqual(rc, 0, out)
        self.assertIn("MODE-CAREFUL", repo.log())
        self.assertNotEqual(repo.state().get("fast"), "1")

    def test_an_unknown_mode_stops_the_run(self):
        repo, (rc, out) = self.setup("", SKYWRIGHTS_MODE="turbo")
        self.assertEqual(rc, 1)
        self.assertIn("STOP the mode must be fix, small, feature, careful, explore, not turbo", out)


if __name__ == "__main__":
    unittest.main()
