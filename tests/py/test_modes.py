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


class PickTests(unittest.TestCase):
    def test_the_environment_wins_over_the_plan(self):
        self.assertEqual(modes.pick({"SKYWRIGHTS_MODE": "Small"}, "careful"), "fast")
        self.assertEqual(modes.pick({}, "careful"), "careful")
        self.assertEqual(modes.pick({}, ""), "")

    def test_an_unknown_name_is_refused(self):
        with self.assertRaises(modes.UnknownProfile):
            modes.pick({"SKYWRIGHTS_MODE": "turbo"}, "")

    def test_it_fills_only_what_is_not_set(self):
        env = {}
        envvars.put("tickets_per_session", "9", env)
        filled = modes.apply(env, "careful")
        self.assertEqual(envvars.get("tickets_per_session", environ=env), "9")
        self.assertEqual(envvars.get("gate_full", environ=env), "1")
        self.assertNotIn("tickets_per_session", filled)
        self.assertEqual(modes.apply({}, "normal"), ["review"])

    def test_every_profile_sets_only_known_settings(self):
        # every setting a profile sets is in the settings table of docs/commands-and-settings.md
        doc = (ROOT / "docs" / "commands-and-settings.md").read_text(encoding="utf-8")
        for name, values in modes.PROFILES.items():
            for key in values:
                self.assertIn("`%s`" % key, doc, "%s in %s" % (key, name))


class ModeTests(unittest.TestCase):
    def test_each_mode_stands_on_the_profile_it_replaces(self):
        # the modes change names, not behaviour: each one fills exactly what its old profile filled
        self.assertEqual(modes.MODES, {"fix": "normal", "small": "fast", "feature": "standard",
                                          "careful": "careful", "explore": "standard"})
        for old, mode in (("fast", "small"), ("standard", "feature"), ("careful", "careful")):
            self.assertEqual(modes.resolve({}, "", old), (mode, old))
            self.assertEqual(modes.resolve({}, mode), (mode, old))
        self.assertEqual(modes.resolve({}, "", "normal"), ("", "normal"))
        self.assertEqual(modes.resolve({}, "", ""), ("", ""))

    def test_the_order_env_mode_then_mode_line_then_profile_line(self):
        self.assertEqual(modes.resolve({"SKYWRIGHTS_MODE": "small"}, "careful", "standard"), ("small", "fast"))
        self.assertEqual(modes.resolve({}, "`Small`", "careful"), ("small", "fast"))
        self.assertEqual(modes.resolve({}, "", "careful"), ("careful", "careful"))

    def test_an_unknown_mode_names_the_five(self):
        with self.assertRaises(modes.UnknownProfile) as caught:
            modes.resolve({"SKYWRIGHTS_MODE": "turbo"})
        self.assertEqual(str(caught.exception), "the mode must be fix, small, feature, careful, explore, not turbo")

    def test_env_profile_reads_the_mode_variable(self):
        self.assertEqual(modes.env_profile({"SKYWRIGHTS_MODE": "careful"}), "careful")
        self.assertEqual(modes.env_profile({"SKYWRIGHTS_MODE": "turbo"}), "")
        self.assertEqual(modes.env_profile({}), "")


class ProfileDriveTests(unittest.TestCase):
    def setup(self, profile_line="", **env):
        repo = Repo(tickets=(("01-a", "A", "—"),))
        self.addCleanup(repo.close)
        for folder in ("agents", "guides"):
            shutil.copytree(str(ROOT / folder), str(repo.path(folder)))
        repo.path("plans/f/commands.md").write_text(
            "# Commands: f\n\nSmoke: `%s -c \"pass\"`\nTest: `%s -c \"pass\"`\n%s" % (PYTHON, PYTHON, profile_line),
            encoding="utf-8")
        repo.commit("plan")
        return repo, repo.flow("start", **env)

    def test_the_plans_profile_is_logged_and_turns_fast_on(self):
        repo, (rc, out) = self.setup("Profile: `fast`\n")
        self.assertEqual(rc, 0, out)
        self.assertIn("PROFILE-FAST", repo.log())
        self.assertEqual(repo.state().get("fast"), "1")

    def test_a_setting_given_wins_over_the_profile(self):
        repo, (rc, out) = self.setup("Profile: fast\n", fast="0")
        self.assertEqual(rc, 0, out)
        self.assertNotEqual(repo.state().get("fast"), "1")

    def test_the_plans_mode_is_logged_and_sets_its_profile(self):
        repo, (rc, out) = self.setup("Mode: `small`\n")
        self.assertEqual(rc, 0, out)
        self.assertIn("MODE-SMALL", repo.log())
        self.assertIn("PROFILE-FAST", repo.log())
        self.assertEqual(repo.state().get("fast"), "1")

    def test_flow_mode_wins_over_the_plans_mode(self):
        repo, (rc, out) = self.setup("Mode: `small`\n", SKYWRIGHTS_MODE="careful")
        self.assertEqual(rc, 0, out)
        self.assertIn("MODE-CAREFUL", repo.log())
        self.assertNotEqual(repo.state().get("fast"), "1")

    def test_an_unknown_profile_stops_the_run(self):
        repo, (rc, out) = self.setup("", SKYWRIGHTS_MODE="turbo")
        self.assertEqual(rc, 1)
        self.assertIn("STOP the mode must be fix, small, feature, careful, explore, not turbo", out)


if __name__ == "__main__":
    unittest.main()
