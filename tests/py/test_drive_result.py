"""drive's machine-readable end for unattended runs: result-<feature>.json on every WAKE, one exit code per reason
with --exit-codes or FLOW_UNATTENDED=1, and WAKE limit when a launched agent stops on a usage or rate limit."""

import json
import subprocess
import sys
import tempfile
import unittest

import helpers
from test_drive import Fixture, brief, wakes

sys.path.insert(0, str(helpers.ROOT))
from skywrights.commands import drive_result, launch
from skywrights.infra import runner

RESULT = ".skywrights/state/result-f.json"
# The first ticket-builder call stops the way `claude -p` does on a usage limit, then the normal fake agent runs.
LIMITED = r'''
import json, runpy, sys
from pathlib import Path
BASE = Path(__file__).resolve().parent
mark = BASE / "limited.done"
if sys.argv[1] == "ticket-builder" and not mark.exists():
    mark.write_text("1")
    sys.stdin.read()
    print("You've hit your session limit · resets 3:45pm")
    sys.exit(1)
runpy.run_path(str(BASE / "real_agent.py"), run_name="__main__")
'''


def result(fx):
    return json.loads(fx.read(RESULT))


class ResultFile(unittest.TestCase):
    def test_done_writes_the_result_and_exits_0(self):
        fx = Fixture(self)
        fx.start()
        done = fx.drive("--launcher", fx.fake())
        self.assertEqual(done.returncode, 0, brief(done))
        found = result(fx)
        self.assertEqual(found["schema"], 1)
        self.assertEqual(found["reason"], "done")
        self.assertEqual(found["exit_code"], 0)
        self.assertEqual([(t["num"], t["status"]) for t in found["tickets"]], [("01", "resolved"), ("02", "resolved")])
        self.assertTrue(found["line"].startswith("DONE"), found)
        text = fx.read(RESULT)
        self.assertNotIn(fx.token, text)
        self.assertNotIn(fx.digest, text)
        self.assertNotIn("FLOW_SESSION", text)

    def test_ask_user_exits_10_only_with_exit_codes(self):
        scenario = {"builder_asks": {"01-a.md": "user"}, "po_last": "ANSWER: USER"}
        fx = Fixture(self, scenario)
        fx.start()
        done = fx.drive("--launcher", fx.fake(), "--exit-codes")
        self.assertEqual(done.returncode, 10, brief(done))
        self.assertTrue(wakes(done)[0].startswith("WAKE ask-user: "), brief(done))
        self.assertEqual(result(fx)["reason"], "ask-user")
        self.assertEqual(result(fx)["exit_code"], 10)
        plain = Fixture(self, scenario)
        plain.start()
        done = plain.drive("--launcher", plain.fake())
        self.assertEqual(done.returncode, 0, brief(done))
        self.assertEqual(result(plain)["exit_code"], 0)

    def test_unattended_turns_exit_codes_on_and_evaluates_a_done_run(self):
        fx = Fixture(self, {"builder_noop": True})
        fx.start()
        done = fx.drive("--launcher", fx.fake(), FLOW_UNATTENDED="1", FLOW_MAX_RETRIES="1")
        self.assertEqual(done.returncode, 12, brief(done))
        self.assertEqual(result(fx)["reason"], "stop")
        ok = Fixture(self)
        ok.start()
        done = ok.drive("--launcher", ok.fake(), FLOW_UNATTENDED="1")
        self.assertEqual(done.returncode, 0, brief(done))
        found = result(ok)
        self.assertEqual(found["eval"], ".skywrights/state/eval/f/eval.json", found)
        self.assertTrue(ok.repo.path(found["eval"]).is_file(), found)
        self.assertEqual(ok.repo.porcelain(), "")


class Limit(unittest.TestCase):
    def test_a_usage_limit_wakes_limit_and_the_step_is_repeated_next_time(self):
        fx = Fixture(self)
        real = fx.fake_dir / "real_agent.py"
        real.write_text(fx.script.read_text(encoding="utf-8"), encoding="utf-8")
        fx.script.write_text(LIMITED, encoding="utf-8")
        fx.start()
        done = fx.drive("--launcher", fx.fake(), "--exit-codes", FLOW_MAX_RETRIES="1")
        self.assertEqual(done.returncode, 13, brief(done))
        wake = wakes(done)[0]
        self.assertTrue(wake.startswith("WAKE limit: ticket-builder through fake stopped on a usage or rate limit"), wake)
        self.assertIn("resets (3:45pm)", wake)
        self.assertEqual(result(fx)["limit_reset"], "3:45pm")
        self.assertNotIn("ticket-builder", fx.counts(), "the real agent ran")
        text = fx.read(HANDOFF)
        fx.digest = text.split("FLOW_TRUST=")[1].split()[0]
        again = fx.drive("--launcher", fx.fake(), "--exit-codes", FLOW_MAX_RETRIES="1")
        self.assertEqual(again.returncode, 0, brief(again))
        self.assertTrue(wakes(again)[0].startswith("WAKE done: "), brief(again))
        self.assertEqual(fx.counts().get("build:01-a.md"), 1, fx.counts())


HANDOFF = ".skywrights/state/handoff-f.md"


class Units(unittest.TestCase):
    def test_shared_error_result_redacts_resume_values(self):
        from skywrights.commands.drive import Wake

        digest = "0123456789abcdef.0123456789abcdef"
        token = "secret-token"
        wake = Wake("stop", "FLOW_SESSION=" + token, "TRUST " + digest)
        with tempfile.TemporaryDirectory() as top:
            record = drive_result.record(top, "f", {"FLOW_SESSION": token}, wake, 12, "now")
        self.assertEqual(record["text"], "FLOW_SESSION=[redacted]")
        self.assertEqual(record["line"], "TRUST [redacted]")

    def test_failed_process_and_reported_errors_override_pass_text(self):
        for code, body in [(1, "REVIEW: PASS"), (0, '{"is_error":true,"result":"REVIEW: PASS"}')]:
            self.assertTrue(runner.failed(launch.Claude(), subprocess.CompletedProcess([], code, body)))
        self.assertFalse(runner.failed(launch.Claude(), subprocess.CompletedProcess([], 0, "REVIEW: PASS")))

    def test_exit_codes(self):
        self.assertEqual([drive_result.exit_code(r) for r in ("done", "ask-user", "replan", "stop", "limit", "time",
                                                               "handoff", "launcher", "lanes", "spawn", "unknown")],
                         [0, 10, 11, 12, 13, 14, 15, 16, 17, 17, 17])

    def test_claude_limits_are_read_only_from_a_failed_run(self):
        claude = launch.Claude()

        def run(code, data, err=""):
            return subprocess.CompletedProcess([], code, json.dumps(data) if isinstance(data, dict) else data, err)

        self.assertEqual(claude.limit(run(1, {"is_error": True, "result": "You've hit your weekly limit · resets Mon 12:00am"})),
                         ("You've hit your weekly limit · resets Mon 12:00am", "Mon 12:00am"))
        self.assertEqual(claude.limit(run(0, {"is_error": True, "result": "Request rejected (429)"})),
                         ("Request rejected (429)", None))
        self.assertEqual(claude.limit(run(0, {"is_error": True, "api_error_status": 429, "result": "API Error"})),
                         ("API Error", None))
        self.assertEqual(claude.limit(run(1, "", "Claude AI usage limit reached|1734567890")),
                         ("Claude AI usage limit reached", "2024-12-19T00:24:50Z"))
        self.assertIsNone(claude.limit(run(0, {"is_error": False, "result": "Added a rate limit to the API. 429 is returned"})))
        self.assertIsNone(claude.limit(run(1, {"is_error": True, "result": "Error: tool failed"})))

    def test_codex_and_fake_read_a_failed_exit(self):
        found = launch.Codex().limit(subprocess.CompletedProcess([], 1, "", "You've hit your usage limit. Try again in 2 hours."))
        self.assertEqual(found, ("You've hit your usage limit. Try again in 2 hours.", "2 hours"))
        self.assertIsNone(launch.Codex().limit(subprocess.CompletedProcess([], 0, "rate limit done", "")))


if __name__ == "__main__":
    unittest.main()
