"""Synthetic, offline lifecycle scenarios shared by test_lifecycle_trace.py and tests/trace_capture.py.

Each scenario function runs the real engine once, through the public entry points (`python -m skywrights ...`
and scripts/flow.py), against a disposable git repository and a fake launcher (`fake:<script>`), and returns a
plain-data record. No network, no model provider, no real project. The record holds, per CLI call, the argv, exit
code, stdout and stderr; selected private state files; and the conductor event log. The tests assert on a record;
trace_capture.py normalizes and writes it, so a refactor can be diffed against a baseline.

This module is not a test file (no test_ prefix), so tests/shard.py does not collect it.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import helpers
from helpers import Repo

sys.path.insert(0, str(helpers.ROOT))

STATE = ".skywrights/state"
# Settings that would make a run depend on this machine: no health probe, no code-intelligence lookup.
PINNED = helpers.HERMETIC


class Scope:
    """Collects cleanups, so a scenario can use fixtures written for unittest (addCleanup) outside a TestCase."""

    def __init__(self):
        self.cleanups = []

    def addCleanup(self, function, *args, **kwargs):
        self.cleanups.append((function, args, kwargs))

    def close(self):
        while self.cleanups:
            function, args, kwargs = self.cleanups.pop()
            try:
                function(*args, **kwargs)
            except Exception:  # a failed cleanup never hides the result
                pass


class Record:
    """What one scenario did: ordered CLI steps, files read afterwards, and free-form facts."""

    def __init__(self, name):
        self.name = name
        self.steps = []
        self.files = {}
        self.facts = {}

    def step(self, name, argv, proc, cwd=None):
        item = dict(name=name, argv=[str(a) for a in argv], code=proc.returncode, stdout=proc.stdout,
                    stderr=proc.stderr, json=None)
        try:
            item["json"] = json.loads(proc.stdout)
        except ValueError:
            pass
        self.steps.append(item)
        return item

    def get(self, name):
        found = [s for s in self.steps if s["name"] == name]
        if len(found) != 1:
            raise KeyError("%s: %d steps named %s" % (self.name, len(found), name))
        return found[0]

    def snap(self, key, path):
        path = Path(path)
        if path.is_file():
            self.files[key] = path.read_text(encoding="utf-8")
        return self.files.get(key)

    def as_data(self):
        return dict(name=self.name, steps=self.steps, files=self.files, facts=self.facts)


def clean_env(**extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FLOW_", "SKYWRIGHTS_"))}
    env["PYTHONPATH"] = str(helpers.ROOT)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.update(extra)
    return helpers.pack(env)


def events(log_text):
    """The event names of a conductor log (`<time>,<n>,<EVENT> ...` lines), in order."""
    return [line.split(",", 2)[2].split()[0] for line in log_text.splitlines() if line.count(",") >= 2]


def skywrights(rec, name, cwd, env, *args, timeout=600, stdin=subprocess.DEVNULL):
    argv = [sys.executable, "-B", "-m", "skywrights", *args]
    proc = subprocess.run(argv, cwd=str(cwd), env=env, stdin=stdin, capture_output=True, text=True,
                          encoding="utf-8", timeout=timeout)
    return rec.step(name, list(args), proc)


GRAPH = ("import json, sys\nfrom pathlib import Path\nfrom skywrights.commands import delivery_report\n"
         "print(json.dumps(delivery_report.status(Path.cwd().resolve(), sys.argv[1])))")


def graph_status(rec, name, cwd, env, feature):
    """The ticket graph with the approved delivery's outstanding work, as the status export writes it."""
    proc = subprocess.run([sys.executable, "-B", "-c", GRAPH, feature], cwd=str(cwd), env=env,
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=600)
    return rec.step(name, [feature], proc)


def state_files(top):
    """Sorted relative paths of every file under .skywrights/state, as a stable inventory (no gate attempt logs)."""
    base = Path(top) / STATE
    found = []
    for path in sorted(base.rglob("*")):
        rel = path.relative_to(base).as_posix()
        if path.is_file() and "gate-attempts" not in rel:
            found.append(rel)
    return found


# ---------------------------------------------------------------------------------------------------------------
# Direct (no ticket plan) deliveries: Quick, Explore, escalation, blocking. A repo like test_run_entry's.
# ---------------------------------------------------------------------------------------------------------------

def direct_repo(scope, commands=None):
    import test_run_entry

    repo = Repo(local=False)
    scope.addCleanup(repo.close)
    root = repo.dir
    config = root / ".skywrights/commands.md"
    config.parent.mkdir()
    (root / "check.py").write_text("assert 1 + 1 == 2\nprint('TAP version 13\\nok 1\\n1..1')\n")
    config.write_text(commands or ('Test: "%s" check.py\nLint: echo lint\nSensitive: billing/\nShared: shared/\n'
                                   % sys.executable))
    (root / "agent.py").write_text(test_run_entry.FAKE)
    repo.commit("project defaults")
    return repo


def run_direct(rec, name, repo, *args, mode="--non-interactive", launcher="", env=None):
    env = clean_env(SKYWRIGHTS_LAUNCHER=launcher, SKYWRIGHTS_MODELS="", **(env or {}))
    return skywrights(rec, name, repo.dir, env, "run", *args, mode)


def direct_quick(scope):
    """A routed Quick edit end to end: routing evidence, persistence, exports, strict retro, receipt checks."""
    rec = Record("direct_quick")
    repo = direct_repo(scope)
    base = repo.head()
    rec.facts["base"] = base
    first = run_direct(rec, "run", repo, "--task", "edit button", "--launcher", "fake:agent.py", mode="--ci")
    result = first["json"]
    feature, delivery_id = result["feature"], result["delivery_id"]
    rec.facts.update(feature=feature, head=repo.head())
    env = clean_env()
    rec.snap("delivery", repo.dir / STATE / ("delivery-%s.json" % feature))
    rec.snap("routing", repo.dir / STATE / ("routing-%s.json" % feature))
    rec.snap("report", repo.dir / STATE / "reports" / (feature + ".json"))
    exports = repo.dir / result["reports"]
    for fname in ("outcome.json", "retro.json", "retro.md", "status.json", "report.txt"):
        rec.snap("export/" + fname, exports / fname)
    rec.facts["state_files"] = state_files(repo.dir)
    rec.facts["porcelain_after_run"] = repo.porcelain()
    skywrights(rec, "retro_json", repo.dir, env, "retro", feature, "--strict", "--format", "json")
    skywrights(rec, "retro_markdown", repo.dir, env, "retro", feature, "--format", "markdown")
    # receipt: verify-only publish (no --draft), with the exact allowed file list
    producer = Path(tempfile.mkdtemp(prefix="producer-"))
    scope.addCleanup(shutil.rmtree, str(producer), True)
    (producer / "stdout.json").write_text(first["stdout"], encoding="utf-8")
    def publish(revision=None, baseline=base, files=("ui/button label",), attempt=result["attempt"], extra=()):
        argv = ["publish", feature, "--delivery-id", delivery_id, "--attempt", str(attempt),
                "--revision", revision or rec.facts["head"], "--baseline", baseline]
        for name in files:
            argv += ["--quick-file", name]
        return argv + list(extra)

    skywrights(rec, "publish_ok", repo.dir, env, *publish())
    skywrights(rec, "publish_with_producer", repo.dir, env, *publish(extra=("--result", str(producer / "stdout.json"),
                                                                              "--run-exit", "0")))
    skywrights(rec, "publish_producer_exit_nonzero", repo.dir, env,
                 *publish(extra=("--result", str(producer / "stdout.json"), "--run-exit", "12")))
    skywrights(rec, "publish_wrong_file", repo.dir, env, *publish(files=("outside",)))
    skywrights(rec, "publish_wrong_attempt", repo.dir, env, *publish(attempt=2))
    skywrights(rec, "publish_wrong_baseline", repo.dir, env, *publish(baseline=rec.facts["head"]))
    # the work moves on after verification: the receipt and the retro both go stale
    (repo.dir / "ui/button label").write_text("changed after verification", encoding="utf-8")
    repo.commit("change after verification")
    rec.facts["head_after"] = repo.head()
    skywrights(rec, "publish_stale_revision", repo.dir, env, *publish())
    skywrights(rec, "publish_new_revision", repo.dir, env, *publish(revision=repo.head()))
    skywrights(rec, "retro_strict_stale", repo.dir, env, "retro", feature, "--strict", "--format", "json")
    return rec


def direct_quick_command_line(scope):
    """A direct Quick delivery whose project also declares a `Quick:` command: the command is a check, not routing."""
    rec = Record("direct_quick_command_line")
    commands = ('Quick: "%s" check.py\nTest: "%s" check.py\nLint: echo lint\n' % (sys.executable, sys.executable))
    repo = direct_repo(scope, commands)
    run_direct(rec, "run", repo, "--task", "edit button", "--launcher", "fake:agent.py", mode="--ci")
    rec.facts["commands"] = commands
    return rec


def direct_routes(scope):
    """Cheap entry decisions: explicit routes, escalations, blocks, clarification, no launcher."""
    rec = Record("direct_routes")
    repo = direct_repo(scope)
    for route in ("quick", "small", "fix", "feature", "careful", "explore"):
        run_direct(rec, "preview_" + route, repo, "--task", "do a thing", "--route", route, "--scope", "ui/x",
                   "--dry-run", mode="--ci")
    run_direct(rec, "quick_forced_on_sensitive", repo, "--task", "change", "--scope", "billing/a", "--route",
               "quick", "--dry-run", mode="--ci")
    run_direct(rec, "quick_forced_on_shared", repo, "--task", "change", "--scope", "shared/a", "--route",
               "quick", "--dry-run", mode="--ci")
    run_direct(rec, "no_launcher", repo, "--task", "unknown", mode="--ci")
    run_direct(rec, "ticket_intake", repo, "--ticket", "agent.py", "--route", "small", "--dry-run", mode="--ci")
    run_direct(rec, "two_inputs", repo, "--task", "x", "--plan", "plans/f", "--dry-run", mode="--ci")
    run_direct(rec, "no_input", repo, "--dry-run", mode="--ci")
    run_direct(rec, "resume_unknown_delivery", repo, "--resume", "never-started", mode="--ci")
    run_direct(rec, "explore_run", repo, "--task", "choose layout", "--route", "explore", mode="--ci")
    run_direct(rec, "scope_expansion", repo, "--task", "too large", "--launcher", "fake:agent.py", mode="--ci")
    return rec


def direct_pause_and_block(scope):
    """Direct runs that stop: preflight fails before any agent (12), the agent asks the user (10), a failing check
    blocks the Quick edit (12)."""
    rec = Record("direct_pause_and_block")
    repo = direct_repo(scope)
    config = repo.dir / ".skywrights/commands.md"
    original = config.read_text(encoding="utf-8")
    config.write_text('Test: echo ok\nPreflight: "%s" -c "raise SystemExit(7)"\n' % sys.executable)
    repo.commit("project readiness probe fails")
    failed = run_direct(rec, "preflight_failed", repo, "--task", "edit button", "--launcher", "fake:agent.py",
                        mode="--ci")
    rec.snap("preflight_report", repo.dir / STATE / "reports" / (failed["json"]["feature"] + ".json"))
    config.write_text(original)
    repo.commit("probe removed")
    run_direct(rec, "ask_user", repo, "--task", "decision", "--launcher", "fake:agent.py", mode="--ci")
    (repo.dir / "check.py").write_text("raise SystemExit(1)\n")
    repo.commit("failing check")
    run_direct(rec, "failing_check", repo, "--task", "edit button", "--launcher", "fake:agent.py", mode="--ci")
    return rec


# ---------------------------------------------------------------------------------------------------------------
# Planned deliveries: a committed plan (plans/f) run by the real driver with the fake launcher of test_drive.
# ---------------------------------------------------------------------------------------------------------------

T1, T2 = "plans/f/tasks/01-a.md", "plans/f/tasks/02-b.md"


def planned_fixture(scope, scenario=None, one_ticket=False, commands="", **env):
    """test_drive.Fixture with the machine-dependent settings pinned and scouts off (fewer fake launches)."""
    from test_drive import Fixture

    settings = dict(PINNED, scouts="off")
    settings.update(env)
    fx = Fixture(scope, scenario, **settings)
    if one_ticket:
        fx.repo.path(T2).unlink()
    if commands:
        config = fx.repo.path("plans/f/commands.md")
        config.write_text(config.read_text(encoding="utf-8") + commands, encoding="utf-8")
    if fx.repo.porcelain():
        fx.repo.commit("lifecycle fixture")
    return fx


def run_planned(rec, name, fx, *args, ci=True):
    mode = "--ci" if ci else "--non-interactive"
    return skywrights(rec, name, fx.repo.dir, fx.env(), "run", mode, "--launcher", fx.fake(), *args)


def roles(fx):
    """The agent roles the fake launcher was started as, in order."""
    return [call["agent"] for call in fx.calls()]


def snap_planned(rec, fx, label, feature="f"):
    """Private state after an attempt: delivery record, driver result, report, log events, exports of that attempt."""
    top = fx.repo.dir
    rec.snap(label + "/delivery", top / STATE / ("delivery-%s.json" % feature))
    rec.snap(label + "/result", top / STATE / ("result-%s.json" % feature))
    rec.snap(label + "/report", top / STATE / "reports" / (feature + ".json"))
    rec.facts[label + "/events"] = events(fx.repo.log())
    rec.facts[label + "/done_lines"] = [line.split(",", 2)[2] for line in fx.repo.log().splitlines()
                                       if line.count(",") >= 2 and line.split(",", 2)[2].split()[0] == "DONE"]
    rec.facts[label + "/roles"] = roles(fx)


def snap_exports(rec, fx, label, result):
    folder = fx.repo.dir / result["reports"]
    rec.facts[label + "/export_files"] = sorted(p.name for p in folder.iterdir())
    for fname in ("outcome.json", "retro.json", "retro.md", "status.json", "report.txt"):
        rec.snap("%s/export/%s" % (label, fname), folder / fname)


def producer_file(scope, rec, name):
    """Save a step's stdout outside the checkout (a publish job needs a clean tree); returns the path."""
    folder = Path(tempfile.mkdtemp(prefix="producer-"))
    scope.addCleanup(shutil.rmtree, str(folder), True)
    path = folder / (name + ".json")
    path.write_text(rec.get(name)["stdout"], encoding="utf-8")
    return str(path)


def publish_argv(result, digest, tickets=("01", "02"), revision=None, attempt=None, baseline=None, producer=None,
                 exit_code=None, approval=None):
    argv = ["publish", "f", "--delivery-id", result["delivery_id"], "--attempt", str(attempt or result["attempt"]),
            "--revision", revision or result["revision"], "--baseline", baseline or result["delivery_base"],
            "--approval", approval or digest]
    for ticket in tickets:
        argv += ["--ticket", ticket]
    if producer:
        argv += ["--result", producer, "--run-exit", str(exit_code if exit_code is not None else 0)]
    return argv


def planned_preview_and_approval(scope):
    """Plan inspection and exact approval: preview per mode, approval needed, a changed plan needs a new digest."""
    rec = Record("planned_preview_and_approval")
    fx = planned_fixture(scope)
    base_config = fx.repo.path("plans/f/commands.md").read_text(encoding="utf-8")
    top = fx.repo.dir
    run_planned(rec, "preview_legacy", fx, "--plan", "plans/f", "--dry-run")
    rec.facts["state_after_preview"] = (top / STATE).exists()
    run_planned(rec, "no_approval", fx, "--plan", "plans/f")
    digest = rec.get("preview_legacy")["json"]["approval_digest"]
    run_planned(rec, "wrong_digest", fx, "--plan", "plans/f", "--approve", "0" * 64)
    # the plan changes after review: a new digest, the old approval no longer authorizes the work
    ticket = fx.repo.path(T1)
    ticket.write_text(ticket.read_text(encoding="utf-8").replace("- x", "- x and y"), encoding="utf-8")
    fx.repo.commit("plan changed after review")
    run_planned(rec, "preview_changed", fx, "--plan", "plans/f", "--dry-run")
    run_planned(rec, "old_digest_after_change", fx, "--plan", "plans/f", "--approve", digest)
    rec.facts["agent_calls_before_approval"] = len(fx.calls())
    # a later plan edit that renames nothing but adds an open ticket needs the amendment flow, not the old digest
    config = fx.repo.path("plans/f/commands.md")
    for mode, extra in (("small", ""), ("feature", ""), ("careful", "Acceptance: echo ok\nAcceptance criteria: x\nGate: each\n"),
                        ("fix", ""), ("explore", "")):
        config.write_text(base_config + "\nMode: %s\n%s" % (mode, extra), encoding="utf-8")
        fx.repo.commit("mode " + mode)
        run_planned(rec, "preview_mode_" + mode, fx, "--plan", "plans/f", "--dry-run")
    # a Fix plan is one ticket and its ticket must be test-first
    fx.repo.path(T2).unlink()
    config.write_text(base_config + "\nMode: fix\n", encoding="utf-8")
    fx.repo.commit("one ticket, not test-first")
    run_planned(rec, "preview_fix_not_test_first", fx, "--plan", "plans/f", "--dry-run")
    check = "```check\n$ \"%s\" t.py\nexit 0\n```\n\n" % sys.executable
    ticket.write_text(ticket.read_text(encoding="utf-8").replace("Test first: no", "Test first: yes")
                      .replace("Type: task", "Type: fix").replace("## Answer", check + "## Answer"), encoding="utf-8")
    fx.repo.commit("a test-first fix ticket with a reproduction check")
    run_planned(rec, "preview_fix_test_first", fx, "--plan", "plans/f", "--dry-run")
    rec.facts["agent_calls_total"] = len(fx.calls())
    return rec


def planned_mode_run(scope, mode, extra="", name=None):
    """One approved single-ticket run under a mode (no stories), then every post-run check."""
    rec = Record(name or "planned_%s_run" % mode)
    fx = planned_fixture(scope, one_ticket=True, commands="\nMode: %s\n%s" % (mode, extra))
    top = fx.repo.dir
    env = clean_env()
    pre = run_planned(rec, "preview", fx, "--plan", "plans/f", "--dry-run")
    digest = pre["json"]["approval_digest"]
    first = run_planned(rec, "run", fx, "--plan", "plans/f", "--approve", digest)
    result = first["json"]
    snap_planned(rec, fx, "run")
    if result.get("reports"):
        snap_exports(rec, fx, "run", result)
    rec.facts["state_files"] = state_files(top)
    rec.facts["porcelain"] = fx.repo.porcelain()
    graph_status(rec, "status_graph", top, env, "f")
    skywrights(rec, "retro_json", top, env, "retro", "f", "--strict", "--format", "json")
    skywrights(rec, "retro_markdown", top, env, "retro", "f", "--format", "markdown")
    if result.get("status") == "completed":
        producer = producer_file(scope, rec, "run")
        revision = fx.repo.head()
        result = dict(result, revision=revision)
        skywrights(rec, "publish_ok", top, env, *publish_argv(result, digest, tickets=("01",)))
        skywrights(rec, "publish_with_producer", top, env,
                     *publish_argv(result, digest, tickets=("01",), producer=producer))
        skywrights(rec, "publish_wrong_approval", top, env,
                     *publish_argv(result, digest, tickets=("01",), approval="f" * 64))
        skywrights(rec, "publish_missing_ticket", top, env, *publish_argv(result, digest, tickets=("01", "02")))
        fx.repo.path("later.txt").write_text("after verification\n", encoding="utf-8")
        fx.repo.commit("work after verification")
        skywrights(rec, "publish_stale", top, env, *publish_argv(result, digest, tickets=("01",)))
        skywrights(rec, "retro_strict_stale", top, env, "retro", "f", "--strict", "--format", "json")
    return rec


def planned_small_run(scope):
    return planned_mode_run(scope, "small")


def planned_feature_run(scope):
    return planned_mode_run(scope, "feature")


def planned_careful_blocked(scope):
    """Careful needs acceptance tests first. A tester that writes none blocks before any build (checkpoint 7)."""
    return planned_mode_run(scope, "careful", "Acceptance: echo ok\nAcceptance criteria: x\nGate: each\n",
                            name="planned_careful_blocked")


def planned_pause_resume(scope):
    """Two dependent tickets (B blocked by A), one review rejection and bounded repair, a
    ticket-limit pause (exit 15), a resume that completes (exit 0) and a second resume that does no new work."""
    rec = Record("planned_pause_resume")
    fx = planned_fixture(scope, scenario={"review_fails": [1]}, tickets_per_session="1",
                         gate_inputs="[]")
    top = fx.repo.dir
    env = clean_env()
    digest = run_planned(rec, "preview", fx, "--plan", "plans/f", "--dry-run")["json"]["approval_digest"]
    rec.facts["calls_after_preview"] = len(fx.calls())
    a1 = run_planned(rec, "attempt1", fx, "--plan", "plans/f", "--approve", digest)
    snap_planned(rec, fx, "attempt1")
    snap_exports(rec, fx, "attempt1", a1["json"])
    rec.facts["tickets_after_1"] = {n: fx.read(p) for n, p in (("01", T1), ("02", T2))}
    graph_status(rec, "status_after_1", top, env, "f")
    skywrights(rec, "retro_after_1", top, env, "retro", "f", "--strict", "--format", "json")
    rec.facts["builders_after_1"] = fx.counts().get("ticket-builder", 0)
    a2 = run_planned(rec, "attempt2", fx, "--resume", "f")
    snap_planned(rec, fx, "attempt2")
    snap_exports(rec, fx, "attempt2", a2["json"])
    rec.facts["state_files"] = state_files(top)
    rec.facts["builders_after_2"] = fx.counts().get("ticket-builder", 0)
    graph_status(rec, "status_after_2", top, env, "f")
    skywrights(rec, "retro_after_2", top, env, "retro", "f", "--strict", "--format", "json")
    r2 = dict(a2["json"], revision=fx.repo.head())
    stdout1, stdout2 = producer_file(scope, rec, "attempt1"), producer_file(scope, rec, "attempt2")
    skywrights(rec, "publish_attempt2", top, env, *publish_argv(r2, digest, producer=stdout2))
    skywrights(rec, "publish_attempt1_paused_producer", top, env,
                 *publish_argv(r2, digest, attempt=1, producer=stdout1, exit_code=15))
    skywrights(rec, "publish_attempt2_with_attempt1_stdout", top, env,
                 *publish_argv(r2, digest, producer=stdout1))
    skywrights(rec, "publish_wrong_approval", top, env, *publish_argv(r2, digest, approval="e" * 64))
    skywrights(rec, "publish_missing_ticket", top, env, *publish_argv(r2, digest, tickets=("01",)))
    # a third attempt re-checks the finished delivery and starts no worker; it supersedes the attempt-2 receipt
    a3 = run_planned(rec, "attempt3", fx, "--resume", "f")
    snap_planned(rec, fx, "attempt3")
    rec.facts["builders_after_3"] = fx.counts().get("ticket-builder", 0)
    stdout3 = producer_file(scope, rec, "attempt3")
    r3 = dict(a3["json"], revision=fx.repo.head())
    skywrights(rec, "publish_attempt3", top, env, *publish_argv(r3, digest, producer=stdout3))
    skywrights(rec, "publish_superseded_attempt2", top, env, *publish_argv(r2, digest, producer=stdout2))
    fx.repo.path("later.txt").write_text("after verification\n", encoding="utf-8")
    fx.repo.commit("work after verification")
    skywrights(rec, "publish_stale_attempt3", top, env, *publish_argv(r3, digest, producer=stdout3))
    skywrights(rec, "retro_strict_stale", top, env, "retro", "f", "--strict", "--format", "json")
    return rec


# ---------------------------------------------------------------------------------------------------------------
# Stories. Engine seam (scripts/flow.py through the conductor, as test_story_drive does it) and CLI (run --plan).
# ---------------------------------------------------------------------------------------------------------------

class _Proc:
    def __init__(self, code, out):
        self.returncode, self.stdout, self.stderr = code, out, ""


def story_session(scope, spec, **env):
    """test_story_drive.StoryDrive, set up for `spec` ([(story or None, extra header lines)])."""
    import test_story_drive

    case = test_story_drive.StoryDrive("setup")
    scope.addCleanup(case.doCleanups)
    case.setup(spec, depths=(("s1", "light"), ("s2", "light")), **env)
    return case


def flow_call(rec, case, name, *args):
    code, out = case.flow(*args)
    rec.step(name, ["scripts/flow.py", "f", *args], _Proc(code, out))
    return code, out


def stories_engine(scope):
    """Two stories (s1: 01,02  s2: 03,04), B depends on A in each. The story is owned on one lane and claimed once.
    A builder stops mid story and a fresh builder takes ticket 02 over (with the handoff line of 01). The story
    review rejects, bounded repair rebuilds the reopened ticket, the ticket limit pauses (HANDOFF) and a new session
    resumes; only the engine resolves tickets and DONE is logged once."""
    rec = Record("stories_engine")
    case = story_session(scope, [("s1", []), ("s1", []), ("s2", []), ("s2", [])], tickets_per_session="3")
    rec.facts["start"] = list(case.start)
    flow_call(rec, case, "next_claim_s1", "next")
    rec.facts["story_lane_while_s1_claimed"] = {k: v for k, v in sorted(case.repo.state().items())
                                                if k.startswith("story_lane")}
    case.finish(1, handoff="A is done; B reads it")
    flow_call(rec, case, "next_ticket_2", "next")
    flow_call(rec, case, "next_ticket_2_second_builder", "next")  # the first builder stopped: a fresh one takes over
    flow_call(rec, case, "prompt_ticket_2", "prompt")
    case.finish(2)
    code, line = flow_call(rec, case, "next_story_review", "next")
    case.reply.write_text("not good enough\nREVIEW: FAIL\n", encoding="utf-8")
    flow_call(rec, case, "verdict_fail", "verdict", str(case.reply))
    flow_call(rec, case, "next_repair_build", "next")
    rec.facts["ticket_02_after_reject"] = case.repo.path(case.paths[2]).read_text(encoding="utf-8")
    case.finish(2)
    flow_call(rec, case, "next_story_review_2", "next")
    case.reply.write_text("fine\nREVIEW: PASS\n", encoding="utf-8")
    flow_call(rec, case, "verdict_pass", "verdict", str(case.reply))
    flow_call(rec, case, "next_pause", "next")
    flow_call(rec, case, "next_pause_again", "next")
    rec.facts["events_before_resume"] = case.events()
    state = case.repo.state()
    rec.facts["state_before_resume"] = {k: v for k, v in state.items() if k in ("done", "session_done", "phase")}
    code, out = case.repo.flow("start", **case.env)
    rec.step("start_new_session", ["scripts/flow.py", "f", "start"], _Proc(code, out.split()[0] if out else out))
    if code == 0:
        case.env["session"] = out.split()[1]
    for index in range(20):
        code, out = flow_call(rec, case, "resume_next_%d" % index, "next")
        word = out.split()[0] if out else ""
        if word == "BUILD":
            if "story_lane_while_s2_claimed" not in rec.facts:
                rec.facts["story_lane_while_s2_claimed"] = {k: v for k, v in sorted(case.repo.state().items())
                                                           if k.startswith("story_lane")}
            case.finish(int(out.split()[2]))
        elif word == "REVIEW":
            case.reply.write_text("fine\nREVIEW: PASS\n", encoding="utf-8")
            flow_call(rec, case, "resume_verdict_%d" % index, "verdict", str(case.reply))
        else:
            break
    at_done = case.events()
    rec.facts["at_completion"] = dict(done=at_done.count("DONE"), verified=at_done.count("TICKET-VERIFIED"),
                                      events=len(at_done))
    flow_call(rec, case, "next_after_done", "next")
    rec.facts["events"] = case.events()
    rec.facts["log"] = case.repo.log()
    rec.facts["tickets"] = {n: case.repo.path(p).read_text(encoding="utf-8") for n, p in case.paths.items()}
    rec.facts["porcelain"] = case.repo.porcelain()
    return rec


def story_builder_cannot_resolve(scope):
    """A builder that writes `resolved` on a claimed story ticket is refused; the engine alone verifies and resolves."""
    rec = Record("story_builder_cannot_resolve")
    case = story_session(scope, [("a", [])] * 2, chained=False)
    case.advance(1)
    flow_call(rec, case, "prompt", "prompt")
    case.repo.set_status(case.paths[1], "resolved")
    case.repo.commit("skip verification")
    flow_call(rec, case, "next_after_self_resolve", "next")
    rec.facts["events"] = case.events()
    return rec


def single_tickets_engine(scope):
    """Tickets without stories: no story claim, one ticket at a time in dependency order, then DONE."""
    rec = Record("single_tickets_engine")
    import test_story_drive

    case = test_story_drive.StoryDrive("setup")
    scope.addCleanup(case.doCleanups)
    case.setup([(None, []), (None, []), (None, [])], depths=())
    seen = case.drive()
    rec.facts["seen"] = seen
    rec.facts["events"] = case.events()
    rec.facts["log"] = case.repo.log()
    return rec


STORY_FAKE_PATCH = ('p.write_text(re.sub(r"(?m)^Status: .*$", "Status: resolved", p.read_text()))',
                    'p.write_text(re.sub(r"(?m)^Status: .*$", "Status: submitted" if "Status: claimed" in p.read_text() '
                    'else "Status: resolved", p.read_text()))')


def story_ticket(num, title, story, blocked):
    return ("# %s\n\nType: task\nStatus: open\nBlocked by: %s\nTest first: no\nStory: %s\nLevel: 2\n\nbody\n\n"
            "## Done when\n\n- x\n\n## Answer\n" % (title, blocked, story))


def stories_cli(scope):
    """The same shape through `skywrights run --plan`: two stories, B after A, one review rejection with repair,
    a ticket-limit pause (exit 15), resume to completion (exit 0)."""
    from test_drive import FAKE

    rec = Record("stories_cli")
    fx = planned_fixture(scope, scenario={"review_fails": [1]}, tickets_per_session="3", gate_inputs="[]",
                         commands="\nStory s1: light\nStory s2: light\nQuick: `\"%s\" t.py`\n" % sys.executable)
    old, new = STORY_FAKE_PATCH
    assert old in FAKE
    fx.script.write_text(FAKE.replace(old, new), encoding="utf-8")
    for rel in (T1, T2):
        fx.repo.path(rel).unlink()
    for num, title, story, blocked in ((1, "A1", "s1", "—"), (2, "B1", "s1", "01"), (3, "A2", "s2", "02"),
                                      (4, "B2", "s2", "03")):
        fx.repo.path("plans/f/tasks/%02d-t%d.md" % (num, num)).write_text(story_ticket(num, title, story, blocked),
                                                                          encoding="utf-8")
    fx.repo.commit("two stories")
    top = fx.repo.dir
    env = clean_env()
    digest = run_planned(rec, "preview", fx, "--plan", "plans/f", "--dry-run")["json"]["approval_digest"]
    a1 = run_planned(rec, "attempt1", fx, "--plan", "plans/f", "--approve", digest)
    snap_planned(rec, fx, "attempt1")
    graph_status(rec, "status_after_1", top, env, "f")
    rec.facts["tickets_after_1"] = {i: fx.read("plans/f/tasks/%02d-t%d.md" % (i, i)) for i in range(1, 5)}
    attempt = a1["json"]["attempt"]
    code = a1["code"]
    for index in range(2, 6):
        if code == 0:
            break
        step = run_planned(rec, "attempt%d" % index, fx, "--resume", "f")
        snap_planned(rec, fx, "attempt%d" % index)
        code = step["code"]
        attempt = index
    rec.facts["last_attempt"] = attempt
    graph_status(rec, "status_final", top, env, "f")
    skywrights(rec, "retro_final", top, env, "retro", "f", "--strict", "--format", "json")
    rec.facts["tickets_final"] = {i: fx.read("plans/f/tasks/%02d-t%d.md" % (i, i)) for i in range(1, 5)}
    last = rec.steps[[s["name"] for s in rec.steps].index("attempt%d" % attempt)]
    final = dict(last["json"], revision=fx.repo.head())
    all_tickets = ("01", "02", "03", "04")
    stdout = producer_file(scope, rec, "attempt%d" % attempt)
    skywrights(rec, "publish_final", top, env, *publish_argv(final, digest, tickets=all_tickets, producer=stdout))
    skywrights(rec, "publish_missing_ticket", top, env, *publish_argv(final, digest, tickets=all_tickets[:3]))
    skywrights(rec, "publish_paused_attempt1", top, env,
                 *publish_argv(final, digest, tickets=all_tickets, attempt=1,
                               producer=producer_file(scope, rec, "attempt1"), exit_code=15))
    return rec


def headless_planning(scope):
    """A task with no plan: scouts, planner, independent plan review, a draft needing approval (exit 10), then the
    exact digest builds the approved draft. Uses the PREPARE fake of test_run_planning."""
    from test_drive import FAKE, Fixture
    from test_run_planning import PREPARE

    rec = Record("headless_planning")
    settings = dict(PINNED)
    fx = Fixture(scope, None, **settings)
    shutil.rmtree(fx.repo.path("plans/f"))
    fx.repo.path(".skywrights/commands.md").write_text('Test: "%s" t.py\n' % sys.executable, encoding="utf-8")
    fx.script.write_text(PREPARE + FAKE, encoding="utf-8")
    fx.repo.commit("project without feature plans")
    env = fx.env()
    env.pop("invoke", None)

    def request(name, *extra):
        return skywrights(rec, name, fx.repo.dir, env, "run", "--task", "Build a widget", "--feature", "f",
                            "--launcher", fx.fake(), "--route", "feature", "--non-interactive", *extra)

    first = request("draft")
    rec.facts["planning_roles"] = [m["role"] for m in first["json"]["model_usage"]]
    rec.facts["plan_dir_after_draft"] = fx.repo.path("plans/f").exists()
    rec.snap("review_receipt", fx.repo.path(STATE + "/reviewed-f.json"))
    request("stale_digest", "--approve", "old")
    final = request("approved", "--approve", first["json"]["approval_digest"])
    snap_planned(rec, fx, "final")
    rec.facts["final_roles"] = roles(fx)
    skywrights(rec, "retro_json", fx.repo.dir, clean_env(), "retro", "f", "--strict", "--format", "json")
    rec.facts["final_status"] = final["json"]["status"]
    return rec


class _Host(unittest.TestCase):
    """A TestCase instance for helpers written for unittest (Session wants addCleanup and assertEqual)."""

    def runTest(self):
        pass


def engine_mode(scope, mode):
    """A whole session of one mode through scripts/flow.py (the golden-flow scenarios), to DONE. Evidence for the
    routes whose full delivery the fake CLI launcher cannot play: Fix, Explore (built as Feature) and Careful."""
    import test_golden
    import test_golden_flow as golden

    host = _Host()
    scope.addCleanup(host.doCleanups)
    scenario, plan, commands, spec, env = golden.SCENARIOS[mode]
    session = test_golden.Session(host, plan, commands="Mode: %s\n%s" % (mode, commands), spec=spec, **env)
    scenario(session)
    if mode == "careful":  # the golden scenario stops at the whole-round review; answer it
        session.verdict(test_golden.PASS)
        session.call("next")
    text = session.text()
    head, log = text.split(test_golden.LOG_MARK + "\n")
    log = log.split(test_golden.KEYS_MARK)[0]
    rec = Record("engine_" + mode)
    rec.facts["calls"] = [line[2:] for line in head.splitlines() if line.startswith("$ ")]
    rec.facts["events"] = [line.split(",", 1)[1].split()[0] for line in log.splitlines() if "," in line]
    rec.facts["last_answer"] = [line for line in head.splitlines() if line and not line.startswith(("#", "$"))][-1]
    rec.files["transcript"] = text
    return rec


def engine_fix(scope):
    return engine_mode(scope, "fix")


def engine_explore(scope):
    return engine_mode(scope, "explore")


def engine_small(scope):
    return engine_mode(scope, "small")


def engine_feature(scope):
    return engine_mode(scope, "feature")


def engine_careful(scope):
    return engine_mode(scope, "careful")


SCENARIOS = dict(
    direct_quick=direct_quick,
    direct_quick_command_line=direct_quick_command_line,
    direct_routes=direct_routes,
    direct_pause_and_block=direct_pause_and_block,
    planned_preview_and_approval=planned_preview_and_approval,
    planned_small_run=planned_small_run,
    planned_feature_run=planned_feature_run,
    planned_careful_blocked=planned_careful_blocked,
    planned_pause_resume=planned_pause_resume,
    stories_engine=stories_engine,
    story_builder_cannot_resolve=story_builder_cannot_resolve,
    single_tickets_engine=single_tickets_engine,
    stories_cli=stories_cli,
    headless_planning=headless_planning,
    engine_fix=engine_fix,
    engine_explore=engine_explore,
    engine_small=engine_small,
    engine_feature=engine_feature,
    engine_careful=engine_careful,
)

_CACHE = {}
_SCOPE = Scope()


def get(name):
    """The record of a scenario, running it once per process."""
    if name not in _CACHE:
        _CACHE[name] = SCENARIOS[name](_SCOPE)
    return _CACHE[name]


# slowest first, so a pool finishes about when the longest chain does (seconds on an idle machine, roughly)
WEIGHT = dict(planned_pause_resume=120, stories_cli=110, headless_planning=60, stories_engine=40,
              engine_careful=40, engine_feature=38, engine_small=23, engine_fix=16, engine_explore=16,
              planned_small_run=40, planned_feature_run=40, planned_careful_blocked=20, direct_quick=15,
              direct_routes=12, direct_pause_and_block=12, planned_preview_and_approval=10)


def prefetch(names=None, workers=4):
    """Run scenarios side by side (each in its own temp folders and processes) and cache their records.

    Scenarios share nothing, so running them in a small thread pool changes the wall time, not a record."""
    from concurrent.futures import ThreadPoolExecutor

    todo = sorted((n for n in (names or SCENARIOS) if n not in _CACHE), key=lambda n: -WEIGHT.get(n, 5))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for name, record in zip(todo, pool.map(lambda n: SCENARIOS[n](_SCOPE), todo)):
            _CACHE[name] = record


def close():
    _CACHE.clear()
    _SCOPE.close()
