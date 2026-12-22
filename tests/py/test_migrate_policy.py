"""`skywrights migrate` and the execution policy a 0.75 run saved: it is translated to what 0.76 computes, or the run is
refused. The old policies are literals of what Feature Flow 0.75.11 saved; the end-to-end run is tests/migrate_resume.py."""

import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from helpers import ROOT
from skywrights.commands import delivery, migrate_policy, stop_policy

OLD_LIMITS = ("FLOW_GATE_TIMEOUT", "FLOW_DRIVE_MINUTES", "FLOW_TICKETS_PER_SESSION", "FLOW_BUDGET", "FLOW_AGENT_TIMEOUT",
              "FLOW_SCOUTS", "FLOW_INTERNAL", "FLOW_MAX_REVIEW_ROUNDS", "FLOW_MAX_RETRIES", "FLOW_REVIEWERS",
              "FLOW_ROUND_REVIEW", "FLOW_BASE_GATE", "FLOW_GATE_FULL", "FLOW_GATE", "FLOW_FAST", "FLOW_BATCH",
              "FLOW_HEALTH", "FLOW_RELAY", "FLOW_DEPTH_LOCK", "FLOW_SMALL_FILES", "FLOW_SMALL_LINES")
SHA = "a" * 40


def old_policy(mode="ci", **limits):
    return {"execution_mode": mode, "launcher": "claude", "models": "m" * 8,
            "limits": dict({name: "" for name in OLD_LIMITS}, **limits),
            "smoke_digest": migrate_policy.SMOKE_NONE, "gate_inputs": None,
            "unattended": {"FLOW_ON_ASK_USER": "stop", "FLOW_ON_REPAIR": "stop", "FLOW_ON_REPLAN": "stop",
                           "FLOW_REPAIR_MAX": 3} if mode == "ci" else {}}


def fresh(mode="ci", **channel):
    """What a 0.76 run computes with no SKYWRIGHTS_* setting and the given private-channel keys."""
    environ = {"SKYWRIGHTS_INTERNAL": json.dumps(channel)} if channel else {}
    return stop_policy.execution_policy(mode, "claude", SimpleNamespace(fingerprint=lambda: "m" * 8), environ)


def approval(policy, parent=None, scope=("01",)):
    row = dict(reviewed_revision=SHA, plan_digest=SHA, approved_scope=list(scope), execution_policy=policy,
               obligations={"parked": [], "test_evidence": "required", "whole_delivery_review": True, "round_review": False},
               approved_inputs=SHA, approved_acceptance=SHA, parent_digest=parent)
    row["approval_digest"] = delivery.digest(row)
    return row


def record(rows, policy):
    last = rows[-1]
    attempt = {"attempt": 1, "approval_digest": last["approval_digest"], "parent_digest": last["parent_digest"],
               "execution_policy": copy.deepcopy(policy), "outcome": {"status": "paused", "exit_code": 15, "revision": SHA}}
    return {"schema": 1, "feature": "f", "delivery_id": "b" * 32, "approvals": rows, "attempts": [attempt], "latest": attempt}


class TranslateTests(unittest.TestCase):
    def test_a_default_policy_becomes_what_a_fresh_run_computes(self):
        for mode in ("ci", "interactive"):
            with self.subTest(mode=mode):
                self.assertEqual(migrate_policy.translate(old_policy(mode)), fresh(mode))

    def test_a_value_that_is_still_a_setting_is_kept(self):
        saved = old_policy(FLOW_TICKETS_PER_SESSION="2", FLOW_DRIVE_MINUTES="30")
        saved["FLOW_PLAN_REVISIONS"] = "1"
        saved["unattended"].update(FLOW_ON_ASK_USER="po")
        new = migrate_policy.translate(saved)
        self.assertEqual(new["limits"]["tickets_per_session"], "2")
        self.assertEqual(new["limits"]["drive_minutes"], "30")
        self.assertEqual((new["plan_revisions"], new["unattended"]["SKYWRIGHTS_ON_ASK_USER"]), ("1", "po"))
        self.assertEqual(new, fresh(tickets_per_session="2", plan_revisions="1") | {
            "limits": dict(fresh()["limits"], tickets_per_session="2", drive_minutes="30"),
            "unattended": dict(fresh()["unattended"], SKYWRIGHTS_ON_ASK_USER="po")})

    def test_a_removed_setting_that_was_set_is_refused(self):
        cases = [old_policy(FLOW_ROUND_REVIEW="1"), old_policy(FLOW_MAX_RETRIES="5"), old_policy(FLOW_GATE="off")]
        replan = old_policy()
        replan["unattended"]["FLOW_ON_REPLAN"] = "allow"
        smoke = old_policy()
        smoke["smoke_digest"] = "c" * 64
        for saved in cases + [replan, smoke]:
            with self.subTest(saved=saved):
                with self.assertRaises(migrate_policy.Refusal):
                    migrate_policy.translate(saved)


class PrepareTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name)

    def write(self, name, value):
        (self.state / name).write_text(value if isinstance(value, str) else json.dumps(value, indent=2, sort_keys=True) + "\n",
                                       encoding="utf-8")

    def saved(self, policy, amended=False):
        rows = [approval(policy)]
        if amended:
            rows.append(approval(policy, rows[0]["approval_digest"], ("01", "02")))
        self.write("delivery-f.json", record(rows, policy))
        self.write("layout-f.json", dict(rows[-1], plan="plans/f", tickets="tasks", delivery_id="b" * 32))
        self.write("flow-f.state", "delivery_digest=%s\nattempt=1\n" % rows[-1]["approval_digest"])
        self.write("result-f.json", {"approval_digest": rows[-1]["approval_digest"]})
        return rows

    def test_the_policy_and_every_digest_that_covers_it_are_rewritten_consistently(self):
        rows = self.saved(old_policy(FLOW_TICKETS_PER_SESSION="2"), amended=True)
        files, digests = migrate_policy.prepare(str(self.state))
        self.assertEqual(sorted(files), ["delivery-f.json", "layout-f.json"])
        new = json.loads(files["delivery-f.json"])
        self.assertEqual([r["execution_policy"] for r in new["approvals"]], [fresh(tickets_per_session="2")] * 2)
        first, second = new["approvals"]
        for row in new["approvals"]:
            self.assertEqual(row["approval_digest"], delivery.digest({k: v for k, v in row.items() if k != "approval_digest"}))
        self.assertEqual((first["parent_digest"], second["parent_digest"]), (None, first["approval_digest"]))
        self.assertEqual(digests, {r["approval_digest"]: n["approval_digest"] for r, n in zip(rows, new["approvals"])})
        self.assertEqual(new["attempts"][0]["approval_digest"], second["approval_digest"])
        self.assertEqual(new["attempts"][0]["execution_policy"], second["execution_policy"])
        self.assertEqual(new["latest"], new["attempts"][-1])
        self.assertEqual({k: second[k] for k in ("plan_digest", "approved_scope", "obligations", "approved_inputs", "reviewed_revision")},
                         {k: rows[1][k] for k in ("plan_digest", "approved_scope", "obligations", "approved_inputs", "reviewed_revision")})
        layout = json.loads(files["layout-f.json"])
        self.assertEqual({k: layout[k] for k in ("execution_policy", "approval_digest", "parent_digest")},
                         {k: second[k] for k in ("execution_policy", "approval_digest", "parent_digest")})
        migrate_policy.apply(str(self.state), files, digests)
        self.assertIn("delivery_digest=" + second["approval_digest"], (self.state / "flow-f.state").read_text(encoding="utf-8"))
        self.assertEqual(json.loads((self.state / "result-f.json").read_text(encoding="utf-8")),
                         {"approval_digest": second["approval_digest"]})

    def test_a_refused_run_names_the_setting_and_the_feature(self):
        self.saved(old_policy(FLOW_ROUND_REVIEW="1"))
        with self.assertRaises(migrate_policy.Refusal) as caught:
            migrate_policy.prepare(str(self.state))
        self.assertIn("f is not migrated", str(caught.exception))
        self.assertIn("FLOW_ROUND_REVIEW=1", str(caught.exception))

    def test_a_record_whose_digest_does_not_verify_is_refused(self):
        rows = self.saved(old_policy())
        saved = json.loads((self.state / "delivery-f.json").read_text(encoding="utf-8"))
        saved["approvals"][0]["approved_scope"] = ["01", "02"]
        self.write("delivery-f.json", saved)
        with self.assertRaises(migrate_policy.Refusal) as caught:
            migrate_policy.prepare(str(self.state))
        self.assertIn("does not verify", str(caught.exception))
        self.assertTrue(rows)

    def test_a_policy_already_in_the_new_shape_is_left_alone(self):
        self.saved(fresh())
        self.assertEqual(migrate_policy.prepare(str(self.state)), ({}, {}))


class MigrateCommandTests(unittest.TestCase):
    def test_a_refused_run_changes_nothing_and_exits_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, home = Path(tmp) / "repo", Path(tmp) / "home"
            state = repo / ".feature-flow" / "state"
            state.mkdir(parents=True)
            home.mkdir()
            rows = [approval(old_policy(FLOW_BUDGET="9"))]
            (state / "delivery-f.json").write_text(json.dumps(record(rows, rows[0]["execution_policy"])), encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=str(repo), check=True)
            env = {k: v for k, v in os.environ.items() if not k.startswith(("FEATURE_FLOW", "SKYWRIGHTS"))}
            env.update(HOME=str(home), USERPROFILE=str(home), PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1")
            for extra in ((), ("--dry-run",)):
                done = subprocess.run([sys.executable, "-m", "skywrights", "migrate", "--repo", str(repo), *extra], env=env,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertIn("FLOW_BUDGET=9", done.stderr)
                self.assertTrue((state / "delivery-f.json").is_file())
                self.assertFalse((repo / ".skywrights").exists())


if __name__ == "__main__":
    unittest.main()
