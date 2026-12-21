"""One door for draft edits (feature_flow/plan/draft_edit.py): the lock, the freeze rule, stale writes and approvals,
reached through the core, the page's picks, the MCP save_draft and mode-fit set."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock
from pathlib import Path

import helpers

sys.path.insert(0, str(helpers.ROOT))
from feature_flow.commands import block_api, block_mcp_write
from feature_flow.conductor import modefit
from feature_flow.infra import plan_approval, plan_lock
from feature_flow.pages import flow_plan
from feature_flow.plan import draft_edit
from feature_flow.plan.block_modes import mode_flow
from test_lanes_width import CSV, write_plan


class Draft(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name).resolve()
        subprocess.run(["git", "init", "-q", str(self.dir)], check=True)
        self.cwd = os.getcwd()
        self.addCleanup(os.chdir, self.cwd)
        os.chdir(str(self.dir))
        state = self.dir / ".feature-flow" / "state"
        write_plan(state / "draft-root", CSV)
        (state / "draft").mkdir()
        shutil.move(str(state / "draft-root" / "plans" / "csv"), str(state / "draft" / "csv"))
        self.draft = state / "draft" / "csv"
        self.commands = self.draft / "commands.md"
        self.commands.write_text(self.commands.read_text(encoding="utf-8") + "Profile: `standard`\n", encoding="utf-8")
        self.accepted = self.dir / "plans" / "csv"

    def digest(self):
        return plan_approval.digest(self.draft, "csv")

    def accept(self):
        shutil.copytree(str(self.draft), str(self.accepted))

    def snapshot(self):
        return {p.relative_to(self.draft).as_posix(): p.read_bytes() for p in self.draft.rglob("*") if p.is_file()}


class Core(Draft):
    def test_a_valid_edit_changes_the_digest(self):
        before = self.digest()
        self.assertTrue(draft_edit.commit(self.draft, {self.commands: b"Test: `true`\n"}, expected=before))
        self.assertNotEqual(self.digest(), before)
        self.assertEqual(self.commands.read_bytes(), b"Test: `true`\n")

    def test_a_stale_digest_writes_nothing(self):
        before = self.digest()
        self.commands.write_bytes(b"changed elsewhere\n")
        saved = self.snapshot()
        with self.assertRaises(draft_edit.Stale):
            draft_edit.commit(self.draft, {self.commands: b"mine\n"}, expected=before)
        self.assertEqual(self.snapshot(), saved)

    def test_two_concurrent_writers_one_loses_and_nothing_of_it_is_written(self):
        expected = self.digest()
        gate = threading.Barrier(2)
        results = {}

        def writer(name):
            gate.wait(5)
            try:
                draft_edit.commit(self.draft, {self.commands: ("from %s\n" % name).encode(),
                                               self.draft / (name + ".txt"): b"x"}, expected=expected)
                results[name] = "won"
            except draft_edit.Stale:
                results[name] = "stale"

        threads = [threading.Thread(target=writer, args=(name,)) for name in ("a", "b")]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
        self.assertEqual(sorted(results.values()), ["stale", "won"])
        winner = [name for name, result in results.items() if result == "won"][0]
        loser = "a" if winner == "b" else "b"
        self.assertEqual(self.commands.read_text(encoding="utf-8"), "from %s\n" % winner)
        self.assertTrue((self.draft / (winner + ".txt")).exists())
        self.assertFalse((self.draft / (loser + ".txt")).exists())
        self.assertEqual([p.name for p in self.draft.glob("*.tmp")], [])
        self.assertFalse(list((self.dir / ".feature-flow/state").glob("plan-accept-*.lock")))

    def test_an_accepted_plan_freezes_its_draft(self):
        self.accept()
        saved = self.snapshot()
        with self.assertRaises(draft_edit.Frozen):
            draft_edit.commit(self.draft, {self.commands: b"late\n"})
        self.assertEqual(self.snapshot(), saved)

    def test_a_busy_lock_refuses_and_a_held_lock_is_not_taken_twice(self):
        real = plan_lock.lock
        with plan_lock.lock(self.dir, "csv"):
            draft_edit.commit(self.draft, {self.commands: b"held\n"}, held=True)
            with self.assertRaises(ValueError):
                with mock.patch.object(draft_edit.plan_lock, "lock", lambda top, feature: real(top, feature, 0)):
                    draft_edit.commit(self.draft, {self.commands: b"busy\n"})
        self.assertEqual(self.commands.read_bytes(), b"held\n")

    def test_a_missing_draft_is_refused_under_the_lock(self):
        shutil.rmtree(str(self.draft))
        with self.assertRaises(draft_edit.NoDraft):
            draft_edit.commit(self.draft, {self.commands: b"x"})

    def test_source_edit_refuses_a_brainstorm_that_moved(self):
        source = self.dir / "brainstorm.md"
        source.write_text("one\n", encoding="utf-8")
        draft_edit.commit_source(self.dir, "csv", source, "two\n", "one\n")
        with self.assertRaises(draft_edit.Stale):
            draft_edit.commit_source(self.dir, "csv", source, "three\n", "one\n")
        self.assertEqual(source.read_text(encoding="utf-8"), "two\n")


class Approval(Draft):
    def approved(self, picks):
        return {"digest": self.digest(), "picks": picks}

    def test_approval_of_an_edited_draft_needs_the_new_digest(self):
        picks = {"profile": "careful"}
        old = self.approved(picks)
        block_mcp_write.save_draft(self.dir, "csv", mode_flow("careful"))
        self.assertNotEqual(self.digest(), old["digest"])
        saved = self.snapshot()
        with self.assertRaisesRegex(ValueError, "draft changed since review"):
            flow_plan.apply_picks(self.draft, picks, approval=old, held=True)
        self.assertEqual(self.snapshot(), saved)
        flow_plan.apply_picks(self.draft, picks, approval=self.approved(picks), held=True)
        plan_approval.check(self.draft)
        self.assertIn("careful", self.commands.read_text(encoding="utf-8"))

    def test_an_edit_after_a_live_approval_leaves_a_receipt_that_no_longer_matches(self):
        picks = {"lanes": "2"}
        flow_plan.apply_picks(self.draft, picks, approval=self.approved(picks), held=True)
        plan_approval.check(self.draft)
        draft_edit.commit(self.draft, {self.commands: self.commands.read_bytes() + b"Note: x\n"})
        with self.assertRaisesRegex(ValueError, "draft changed since review"):
            plan_approval.check(self.draft)

    def test_an_accepted_plan_refuses_the_pages_picks_even_with_an_approval(self):
        approval = self.approved({"lanes": "2"})
        self.accept()
        saved = self.snapshot()
        with self.assertRaises(draft_edit.Frozen):
            flow_plan.apply_picks(self.draft, {"lanes": "2"}, approval=approval, held=True)
        with self.assertRaises(draft_edit.Frozen):
            flow_plan.apply_picks(self.draft, {"lanes": "3"})
        self.assertEqual(self.snapshot(), saved)

    def test_direct_picks_that_lose_a_race_write_nothing(self):
        real = flow_plan.Plan
        raced = []

        def racing(folder):
            plan = real(folder)
            if not raced:
                raced.append(1)
                self.commands.write_bytes(self.commands.read_bytes() + b"Other: writer\n")
            return plan

        with mock.patch.object(flow_plan, "Plan", racing):
            with self.assertRaises(draft_edit.Stale):
                flow_plan.apply_picks(self.draft, {"lanes": "2"})
        self.assertIn(b"Other: writer", self.commands.read_bytes())
        self.assertNotIn(b"Lanes: `2`", self.commands.read_bytes())


class Mcp(Draft):
    def test_save_draft_changes_the_digest(self):
        before = self.digest()
        flow = mode_flow("careful")
        out = block_mcp_write.save_draft(self.dir, "csv", flow)
        self.assertTrue(out["saved"])
        self.assertEqual(json.loads((self.draft / "flow.json").read_text(encoding="utf-8")), flow)
        self.assertNotEqual(self.digest(), before)

    def test_save_draft_into_an_accepted_plan_is_refused_and_writes_nothing(self):
        self.accept()
        with self.assertRaises(block_api.BlockCommandError) as caught:
            block_mcp_write.save_draft(self.dir, "csv", mode_flow("careful"))
        self.assertEqual(caught.exception.code, "plan_accepted")
        self.assertFalse((self.draft / "flow.json").exists())
        self.assertEqual([p.name for p in self.draft.glob("*.tmp")], [])

    def test_save_draft_waits_for_the_plan_lock(self):
        done = threading.Event()
        thread = threading.Thread(target=lambda: (block_mcp_write.save_draft(self.dir, "csv", mode_flow("careful")),
                                                  done.set()))
        with plan_lock.lock(self.dir, "csv"):
            thread.start()
            self.assertFalse(done.wait(.2))
        thread.join(5)
        self.assertTrue(done.is_set())


class ModeFit(Draft):
    def test_set_mode_is_refused_once_the_plan_is_accepted(self):
        self.accept()
        with self.assertRaises(draft_edit.Frozen):
            modefit.set_mode(self.draft, "careful")
        self.assertNotIn("careful", self.commands.read_text(encoding="utf-8"))

    def test_set_mode_changes_the_digest(self):
        before = self.digest()
        modefit.set_mode(self.draft, "careful")
        self.assertNotEqual(self.digest(), before)
        self.assertIn("Mode: `careful`", self.commands.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
