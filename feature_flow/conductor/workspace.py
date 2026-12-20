"""The Workspace a phase works in: the main worktree, lane k, or the integration worktree that `integrate`
merges in. It holds the folder, the state view (the run's keys plain, a lane's keys as `L<k>.<key>`), the lane
number (0 outside lanes) and the repo top, and the per-ticket steps that read them. Phases, schedulers, guards
and build checks read the state, the lane and the lane word from the Workspace they are handed.

The Conductor is the main worktree's Workspace: one ticket at a time, the run-wide phases and the facade's own
commands work on it. A lane's or the integration worktree's Workspace is its own object over the Conductor:
what it does not hold itself (the settings, the paths, the scheduler, the whole run state) comes from there.
"""

import contextlib
import os
from pathlib import Path

from feature_flow.infra import redaction
from feature_flow.conductor import codehash, codeintel, levelcalc, role_events, scouts, stories
from feature_flow.verify import checks, proof
from feature_flow.plan import tickets
from feature_flow.infra import git, state
from feature_flow.conductor import budget as time_budget
from feature_flow.conductor.errors import NoPhase, Stop
from feature_flow.conductor.phases import REGISTRY, Phase
from feature_flow.conductor.phases.build import Build
from feature_flow.conductor.policy import engineering, limits
from feature_flow.conductor.policy.levels import CONVERT
from feature_flow.conductor.policy.review import FINDING, FULL_ROUNDS
from feature_flow.conductor.store import NOTE_SEP, TicketState

MAIN, LANE, INTEGRATION = "main", "lane", "integration"


class Workspace:
    folder = None  # the folder git, the checks and relative paths work in; None: the working folder

    def __init__(self, c, kind=MAIN, lane=0, folder=None):
        self.c = c
        self.kind = kind
        self.lane = lane  # 0 outside lanes
        self.top = c.top  # the main worktree's top
        self.folder = Path(folder) if folder is not None else None  # None: the working folder, never changed
        self.st = TicketState(c.all, lane)  # the run's keys plain, a lane's as L<k>.<key>
        # where prompts look for an install's .feature-flow/: as before, the working folder in the main worktree,
        # the main worktree's top elsewhere, so the guides and roles are never a lane's copies
        self.prompts_top = "." if kind == MAIN else str(c.top)

    def __getattr__(self, name):
        """What a lane's or the integration Workspace does not hold itself comes from the Conductor."""
        c = self.__dict__.get("c")
        if c is None or c is self:
            raise AttributeError(name)
        return getattr(c, name)

    @contextlib.contextmanager
    def entered(self):
        """Work in this Workspace. The working folder never changes: every helper gets cwd=self.folder, and a
        relative ticket or plan path is read and written through at()."""
        if self.folder is not None and self.all.get("project_commands_sha"):
            self.c.check_project_commands(self.folder)
        yield self

    def at(self, path):
        """path, relative to this Workspace's folder, for a file read or write; unchanged without a folder."""
        path = Path(path)
        return path if self.folder is None or path.is_absolute() else self.folder / path

    # ---- the state view ------------------------------------------------

    def get(self, key, default=""):
        return self.st.get(key, default)

    def num(self, key):
        return self.st.num(key)

    def save(self):
        self.all.save()

    def log(self, event):
        state.log(self.log_file, self.get("num"), event)

    def emit(self, line):
        event = line.split(" ", 1)[0]
        if event == "DONE" and (revision := git.commit_sha("HEAD", cwd=self.folder)):
            event += " " + revision
        self.log(event)
        return line

    def ticket(self):
        return self.get("ticket")

    def ticket_name(self):
        return tickets.name(self.ticket())

    def lane_word(self):
        return " %d" % self.lane if self.lane else ""

    def scout_slot(self):
        return "L%d" % self.lane if self.lane else ""

    def count_run(self):
        runs = self.num("runs") + 1
        limit = self.num("limit")
        if runs > limit:
            raise Stop("run limit of %d phases reached, stopping" % limit)
        self.st["runs"] = runs

    def run_limit(self):
        result = checks.flow_status(self.scripts, self.feature, "--counts", cwd=self.folder)
        total = 0
        for word in result.out.split():
            if word.startswith("total="):
                total = int(word[len("total="):])
        return total * 3 * self.max_retries * (self.max_rounds + 1) + 1

    def checkpointing(self):
        """True when the plan's `Gate:` is `batch N` or `end` with the gate on: each ticket gets only the cheap
        checks (Quick, the floor guard, the footprint, test first), and the full gate, the Done when checks and one
        review of the tickets since the last checkpoint run every N tickets (conductor.checkpoint)."""
        return bool(self.gate_on) and (self.settings.gate_every != 1 or stories.active(self))

    def has_quick(self):
        """True when commands.md has a usable Quick command."""
        value = tickets.commands_value(self.at(self.commands), "Quick")
        return bool(value) and not value.startswith("<")

    def gate_quick(self):
        """True when this ticket's gate may run Quick in place of Test."""
        if os.environ.get("FLOW_GATE_FULL") == "1":
            return False
        if not tickets.commands_value(self.at(self.commands), "Quick"):
            return False
        if self.per_session > 0 and self.all.num("session_done") + 1 >= self.per_session:  # the run's count
            return False
        counts = {}
        for word in checks.flow_status(self.scripts, self.feature, "--counts", cwd=self.folder).out.split():
            key, _, value = word.partition("=")
            if value.isdigit():
                counts[key] = int(value)
        return sum(counts.get(k, 0) for k in ("open", "claimed", "waiting", "unknown")) > 0

    # ---- the pending phase ---------------------------------------------

    def pending(self):
        """The class of the phase pending in this view of the state: Phase, whose defaults do nothing, for none."""
        return REGISTRY.get(self.get("phase"), Phase)

    def prompt_text(self):
        phase = self.pending()
        if not phase.lane_scoped:
            raise NoPhase("no BUILD or REVIEW is pending for %s" % self.feature)
        return phase.prompt(self)

    def phase_key(self):
        """Names the phase handed out last, so scout replies saved for one phase never reach another."""
        return self.pending().key(self)

    def scout_questions(self):
        """[(agent, role, question)] for the phase handed out last: a build's first attempt above level 1 (or with
        no level), a level 3 ticket's first review, and the first round of the feature review, cut to the scout
        levels: none at off, the first one of each kind at light."""
        return scouts.by_level(self.pending().scout_questions(self), self.settings.scout_code,
                               self.settings.scout_web)

    def list_scouts(self):
        """`SCOUT <k> <agent> <reply file>` lines for the phase handed out last, or NONE. Clears old replies."""
        if self.get("phase") not in REGISTRY:
            raise NoPhase("no BUILD or REVIEW is pending for %s" % self.feature)
        found = self.scout_questions()  # the tester's raises NoPhase: it gets no scouts
        folder = self.state_file.parent
        scouts.clear(folder, self.feature, self.scout_slot())
        self.st["scout_key"] = self.phase_key()
        self.st["scout_n"] = len(found)
        self.save()
        if found:
            self.log("SCOUTS-%d" % len(found))
        return scouts.listing(folder, self.feature, self.scout_slot(), found)

    def show_head(self, path):
        """path's text at HEAD of the main worktree, or "" when it is not there."""
        try:
            return git.show_text("HEAD:%s" % Path(path).as_posix())
        except RuntimeError:
            return ""

    def scout_findings(self):
        """The scout replies saved for the phase handed out last, as a section for its prompt, or ""."""
        if self.get("scout_key") != self.phase_key():
            return ""
        text = scouts.section(self.state_file.parent, self.feature, self.scout_slot(), self.num("scout_n"),
                              on_reply=lambda k: role_events.scout(self, k, returned=True))
        codeintel.keep_lines(state.file_path(self.state_file.parent, self.feature, "codeintel"), self.phase_key(), text)
        return text

    # ---- the ticket's outcome ------------------------------------------

    def round_cap(self):
        """The send-back rounds this ticket may have: 1 at level 1, else FLOW_MAX_REVIEW_ROUNDS."""
        return limits.round_cap(self.num("level"), self.max_rounds)

    def send_back(self, source, findings, kind="review"):
        """Write the findings into the ticket, reopen it, commit, and build again. kind is review or check: each
        has its own count of rounds (policy.limits.cap_of), and `round` counts both."""
        key = "check_rounds" if kind == "check" else "review_rounds"
        used = self.num(key) + 1
        cap = limits.cap_of(kind, self.num("level"), self.max_rounds)
        if used > cap:
            # Standalone builders mark their work resolved before checks. A terminal
            # rejection must not leave a completed prerequisite in the ticket graph.
            path = self.at(self.ticket())
            if tickets.status(path) in tickets.DONE:
                if not git.tracked_clean(cwd=self.folder):
                    raise Stop("cannot reopen rejected ticket with pending tracked edits")
                tickets.set_open(path)
                if not git.commit_file(self.ticket(), "chore(%s): reopen %s at %s limit"
                                       % (self.feature, self.get("num"), kind), cwd=self.folder):
                    raise Stop("cannot commit reopened ticket at the %s limit" % kind)
                if self.get("phase") == "review":
                    self.st["review_sha"] = git.head(cwd=self.folder)
                    self.st["verdict"] = "fail"
                    self.save()
            if self.lane and kind == "review" and self.get("phase") == "review":
                # Another lane may overwrite the run-wide findings before the operator can inspect them.
                path = self.state_file.with_name(self.state_file.name + ".lane-%d.findings" % self.lane)
                state.write_text(path, findings)
                self.st.update({"review_blocked": "1", "verdict": "fail"})
                self.save()
                self.log("LANE-BLOCKED %d review limit" % self.lane)
                return None  # the scheduler can still dispatch unrelated work
            level = self.num("level")
            raise Stop("%s still fails the %s after %d round(s)%s" % (
                self.ticket_name(), source, cap,
                " at level %d. the user decides what happens next" % level if level else ""))
        round_no = self.num("round") + 1
        self.st[key] = used
        self.st["round"] = round_no
        self.st["due_minors"] = ""  # the next round's reviews list them again if they are still there
        tickets.append_findings(self.at(self.ticket()), round_no, source, findings)
        tickets.set_open(self.at(self.ticket()))
        if not git.commit_file(self.ticket(), "chore(%s): %s review findings, round %d"
                               % (self.feature, self.get("num"), round_no), cwd=self.folder):
            raise Stop("cannot commit the %s findings to %s. this session must be allowed to run git commit"
                       % (source, self.ticket_name()))
        self.st["attempt"] = 0
        self.st["review_attempt"] = 0
        self.st["review_pass"] = "spec"
        if kind == "check" and used == 2:
            from feature_flow.conductor.phases.ask import Ask
            line = Ask.diagnose(self, source)
            if line:
                return line
        return Build.hand_out(self)

    def add_due(self, key, items):
        """Remember follow-ups for when the ticket passes: tab separated in the state, one per item."""
        items = [" ".join(item.split()) for item in items if item.strip()]
        self.st[key] = NOTE_SEP.join(dict.fromkeys([n for n in self.get(key).split(NOTE_SEP) if n] + items))

    def write_due(self, title):
        """Write the follow-ups remembered for this ticket (or the feature review) and forget them."""
        items = [n for key in ("due_checks", "due_minors") for n in self.get(key).split(NOTE_SEP) if n]
        deferred = ["%(summary)s - %(reason)s" % r for r in engineering.saved(self.all) if r["action"] == "defer"]
        if deferred:
            path = self.at(self.plan / "followups.md")
            existing = set(path.read_text(encoding="utf-8").splitlines()) if path.is_file() else set()
            items.extend(item for item in dict.fromkeys(deferred) if "- " + item not in existing)
        self.st["due_checks"] = self.st["due_minors"] = ""
        if items:
            self.write_followups(title, items, "chore(%s): %s follow-ups" % (self.feature, self.get("num")))
            self.log("FOLLOWUPS %d" % len(items))

    def write_followups(self, title, items, message):
        """Append items under a heading of the plan's followups.md and commit it."""
        path = self.plan / "followups.md"
        text = "" if self.at(path).is_file() else (
            "# Follow-ups: %s\n\nWhat the run left for later: minor findings of passing reviews, the findings a "
            "level 2 ticket passed with after %d review rounds, and Done when checks this host could not pass. "
            "Each is a candidate for a cleanup ticket.\n" % (self.feature, FULL_ROUNDS))
        text += "\n## %s\n\n%s\n" % (title, "\n".join("- " + item for item in items))
        with open(str(self.at(path)), "a", encoding="utf-8") as handle:
            handle.write(redaction.diagnostic(text))
        if not git.commit_file(path, message, cwd=self.folder):
            raise Stop("cannot commit %s. this session must be allowed to run git commit" % path.as_posix())

    def pass_ticket(self):
        self.write_due("%s (left for later)" % self.ticket_name())
        if self.round_review and not self.get("deferring"):  # the whole round is reviewed once more at the end
            items = [i for i in self.all.get("reviewed", "").split() if not i.startswith(self.get("num") + ":")]
            self.all["reviewed"] = " ".join(items + ["%s:%s" % (self.get("num"), self.get("base"))])
        time_budget.note_slowest(self)
        return self.scheduler().on_passed(self)

    def pass_with_followups(self, source, findings):
        """A level 2 ticket past its full rounds whose review found no blocker: append the findings to the
        plan's followups.md, commit it, and pass the ticket."""
        found = [line.strip() for line in findings.splitlines() if FINDING.match(line)]
        self.write_followups("%s (round %d, %s)" % (self.ticket_name(), self.num("round") + 1, source), found,
                             "chore(%s): %s follow-ups from the %s" % (self.feature, self.get("num"), source))
        self.st["followups"] = self.num("followups") + 1
        self.log("PASS-FOLLOWUPS")
        return self.pass_ticket()

    def record_deferred(self):
        """Record the latest base once per ticket, including when passing several tickets in a batch."""
        items = [i for i in self.all.get("deferred", "").split() if not i.startswith(self.get("num") + ":")]
        self.all["deferred"] = " ".join(items + ["%s:%s" % (self.get("num"), self.get("base"))])
        self.log("REVIEW-DEFERRED")

    def defer_review(self):
        """Pass this ticket now and have the feature review cover it later."""
        self.record_deferred()
        self.st["deferring"] = "1"
        try:
            return self.pass_ticket()
        finally:
            self.st["deferring"] = ""

    # ---- the code snapshot, the level and the ticket at base -------------

    def flow_code(self):
        """codehash's fingerprint of the flow code, read from the working folder: in a lane or the integration
        worktree that is the main worktree's top (lanes start there and never change it), so the roles and guides
        it covers are the ones the prompts read (prompts_top), never a lane's copies. The names are relative to
        this Workspace's own repo, as when the run worked inside it: in a lane the main worktree's files are
        absolute."""
        return codehash.flow_code(self.scripts, cwd=self.folder)

    def snapshot_code(self):
        whole, each = self.flow_code()
        self.st["code_sha"] = whole
        self.st["code_files"] = codehash.dump(each)

    def check_code(self, allowed=False, final=False):
        """The Conductor's check_code on this Workspace's state, looked up on its class at each call."""
        return type(self.c).check_code(self, allowed, final)

    flow_edit_allowed = levelcalc.flow_edit_allowed
    base_level = levelcalc.base_level  # the level steps live in levelcalc.py; each takes the Workspace as self

    def commands_at_base(self):
        """commands.md as it was at the base commit, or "" when it was not there."""
        rel = proof.repo_relative(self.commands, cwd=self.folder)
        try:
            return git.show_text("%s:%s" % (self.plan_rev(), rel), cwd=self.folder)
        except RuntimeError:
            return ""

    measure_level = levelcalc.measure_level

    def small_note(self):
        """The note for the reviewer when the built diff is small enough for one review, else ""."""
        base = self.ticket_at_base()
        if proof.review_mode(base) != "auto" or self.small_lines <= 0:
            return ""
        if CONVERT.search(base.split("\n## ", 1)[0]):
            return ""
        files, lines, binary = git.diff_size(self.get("base"), "HEAD", self.plan.as_posix(), cwd=self.folder)
        if binary or files > self.small_files or lines > self.small_lines:
            return ""
        return ("the conductor judged this ticket small (%d files, %d lines): one review covers the spec and "
                "quality passes" % (files, lines))

    def plan_rev(self):
        """The commit the ticket's text and commands.md are read at: the base, or after a plan repair kept an earlier
        base, the repaired plan's commit (plan_sha)."""
        return self.get("plan_sha") or self.get("base")

    def ticket_at_base(self):
        """The ticket text as it was at the base commit (or plan_sha), so a builder cannot change what is checked."""
        rel = proof.repo_relative(self.ticket(), cwd=self.folder)
        listed = git._git("ls-tree", "--full-tree", "--name-only", self.plan_rev(), "--", ":(literal)" + rel, check=False, cwd=self.folder)
        if listed.returncode != 0:
            raise Stop("cannot read %s at the base commit: %s" % (rel, listed.stderr.strip()))
        if listed.stdout.strip():
            return git.show_text("%s:%s" % (self.plan_rev(), rel), cwd=self.folder)
        text = self.at(self.ticket()).read_text(encoding="utf-8")
        return text.split("\n## Answer", 1)[0]

    # ---- a read only agent that changed files ----------------------------

    def undo_edit(self, sha, who, rule):
        """A read only agent changed tracked files. A commit stops the run; an edit is saved as a patch in the
        state folder and put back, and the note for the next attempt comes back ("" when nothing changed)."""
        if git.head(cwd=self.folder) != sha:
            raise Stop("the %s changed tracked files, which %s must never do. a commit landed after it was handed "
                       "out (`git log --oneline %s..HEAD`), so the conductor cannot undo it. if the session made that "
                       "commit (never commit between a %s and its next), take it out with `git reset --soft %s` and "
                       "`git stash`, run next, and commit it again once the run is done"
                       % (who, rule, sha[:12], "question" if rule == "a consultant" else "review", sha[:12]))
        if git.tracked_clean(cwd=self.folder):
            return ""
        patch = self.state_file.parent / ("edit-%s-%s%s.patch" % (self.feature, self.get("num") or "plan",
                                                                    "-L%d" % self.lane if self.lane else ""))
        first, attempt = patch, 1
        while patch.exists():
            attempt += 1
            patch = first.with_name("%s-%d.patch" % (first.stem, attempt))
        try:
            names = git.undo_tracked(patch, cwd=self.folder)
        except (OSError, RuntimeError) as err:
            raise Stop("the %s changed tracked files, which %s must never do, and the conductor could not put them "
                       "back: %s" % (who, rule, err))
        self.log("EDIT-UNDONE")
        shown = ", ".join(names[:5]) + (" and %d more" % (len(names) - 5) if len(names) > 5 else "")
        return ("the last %s changed %s, which %s must never do. the conductor put the files back and threw its "
                "answer away (its changes are in %s). change no file: report what you would change instead"
                % (who, shown, rule, patch.as_posix()))

    def edit_retry(self, note, attempts, what):
        """After undo_edit put a read only agent's edit back: the note for the next attempt, or a stop."""
        if attempts >= self.max_retries:
            raise Stop("%s after %d attempt(s): %s" % (what, attempts, note.split(". the conductor", 1)[0]
                       + ". the conductor put the files back"))
        self.st["verdict"] = ""
        self.st["edit_note"] = note
