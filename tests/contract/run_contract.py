#!/usr/bin/env python3
"""Offline integration-contract runner for the Feature Flow / Skywrights CLI.

It drives an executable ONLY through subprocess calls (argv, stdin, stdout, stderr, exit code, files in
the repository it creates). It never imports the engine, so the same file proves any build of the public
CLI: a venv's `feature-flow`, `python -m feature_flow`, or a later renamed executable.

usage: run_contract.py --cli "COMMAND [ARGS...]" [--examples DIR] [--only NAME[,NAME]] [--quick]
                       [--log-dir DIR] [--keep] [--list]

  --cli       the command that starts the CLI, split like a shell line, e.g.
              `/venv/bin/feature-flow` or `/venv/bin/python -m feature_flow`
  --examples  the synthetic examples folder (default: <repo>/examples/contract)
  --only      run only the named scenarios (see --list)
  --quick     skip scenarios marked slow (the multi-ticket ones)
  --log-dir   write one JSON line per executed command (argv, exit, stdout, stderr) and a summary
  --keep      keep the temporary directories

Every scenario builds a fresh temporary git repository and a temporary HOME. The worker is the fake
launcher in examples/contract/worker.py: no model, no network, no credentials. The runner exits 0 when
every selected scenario passes, 1 when one fails, 2 on a usage error.
"""
import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_EXAMPLES = HERE.parents[1] / "examples" / "contract"
TIMEOUT = 240
SHA = re.compile(r"^[0-9a-f]{40}$")
DIGEST = re.compile(r"^[0-9a-f]{64}$")


class Failure(AssertionError):
    pass


def check(condition, message):
    if not condition:
        raise Failure(message)


class Result:
    """One finished CLI call: its exit, raw streams and (when stdout is one JSON object) the parsed body."""

    def __init__(self, argv, code, out, err, path):
        self.argv, self.code, self.out, self.err, self.path = argv, code, out, err, path
        self.json = None
        try:
            body = json.loads(out)
            if isinstance(body, dict):
                self.json = body
        except ValueError:
            pass

    def __getitem__(self, key):
        check(self.json is not None, "stdout is not one JSON object: %r" % self.out[:200])
        return self.json[key]

    def get(self, key, default=None):
        return (self.json or {}).get(key, default)

    def brief(self):
        return "exit %s argv=%s\nstdout=%s\nstderr=%s" % (self.code, " ".join(self.argv[-8:]),
                                                           self.out[:600], self.err[:400])


class Harness:
    """Runs one scenario: temporary repo, temporary HOME, a private controller folder outside the repo."""

    def __init__(self, cli, examples, keep, log):
        self.cli, self.examples, self.keep, self.log = cli, Path(examples), keep, log
        self.root = Path(tempfile.mkdtemp(prefix="contract-")).resolve()
        self.home = self.root / "home"
        self.ctl = self.root / "controller"
        self.repo = self.root / "repo"
        for folder in (self.home, self.ctl, self.repo):
            folder.mkdir()
        self.env_extra = {}
        self.count = 0

    # ------------------------------------------------------------------ environment
    def env(self, **extra):
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("FLOW_", "CONTRACT_", "GIT_", "FEATURE_FLOW", "SKYWRIGHTS", "CLAUDE", "AGENTS"))}
        env.update(HOME=str(self.home), USERPROFILE=str(self.home), GIT_CONFIG_NOSYSTEM="1",
                   GIT_TERMINAL_PROMPT="0")
        env.update(self.env_extra)
        env.update(extra)
        return env

    @property
    def worker(self):
        return "fake:%s" % (self.examples / "worker.py")

    # ------------------------------------------------------------------ subprocess helpers
    def git(self, *args, check_exit=True):
        done = subprocess.run(["git"] + list(args), cwd=str(self.repo), env=self.env(), capture_output=True,
                              text=True, timeout=60)
        if check_exit and done.returncode != 0:
            raise Failure("git %s failed: %s" % (" ".join(args), done.stderr))
        return done.stdout.strip()

    def head(self):
        return self.git("rev-parse", "HEAD")

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-qm", message)

    def cli_run(self, *args, env=None, name=None, stdin=None):
        """Run the CLI in the repo. stdout and stderr go to files in the controller folder, like a CI step."""
        self.count += 1
        name = name or ("%02d-%s" % (self.count, args[0] if args else "cli"))
        out_path, err_path = self.ctl / (name + ".json"), self.ctl / (name + ".err")
        argv = list(self.cli) + [str(a) for a in args]
        with open(str(out_path), "wb") as out, open(str(err_path), "wb") as err:
            try:
                done = subprocess.run(argv, cwd=str(self.repo), env=self.env(**(env or {})), stdout=out,
                                      stderr=err, stdin=subprocess.DEVNULL if stdin is None else None,
                                      input=stdin, timeout=TIMEOUT)
                code = done.returncode
            except subprocess.TimeoutExpired:
                code = 124
        result = Result(argv, code, out_path.read_text(encoding="utf-8", errors="replace"),
                        err_path.read_text(encoding="utf-8", errors="replace"), out_path)
        if self.log:
            self.log.write(json.dumps(dict(argv=argv[len(self.cli):], exit=code, stdout=result.out[:4000],
                                           stderr=result.err[:2000])) + "\n")
            self.log.flush()
        return result

    def run(self, *args, env=None, name=None):
        """`run --ci` with the fake worker."""
        return self.cli_run("run", "--ci", "--launcher", self.worker, *args, env=env, name=name)

    # ------------------------------------------------------------------ repository fixtures
    def init_repo(self):
        self.git("init", "-q")
        self.git("config", "user.email", "contract@example.invalid")
        self.git("config", "user.name", "contract")
        self.git("config", "gc.auto", "0")
        self.git("config", "maintenance.auto", "false")
        self.git("checkout", "-q", "-b", "work")
        (self.repo / ".gitignore").write_text(".feature-flow/state/\n__pycache__/\n", encoding="utf-8")

    def python(self):
        return '"%s"' % sys.executable

    def planned_repo(self, plan):
        """A repo holding examples/contract/plans/<plan> as plans/<plan> plus the check script."""
        self.init_repo()
        shutil.copytree(str(self.examples / "plans" / plan), str(self.repo / "plans" / plan))
        shutil.copy(str(self.examples / "check.py"), str(self.repo / "check.py"))
        commands = self.repo / "plans" / plan / "commands.md"
        commands.write_text(commands.read_text(encoding="utf-8").replace("{python}", self.python()),
                            encoding="utf-8")
        self.commit("plan")
        return "plans/" + plan

    def quick_repo(self):
        self.init_repo()
        (self.repo / ".feature-flow").mkdir()
        shutil.copy(str(self.examples / "check.py"), str(self.repo / "check.py"))
        (self.repo / ".feature-flow" / "commands.md").write_text(
            "Test: %s check.py\nLint: echo lint\n" % self.python(), encoding="utf-8")
        self.commit("project defaults")

    # ------------------------------------------------------------------ common assertions
    def one_json(self, result, expect_exit):
        check(result.code == expect_exit, "expected exit %s\n%s" % (expect_exit, result.brief()))
        check(result.json is not None, "stdout must be exactly one JSON object\n%s" % result.brief())
        check(result.json.get("exit_code") == result.code,
              "JSON exit_code %r differs from the process exit %r" % (result.json.get("exit_code"), result.code))
        check(result.json.get("schema_version") == 1, "unexpected schema_version %r" % result.json.get("schema_version"))
        return result.json

    def state(self):
        return self.repo / ".feature-flow" / "state"

    def close(self):
        if not self.keep:
            shutil.rmtree(str(self.root), ignore_errors=True)


SCENARIOS = []


def scenario(name, slow=False):
    def register(fn):
        SCENARIOS.append((name, slow, fn))
        return fn
    return register
