"""A delivery paused by the original Feature Flow 0.75.11 and resumed by Skywrights after `skywrights migrate`.

usage: python tests/migrate_resume.py PATH-TO-0.75.11-SOURCE

PATH holds the old `feature_flow/` package (a checkout or sdist of 0.75.11). Everything runs in temporary HOME and
repository folders with the fake worker of examples/contract; nothing is installed and no network is used. It is
outside tests/py because it needs the old source.

1. the old code installs --user, plans and approves the two-story example and pauses at a handoff (exit 15);
2. `skywrights migrate --home-only` and `migrate --repo` move the install and the state;
3. `skywrights run --resume` completes the same delivery (same delivery id, attempt 2) and the strict retro agrees.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests" / "contract"))
import run_contract as rc  # noqa: E402


class OldHarness(rc.Harness):
    def init_repo(self):
        super().init_repo()
        (self.repo / ".gitignore").write_text(".feature-flow/state/\n__pycache__/\n", encoding="utf-8")


def main(old_source):
    old_source = Path(old_source).resolve()
    if not (old_source / "feature_flow" / "__init__.py").is_file():
        raise SystemExit("%s has no feature_flow/ package" % old_source)
    h = OldHarness([sys.executable, "-m", "feature_flow"], rc.DEFAULT_EXAMPLES, False, None,
                   {"PYTHONPATH": str(old_source)}, True)
    h.env_extra["CONTRACT_WORKER_LOG"] = str(h.ctl / "worker-calls.log")
    h.env_extra["FLOW_TICKETS_PER_SESSION"] = "2"
    try:
        version = h.cli_run("--version")
        rc.check(version.out.startswith("feature-flow 0.75."), "the old code answers: " + version.out)
        rc.check(h.cli_run("install", "--user").code == 0, "old install --user")
        plan = h.planned_repo("two-story")
        digest = h.one_json(h.run("--plan", plan, "--dry-run"), 0)["approval_digest"]
        paused = h.one_json(h.run("--plan", plan, "--approve", digest), 15)
        rc.check(paused["status"] == "paused" and paused["attempt"] == 1, "the old code paused at a handoff")
        old_state = (h.repo / ".feature-flow" / "state").is_dir()
        rc.check(old_state and (h.home / ".feature-flow").is_dir(), "the old layout exists before migrate")

        h.cli, h.env_pass = [sys.executable, "-m", "skywrights"], {"PYTHONPATH": str(ROOT)}
        h.env_extra.pop("FLOW_TICKETS_PER_SESSION")  # Skywrights refuses FLOW_* settings; the flag carries it
        for args in (("migrate", "--home-only"), ("migrate", "--repo", str(h.repo))):
            done = h.cli_run(*args)
            rc.check(done.code == 0, "%s\n%s" % (" ".join(args), done.brief()))
        rc.check(not (h.repo / ".feature-flow").exists() and (h.repo / ".skywrights" / "state").is_dir(), "state moved")
        session = (h.repo / ".skywrights" / "state" / "session-two-story").read_text(encoding="utf-8")
        rc.check(re.search(r"^trust=new$", session, re.M) and re.search(r"^HANDOFF=1$", session, re.M), "session set to a fresh start")

        final = h.one_json(h.run("--tickets-per-session", "2", "--resume", "two-story"), 0)
        rc.check(final["status"] == "completed" and final["feature_accepted"] is True, "resume completes: %s" % final["status"])
        rc.check(final["delivery_id"] == paused["delivery_id"] and final["attempt"] == 2, "same delivery, attempt 2")
        retro = h.cli_run("retro", "two-story", "--strict", "--format", "json")
        rc.check(retro.code == 0 and retro.json["status"] == "completed", "strict retro\n" + retro.brief()[:600])
        print("ok: paused by %s, migrated, resumed by skywrights, delivery %s completed" % (version.out.strip(), final["delivery_id"][:8]))
        return 0
    finally:
        h.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    sys.exit(main(sys.argv[1]))
