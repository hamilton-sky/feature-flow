#!/usr/bin/env python3
"""Offline integration-contract runner for the Skywrights / Skywrights CLI.

It drives an executable ONLY through subprocess calls (argv, stdin, stdout, stderr, exit code, files in
the repository it creates). It never imports the engine, so the same file proves any build of the public
CLI: a venv's `skywrights`, `python -m skywrights`, or a later renamed executable.

usage: run_contract.py --cli "COMMAND [ARGS...]" [--examples DIR] [--only NAME[,NAME]] [--quick]
                       [--log-dir DIR] [--keep] [--list]

  --cli       the command that starts the CLI, split like a shell line, e.g.
              `/venv/bin/skywrights` or `/venv/bin/python -m skywrights`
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
TIMEOUT = 900  # seconds for one CLI call; a driver-backed run is the slow case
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

    def __contains__(self, key):
        return self.json is not None and key in self.json

    def get(self, key, default=None):
        return (self.json or {}).get(key, default)

    def brief(self):
        why = ""
        if isinstance(self.json, dict):  # the fields that say why a run stopped, which a cut stdout can lose
            why = "\nwhy=%s" % json.dumps({k: self.json.get(k) for k in ("status", "reason", "verification", "outcome")})[:1200]
        return "exit %s argv=%s%s\nstdout=%s\nstderr=%s" % (self.code, " ".join(self.argv[-8:]), why,
                                                             self.out[:600], self.err[:400])


class Harness:
    """Runs one scenario: temporary repo, temporary HOME, a private controller folder outside the repo."""

    def __init__(self, cli, examples, keep, log, env_pass=None, install=True):
        self.cli, self.examples, self.keep, self.log = cli, Path(examples), keep, log
        self.env_pass, self.install_wanted, self.installed = dict(env_pass or {}), install, False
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
        """A hermetic environment: nothing inherited except a minimal PATH, the temp HOME and what the
        caller passes with --env (the engine's own import path, if it needs one)."""
        env = dict(PATH=self.path_value(), HOME=str(self.home), USERPROFILE=str(self.home), TMPDIR=str(self.root),
                   GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0", LANG="C.UTF-8", NO_COLOR="1")
        # Windows needs these to start any shell or program; every real Windows session has them
        env.update({key: os.environ[key] for key in ("SystemRoot", "ComSpec", "PATHEXT") if key in os.environ})
        env.update(self.env_pass)
        env.update(self.env_extra)
        env.update(extra)
        return env

    def path_value(self):
        """git, the interpreter that runs the fake worker, and the system folders. No model CLI."""
        folders = []
        for exe in (shutil.which("git"), sys.executable):
            if exe and str(Path(exe).parent) not in folders:
                folders.append(str(Path(exe).parent))
        for system in ("/usr/bin", "/bin"):
            if system not in folders:
                folders.append(system)
        return os.pathsep.join(folders)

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
            self.log.write(json.dumps(dict(argv=argv[len(self.cli):], exit=code, stdout=result.out[:60000],
                                           stderr=result.err[:8000])) + "\n")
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
        (self.repo / ".gitignore").write_text(".skywrights/state/\n__pycache__/\n", encoding="utf-8")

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
        (self.repo / ".skywrights").mkdir()
        shutil.copy(str(self.examples / "check.py"), str(self.repo / "check.py"))
        (self.repo / ".skywrights" / "commands.md").write_text(
            "Test: %s check.py\nLint: echo lint\n" % self.python(), encoding="utf-8")
        self.commit("project defaults")

    # ------------------------------------------------------------------ common assertions
    def one_json(self, result, expect_exit):
        check(result.code == expect_exit, "expected exit %s\n%s" % (expect_exit, result.brief()))
        check(result.json is not None, "stdout must be exactly one JSON object\n%s" % result.brief())
        check(result.json.get("exit_code") == result.code,
              "JSON exit_code %r differs from the process exit %r" % (result.json.get("exit_code"), result.code))
        check(result.json.get("schema_version") == 1, "unexpected schema_version %r" % result.json.get("schema_version"))
        return result

    def state(self):
        return self.repo / ".skywrights" / "state"

    def close(self):
        if not self.keep:
            shutil.rmtree(str(self.root), ignore_errors=True)


class Context:
    """Creates the harnesses of one scenario and removes them afterwards."""

    def __init__(self, cli, examples, keep, log, env_pass, install):
        self.args = (cli, examples, keep, log, env_pass, install)
        self.made = []

    def harness(self, **worker_env):
        h = Harness(*self.args)
        h.env_extra["CONTRACT_WORKER_LOG"] = str(h.ctl / "worker-calls.log")
        h.env_extra.update(worker_env)
        self.made.append(h)
        return h

    def close(self):
        for h in self.made:
            h.close()


def worker_calls(h):
    path = h.ctl / "worker-calls.log"
    return path.read_text(encoding="utf-8").splitlines() if path.is_file() else []


def install_profile(h):
    """Preflight for planned work: the runner scripts the driver needs live under HOME (`install --user`).
    Returns False when the CLI has no install command (a self-contained engine)."""
    if h.installed or not h.install_wanted:
        return h.installed
    done = h.cli_run("install", "--user", name="00-install")
    check(done.code == 0, "install --user failed\n" + done.brief())
    check((h.home / ".skywrights" / "scripts" / "flow-trust.py").is_file(),
          "install --user did not place the runner scripts under HOME/.skywrights/scripts")
    h.installed = True
    return True


SCENARIOS = []


def scenario(name, slow=False):
    def register(fn):
        SCENARIOS.append((name, slow, fn))
        return fn
    return register


def quick_task(h, feature="greet", **kw):
    return h.run("--task", "edit greeting", "--feature", feature, "--route", "auto", "--scope", "notes/greeting.txt", **kw)


def publish_quick(h, run, revision=None, baseline=None, attempt=None, result=True, run_exit="0", extra=(), file="notes/greeting.txt"):
    argv = ["publish", run["feature"], "--delivery-id", run["delivery_id"], "--attempt", str(attempt or run["attempt"]),
            "--revision", revision or h.head(), "--baseline", baseline or run["base"], "--quick-file", file, *extra]
    if result:
        argv += ["--result", str(run.path), "--run-exit", run_exit]
    return h.cli_run(*argv)


def expect_verified(h, pub, run, strategy):
    check(pub.code == 0, "publish must exit 0\n" + pub.brief())
    check(pub.json is not None and pub.json.get("verified") is True, "publish stdout must be one JSON object with verified true\n" + pub.brief())
    check(pub.json["delivery_id"] == run["delivery_id"] and pub.json["attempt"] == run["attempt"] and
          pub.json["strategy"] == strategy, "publish receipt differs from the run\n" + pub.brief())
    check(pub.err.strip() == "", "a verified publish writes nothing to stderr: " + pub.err[:200])


def expect_refused(pub, code=12):
    check(pub.code == code, "publish must refuse with exit %s\n%s" % (code, pub.brief()))
    check(pub.out.strip() == "", "a refused publish must leave stdout empty (never verified:false)\n" + pub.brief())
    check(pub.err.strip() != "", "a refused publish explains itself on stderr")


# ====================================================================== scenarios: no driver
@scenario("preflight")
def preflight(ctx):
    h = ctx.harness()
    version = h.cli_run("--version")
    check(version.code == 0 and version.err == "", "--version must exit 0 with an empty stderr\n" + version.brief())
    match = re.match(r"^(\S+) (\d+\.\d+\.\d+\S*)\n?$", version.out)
    check(match, "--version must print '<name> <semver>' on one line: %r" % version.out)
    expected = os.environ.get("CONTRACT_EXPECT_VERSION")
    check(not expected or match.group(2) == expected, "version %s, expected %s" % (match.group(2), expected))
    check(shutil.which("git", path=h.path_value()), "git must be on PATH")
    wanted = {"run": ["--ci", "--task", "--plan", "--resume", "--feature", "--route", "--launcher", "--approve",
                      "--amend", "--dry-run", "--scope", "--assessment"],
              "publish": ["--delivery-id", "--attempt", "--revision", "--baseline", "--approval", "--ticket",
                          "--quick-file", "--result", "--run-exit"]}
    for command, flags in wanted.items():
        done = h.cli_run(command, "--help")
        check(done.code == 0, "%s --help must exit 0\n%s" % (command, done.brief()))
        missing = [flag for flag in flags if flag not in done.out]
        check(not missing, "%s --help lacks %s" % (command, missing))
    return "%s %s" % (match.group(1), match.group(2))


@scenario("preview-dry-run")
def preview(ctx):
    h = ctx.harness()
    plan = h.planned_repo("one-ticket")
    pre = h.one_json(h.run("--plan", plan, "--dry-run"), 0)
    check(pre["status"] == "preview" and pre["strategy"] == "planned" and pre["source"] == "plan", "planned preview shape: %r" % pre["status"])
    check(DIGEST.match(pre["approval_digest"]), "approval_digest must be 64 hex")
    check(pre["approved_scope"] == ["01"] and pre["reviewed_revision"] == h.head(), "scope or reviewed revision wrong")
    check(pre["execution_policy"]["launcher"] == h.worker and "limits" in pre["execution_policy"], "policy must show the launcher and limits")
    check(pre["obligations"]["checks"] and pre["agent_calls"] == 0, "obligations must list the checks; no agent may run")
    check(not h.state().exists(), "a preview must not write state")
    check(worker_calls(h) == [], "a preview must never start the worker")
    q = ctx.harness()
    q.quick_repo()
    pre = q.one_json(q.run("--task", "edit greeting", "--feature", "greet", "--route", "quick", "--scope",
                           "notes/greeting.txt", "--dry-run"), 0)
    check(pre["status"] == "preview" and pre["strategy"] == "direct" and pre["scope"] == ["notes/greeting.txt"], "quick preview shape")
    check(pre["base"] == q.head() and not q.state().exists() and worker_calls(q) == [], "quick preview wrote state or ran a worker")
    # difference: `--route auto` cannot be previewed without facts, because a preview never launches the scout
    auto = q.one_json(q.run("--task", "edit greeting", "--route", "auto", "--dry-run"), 12)
    check(auto["status"] == "planning_required", "auto route without facts is planning_required, got %r" % auto["status"])
    return "planned + quick previews are side-effect free"


@scenario("approval-required")
def approval(ctx):
    h = ctx.harness()
    plan = h.planned_repo("one-ticket")
    base = h.head()
    digest = h.one_json(h.run("--plan", plan, "--dry-run"), 0)["approval_digest"]
    got = h.one_json(h.run("--plan", plan), 10)
    check(got["status"] == "approval_required" and got["outcome"]["status"] == "approval_required", "status %r" % got["status"])
    check(got["approval_digest"] == digest, "the request and the preview must agree on the digest")
    check(got["feature_accepted"] is False and got["outcome"]["delivery_accepted"] is False, "an approval request accepts nothing")
    check(got["agent_calls"] == 0 and worker_calls(h) == [], "no worker may start before approval")
    check(re.match(r"^[0-9a-f]{32}$", got["delivery_id"]) and got["attempt"] == 1, "delivery_id/attempt: %r %r" % (got["delivery_id"], got["attempt"]))
    check("--approve" in got["next_action"]["action"] and got["next_action"]["owner"], "next_action must tell who approves what")
    check(got["approved_scope"] == ["01"] and got["reviewed_revision"] == base == got["outcome"]["revision"], "reviewed scope/revision")
    for key in ("execution_policy", "obligations", "plan", "model_policy"):
        check(key in got, "approval JSON lacks %s" % key)
    check(h.head() == base and h.git("status", "--porcelain") == "", "an approval request must leave the checkout untouched")
    reports = h.repo / got["reports"]
    check(all((reports / n).is_file() for n in ("outcome.json", "retro.json", "retro.md")), "per-attempt reports missing in %s" % reports)
    # repeating the request is another attempt of the same delivery, still waiting
    again = h.one_json(h.run("--plan", plan), 10)
    check(again["delivery_id"] == got["delivery_id"] and again["attempt"] == 2, "a repeated request advances the attempt")
    return "digest %s... attempt %s" % (digest[:8], again["attempt"])


@scenario("stale-digest")
def stale_digest(ctx):
    h = ctx.harness()
    plan = h.planned_repo("one-ticket")
    first = h.one_json(h.run("--plan", plan, "--dry-run"), 0)["approval_digest"]
    wrong = h.one_json(h.run("--plan", plan, "--approve", "0" * 64), 10)
    check(wrong["status"] == "approval_required" and wrong["approval_digest"] == first, "a wrong digest must be refused with the real one")
    check(wrong["agent_calls"] == 0 and worker_calls(h) == [], "a wrong digest must not start a worker")
    commands = h.repo / plan / "commands.md"
    commands.write_text(commands.read_text(encoding="utf-8") + "Lint: echo lint\n", encoding="utf-8")
    h.commit("change the reviewed commands")
    stale = h.one_json(h.run("--plan", plan, "--approve", first), 10)
    check(stale["status"] == "approval_required" and DIGEST.match(stale["approval_digest"]) and stale["approval_digest"] != first,
          "a changed plan must demand a fresh digest")
    check(stale["agent_calls"] == 0 and worker_calls(h) == [], "a stale digest must not start a worker")
    fresh = h.one_json(h.run("--plan", plan, "--dry-run"), 0)["approval_digest"]
    check(fresh == stale["approval_digest"], "the preview shows the digest that is now required")
    return "stale %s... -> fresh %s..." % (first[:8], fresh[:8])


@scenario("clarification-vs-approval")
def clarification(ctx):
    h = ctx.harness(CONTRACT_WORKER_MODE="ask")
    h.quick_repo()
    got = h.one_json(quick_task(h, "ask1"), 10)
    check(got["status"] == "clarification_required" and got["outcome"]["reason"] == "clarification_required", "status %r" % got["status"])
    check("approval_digest" not in got, "a clarification carries no approval digest")
    check(got["reason"] == "Which greeting should it be?" and got["consultations"] == ["user"], "the question must be in `reason`")
    check(got["next_action"]["action"] == got["reason"], "next_action.action repeats the question")
    p = ctx.harness()
    plan = p.planned_repo("one-ticket")
    ask = p.one_json(p.run("--plan", plan), 10)
    check(ask["status"] == "approval_required" and "approval_digest" in ask, "an approval has a digest")
    check(ask["status"] != got["status"], "a controller tells them apart by status")
    return "same exit 10, distinguished by status"


@scenario("quick-success-publish")
def quick_success(ctx):
    h = ctx.harness()
    h.quick_repo()
    base = h.head()
    run = h.one_json(quick_task(h), 0)
    check(run["status"] == "completed" and run["strategy"] == "direct" and run["selected_route"] == "quick", "run shape")
    check(run["outcome"]["scoped_success"] is True and run["outcome"]["verification"] == "passed" and
          run["outcome"]["status"] == "completed", "Quick must report scoped_success")
    check(run["scope"] == ["notes/greeting.txt"] and run["base"] == base and run["revision"] == h.head() == run["outcome"]["revision"], "scope/base/revision")
    check(h.head() != base and h.git("status", "--porcelain") == "", "the worker committed and the checkout is clean")
    check(run["attempt"] == 1 and re.match(r"^[0-9a-f]{32}$", run["delivery_id"]), "delivery id/attempt")
    check(run["verification"]["failed"] == 0 and run["verification"]["passed"] >= 1, "verification counts")
    check(run["agent_calls"] == run["direct_agent_calls"] == 2 and run["driver_agent_calls"] == 0, "scout+builder calls")
    reports = h.repo / run["reports"]
    check(sorted(p.name for p in reports.iterdir()) == ["outcome.json", "retro.json", "retro.md"], "Quick reports: %s" % sorted(p.name for p in reports.iterdir()))
    check(run.err == "", "stderr should be silent on success: %r" % run.err[:200])
    saved = json.loads((reports / "outcome.json").read_text(encoding="utf-8"))
    check(saved["outcome"] == run["outcome"] and saved["delivery_id"] == run["delivery_id"] and saved["attempt"] == 1, "outcome.json repeats the run outcome")
    pub = publish_quick(h, run)
    expect_verified(h, pub, run, "direct")
    again = publish_quick(h, run)
    check(again.out == pub.out and again.code == 0, "a repeated publication request is idempotent")
    # verify-only also succeeds WITHOUT the producer inputs: the stdout/exit cross-check is opt-in, so a
    # controller must always pass --result and --run-exit (the contract requires both)
    bare = publish_quick(h, run, result=False)
    check(bare.code == 0 and bare.out == pub.out, "publish without --result/--run-exit still verifies (opt-in cross-check)\n" + bare.brief())
    retro = h.cli_run("retro", "greet", "--strict", "--format", "json")
    check(retro.code == 0 and retro.json and retro.json["status"] == "completed" and retro.json["delivery_id"] == run["delivery_id"], "strict retro json\n" + retro.brief())
    check(retro.json["schema"] == 1 and retro.json["attempt"] == 1, "retro uses `schema`, not schema_version")
    md = h.cli_run("retro", "greet", "--format", "markdown")
    check(md.code == 0 and md.out.startswith("### ") and "| Status | completed |" in md.out, "markdown retro table\n" + md.out[:200])
    return "delivery %s... verified, publication repeated" % run["delivery_id"][:8]


@scenario("publish-refusals")
def publish_refusals(ctx):
    h = ctx.harness()
    h.quick_repo()
    run = h.one_json(quick_task(h), 0)
    good = run.out
    scratch = h.ctl / "scratch.json"

    def with_body(body, run_exit="0"):
        scratch.write_text(body if isinstance(body, str) else json.dumps(body), encoding="utf-8")
        return h.cli_run("publish", "greet", "--delivery-id", run["delivery_id"], "--attempt", "1", "--revision", h.head(),
                         "--baseline", run["base"], "--quick-file", "notes/greeting.txt", "--result", str(scratch),
                         "--run-exit", run_exit)

    expect_verified(h, with_body(good), run, "direct")
    for label, mutate in (("other delivery", lambda b: b.update(delivery_id="0" * 32)), ("other attempt", lambda b: b.update(attempt=9)),
                          ("status blocked", lambda b: b.update(status="blocked")), ("no outcome", lambda b: b.pop("outcome")),
                          ("exit_code 12 in body", lambda b: b.update(exit_code=12)), ("other revision", lambda b: b.update(revision="a" * 40)),
                          ("other scope", lambda b: b.update(scope=["other.txt"]))):
        changed = json.loads(good)
        mutate(changed)
        expect_refused(with_body(changed))
    for label, text in (("not json", "not json"), ("empty", ""), ("two objects", good + good), ("an array", "[]"), ("a string", '"ok"')):
        expect_refused(with_body(text))
    expect_refused(with_body(good, "12"))  # the producer failed, whatever its stdout claims
    expect_refused(with_body(good, "1"))
    expect_refused(h.cli_run("publish", "greet", "--delivery-id", run["delivery_id"], "--attempt", "1", "--revision", h.head(),
                            "--baseline", run["base"], "--quick-file", "notes/greeting.txt", "--result", str(h.ctl / "nonexistent.json"),
                            "--run-exit", "0"))
    # result and run-exit travel together; each alone is refused
    common = ["publish", "greet", "--delivery-id", run["delivery_id"], "--attempt", "1", "--revision", h.head(), "--baseline",
              run["base"], "--quick-file", "notes/greeting.txt"]
    expect_refused(h.cli_run(*common, "--run-exit", "0"))
    expect_refused(h.cli_run(*common, "--result", str(run.path)))
    # independent inputs must match the saved delivery
    swaps = {"--delivery-id": "f" * 32, "--attempt": "2", "--revision": "a" * 40, "--baseline": "b" * 40, "--quick-file": "other.txt"}
    for flag, value in swaps.items():
        argv = list(common)
        argv[argv.index(flag) + 1] = value
        expect_refused(h.cli_run(*argv, "--result", str(run.path), "--run-exit", "0"))
    expect_refused(h.cli_run(*common, "--quick-file", "extra.txt", "--result", str(run.path), "--run-exit", "0"))
    expect_refused(h.cli_run(*common[:-2], "--result", str(run.path), "--run-exit", "0"))  # no allowed file at all
    unsafe = h.cli_run("publish", "greet", "--delivery-id", run["delivery_id"], "--attempt", "1", "--revision", h.head(),
                       "--baseline", run["base"], "--quick-file", "notes/greeting.txt", "--result", str(run.path), "--run-exit", "abc")
    check(unsafe.code == 2 and unsafe.out == "", "a malformed --run-exit is a usage error (exit 2)\n" + unsafe.brief())
    # a dirty checkout is not a verified revision
    (h.repo / "stray.txt").write_text("uncommitted\n", encoding="utf-8")
    expect_refused(publish_quick(h, run))
    (h.repo / "stray.txt").unlink()
    expect_verified(h, publish_quick(h, run), run, "direct")
    return "%d refusals, all exit 12 with empty stdout" % (len(swaps) + 20)


@scenario("stale-receipt")
def stale_receipt(ctx):
    h = ctx.harness()
    h.quick_repo()
    run = h.one_json(quick_task(h), 0)
    old = h.head()
    expect_verified(h, publish_quick(h, run), run, "direct")
    (h.repo / "notes" / "greeting.txt").write_text("changed after verification\n", encoding="utf-8")
    h.commit("change after verification")
    expect_refused(publish_quick(h, run, revision=old))   # the revision is no longer the checkout
    expect_refused(publish_quick(h, run, revision=h.head()))  # the new revision was never verified
    retro = h.cli_run("retro", "greet", "--strict", "--format", "json")
    check(retro.code == 2 and retro.json and retro.json["status"] == "stale", "strict retro must call the receipt stale (exit 2)\n" + retro.brief())
    loose = h.cli_run("retro", "greet", "--format", "json")
    check(loose.code == 0 and loose.json["status"] == "stale", "non-strict retro keeps exit 0\n" + loose.brief())
    return "stale receipt refused; retro --strict exit 2"


@scenario("superseded-attempt")
def superseded(ctx):
    h = ctx.harness()
    h.quick_repo()
    one = h.one_json(quick_task(h), 0)
    expect_verified(h, publish_quick(h, one), one, "direct")
    two = h.one_json(quick_task(h), 0)
    check(two["delivery_id"] == one["delivery_id"] and two["attempt"] == 2, "a second request advances the attempt")
    check(two["base"] != one["base"], "the Quick baseline is per attempt: publish with the `base` of the attempt you verify")
    expect_refused(publish_quick(h, one))                      # attempt 1 is superseded
    expect_refused(publish_quick(h, one, baseline=one["base"], attempt=1))
    expect_refused(publish_quick(h, two, attempt=1))           # attempt 2's stdout under attempt 1
    expect_verified(h, publish_quick(h, two), two, "direct")
    expect_verified(h, publish_quick(h, two), two, "direct")
    return "attempt 1 refused after attempt 2; attempt 2 verified twice"


@scenario("missing-reports")
def missing_reports(ctx):
    h = ctx.harness()
    h.quick_repo()
    run = h.one_json(quick_task(h), 0)
    shutil.rmtree(str(h.repo / run["reports"]))
    check(not (h.repo / run["reports"]).exists(), "reports folder removed")
    expect_verified(h, publish_quick(h, run), run, "direct")        # the per-attempt files are informational
    retro = h.cli_run("retro", "greet", "--strict", "--format", "json")
    check(retro.code == 0 and retro.json["status"] == "completed", "retro reads the saved report, not the export folder\n" + retro.brief())
    (h.state() / "delivery-greet.json").unlink()                   # the private record is the authority
    expect_refused(publish_quick(h, run))
    none = h.cli_run("retro", "nosuch", "--strict", "--format", "json")
    check(none.code == 2 and none.out.strip() == "null", "an unknown feature: strict exit 2, stdout null\n" + none.brief())
    none = h.cli_run("retro", "nosuch", "--format", "json")
    check(none.code == 0 and none.out.strip() == "null" and none.err.strip(), "non-strict: exit 0, null, diagnostic on stderr\n" + none.brief())
    return "reports are informational; the delivery record is authoritative"


@scenario("quick-blocked-verification")
def quick_blocked(ctx):
    h = ctx.harness()
    h.quick_repo()
    (h.repo / ".skywrights" / "commands.md").write_text("Test: echo success\n", encoding="utf-8")  # no test evidence
    h.commit("a test command that proves nothing")
    base = h.head()
    run = h.one_json(quick_task(h, "blocked1"), 12)
    check(run["status"] == "blocked" and run["outcome"]["scoped_success"] is False and run["outcome"]["verification"] == "inconclusive",
          "echo is not test evidence: status %r" % run["status"])
    check(run["verification"]["inconclusive"] == 1 and run["reason"], "inconclusive verification must be reported")
    for code in ("12", "0"):   # neither the real exit nor a lying one verifies
        expect_refused(publish_quick(h, run, baseline=base, run_exit=code))
    retro = h.cli_run("retro", "blocked1", "--strict", "--format", "json")
    check(retro.code == 0 and retro.json["status"] == "blocked", "a readable blocked run exports with exit 0 (the export succeeded)\n" + retro.brief())
    check(retro.json["outcome"]["scoped_success"] is False, "retro must not call it accepted")
    return "blocked exit 12; publish refuses both producer exits"


@scenario("unknown-or-malformed")
def malformed(ctx):
    h = ctx.harness()
    h.quick_repo()

    def safe(result, expect_exit):
        check(result.code == expect_exit, "expected exit %s\n%s" % (expect_exit, result.brief()))
        if result.out.strip():
            check(result.json is not None and result.json.get("status") != "completed" and result.json.get("exit_code") == result.code,
                  "stdout must be one non-completed JSON object\n" + result.brief())

    safe(h.cli_run("frobnicate"), 2)
    safe(h.cli_run("run", "--ci"), 2)
    safe(h.cli_run("run", "--ci", "--task", "x", "--plan", "plans/x"), 2)
    safe(h.cli_run("run", "--ci", "--task", "x", "--resume", "x"), 2)
    safe(h.cli_run("run", "--ci", "--route", "nonsense", "--task", "x"), 2)
    safe(h.cli_run("publish"), 2)
    safe(h.run("--task", "x", "--feature", "a1", "--route", "quick", "--scope", "x.txt", "--approve", "zz"), 12)   # nothing to approve
    safe(h.cli_run("run", "--ci", "--launcher", "nope", "--task", "x", "--feature", "a2", "--route", "quick", "--scope", "x.txt"), 12)
    safe(h.cli_run("run", "--ci", "--launcher", "fake:" + str(h.ctl / "missing.py"), "--task", "x", "--feature", "a3", "--route", "auto"), 16)
    safe(h.run("--plan", "plans/none"), 12)
    safe(h.run("--resume", "nosuch"), 12)
    safe(h.cli_run("run", "--ci", "--task", "x", "--feature", "a4", "--route", "auto"), 12)   # no launcher, no facts
    return "every malformed request stops with a nonzero exit and never a completed status"


# ====================================================================== scenarios: driver-backed (slow)
def planned_publish(h, run, plan_feature, digest, base, tickets, revision=None, attempt=None, run_exit="0", result=True, approval=True):
    argv = ["publish", plan_feature, "--delivery-id", run["delivery_id"], "--attempt", str(attempt or run["attempt"]),
            "--revision", revision or h.head(), "--baseline", base]
    if approval:
        argv += ["--approval", digest]
    for ticket in tickets:
        argv += ["--ticket", ticket]
    if result:
        argv += ["--result", str(run.path), "--run-exit", run_exit]
    return h.cli_run(*argv)


@scenario("planned-two-story-handoff-resume", slow=True)
def planned_handoff(ctx):
    limit = ["--tickets-per-session", "2"]
    h = ctx.harness()
    install_profile(h)
    plan = h.planned_repo("two-story")
    base = h.head()
    pre = h.one_json(h.run("--plan", plan, "--dry-run", *limit), 0)
    digest = pre["approval_digest"]
    check(pre["approved_scope"] == ["01", "02", "03", "04"] and pre["obligations"]["tickets_per_session"] == 2, "the preview shows the session limit")
    first = h.one_json(h.run("--plan", plan, "--approve", digest, *limit), 15)
    check(first["status"] == "paused" and first["feature_accepted"] is False and first["outcome"]["delivery_accepted"] is False, "a handoff accepts nothing: %r" % first["status"])
    check(first["attempt"] == 1 and first["delivery_base"] == base and first["agent_calls"] > 0, "first attempt")
    check(first["next_action"]["action"], "a handoff names its next action")
    reports = h.repo / first["reports"]
    check(all((reports / n).is_file() for n in ("outcome.json", "retro.json", "retro.md", "status.json", "report.txt")), "handoff exports five files")
    # a paused delivery cannot be published
    expect_refused(planned_publish(h, first, "two-story", digest, base, ["01", "02", "03", "04"], run_exit="15"))
    doctor = h.cli_run("doctor", "two-story", "--portable")
    check(doctor.code == 0 and "delivery" in doctor.out, "doctor --portable must pass before a resume\n" + doctor.brief())
    final = h.one_json(h.run("--resume", "two-story", *limit), 0)
    check(final["status"] == "completed" and final["feature_accepted"] is True and final["outcome"]["delivery_accepted"] is True, "resume must complete")
    check(final["delivery_id"] == first["delivery_id"] and final["attempt"] == 2, "same delivery, attempt advances")
    check(final["outcome"]["revision"] == h.head() and final["agent_calls"] > 0, "outcome revision is the checkout")
    check(final["approved_scope"] == first["approved_scope"], "approved scope carried over")
    reports = h.repo / final["reports"]
    check(all((reports / n).is_file() for n in ("outcome.json", "retro.json", "retro.md")), "resume reports")
    retro = h.cli_run("retro", "two-story", "--strict", "--format", "json")
    check(retro.code == 0 and retro.json["status"] == "completed" and retro.json["feature_accepted"] is True and
          len(retro.json["attempts"]) >= 2 and retro.json["delivery_id"] == final["delivery_id"], "strict retro after resume\n" + retro.brief()[:600])
    check(h.cli_run("retro", "two-story", "--format", "markdown").code == 0, "markdown retro")
    tickets = ["01", "02", "03", "04"]
    pub = planned_publish(h, final, "two-story", digest, base, tickets)
    expect_verified(h, pub, final, "planned")
    expect_verified(h, planned_publish(h, final, "two-story", digest, base, tickets), final, "planned")   # repeated
    bare = planned_publish(h, final, "two-story", digest, base, tickets, result=False)   # opt-in cross-check
    check(bare.code == 0 and bare.out == pub.out, "planned publish without --result/--run-exit: exit %s\n%s" % (bare.code, bare.brief()))
    expect_refused(planned_publish(h, final, "two-story", digest, base, tickets[:3]))            # a ticket left out
    expect_refused(planned_publish(h, final, "two-story", digest, base, tickets + ["05"]))       # an unknown ticket
    expect_refused(planned_publish(h, final, "two-story", "1" * 64, base, tickets))              # another approval
    expect_refused(planned_publish(h, final, "two-story", digest, base, tickets, approval=False))
    expect_refused(planned_publish(h, final, "two-story", digest, "c" * 40, tickets))            # another baseline
    expect_refused(planned_publish(h, first, "two-story", digest, base, tickets, attempt=1, run_exit="15"))   # superseded pause
    (h.repo / "extra.txt").write_text("later work\n", encoding="utf-8")
    h.commit("work after the verified revision")
    expect_refused(planned_publish(h, final, "two-story", digest, base, tickets, revision=h.head()))   # stale receipt
    return "15 -> doctor 0 -> resume 0, delivery %s..." % final["delivery_id"][:8]


@scenario("planned-blocked-not-retried", slow=True)
def planned_blocked(ctx):
    env = {"CONTRACT_WORKER_MODE": "noop"}
    h = ctx.harness(**env)
    install_profile(h)
    plan = h.planned_repo("one-ticket")
    base = h.head()
    digest = h.one_json(h.run("--plan", plan, "--dry-run"), 0)["approval_digest"]
    run = h.one_json(h.run("--plan", plan, "--approve", digest), 12)
    check(run["status"] == "blocked" and run["feature_accepted"] is False and run["outcome"]["delivery_accepted"] is False, "blocked run: %r" % run["status"])
    check(run["terminal_reason"] == "blocked" and run["next_action"]["owner"], "blocked run names a next action")
    calls = len(worker_calls(h))
    again = h.one_json(h.run("--resume", "one-ticket"), 12)
    check(again["status"] == "blocked" and again["agent_calls"] == 0 and len(worker_calls(h)) == calls, "a blocked run is not retried")
    check(again["delivery_id"] == run["delivery_id"] and again["attempt"] == 2, "still the same delivery")
    for code in ("12", "0"):
        expect_refused(planned_publish(h, run, "one-ticket", digest, base, ["01"], run_exit=code))
    retro = h.cli_run("retro", "one-ticket", "--strict", "--format", "json")
    check(retro.code == 0 and retro.json["status"] == "blocked" and retro.json.get("feature_accepted") is not True, "blocked export is readable, not accepted\n" + retro.brief()[:500])
    return "blocked 12, resume 12 without a worker call, publish refused"


@scenario("task-draft-approve-complete", slow=True)
def task_draft(ctx):
    h = ctx.harness(CONTRACT_WORKER_ROUTE="feature")
    install_profile(h)
    h.quick_repo()
    base = h.head()
    ask = ("--task", "Build a note", "--feature", "draft1", "--route", "auto")
    first = h.one_json(h.run(*ask), 10)
    check(first["status"] == "approval_required" and first["selected_route"] == "feature", "a planless task drafts a plan and asks for approval")
    digest = first["approval_digest"]
    check(DIGEST.match(digest) and first["plan"].endswith("draft/draft1") and first["approved_scope"] == ["01"], "draft approval JSON")
    check(first["agent_calls"] > 0 and h.head() == base, "drafting used the worker and committed nothing")
    wrong = h.one_json(h.run(*ask, "--approve", "0" * 64), 10)
    check(wrong["status"] == "approval_required" and wrong["agent_calls"] == 0 and wrong["attempt"] == 2, "a wrong digest repeats the request")
    done = h.one_json(h.run(*ask, "--approve", digest), 0)
    check(done["status"] == "completed" and done["feature_accepted"] is True and done["outcome"]["delivery_accepted"] is True, "approved draft completes")
    check(done["delivery_id"] == first["delivery_id"] and done["outcome"]["revision"] == h.head(), "same delivery, current revision")
    expect_verified(h, planned_publish(h, done, "draft1", digest, base, ["01"]), done, "planned")
    return "draft -> approval_required -> approve -> completed -> verified"


@scenario("exit-codes-11-13-17", slow=True)
def other_exit_codes(ctx):
    """Exits the other scenarios cannot reach cheaply: 11 escalation, 13 usage limit, 17 external assignment.
    14 (time handoff, needs SKYWRIGHTS_DRIVE_MINUTES of wall clock) and 18 (an active worker) are not exercised."""
    q = ctx.harness()
    q.quick_repo()
    (q.repo / ".skywrights" / "commands.md").write_text("Test: %s check.py\nSensitive: billing/\n" % q.python(), encoding="utf-8")
    q.commit("protected path")
    esc = q.one_json(q.run("--task", "change", "--feature", "s1", "--route", "quick", "--scope", "billing/a"), 11)
    check(esc["status"] == "escalation_required" and esc["selected_route"] == "careful" and esc["agent_calls"] == 0, "escalation shape")
    check(esc["outcome"]["delivery_accepted"] is False and esc["next_action"]["owner"], "escalation names an owner")
    h = ctx.harness(CONTRACT_WORKER_MODE="limit")
    install_profile(h)
    plan = h.planned_repo("one-ticket")
    digest = h.one_json(h.run("--plan", plan, "--dry-run"), 0)["approval_digest"]
    limit = h.one_json(h.run("--plan", plan, "--approve", digest), 13)
    check(limit["status"] == "paused" and limit["feature_accepted"] is False and limit["outcome"]["status"] == "paused", "usage limit pauses")
    e = ctx.harness()
    install_profile(e)
    plan = e.planned_repo("one-ticket")
    ext = ("--launcher", "subagent", "--plan", plan)
    digest = e.one_json(e.cli_run("run", "--ci", *ext, "--dry-run"), 0)["approval_digest"]
    pending = e.one_json(e.cli_run("run", "--ci", *ext, "--approve", digest), 17)
    check(pending["terminal_reason"] == "dispatch_required" and pending["agent_calls"] == 0 and pending["next_action"]["owner"] == "runner", "external assignment")
    check((e.repo / pending["next_action"]["evidence"]).is_file(), "the assignment file named in next_action.evidence exists")
    return "11 escalation, 13 usage limit, 17 external assignment"


# ====================================================================== main
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--cli", help="command that starts the CLI, split like a shell line")
    parser.add_argument("--examples", default=str(DEFAULT_EXAMPLES))
    parser.add_argument("--only", default="")
    parser.add_argument("--quick", action="store_true", help="skip driver-backed (slow) scenarios")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--log-dir")
    parser.add_argument("--keep", action="store_true")
    parser.add_argument("--no-install", action="store_true", help="the engine needs no `install --user` step")
    parser.add_argument("--env", action="append", default=[], metavar="KEY=VALUE", help="extra environment for the CLI")
    args = parser.parse_args(argv)
    if args.list:
        for name, slow, _ in SCENARIOS:
            print("%s%s" % (name, "  (slow)" if slow else ""))
        return 0
    if not args.cli:
        parser.error("--cli is required")
    cli = shlex.split(args.cli)
    env_pass = {}
    for item in args.env:
        key, _, value = item.partition("=")
        if not key or not _:
            parser.error("--env wants KEY=VALUE")
        env_pass[key] = value
    wanted = [n for n in args.only.split(",") if n]
    unknown = [n for n in wanted if n not in [s[0] for s in SCENARIOS]]
    if unknown:
        parser.error("unknown scenario %s (see --list)" % ", ".join(unknown))
    log = None
    if args.log_dir:
        Path(args.log_dir).mkdir(parents=True, exist_ok=True)
        log = open(os.path.join(args.log_dir, "commands.jsonl"), "w", encoding="utf-8")
    rows, failed = [], 0
    for name, slow, fn in SCENARIOS:
        if (wanted and name not in wanted) or (args.quick and slow and not wanted):
            continue
        ctx = Context(cli, args.examples, args.keep, log, env_pass, not args.no_install)
        started, note = time.time(), ""
        try:
            note = fn(ctx) or ""
            verdict = "PASS"
        except Failure as exc:
            verdict, note = "FAIL", str(exc)
        except Exception:
            verdict, note = "ERROR", traceback.format_exc()
        finally:
            ctx.close()
        failed += verdict != "PASS"
        rows.append((name, verdict, time.time() - started, note))
        print("%-5s %-38s %6.1fs  %s" % (verdict, name, rows[-1][2], note.splitlines()[0] if verdict == "PASS" and note else ""), flush=True)
        if verdict != "PASS":
            print("      " + note.replace("\n", "\n      "), flush=True)
    print("\n%d scenario(s), %d passed, %d failed" % (len(rows), len(rows) - failed, failed))
    if args.log_dir:
        with open(os.path.join(args.log_dir, "summary.json"), "w", encoding="utf-8") as out:
            json.dump([dict(name=r[0], verdict=r[1], seconds=round(r[2], 1), note=r[3]) for r in rows], out, indent=1)
        log.close()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
