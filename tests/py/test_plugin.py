import json
import re
import sys
import unittest

import helpers

sys.path.insert(0, str(helpers.ROOT))
from skywrights import __version__  # the package under test, from this checkout

PLUGIN = helpers.ROOT / ".claude-plugin"


class PluginTests(unittest.TestCase):
    def load(self, name):
        return json.loads((PLUGIN / name).read_text(encoding="utf-8"))

    def test_the_plugin_manifest_names_the_package_version(self):
        manifest = self.load("plugin.json")
        self.assertEqual(manifest["name"], "skywrights")
        self.assertEqual(manifest["version"], __version__)
        self.assertTrue(re.match(r"^[a-z0-9]+(-[a-z0-9]+)*$", manifest["name"]))

    def test_the_marketplace_lists_this_repo_as_the_plugin(self):
        market = self.load("marketplace.json")
        self.assertEqual(market["owner"]["name"], "hamilton-sky")
        self.assertEqual([(p["name"], p["source"]) for p in market["plugins"]], [("skywrights", "./")])

    def test_both_manifests_carry_the_package_version_and_the_skywrights_repo(self):
        repo = "https://github.com/hamilton-sky/skywrights"
        entry = self.load("marketplace.json")["plugins"][0]
        for name, manifest in (("plugin.json", self.load("plugin.json")), ("marketplace.json", entry)):
            with self.subTest(manifest=name):
                self.assertEqual(manifest["name"], "skywrights")
                self.assertEqual(manifest["version"], __version__)
                self.assertEqual(manifest["homepage"], repo)
                self.assertEqual(manifest["repository"], repo)

    def test_the_default_folders_hold_what_the_skill_needs(self):
        root = helpers.ROOT
        for rel in ("skills/skywrights/SKILL.md", "agents/ticket-builder.md", "agents/ticket-reviewer.md",
                    "scripts/flow.py", "scripts/flow-trust.py", "skywrights/__init__.py", "guides/build.md"):
            self.assertTrue((root / rel).is_file(), rel)

    def test_the_skill_knows_the_plugin_folder_and_role_names(self):
        text = (helpers.ROOT / "skills" / "skywrights" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("${CLAUDE_PLUGIN_ROOT}/scripts/flow.py", text)
        self.assertIn("skywrights:ticket-builder", text)


if __name__ == "__main__":
    unittest.main()
