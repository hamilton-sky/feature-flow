"""With SKYWRIGHTS_LAUNCHER=subagent, drive hands each agent step back as `WAKE spawn`, and
the next drive picks the saved replies up from .skywrights/state/spawn-<feature>.json and carries the step on."""

import hashlib
import json
import os
import re
import subprocess
import sys
import unittest
from unittest import mock

from helpers import slow
from test_drive import T1, TRUST, Fixture, brief, wakes
from skywrights.commands import run

PENDING = ".skywrights/state/spawn-f.json"
PROMPT = re.compile(r"Read (\S+) in full \(its sha256 is ([0-9a-f]{64})\)")
REPLY = re.compile(r"save its whole reply to (\S+)")
NAMES = ("ticket-builder", "ticket-reviewer", "flow-scout", "flow-web", "flow-tester", "flow-advisor", "flow-po")


def roles(wake):
    """[{agent, prompt, sha, reply, model}] of a `WAKE spawn: ...` line, in its order."""
    found = []
    for part in wake.split(": ", 1)[1].split("; "):
        names = [(part.find(name), name) for name in NAMES if name in part]
        if not names:
            continue
        model = re.search(r"\(model (\S+?)\)", part)
        found.append({"agent": min(names)[1], "prompt": PROMPT.search(part).group(1),
                      "sha": PROMPT.search(part).group(2), "reply": REPLY.search(part).group(1).rstrip(".,"),
                      "model": model.group(1) if model else None})
    return found


class Spawn(unittest.TestCase):
    def begin(self, scouts=False, pair=False, review=""):
        self.fx = Fixture(self, {}, **({} if scouts else {"scouts": "off"}))
        if review:
            self.fx.extra.update({"internal": "1", "review": review})
        if pair:
            for rel in ("plans/f/tasks/01-a.md", "plans/f/tasks/02-b.md"):
                path = self.fx.repo.path(rel)
                path.write_text(path.read_text(encoding="utf-8").replace("Test first: no", "Test first: no\nLevel: 2"),
                                encoding="utf-8")
            self.fx.repo.commit("level 2")
            self.fx.extra.update({"internal": "1", "reviewers": "2", "review": "ticket"})
        self.fx.start()

    def drive(self, *args, **env):
        env.setdefault("SKYWRIGHTS_LAUNCHER", "subagent")
        env.setdefault("progress", "0")
        done = self.fx.drive(*args, **env)
        trusted = [m.group(1) for m in map(TRUST.match, done.stdout.splitlines()) if m]
        if trusted:
            self.fx.digest = trusted[-1]
        return done

    def spawn(self, done):
        self.assertEqual(done.returncode, 0, brief(done))
        found = wakes(done)
        self.assertEqual(len(found), 1, brief(done))
        self.assertTrue(found[0].startswith("WAKE spawn: "), brief(done))
        self.assertEqual(done.stdout.rstrip("\n").splitlines()[-1], found[0])
        return roles(found[0])

    def work(self, role):
        prompt = "Read %s in full (its sha256 is %s) and follow it as your whole prompt." % (role["prompt"], role["sha"])
        reply = subprocess.run([sys.executable, str(self.fx.script), role["agent"], role["model"] or "default"],
                               input=prompt, cwd=str(self.fx.repo.dir), env=self.fx.env(), stdout=subprocess.PIPE,
                               universal_newlines=True, timeout=120).stdout
        self.fx.repo.path(role["reply"]).write_text(reply, encoding="utf-8")

    def test_a_builder_step_is_handed_out_with_its_prompt_and_reply_file_and_no_agent_started(self):
        self.begin()
        done = self.drive()
        found = self.spawn(done)
        self.assertEqual([r["agent"] for r in found], ["ticket-builder"])
        self.assertEqual(hashlib.sha256(self.fx.repo.path(found[0]["prompt"]).read_bytes()).hexdigest(), found[0]["sha"])
        self.assertIn(".skywrights/state/", found[0]["reply"])
        self.assertFalse(self.fx.repo.path(found[0]["reply"]).exists())
        self.assertEqual(self.fx.calls(), [])
        result = json.loads(self.fx.read(".skywrights/state/result-f.json"))
        self.assertEqual(result["driver_agent_calls"], 0)
        self.assertIn(wakes(done)[0], self.fx.read(".skywrights/state/handoff-f.md"))
        pending = json.loads(self.fx.read(PENDING))
        self.assertEqual((pending["digest"], pending["step"]), (self.fx.digest, "build"))
        if os.name != "nt":  # Windows has no group or other mode bits
            self.assertEqual(self.fx.repo.path(PENDING).stat().st_mode & 0o077, 0)

    def test_the_next_drive_carries_the_build_on_and_names_the_reviewer_not_the_builder(self):
        self.begin(review="ticket")
        self.work(self.spawn(self.drive())[0])
        second = self.drive()
        self.assertEqual([r["agent"] for r in self.spawn(second)], ["ticket-reviewer"])
        self.assertNotIn("ticket-builder", wakes(second)[0])

    @slow
    def test_saving_every_named_reply_reaches_done_and_removes_the_pending_file(self):
        self.begin(scouts=True)
        seen = set()
        for _ in range(40):
            done = self.drive()
            found = wakes(done)
            self.assertEqual(len(found), 1, brief(done))
            if found[0].startswith("WAKE done: "):
                break
            for role in self.spawn(done):
                seen.add(role["agent"])
                self.work(role)
        else:
            self.fail("no WAKE done in 40 drives")
        self.assertIn("flow-scout", seen)
        self.assertFalse(self.fx.repo.path(PENDING).exists())
        self.assertIn("Status: resolved", self.fx.read(T1))

    def test_a_scout_step_names_every_scout_with_its_own_files_and_model(self):
        self.begin(scouts=True)
        found = self.spawn(self.drive())
        scouts = [r for r in found if r["agent"] == "flow-scout"]
        self.assertTrue(scouts, found)
        self.assertEqual({r["model"] for r in scouts}, {"haiku"})
        self.assertEqual(len({r["reply"] for r in found}), len(found))
        self.assertEqual(len({r["prompt"] for r in found}), len(found))

    def reach_the_pair(self):
        self.begin(pair=True)
        for _ in range(6):
            found = self.spawn(self.drive())
            if found[0]["agent"] == "ticket-reviewer":
                return found
            for role in found:
                self.work(role)
        self.fail("no review step reached")

    def test_a_pair_review_names_both_reviewers_and_a_missing_reply_names_only_that_reviewer(self):
        first, second = self.reach_the_pair()
        self.assertNotEqual((first["prompt"], first["reply"]), (second["prompt"], second["reply"]))
        self.assertEqual({first["model"], second["model"]}, {"sonnet"})
        self.work(first)
        head = self.fx.repo.head()
        again = self.spawn(self.drive())
        self.assertEqual([r["reply"] for r in again], [second["reply"]])
        self.assertEqual(self.fx.repo.head(), head)
        self.work(second)
        self.assertEqual([r["agent"] for r in self.spawn(self.drive())], ["ticket-builder"])

    def test_truncated_negative_keeps_the_external_review_jobs(self):
        from test_paired_recovery import FAIL, NEGATIVE, PASS

        first, second = self.reach_the_pair()
        first_reply = self.fx.repo.path(first["reply"])
        second_reply = self.fx.repo.path(second["reply"])
        first_reply.write_text(NEGATIVE, encoding="utf-8")
        second_reply.write_text(PASS, encoding="utf-8")
        pending = json.loads(self.fx.read(PENDING))
        head = self.fx.repo.head()
        for _ in range(2):
            stopped = self.drive("--exit-codes")
            self.assertEqual(stopped.returncode, 12, brief(stopped))
            self.assertIn("RETRY paired review reply 1", wakes(stopped)[0])
            saved = json.loads(self.fx.read(PENDING))
            self.assertEqual(saved, dict(pending, digest=self.fx.digest))
            self.assertEqual(self.fx.repo.head(), head)
        first_reply.write_text(FAIL, encoding="utf-8")
        self.assertEqual([item["agent"] for item in self.spawn(self.drive())], ["ticket-builder"])
        self.assertNotEqual(json.loads(self.fx.read(PENDING))["agents"], pending["agents"])
        evidence = self.fx.repo.path(".skywrights/state/review-history/f")
        self.assertTrue(any("major - compatibility regression" in path.read_text(encoding="utf-8")
                            for path in evidence.glob("*.md")))

    def test_a_drive_with_no_reply_names_the_same_role_and_leaves_the_ticket_open(self):
        self.begin()
        first = self.spawn(self.drive())
        again = self.spawn(self.drive())
        self.assertEqual([r["reply"] for r in again], [r["reply"] for r in first])
        self.assertIn("Status: open", self.fx.read(T1))

    def stopped(self, done):
        self.assertEqual(done.returncode, 0, brief(done))
        found = wakes(done)
        self.assertEqual(len(found), 1, brief(done))
        self.assertTrue(found[0].startswith("WAKE stop: "), found)
        self.assertIn("spawn-f.json", found[0])
        self.assertTrue(self.fx.repo.path(PENDING).is_file())

    def test_a_wrong_digest_is_a_stop_naming_the_pending_file(self):
        self.begin()
        self.work(self.spawn(self.drive())[0])
        self.fx.digest = "0" * 16 + "." + "0" * 16
        self.stopped(self.drive())

    def test_a_pending_file_that_does_not_parse_is_a_stop(self):
        self.begin()
        self.spawn(self.drive())
        self.fx.repo.path(PENDING).write_text("{not json", encoding="utf-8")
        self.stopped(self.drive())

    def test_a_reply_path_outside_the_state_folder_is_a_stop(self):
        self.begin()
        self.spawn(self.drive())
        pending = json.loads(self.fx.read(PENDING))
        pending["agents"][0]["reply"] = str(self.fx.repo.path("plans/f/tasks/02-b.md"))
        self.fx.repo.path(PENDING).write_text(json.dumps(pending), encoding="utf-8")
        self.stopped(self.drive())
        self.assertNotIn("Status: resolved", self.fx.read("plans/f/tasks/02-b.md"))

    def test_a_prompt_path_outside_the_state_folder_is_a_stop(self):
        self.begin()
        self.spawn(self.drive())
        pending = json.loads(self.fx.read(PENDING))
        pending["agents"][0]["prompt"] = "../../t.py"
        self.fx.repo.path(PENDING).write_text(json.dumps(pending), encoding="utf-8")
        self.stopped(self.drive())

    def test_the_launcher_option_wins_over_flow_launcher(self):
        with mock.patch.dict(os.environ, {"SKYWRIGHTS_LAUNCHER": "subagent"}):
            self.assertEqual(run.options(["--task", "x", "--launcher", "fake:agent.py"]).launcher, "fake:agent.py")
            self.assertEqual(run.options(["--task", "x"]).launcher, "subagent")
            self.assertEqual(run.options(["--task", "x", "--launcher", ""]).launcher, "subagent")

    def test_an_unknown_flow_launcher_exits_2_naming_it(self):
        self.begin()
        done = self.drive(SKYWRIGHTS_LAUNCHER="bogus-launcher")
        self.assertEqual(done.returncode, 2, brief(done))
        self.assertIn("bogus-launcher", done.stderr)
        self.assertEqual(wakes(done), [])


if __name__ == "__main__":
    unittest.main()
