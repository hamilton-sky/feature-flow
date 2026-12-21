"""The engine-only wheel: what it leaves out, that it installs alone, runs a delivery with no install step and swaps
with the full wheel without residue.

tools/build_engine.py builds the engine from this checkout; the full wheel is built from a copy of it. Both are
installed into fresh virtual environments outside the checkout with --no-index, so nothing is downloaded. The
build uses the setuptools already installed (--no-isolation); the test skips when `build` or `setuptools` is
missing (CI's packaging job, tests/package_smoke.py, builds with isolation).
"""

import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

from helpers import ROOT

sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests" / "contract"))
sys.path.insert(0, str(ROOT / "tests" / "py"))
import build_engine  # noqa: E402
from test_engine_imports import ENTRIES, OPTIONAL  # noqa: E402

FRESH = {"PYTHONDONTWRITEBYTECODE": "1", "PIP_DISABLE_PIP_VERSION_CHECK": "1"}


def clean_env(**extra):
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "FEATURE_FLOW_HOME")}
    env.update(FRESH)
    env.update(extra)
    return env


def run(argv, **kw):
    kw.setdefault("env", clean_env())
    return subprocess.run([str(a) for a in argv], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True, **kw)


def prefix(module):
    return "feature_flow/" + module.split(".", 1)[1].replace(".", "/") if "." in module else module


def listing(folder):
    return sorted(str(p.relative_to(folder)) for p in Path(folder).rglob("*")
                  if "__pycache__" not in p.parts and not str(p).endswith(".pyc"))


class EnginePackage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import build  # noqa: F401
            import setuptools  # noqa: F401
        except ImportError as err:
            raise unittest.SkipTest("cannot build offline: %s" % err)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        root = Path(cls.tmp.name).resolve()
        cls.root = root
        cls.engine_wheel, cls.engine_sdist = build_engine.build(root / "engine-dist", root / "stage")
        source = root / "full-src"
        shutil.copytree(str(ROOT), str(source), ignore=shutil.ignore_patterns(
            ".git", "build", "dist", "dist-engine", "*.egg-info", "node_modules", "__pycache__", ".feature-flow"))
        done = run([sys.executable, "-m", "build", "--no-isolation", "--outdir", root / "full-dist", source],
                   env=dict(os.environ, **FRESH))
        if done.returncode:
            raise AssertionError("full build failed:\n" + (done.stdout + done.stderr)[-2000:])
        cls.full_wheel = next((root / "full-dist").glob("*.whl"))

    @classmethod
    def venv(cls, name, wheel=None):
        """A fresh virtual environment (made once per name) with wheel installed, when given."""
        folder = cls.root / ("venv-" + name)
        if not folder.exists():
            done = run([sys.executable, "-m", "venv", folder])
            if done.returncode:
                raise unittest.SkipTest("cannot make a virtual environment: " + done.stderr[-300:])
            if wheel:
                cls.install(folder, wheel)
        return folder

    @staticmethod
    def python(folder):
        return Path(folder) / ("Scripts" if os.name == "nt" else "bin") / ("python.exe" if os.name == "nt" else "python")

    @classmethod
    def install(cls, folder, wheel, replace=False):
        """pip install of one wheel; replace=True (--force-reinstall) is what putting one over the other takes,
        since both carry the same name and version and pip leaves an installed version alone."""
        done = run([cls.python(folder), "-m", "pip", "install", "-q", "--no-index", "--no-deps"]
                   + (["--force-reinstall"] if replace else []) + [wheel])
        assert done.returncode == 0, done.stderr

    @classmethod
    def uninstall(cls, folder):
        done = run([cls.python(folder), "-m", "pip", "uninstall", "-q", "-y", "feature-flow-cli"])
        assert done.returncode == 0, done.stderr

    @classmethod
    def site(cls, folder):
        done = run([cls.python(folder), "-c", "import sysconfig;print(sysconfig.get_paths()['purelib'])"])
        return Path(done.stdout.strip())

    def cli(self, folder):
        return Path(folder) / ("Scripts" if os.name == "nt" else "bin") / ("feature-flow.exe" if os.name == "nt" else "feature-flow")

    # ------------------------------------------------------------------ archives
    def names(self, archive):
        if str(archive).endswith(".whl"):
            return zipfile.ZipFile(str(archive)).namelist()
        return [n.split("/", 1)[1] for n in tarfile.open(str(archive)).getnames() if "/" in n]

    def test_every_optional_module_is_excluded_from_the_engine_build(self):
        for module in OPTIONAL:
            with self.subTest(module=module):
                self.assertTrue(build_engine.excluded(module))

    def test_the_engine_archives_carry_no_excluded_path(self):
        banned = [prefix(m) for m in build_engine.EXCLUDED] + [
            "feature_flow/_bundle/skills", "feature_flow/_bundle/adapters", "feature_flow/_bundle/scripts/flow-view",
            "skills/", "adapters/", "scripts/flow-view", "packages/"]
        for archive in (self.engine_wheel, self.engine_sdist):
            names = self.names(archive)
            self.assertTrue(names)
            for path in banned:
                with self.subTest(archive=archive.name, path=path):
                    self.assertEqual([n for n in names if n == path or n == path + ".py" or n.startswith(path + "/")
                                      or n.startswith(path + ".")], [])
            with self.subTest(archive=archive.name, kind="browser assets"):
                self.assertEqual([n for n in names if n.endswith((".html", ".js", ".css"))], [])

    def test_the_engine_keeps_what_runs_offline(self):
        needed = ["feature_flow/ENGINE", "feature_flow/command.py", "feature_flow/cli.py", "feature_flow/commands/run.py",
                  "feature_flow/commands/drive.py", "feature_flow/commands/retro.py", "feature_flow/commands/delivery_verify.py",
                  "feature_flow/commands/doctor_portable.py", "feature_flow/plan/block_data/v1/flow.schema.json",
                  "feature_flow/plan/block_data/v3/flow.schema.json", "feature_flow/_bundle/guides/build.md",
                  "feature_flow/_bundle/guides/templates/ticket.md", "feature_flow/_bundle/agents/ticket-builder.md",
                  "feature_flow/_bundle/agents/ticket-reviewer.md", "feature_flow/_bundle/scripts/flow.py",
                  "feature_flow/_bundle/scripts/flow-trust.py", "feature_flow/_bundle/scripts/flow-status.py"]
        names = self.names(self.engine_wheel)
        for path in needed:
            with self.subTest(path=path):
                self.assertIn(path, names)
        with zipfile.ZipFile(str(self.engine_wheel)) as wheel:
            self.assertEqual(wheel.read("feature_flow/_bundle/scripts/flow-trust.py"),
                             (ROOT / "scripts" / "flow-trust.py").read_bytes(), "the runner is the pinned file, byte for byte")
        self.assertNotIn("feature_flow/ENGINE", self.names(self.full_wheel))
        self.assertIn("feature_flow/pages/view.py", self.names(self.full_wheel))

    def test_the_two_wheels_are_one_distribution(self):
        def read(wheel):
            with zipfile.ZipFile(str(wheel)) as archive:
                info = [n for n in archive.namelist() if n.endswith(".dist-info/METADATA")][0]
                meta = archive.read(info).decode("utf-8")
                entry = archive.read(info.replace("METADATA", "entry_points.txt")).decode("utf-8")
            fields = dict(line.split(": ", 1) for line in meta.splitlines() if line[:5] in ("Name:", "Versi"))
            return fields, entry
        engine, full = read(self.engine_wheel), read(self.full_wheel)
        self.assertEqual(engine[0], full[0])
        self.assertEqual(engine[1], full[1])
        self.assertEqual(engine[0]["Version"], __import__("feature_flow").__version__)

    # ------------------------------------------------------------------ installed engine
    def test_an_installed_engine_has_no_optional_module_and_its_entries_import(self):
        folder = self.venv("engine", self.engine_wheel)
        python = self.python(folder)
        probe = ("import importlib.util, sys\nbad = [m for m in %r if importlib.util.find_spec(m) is not None]\n"
                 "assert not bad, bad\n[__import__(m) for m in %r]\nimport feature_flow.cli, feature_flow.commands.flow_status\n"
                 "import feature_flow.verify.gate, feature_flow.verify.floorguard\n") % (OPTIONAL, ENTRIES)
        done = run([python, "-I", "-c", probe], cwd=str(self.root))
        self.assertEqual(done.returncode, 0, done.stderr)
        full = self.venv("full", self.full_wheel)
        found = run([self.python(full), "-I", "-c", "import importlib.util;print(all(importlib.util.find_spec(m) for m in %r))"
                     % (OPTIONAL,)], cwd=str(self.root))
        self.assertEqual(found.stdout.strip(), "True", found.stderr)

    def test_an_optional_command_says_the_engine_does_not_have_it(self):
        folder = self.venv("engine", self.engine_wheel)
        home = self.root / "home-optional"
        home.mkdir(exist_ok=True)
        env = clean_env(HOME=str(home))
        version = run([self.cli(folder), "--version"], cwd=str(self.root), env=env)
        self.assertEqual((version.returncode, version.stdout.strip()),
                         (0, "feature-flow " + __import__("feature_flow").__version__), version.stderr)
        for argv in (["install", "--dry-run"], ["uninstall"], ["view", "f"], ["eval", "f"], ["report", "f"],
                     ["import", "tasks.md", "f"]):
            with self.subTest(command=argv[0]):
                done = run([self.cli(folder)] + argv, cwd=str(self.root), env=env)
                self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
                self.assertIn("needs the full Feature Flow install", done.stderr)
        self.assertEqual(listing(home), [], "a command that does not exist writes nothing")

    def test_the_engine_lays_out_a_runner_the_trusted_loader_accepts(self):
        folder = self.venv("engine", self.engine_wheel)
        home = self.root / "home-runtime"
        home.mkdir(exist_ok=True)
        probe = ("import hashlib, json, sys\nfrom pathlib import Path\nfrom feature_flow.infra import paths, runner\n"
                 "top = Path(sys.argv[1])\nfirst = paths.scripts_folder(top, require_package=True)\n"
                 "again = paths.scripts_folder(top)\nroot = first.parent\n"
                 "print(json.dumps(dict(same=str(first) == str(again), root=str(root),\n"
                 "  pin=hashlib.sha256((first / 'flow-trust.py').read_bytes().replace(b'\\r\\n', b'\\n')).hexdigest() == runner.PIN,\n"
                 "  layout=[(root / p).exists() for p in ('feature_flow/__init__.py', 'feature_flow/commands/run.py', "
                 "'guides/templates/ticket.md', 'agents/ticket-builder.md', 'scripts/flow.py')],\n"
                 "  bundle=(root / 'feature_flow' / '_bundle').exists(), engine=(root / 'feature_flow' / 'pages').exists())))\n")
        env = clean_env(HOME=str(home))
        repo = self.root / "repo-runtime"
        repo.mkdir(exist_ok=True)
        done = run([self.python(folder), "-I", "-c", probe, repo], cwd=str(self.root), env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertTrue(got["same"] and got["pin"], got)
        self.assertEqual(got["layout"], [True] * 5)
        self.assertFalse(got["bundle"] or got["engine"])
        self.assertTrue(Path(got["root"]).is_relative_to(home / ".feature-flow" / "engine"), got["root"])
        self.assertEqual([p.name for p in (home / ".feature-flow").iterdir()], ["engine"])
        # the same call on a second run finds it and writes nothing new
        before = listing(home)
        again = run([self.python(folder), "-I", "-c", probe, repo], cwd=str(self.root), env=env)
        self.assertEqual((again.returncode, listing(home)), (0, before), again.stderr)
        # a home that cannot be written still answers with the path the driver then reports as missing
        locked = self.root / "locked-file"
        locked.write_text("not a folder\n", encoding="utf-8")
        refused = run([self.python(folder), "-I", "-c",
                       "from pathlib import Path\nfrom feature_flow.infra import paths\n"
                       "p = paths.scripts_folder(Path('.'), require_package=True)\nprint(p.is_dir())\n"],
                      cwd=str(self.root), env=clean_env(HOME=str(self.root), FEATURE_FLOW_HOME=str(locked)))
        self.assertEqual((refused.returncode, refused.stdout.strip()), (0, "False"), refused.stderr)

    # ------------------------------------------------------------------ deliveries
    def deliver(self, folder, install):
        """One-ticket planned delivery and a Quick one through the CLI at folder, with the fake worker, in a temp
        HOME: the contract's own harness drives it. Returns the harness's HOME."""
        import run_contract as contract

        cli = [str(self.cli(folder))]
        h = contract.Harness(cli, contract.DEFAULT_EXAMPLES, False, None, {}, install=install)
        try:
            version = h.cli_run("--version")
            contract.check(version.code == 0 and version.out.startswith("feature-flow "), "--version\n" + version.brief())
            contract.install_profile(h)
            plan = h.planned_repo("one-ticket")
            base = h.head()
            digest = h.one_json(h.run("--plan", plan, "--dry-run"), 0).json["approval_digest"]
            final = h.one_json(h.run("--plan", plan, "--approve", digest), 0)
            contract.check(final.json["status"] == "completed" and final.json["feature_accepted"] is True,
                           "completed\n" + final.brief())
            feature = plan.split("/")[-1]
            tickets = final.json["approved_scope"]
            doctor = h.cli_run("doctor", feature, "--portable")
            contract.check(doctor.code == 0, "doctor --portable\n" + doctor.brief())
            retro = h.cli_run("retro", feature, "--strict", "--format", "json")
            contract.check(retro.code == 0 and retro.json["status"] == "completed", "retro --strict\n" + retro.brief()[:600])
            contract.expect_verified(h, contract.planned_publish(h, final, feature, digest, base, tickets), final, "planned")
            contract.expect_refused(contract.planned_publish(h, final, feature, "1" * 64, base, tickets))
            home = Path(tempfile.mkdtemp(prefix="home-seen-", dir=str(self.root)))
            shutil.copytree(str(h.home), str(home), dirs_exist_ok=True)
            return home
        except contract.Failure as err:
            self.fail(str(err))
        finally:
            h.close()

    def test_the_engine_delivers_without_an_install_step(self):
        folder = self.venv("engine", self.engine_wheel)
        home = self.deliver(folder, install=False)
        seen = listing(home)
        self.assertTrue(any(n.startswith(".feature-flow/engine/") and n.endswith("scripts/flow-trust.py") for n in seen), seen)
        self.assertFalse(any(n.startswith((".claude", ".agents")) for n in seen), seen)
        self.assertEqual({n.split("/")[1] for n in seen if n.startswith(".feature-flow/")} - {"engine"}, set())

    def test_the_full_wheel_still_delivers_after_its_install_step(self):
        folder = self.venv("full", self.full_wheel)
        home = self.deliver(folder, install=True)
        seen = listing(home)
        self.assertIn(".feature-flow/scripts/flow-trust.py", seen)
        self.assertFalse(any(n.startswith(".feature-flow/engine") for n in seen), seen)

    # ------------------------------------------------------------------ swapping
    def test_swapping_one_wheel_for_the_other_leaves_no_residue(self):
        folder = self.venv("swap")
        site, bin_dir = self.site(folder), self.python(folder).parent
        base = (listing(site), listing(bin_dir))
        for first, second in ((self.engine_wheel, self.full_wheel), (self.full_wheel, self.engine_wheel)):
            with self.subTest(first=first.parent.name):
                self.install(folder, first)
                self.uninstall(folder)
                self.assertEqual((listing(site), listing(bin_dir)), base)
                self.install(folder, second)
                self.uninstall(folder)
                self.assertEqual((listing(site), listing(bin_dir)), base)
        # installing one over the other (no uninstall between) replaces every file of the first
        self.install(folder, self.full_wheel)
        self.install(folder, self.engine_wheel)
        self.assertTrue((site / "feature_flow" / "pages").exists(), "without --force-reinstall pip keeps what is there")
        self.install(folder, self.engine_wheel, replace=True)
        self.assertFalse((site / "feature_flow" / "pages").exists())
        self.assertFalse((site / "feature_flow" / "_forkboard").exists())
        self.assertFalse((site / "feature_flow" / "_bundle" / "skills").exists())
        self.uninstall(folder)
        self.assertEqual((listing(site), listing(bin_dir)), base)
        self.install(folder, self.engine_wheel)
        self.install(folder, self.full_wheel, replace=True)
        self.assertFalse((site / "feature_flow" / "ENGINE").exists())
        self.assertTrue((site / "feature_flow" / "pages" / "view.py").is_file())
        self.uninstall(folder)
        self.assertEqual((listing(site), listing(bin_dir)), base)


if __name__ == "__main__":
    unittest.main()
