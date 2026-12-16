"""Scheduling and story declarations when several plans share project commands."""
from io import StringIO
from pathlib import Path
import tempfile
import unittest

from test_lanes_width import CSV, write_plan
from feature_flow.plan import lint, status


class SharedPreview(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        write_plan(self.root, CSV)
        self.plan = self.root / "plans/csv"
        self.local = self.plan / "commands.md"
        self.local.unlink()
        self.shared = self.root / ".feature-flow/commands.md"
        self.shared.parent.mkdir()
        self.shared.write_text("Test: echo yes\nLanes: auto\nStory elsewhere: strict\n", encoding="utf-8")
        (self.plan / "spec.md").write_text("Mode: careful\n", encoding="utf-8")

    def width(self):
        out = StringIO()
        self.assertEqual(status.run(["csv", "--width"], out, StringIO(), cwd=self.root), 0)
        return out.getvalue()

    def test_shared_settings_use_real_plan_mode_and_held_lanes(self):
        self.assertIn("2 starting: 01, 02 (auto, careful limit 2)", self.width())
        saved = self.shared.parent / "state/flow-csv.state"
        saved.parent.mkdir()
        held = "lanes=2\nL1.phase=review\nL1.num=01\n"
        saved.write_text(held, encoding="utf-8")
        self.assertIn("1 starting: 02 (resuming occupied lanes, 1 occupied)", self.width())
        self.assertEqual(saved.read_text(encoding="utf-8"), held)

    def test_shared_story_depths_can_belong_to_other_plans(self):
        def stories():
            errors, _ = lint.plan_problems("plans/csv", cwd=self.root)
            return "\n".join(e for e in errors if "Story " in e)

        self.assertEqual(stories(), "")
        path = self.plan / "tasks/01-model.md"
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("Level: 2", "Level: 2\nStory: missing"), encoding="utf-8")
        self.assertIn("Story missing has no depth", stories())
        self.assertNotIn("Story elsewhere", stories())
        self.shared.rename(self.local)
        self.assertIn("Story elsewhere names no ticket", stories())
