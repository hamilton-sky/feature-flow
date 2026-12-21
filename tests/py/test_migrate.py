"""`skywrights migrate`: a Feature Flow 0.75.x install and repo moved to the Skywrights names, in temporary
homes and repos only. The cross-version run (a delivery paused by the original 0.75.11, resumed after migrate)
is tests/migrate_resume.py."""

import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT

OLD_SKILL = b"---\nname: feature-flow\n---\nthe old skill\n"


def listing(folder):
    return sorted((str(p.relative_to(folder)), p.read_bytes() if p.is_file() else None)
                  for p in Path(folder).rglob("*") if ".git/" not in str(p) and not str(p).endswith(".git"))


class MigrateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home, self.repo = self.root / "home", self.root / "repo"
        for folder in (self.home, self.repo):
            folder.mkdir()
        self.old_skill = self.home / ".claude" / "skills" / "feature-flow" / "SKILL.md"
        self.old_skill.parent.mkdir(parents=True)
        self.old_skill.write_bytes(OLD_SKILL)
        (self.home / ".claude" / "feature-flow.sha256").write_text(
            "%s  skills/feature-flow/SKILL.md\n" % hashlib.sha256(OLD_SKILL).hexdigest(), encoding="utf-8")
        (self.home / ".feature-flow" / "scripts").mkdir(parents=True)
        (self.home / ".feature-flow" / "scripts" / "flow.py").write_text("old conductor\n", encoding="utf-8")
        state = self.repo / ".feature-flow" / "state"
        state.mkdir(parents=True)
        self.files = {
            "handoff-f.md": "HANDOFF /feature-flow f abc\nfeature-flow drive f --from-state\n",
            "result-f.json": '{"handoff": ".feature-flow/state/handoff-f.md"}\n',
            "flow-f.state": "code_sha=abc\ncode_files={\"<package>/feature_flow/x.py\": \"1\"}\n",
            "flow-f.trust": '{".feature-flow/state/flow-f.state": "1"}\n',
            "session-f": "FLOW_TRUST=abc\nFLOW_SESSION=tok\nHANDOFF=1\n",
        }
        for name, text in self.files.items():
            (state / name).write_text(text, encoding="utf-8")
        os.chmod(state / "session-f", 0o600)
        subprocess.run(["git", "init", "-q"], cwd=str(self.repo), check=True)

    def migrate(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FEATURE_FLOW", "SKYWRIGHTS", "CLAUDE_HOME", "AGENTS_HOME"))}
        env.update(HOME=str(self.home), USERPROFILE=str(self.home), PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run([sys.executable, "-m", "skywrights", "migrate"] + list(args), cwd=str(self.root), env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)

    def backups(self, folder, prefix):
        return sorted(p.name for p in Path(folder).iterdir() if p.name.startswith(prefix))

    def test_a_dry_run_changes_nothing(self):
        before = (listing(self.home), listing(self.repo))
        done = self.migrate("--dry-run", "--repo", str(self.repo))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("dry run", done.stdout)
        self.assertEqual((listing(self.home), listing(self.repo)), before)
        done = self.migrate("--dry-run", "--home-only")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((listing(self.home), listing(self.repo)), before)

    def test_the_home_moves_and_the_old_skill_is_retired(self):
        done = self.migrate("--home-only")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse((self.home / ".feature-flow").exists())
        self.assertEqual(len(self.backups(self.home, ".feature-flow.migrated-")), 1)
        self.assertTrue((self.home / ".skywrights" / "skywrights" / "__init__.py").is_file(), "installed from the package")
        self.assertTrue((self.home / ".claude" / "skills" / "skywrights" / "SKILL.md").is_file())
        self.assertFalse(self.old_skill.exists(), "an unedited old skill is removed")
        copy = self.backups(self.home, ".feature-flow.migrated-")[0]
        self.assertTrue((self.home / copy / "_skills-claude" / "SKILL.md").is_file(), "and kept in the backup")
        self.assertIn("to roll back", done.stdout)

    def test_an_edited_old_skill_is_kept_and_named(self):
        self.old_skill.write_bytes(OLD_SKILL + b"my edit\n")
        done = self.migrate("--home-only")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.old_skill.read_bytes(), OLD_SKILL + b"my edit\n")
        self.assertIn("kept    %s" % self.old_skill, done.stdout)

    def test_an_existing_target_stops_everything_unchanged(self):
        (self.home / ".skywrights").mkdir()
        (self.repo / ".skywrights").mkdir()
        before = (listing(self.home), listing(self.repo))
        for args in (("--home-only",), ("--repo", str(self.repo))):
            with self.subTest(args=args):
                done = self.migrate(*args)
                self.assertEqual(done.returncode, 2)
                self.assertIn("already exists", done.stderr)
                self.assertEqual((listing(self.home), listing(self.repo)), before)

    def test_a_repo_moves_with_a_backup_and_only_display_text_is_rewritten(self):
        done = self.migrate("--repo", str(self.repo))
        self.assertEqual(done.returncode, 0, done.stderr)
        old, new = self.repo / ".feature-flow", self.repo / ".skywrights"
        self.assertFalse(old.exists())
        state = new / "state"
        self.assertEqual((state / "handoff-f.md").read_text(encoding="utf-8"),
                         "HANDOFF /skywrights f abc\nskywrights drive f --from-state\n")
        self.assertEqual((state / "result-f.json").read_text(encoding="utf-8"), '{"handoff": ".skywrights/state/handoff-f.md"}\n')
        for name in ("flow-f.state", "flow-f.trust"):
            self.assertEqual((state / name).read_text(encoding="utf-8"), self.files[name], name + " carries digests of the old code")
        self.assertEqual((state / "session-f").read_text(encoding="utf-8"), "FLOW_TRUST=new\nFLOW_SESSION=tok\nHANDOFF=1\n")
        self.assertEqual(oct(os.stat(str(state / "session-f")).st_mode & 0o777), "0o600")
        archives = self.backups(self.repo / ".git", "feature-flow-migrated-")
        self.assertEqual(len(archives), 1)
        self.assertIn("--resume", done.stdout)

    def test_the_repo_rollback_restores_the_original_bytes(self):
        before = listing(self.repo / ".feature-flow")
        self.assertEqual(self.migrate("--repo", str(self.repo)).returncode, 0)
        archive = self.repo / ".git" / self.backups(self.repo / ".git", "feature-flow-migrated-")[0]
        shutil.rmtree(str(self.repo / ".skywrights"))
        with tarfile.open(str(archive)) as tar:
            tar.extractall(str(self.repo), **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))
        self.assertEqual(listing(self.repo / ".feature-flow"), before)

    def test_no_old_install_is_not_an_error(self):
        empty = self.root / "empty"
        empty.mkdir()
        self.home = empty
        done = self.migrate("--home-only")
        self.assertEqual((done.returncode, "nothing to migrate" in done.stdout), (0, True), done.stderr)

    def test_usage_errors(self):
        for args in (["--bogus"], ["--home-only", "--repo", str(self.repo)], ["--repo"]):
            with self.subTest(args=args):
                self.assertEqual(self.migrate(*args).returncode, 2)


if __name__ == "__main__":
    unittest.main()
