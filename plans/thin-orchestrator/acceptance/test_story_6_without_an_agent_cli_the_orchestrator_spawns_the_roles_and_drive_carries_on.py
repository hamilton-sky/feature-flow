"""Story 6: FLOW_LAUNCHER=subagent hands each agent step back as `WAKE spawn`; the next drive carries on."""

import json
import re
import subprocess
import sys
import unittest

from fixture import Fixture, T1, T2, TRUST_RE, brief, wake_lines

AGENTS = ("ticket-builder", "ticket-reviewer", "flow-scout", "flow-web", "flow-tester", "flow-architect",
          "flow-designer", "flow-po", "flow-advisor")
PROMPT = re.compile(r"Read (\S+) in full \(its sha256 is ([0-9a-f]{64})\)")
REPLY = re.compile(r"save its whole reply to (\S+?)(?=[;,]|\s|$)")
BAD_DIGEST = "0" * 16 + "." + "0" * 16


def spawned(wake):
    """The roles of a `WAKE spawn: ...` line: [{agent, text, prompt, sha, reply, model}], in the line's order."""
    body = wake.split(": ", 1)[1]
    roles = []
    for segment in body.split("; "):
        found = [(segment.find(name), name) for name in AGENTS if name in segment]
        if not found:
            continue
        prompt, reply = PROMPT.search(segment), REPLY.search(segment)
        roles.append({"agent": min(found)[1], "text": segment,
                      "prompt": prompt.group(1) if prompt else None, "sha": prompt.group(2) if prompt else None,
                      "reply": reply.group(1).rstrip(".") if reply else None,
                      "model": (re.search(r"model (\S+?)[\s,;)`]", segment + " ") or [None, None])[1]})
    return roles


class Spawn(unittest.TestCase):
    def setUp(self):
        self.fx = None

    def begin(self, scenario=None, level_2=False, **env):
        self.fx = Fixture(self, scenario, env=env)
        if level_2:
            self.fx.make_level_2()
        self.fx.start()
        return self.fx

    def drive(self, **env):
        env.setdefault("FLOW_LAUNCHER", "subagent")
        env.setdefault("FLOW_PROGRESS", "0")
        done = self.fx.drive(**env)
        trusted = [m.group(1) for m in map(TRUST_RE.match, done.stdout.splitlines()) if m]
        if trusted:
            self.fx.digest = trusted[-1]
        return done

    def one_spawn(self, done):
        self.assertEqual(done.returncode, 0, brief(done))
        wakes = wake_lines(done.stdout)
        self.assertEqual(len(wakes), 1, brief(done))
        self.assertTrue(wakes[0].startswith("WAKE spawn: "), brief(done))
        lines = done.stdout.rstrip("\n").splitlines()
        self.assertRegex(lines[-2], TRUST_RE.pattern)
        self.assertEqual(lines[-1], wakes[0])
        return spawned(wakes[0])

    def do_the_work(self, role):
        """The orchestrator's part: spawn the role (here: the fake script) and save its whole reply."""
        prompt = "Read %s in full (its sha256 is %s) and follow it as your whole prompt." % (role["prompt"], role["sha"])
        reply = subprocess.run([sys.executable, str(self.fx.script), role["agent"], role["model"] or "default"],
                               input=prompt, cwd=str(self.fx.repo.dir), env=self.fx.env(), stdout=subprocess.PIPE,
                               universal_newlines=True, timeout=120).stdout
        target = self.fx.repo.path(role["reply"])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(reply, encoding="utf-8")

    def check_prompt_file(self, role):
        self.assertIsNotNone(role["prompt"], role["text"])
        path = self.fx.repo.path(role["prompt"])
        self.assertTrue(path.is_file(), role["text"])
        import hashlib
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), role["sha"])
        self.assertIn(".feature-flow/state/", role["reply"].replace("\\", "/"))

    # - [ ] With `FLOW_LAUNCHER=subagent` (and no `--launcher`), `drive` on the fixture plan starts no agent and
    #   ends with `TRUST <digest>` and exactly one `WAKE spawn: ...` line naming `ticket-builder`, the text
    #   `Read <path> in full (its sha256 is <sha>)` for a prompt file that exists and has that sha256, and a
    #   reply file under `.feature-flow/state/`. The handoff file is fresh and holds that wake.
    def test_the_subagent_launcher_ends_with_trust_and_one_spawn_wake_naming_the_builder(self):
        fx = self.begin(FLOW_SCOUTS="off")
        done = self.drive()
        roles = self.one_spawn(done)
        self.assertEqual([r["agent"] for r in roles], ["ticket-builder"], done.stdout)
        self.check_prompt_file(roles[0])
        self.assertFalse(fx.cli_log.exists(), "an agent CLI was started")
        self.assertEqual(fx.calls(), [])
        self.assertIn(wake_lines(done.stdout)[0], fx.read(".feature-flow/state/handoff-f.md"))

    def test_the_pending_spawn_file_records_the_step_for_the_next_drive(self):
        fx = self.begin(FLOW_SCOUTS="off")
        done = self.drive()
        roles = self.one_spawn(done)
        spawn = json.loads(fx.read(".feature-flow/state/spawn-f.json"))
        self.assertEqual(spawn["digest"], fx.digest)
        self.assertEqual(spawn["step"], "build")
        self.assertTrue(spawn["line"].startswith("BUILD "), spawn["line"])
        self.assertEqual([a["agent"] for a in spawn["agents"]], ["ticket-builder"])
        self.assertEqual(spawn["agents"][0]["sha256"], roles[0]["sha"])

    # - [ ] A `WAKE spawn` names every role of its step: each scout of a step with scouts, and both reviewers
    #   of a `pair` review, each with its own prompt and reply file, and the model the table gives it.
    def test_a_step_with_scouts_names_each_scout_with_its_prompt_reply_and_model(self):
        self.begin()
        roles = self.one_spawn(self.drive())
        scouts = [r for r in roles if r["agent"] == "flow-scout"]
        self.assertTrue(scouts, roles)
        for role in scouts:
            self.check_prompt_file(role)
            self.assertEqual(role["model"], "haiku", role["text"])
        self.assertEqual(len({r["reply"] for r in roles}), len(roles), "each role has its own reply file")

    def reach_the_pair(self):
        fx = self.begin(level_2=True, FLOW_SCOUTS="off")
        for _ in range(6):
            done = self.drive()
            roles = self.one_spawn(done)
            if any(r["agent"] == "ticket-reviewer" for r in roles):
                return roles, done
            for role in roles:
                self.do_the_work(role)
        self.fail("no review step reached")

    def test_a_pair_review_names_both_reviewers_each_with_its_own_prompt_reply_and_model(self):
        roles, done = self.reach_the_pair()
        self.assertEqual([r["agent"] for r in roles], ["ticket-reviewer", "ticket-reviewer"], done.stdout)
        self.assertNotEqual(roles[0]["prompt"], roles[1]["prompt"])
        self.assertNotEqual(roles[0]["reply"], roles[1]["reply"])
        for role in roles:
            self.check_prompt_file(role)
            self.assertEqual(role["model"], "sonnet", role["text"])

    # - [ ] After the test does the builder's work and writes a reply into the named reply file, a second
    #   `drive` with the digest from the first does not name `ticket-builder` again for that build: it carries
    #   the step on and ends with the next step's `WAKE spawn` (naming `ticket-reviewer`). Saving each named
    #   reply and running `drive` again reaches `WAKE done`.
    def test_a_second_drive_carries_the_build_on_and_names_the_reviewer(self):
        fx = self.begin(FLOW_SCOUTS="off")
        roles = self.one_spawn(self.drive())
        self.assertEqual([r["agent"] for r in roles], ["ticket-builder"])
        self.do_the_work(roles[0])
        second = self.drive()
        wake = wake_lines(second.stdout)[0]
        roles = self.one_spawn(second)
        self.assertEqual([r["agent"] for r in roles], ["ticket-reviewer"], wake)
        self.assertNotIn("ticket-builder", wake)

    def test_saving_every_named_reply_and_running_drive_again_reaches_done(self):
        fx = self.begin()  # scouts on
        wakes = []
        for _ in range(40):
            done = self.drive()
            self.assertEqual(done.returncode, 0, brief(done))
            wake = wake_lines(done.stdout)
            self.assertEqual(len(wake), 1, brief(done))
            wakes.append(wake[0])
            if wake[0].startswith("WAKE done: "):
                break
            self.assertTrue(wake[0].startswith("WAKE spawn: "), brief(done))
            for role in spawned(wake[0]):
                self.do_the_work(role)
        else:
            self.fail("no WAKE done in 40 drives: %s" % wakes[-3:])
        for ticket in (T1, T2):
            self.assertIn("Status: resolved", fx.read(ticket))
        self.assertFalse(fx.repo.path(".feature-flow/state/spawn-f.json").exists(), "the pending file stays after DONE")

    # - [ ] A second `drive` before every named reply file has text ends with `WAKE spawn` naming only the roles
    #   still missing a reply, and the plan is unchanged (the ticket is still open).
    def test_a_second_drive_before_every_reply_names_only_the_missing_roles(self):
        roles, done = self.reach_the_pair()
        fx = self.fx
        first, second = roles
        self.do_the_work(first)
        head, porcelain = fx.repo.head(), fx.repo.porcelain()
        again = self.drive()
        left = self.one_spawn(again)
        self.assertEqual([r["reply"] for r in left], [second["reply"]], again.stdout)
        self.assertNotIn(first["reply"], wake_lines(again.stdout)[0])
        self.assertEqual(fx.repo.head(), head)
        self.assertEqual(fx.repo.porcelain(), porcelain)

    def test_a_second_drive_with_no_reply_at_all_names_the_same_roles_and_changes_nothing(self):
        fx = self.begin(FLOW_SCOUTS="off")
        first = self.one_spawn(self.drive())
        head = fx.repo.head()
        again = self.one_spawn(self.drive())
        self.assertEqual([r["reply"] for r in again], [r["reply"] for r in first])
        self.assertEqual(fx.repo.head(), head)
        self.assertIn("Status: open", fx.read(T1))

    # - [ ] A second `drive` with a `FLOW_TRUST` other than the one its `WAKE spawn` printed ends with
    #   `WAKE stop` naming the pending spawn file, which is left in place.
    def test_a_second_drive_with_another_trust_digest_wakes_stop_naming_the_pending_file(self):
        fx = self.begin(FLOW_SCOUTS="off")
        self.one_spawn(self.drive())
        pending = fx.repo.path(".feature-flow/state/spawn-f.json")
        self.assertTrue(pending.is_file())
        fx.digest = BAD_DIGEST
        done = self.drive()
        self.assertEqual(done.returncode, 0, brief(done))
        wakes = wake_lines(done.stdout)
        self.assertEqual(len(wakes), 1, brief(done))
        self.assertTrue(wakes[0].startswith("WAKE stop: "), wakes)
        self.assertIn("spawn-f.json", wakes[0])
        self.assertTrue(pending.is_file(), "the pending spawn file was removed")

    # - [ ] `--launcher` wins over `FLOW_LAUNCHER`; an unknown `FLOW_LAUNCHER` exits 2 naming it.
    def test_the_launcher_option_wins_over_flow_launcher(self):
        fx = self.begin()
        done = fx.drive("--launcher", fx.fake(), FLOW_LAUNCHER="subagent", FLOW_PROGRESS="0")
        self.assertEqual(done.returncode, 0, brief(done))
        wakes = wake_lines(done.stdout)
        self.assertEqual(len(wakes), 1, brief(done))
        self.assertTrue(wakes[0].startswith("WAKE done: "), brief(done))

    def test_an_unknown_flow_launcher_exits_2_naming_it(self):
        fx = self.begin()
        done = fx.drive(FLOW_LAUNCHER="bogus-launcher")
        self.assertEqual(done.returncode, 2, brief(done))
        self.assertNotIn("unknown command", done.stderr[:100])
        self.assertIn("bogus-launcher", done.stderr, brief(done))
        self.assertEqual(wake_lines(done.stdout), [])


if __name__ == "__main__":
    unittest.main()
