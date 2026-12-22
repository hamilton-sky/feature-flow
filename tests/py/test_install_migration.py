"""Upgrade, downgrade, rollback and uninstall of the installed files, in temp folders only.

The source tree is a small fake one, so a version can add, change or drop a file."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import helpers

sys.path.insert(0, str(helpers.ROOT))
import skywrights
from skywrights.commands import install, install_manifest, uninstall


def make_src(root, version, files):
    """A source tree whose version is `version`: files maps a path in it to its text."""
    base = {"skills/skywrights/SKILL.md": "---\nname: skywrights\n---\nskill %s\n" % version,
            "agents/ticket-builder.md": "role %s\n" % version,
            "scripts/flow.py": "print(%r)\n" % version,
            "guides/build.md": "guide\n",
            "adapters/codex/skywrights/SKILL.md": "codex skill %s\n" % version,
            "skywrights/__init__.py": "__version__ = %r\n" % version}
    base.update(files)
    root = Path(root)
    for rel, text in base.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
    return str(root)


def snapshot(folder):
    found = {}
    for top, _dirs, names in os.walk(folder):
        for name in names:
            path = os.path.join(top, name)
            found[os.path.relpath(path, folder)] = Path(path).read_bytes()
    return found


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.repo = base / "repo"
        self.repo.mkdir()
        self.home = base / "home"
        env = {"HOME": str(self.home), "CLAUDE_HOME": str(self.home / ".claude"),
               "AGENTS_HOME": str(self.home / ".agents"), "SKYWRIGHTS_HOME": str(self.home / ".skywrights")}
        patcher = patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.v1 = make_src(base / "v1", "1.0", {"skywrights/old.py": "old = 1\n"})
        self.v2 = make_src(base / "v2", "2.0", {"skywrights/new.py": "new = 1\n"})

    def install(self, src, *args, version=None):
        out, err = [], []
        with patch.object(skywrights, "__version__", version or Path(src).name):
            code = install.run([str(self.repo)] + list(args), src, out.append, err.append)
        return code, "\n".join(out), "\n".join(err)

    def user(self, src, *args):
        out = []
        with patch.object(skywrights, "__version__", Path(src).name):
            code = install.run(["--user"] + list(args), src, out.append, out.append)
        return code, "\n".join(out)

    def manifest(self):
        return json.loads((self.repo / install_manifest.MANIFEST_REL).read_text(encoding="utf-8"))

    def pkg(self, name):
        return self.repo / ".skywrights" / "skywrights" / name

    def shown(self, path):
        """How the installer prints a path: the repo folder as given, the rest joined with a slash."""
        return str(self.repo) + "/" + Path(path).relative_to(self.repo).as_posix()

    def test_a_fresh_install_writes_a_versioned_manifest_of_what_it_wrote(self):
        code, out, _ = self.install(self.v1)
        self.assertEqual(code, 0)
        data = self.manifest()
        self.assertEqual((data["manifest"], data["version"]), (1, "v1"))
        entry = next(f for f in data["files"] if f["path"] == ".skywrights/skywrights/old.py")
        self.assertEqual(entry["sha256"], install._sha256(b"old = 1\n"))
        self.assertEqual((entry["root"], entry["profile"]), ("repo", "full"))
        listed = (self.repo / ".skywrights" / "installed.txt").read_text(encoding="utf-8").split()
        self.assertIn(install_manifest.MANIFEST_REL, listed)
        self.assertIn("added", out)

    def test_an_upgrade_replaces_changed_files_and_removes_a_retired_unedited_one(self):
        self.install(self.v1)
        code, out, _ = self.install(self.v2)
        self.assertEqual(code, 0)
        self.assertFalse(self.pkg("old.py").exists())
        self.assertTrue(self.pkg("new.py").exists())
        self.assertIn("  remove  %s" % self.shown(self.pkg("old.py")), out)
        self.assertIn("  update  %s" % self.shown(self.repo / "scripts" / "flow.py"), out)
        paths = [f["path"] for f in self.manifest()["files"]]
        self.assertNotIn(".skywrights/skywrights/old.py", paths)
        self.assertEqual(self.manifest()["version"], "v2")

    def test_a_retired_file_that_was_edited_is_kept_and_named(self):
        self.install(self.v1)
        self.pkg("old.py").write_text("old = 'mine'\n", encoding="utf-8")
        _, out, _ = self.install(self.v2)
        self.assertEqual(self.pkg("old.py").read_text(encoding="utf-8"), "old = 'mine'\n")
        self.assertIn("kept    %s (no longer shipped, but edited" % self.shown(self.pkg("old.py")), out)

    def test_a_shipped_file_that_was_edited_is_kept(self):
        self.install(self.v1)
        flow = self.repo / "scripts" / "flow.py"
        flow.write_text("mine\n", encoding="utf-8")
        _, out, _ = self.install(self.v2)
        self.assertEqual(flow.read_text(encoding="utf-8"), "mine\n")
        self.assertIn("kept    %s (differs from this version" % self.shown(flow), out)

    def test_an_unknown_file_next_to_the_install_is_never_touched(self):
        self.install(self.v1)
        mine = self.repo / ".skywrights" / "skywrights" / "mine.py"
        mine.write_text("x = 1\n", encoding="utf-8")
        _, out, _ = self.install(self.v2)
        self.assertEqual(mine.read_text(encoding="utf-8"), "x = 1\n")
        self.assertNotIn(self.shown(mine), out)
        _, out, _ = self.uninstall()
        self.assertTrue(mine.exists())

    def test_a_downgrade_removes_what_the_newer_version_added_and_restores_the_older_files(self):
        self.install(self.v2)
        code, out, _ = self.install(self.v1)
        self.assertEqual(code, 0)
        self.assertFalse(self.pkg("new.py").exists())
        self.assertTrue(self.pkg("old.py").exists())
        self.assertEqual((self.repo / "scripts" / "flow.py").read_text(encoding="utf-8"), "print('1.0')\n")
        self.assertEqual(self.manifest()["version"], "v1")

    def test_an_install_from_before_the_manifest_is_retired_by_its_hash_record_only(self):
        self.install(self.v1)
        (self.repo / install_manifest.MANIFEST_REL).unlink()
        self.pkg("old.py").write_text("old = 'mine'\n", encoding="utf-8")
        _, out, _ = self.install(self.v2)
        self.assertIn("kept    %s (no longer shipped" % self.shown(self.pkg("old.py")), out)
        self.assertTrue((self.repo / install_manifest.MANIFEST_REL).exists())
        # no record of the file at all: not ours, so never removed
        (self.repo / ".skywrights" / "skywrights" / "stray.py").write_text("s\n", encoding="utf-8")
        self.install(self.v1)
        self.assertTrue((self.repo / ".skywrights" / "skywrights" / "stray.py").exists())

    def test_a_manifest_from_a_newer_format_is_reported_and_nothing_is_removed_for_it(self):
        self.install(self.v1)
        path = self.repo / install_manifest.MANIFEST_REL
        path.write_text(json.dumps({"manifest": 9, "files": []}), encoding="utf-8")
        _, out, _ = self.install(self.v2)
        self.assertIn("written by a newer skywrights", out)
        self.assertTrue(self.pkg("old.py").exists())

    def test_a_narrower_agent_run_does_not_retire_the_other_agents_files(self):
        self.install(self.v1, "--agent", "all")
        codex = self.repo / ".agents" / "skills" / "skywrights"
        self.assertTrue(codex.exists())
        before = snapshot(str(self.repo / ".agents"))
        self.install(self.v1, "--agent", "claude")
        self.assertEqual(snapshot(str(self.repo / ".agents")), before)

    def test_user_and_repo_installs_keep_separate_manifests(self):
        self.user(self.v1, "--agent", "all")
        self.install(self.v1)
        user_manifest = self.home / ".skywrights" / install_manifest.MANIFEST_NAME
        roots = set(f["root"] for f in json.loads(user_manifest.read_text(encoding="utf-8"))["files"])
        self.assertEqual(roots, {"flow", "claude", "agents"})
        self.user(self.v2, "--agent", "all")
        self.assertFalse((self.home / ".skywrights" / "skywrights" / "old.py").exists())
        self.assertTrue(self.pkg("old.py").exists())  # the repo's own copy is its own install
        self.install(self.v2)
        self.assertFalse(self.pkg("old.py").exists())

    def test_a_dry_run_lists_the_plan_and_changes_nothing(self):
        self.install(self.v1)
        before = snapshot(self.tmp.name)
        _, out, _ = self.install(self.v2, "--dry-run")
        self.assertEqual(snapshot(self.tmp.name), before)
        self.assertIn("  remove  %s" % self.shown(self.pkg("old.py")), out)
        self.assertIn("  add     %s" % self.shown(self.pkg("new.py")), out)
        self.assertIn("would remove 1", out)
        out = self.uninstall("--dry-run")[1]
        self.assertEqual(snapshot(self.tmp.name), before)
        self.assertIn("would remove", out)

    def uninstall(self, *args):
        out, err = [], []
        code = uninstall.run([str(self.repo)] + list(args), out.append, err.append)
        return code, "\n".join(out), "\n".join(err)

    def test_uninstall_removes_only_owned_unmodified_files_and_the_manifest(self):
        self.install(self.v1)
        flow = self.repo / "scripts" / "flow.py"
        flow.write_text("mine\n", encoding="utf-8")
        mine = self.repo / "scripts" / "mine.py"
        mine.write_text("m\n", encoding="utf-8")
        _, out, _ = self.uninstall()
        self.assertTrue(flow.exists() and mine.exists())
        self.assertFalse(self.pkg("old.py").exists())
        self.assertIn("kept    %s (edited since the install" % flow, out)  # uninstall prints the native path
        flow.unlink()
        self.uninstall()
        self.assertFalse((self.repo / install_manifest.MANIFEST_REL).exists())
        self.assertTrue(mine.exists())

    def test_an_interrupted_upgrade_puts_every_file_back(self):
        self.install(self.v1, "--agent", "all")
        before = snapshot(self.tmp.name)
        for fail_at in (1, 2, 4, 7):
            real, calls = os.replace, []

            def flaky(src, dst, real=real, calls=calls, fail_at=fail_at):
                calls.append(dst)
                if len(calls) == fail_at:
                    raise OSError("disk full")
                return real(src, dst)
            with patch.object(os, "replace", flaky), self.assertRaises(OSError):
                self.install(self.v2, "--agent", "all")
            self.assertEqual(snapshot(self.tmp.name), before, "failed at replace %d" % fail_at)

    def test_an_interrupted_fresh_install_leaves_nothing_behind(self):
        before = snapshot(self.tmp.name)
        real, calls = os.replace, []

        def flaky(src, dst):
            calls.append(dst)
            if len(calls) == 5:
                raise OSError("disk full")
            return real(src, dst)
        with patch.object(os, "replace", flaky), self.assertRaises(OSError):
            self.install(self.v1)
        self.assertEqual(snapshot(self.tmp.name), before)
        self.assertEqual(sorted(str(p) for p in self.repo.rglob("*")), [], "left")

    def test_the_main_entry_reports_a_failed_install_with_exit_1(self):
        real = os.replace

        def flaky(src, dst):
            if len(Path(dst).parts) and str(dst).endswith("flow.py"):
                raise OSError("disk full")
            return real(src, dst)
        with patch.object(os, "replace", flaky), patch.object(skywrights, "__version__", "v1"):
            code = install.main(self.v1, [str(self.repo)])
        self.assertEqual(code, 1)
        self.assertFalse((self.repo / "scripts").exists())


if __name__ == "__main__":
    unittest.main()
