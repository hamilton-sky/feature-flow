"""The state machine that tells an interactive session what to do next.

It sets the limits, retries and review rounds. It judges every phase from the repo, never from the
caller, and prints exactly one line per command.
"""

import contextlib
import os
import secrets
from pathlib import Path

from skywrights.plan import commands
from skywrights.conductor import codehash, completion
from skywrights.infra import envvars, git, state
from skywrights.conductor import budget as time_budget, guards, repair, reset as run_reset
from skywrights.conductor import paired, role_events
from skywrights.conductor.replies import SECOND
from skywrights.conductor.errors import NoPhase, Stop
from skywrights.conductor.guards import owner_hash  # the package exports it
from skywrights.conductor.phases import REGISTRY, specialty
from skywrights.conductor.planning import Planner, one_scout
from skywrights.conductor.policy.review import followups_only
from skywrights.conductor.replies import demote, prompt_files, section_after  # the package exports them
from skywrights.conductor.schedulers import BatchScheduler
from skywrights.conductor.settings import Settings, check_project_commands
from skywrights.conductor.store import RunState
from skywrights.conductor.workspace import Workspace


class Conductor(Workspace):
    """The facade of the CLI commands, and the main worktree's Workspace."""

    def __init__(self, feature, scripts):
        self.feature = feature
        self.scripts = Path(scripts)
        self.settings = settings = Settings.load(feature)
        self.root = settings.root
        self.plan = self.root / feature
        self.commands = commands.resolve(self.plan)
        if self.commands == commands.project().absolute():
            self.commands = commands.project()
        for name in ("profile", "max_retries", "max_rounds", "gate_timeout", "gate_on", "small_files",
                     "small_lines", "batch_size", "scouts_on", "relay", "invoke", "reviewers", "review"):
            setattr(self, name, getattr(settings, name))
        self.checks_ran = False
        top = git.toplevel()
        if top is None:
            raise Stop("not inside a git worktree")
        self.top = top.resolve()
        if commands.nested_project(self.top, self.plan):
            raise Stop("run from the repository root to use .skywrights/commands.md")
        try:
            folder = state.state_dir(top)
        except OSError as err:
            raise Stop("cannot write the flow state in %s: %s. this session must be allowed to write there"
                       % (top / state.STATE_DIR, err.strerror or err))
        self.draft_root = state.STATE_DIR / "draft"
        self.draft = self.draft_root / feature
        self.brief_file = state.STATE_DIR / ("brief-%s.md" % feature)
        self.brainstorm_file = state.STATE_DIR / ("brainstorm-%s.md" % feature)
        self.state_file = state.state_path(folder, feature)
        self.log_file = state.log_path(folder, feature)
        self.findings_file = state.file_path(folder, feature, "findings")
        state.read_bytes(self.findings_file, "findings")  # so a call that never touches it still reports it
        self.all = RunState.load(self.state_file)  # the whole run state
        if self.all.get("project_commands_sha"):
            self.check_project_commands()
        Workspace.__init__(self, self)  # the main worktree: the run's state view, no lane
        self.per_session = settings.session_limit(self.driver())  # an agent driver: no handoffs
        self.sched = None  # the scheduler, picked once per call by scheduler()

    def check_project_commands(self, cwd="."):
        check_project_commands(self, cwd)

    def driver(self):
        """Who drives the run: "agent" (an orchestrating agent, driver agent on start) or "person"."""
        return envvars.get("driver") or self.all.get("driver") or "person"

    # ---- the fast path: reviews deferred to one review of the whole feature --

    def fast(self):
        return self.all.get("fast") == "1"

    def deferred(self):
        """[(NN, base)] of the tickets that passed their checks in fast mode without a review of their own."""
        return [tuple(item.split(":", 1)) for item in self.all.get("deferred", "").split() if ":" in item]

    def fast_switch(self, value):
        """`fast on|off` between phases: level 1-2 tickets skip or get their own review (budget.fast_switch)."""
        return time_budget.fast_switch(self, value)

    def check_code(self, allowed=False, final=False):
        """Stop when the files the conductor runs from changed since the ticket was picked."""
        whole, each = self.flow_code()
        if whole == self.get("code_sha"):
            return
        if allowed:
            self.snapshot_code()
            return
        names = codehash.changed(codehash.load(self.get("code_files")), each)
        if final:
            raise Stop("flow code changed during the feature review of %s: %s. a reviewer must never change it"
                       % (self.feature, ", ".join(names)))
        raise Stop("flow code changed while building %s: %s. if you upgraded skywrights or changed its code, run `skywrights resume %s --dry-run` to see what it accepts, then on your yes `skywrights resume %s --accept-code`: it keeps the ticket where it is. if the builder changed it, undo that, or give the ticket a line: Floor: allow flow-edit"
                   % (self.ticket_name(), ", ".join(names), self.feature, self.feature))

    def handoff(self):
        """Release the owner; the user continues in a new session with the printed line."""
        return guards.handoff(self)

    def check_owner(self):
        """While a session owns the feature, every call must carry its token. Checked before any change."""
        guards.check_owner(self)

    # ---- the time budget: fast mode when over, then a re-plan the user says yes to --

    def num_all(self, key):
        return self.all.num(key)

    def budget_cmd(self, value=None):
        """`budget` reports; `budget <minutes>|+<minutes>|off` sets it between phases."""
        return time_budget.budget_cmd(self, value)

    def replan_prompt(self, mode=None, consulted=None):
        """The feature-planner's prompt to fold the open tickets into fewer, or to repair the plan (repair.py)."""
        return guards.replan_prompt(self, mode, consulted)

    def start(self):
        if not self.plan.is_dir():
            return self.emit("PLAN")
        if self.commands == commands.project():
            self.check_project_commands()
        completion.start(self)
        takeover, driver = guards.before_start(self)
        token = secrets.token_hex(8)
        if driver:
            self.all["driver"] = driver
        self.all["owner"] = owner_hash(token)
        self.all["lanes"] = ""  # the recorded state keys still list it
        self.all["session_done"] = 0
        guards.session_settings(self)
        self.save()
        self.log("TAKEOVER" if takeover else "START")
        guards.log_resumes(self)
        self.log("DRIVER-%s" % self.driver().upper())
        if self.profile:
            self.log("PROFILE-%s" % self.profile.upper())
        return "OK %s" % token

    def next(self):
        self.check_owner()
        guards.before_next(self)
        time_budget.tick(self)
        wide = self.run_wide()
        if wide is not None:
            if not self.plan.is_dir():
                raise Stop("no plan folder %s" % self.plan)
            line = guards.after_phase(self)
            if line is not None:
                return line
            run_reset.counters(self)  # a reset that kept the tester's phase has none
            return wide.judge(self).line
        self.scheduler().put_back()
        if not self.plan.is_dir():
            raise Stop("no plan folder %s" % self.plan)
        line = guards.after_phase(self) or guards.after_repair(self)
        if line is not None:
            return line
        if "limit" not in self.all:
            self.all["limit"] = self.run_limit()
            self.all.setdefault("runs", 0)
            self.all.setdefault("done", 0)
        phase = REGISTRY.get(self.get("phase"))
        if phase is not None:
            return phase.judge(self).line
        return self.scheduler().next()

    def scheduler(self):
        """The scheduler of this call, picked once: one ticket at a time (a batch when it may be)."""
        if self.sched is None:
            self.sched = BatchScheduler(self)
        return self.sched

    def run_wide(self):
        """The class of the run-wide phase (the tester, the feature review) pending, else None."""
        phase = REGISTRY.get(self.all.get("phase"))
        return None if phase is None or phase.ticket_scoped else phase

    def reset(self, num=None):
        """Put the feature back to a clean start: reopen a half-built ticket (or ticket num), commit that,
        and forget the run. The tickets stay the truth; only the conductor's note and counters go."""
        return run_reset.reset(self, num)

    def prompt(self, to_file=False):
        """The full prompt for the BUILD or REVIEW that `next` handed out (NoPhase when none is). to_file: in files,
        a `PROMPT-FILE <path> <sha256>` line each, so the session hands a subagent a path, not 20 KB of text."""
        self.check_owner()
        wide = self.run_wide()
        text = wide.prompt(self) if wide is not None else self.prompt_text()
        result = specialty.deliver(self, text, to_file=to_file)
        role_events.assigned(self, len(text.split("\n%s\n" % SECOND)))
        return result

    def consult_prompt(self, role, question_file):
        """A consultant's prompt for the planner's question: before the plan exists, or during a repair of it."""
        ask = repair.consult_prompt if self.plan.is_dir() else lambda c, *a: Planner(c).consult_prompt(*a)
        return ask(self, role, question_file)

    def brainstorm_prompt(self, helper, question_file):
        """A brainstorm helper's prompt. The script counts the helpers per brainstorm and refuses past the limit."""
        return Planner(self).brainstorm_prompt(helper, question_file)

    # ---- scouts: cheap read only helpers the session spawns before a role starts --

    def scouts(self):
        """`SCOUT <k> <agent> <reply file>` lines for the phase handed out last, or NONE. Clears old replies."""
        self.check_owner()
        return self.list_scouts()

    def scout_prompt(self, k):
        """The whole prompt of scout k for the phase handed out last."""
        self.check_owner()
        if self.get("scout_key") != self.phase_key():
            raise NoPhase("run scouts first: no scouts are listed for the phase pending for %s" % self.feature)
        return one_scout(self, self.scout_questions(), k, self.prompts_top, self)

    def plan_scouts(self, brief):
        """The scouts before planning: saves the brief and lists `SCOUT` lines as `scouts` does."""
        return Planner(self).plan_scouts(brief)

    def plan_scout_prompt(self, k):
        return Planner(self).plan_scout_prompt(k)

    def verdict(self, reply):
        """Record the reviewer's reply. Exit 2 (NoPhase) unless a review is pending."""
        self.check_owner()
        reply = Path(reply).resolve()
        wide = REGISTRY.get(self.all.get("phase"))
        if wide is not None and not wide.ticket_scoped:
            paired.reject_outside_review(self, reply)
            if wide.takes_verdict:
                self.all["findings_for"] = ""
            return wide.record(self, reply)
        paired.reject_outside_review(self, reply)
        return self.pending().record(self, reply)

    # ---- planning: stateless, the brief and the draft are all there is --

    def plan_prompt(self, brief, findings=None):
        """The feature-planner's prompt. Saves the brief; a first round (no findings) starts an empty draft."""
        return Planner(self).plan_prompt(brief, findings)

    def plan_review_prompt(self):
        """The plan-reviewer's prompt: the saved brief and the draft, nothing from the planner."""
        return Planner(self).plan_review_prompt()

    def plan_accept(self):
        """Copy a draft that passes the check into the plan folder. Never overwrites, never commits."""
        return Planner(self).plan_accept()
