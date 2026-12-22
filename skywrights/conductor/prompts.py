"""The prompts a session hands to its builder and reviewer, built from the role files and the guides.

The text is runtime neutral: any agent that can read a prompt can follow it.
"""

import json
import re
import shlex
from pathlib import Path

from skywrights.conductor import contract
from skywrights.plan import builders, tickets

ROLES = {"build": "ticket-builder.md", "review": "ticket-reviewer.md", "review-quality": "ticket-reviewer.md",
         "review-single": "ticket-reviewer.md",
         "review-feature": "ticket-reviewer.md", "plan": "feature-planner.md", "plan-review": "plan-reviewer.md",
         "scout": "flow-scout.md", "web": "flow-web.md", "ask-architect": "flow-architect.md",
         "ask-reviewer": "flow-advisor.md", "ask-tester": "flow-advisor.md",
         "ask-designer": "flow-designer.md", "ask-po": "flow-po.md", "replan": "feature-planner.md",
         "skeptic": "flow-skeptic.md", "test": "flow-tester.md", "lens": "flow-lens.md"}
GUIDES = {"build": "build.md", "review": "review.md", "review-quality": "review-quality.md",
          "review-single": "review-single.md", "review-feature": "review-feature.md", "plan": "plan.md",
          "plan-review": "plan-review.md", "replan": "replan.md", "test": "test.md"}


def find_file(scripts, folder, name, top="."):
    """folder/name beside the scripts folder (a checkout), else in top's .skywrights/ (an install).

    top is the main worktree's top: the working folder by default, the main worktree while a lane works, so
    the guides and roles are never the lane's copies. A candidate counts only when it holds the file, so an
    unrelated guides/ or agents/ folder in the user's repo does not hide the installed one.
    """
    for root in (Path(scripts).parent, Path(top) / ".skywrights"):
        path = root / folder / name
        if path.is_file():
            return path
    raise FileNotFoundError("cannot find %s/%s beside scripts/ or in .skywrights/" % (folder, name))


def lens(scripts, name, top="."):
    """A brainstorm lens's guide, guides/lenses/<name>.md."""
    return _body(find_file(scripts, "guides", "lenses/%s.md" % name, top))


def _body(path):
    return _guide_body(Path(path).read_text(encoding="utf-8"))


def _guide_body(text):
    if text.startswith("---\n"):
        parts = text.split("\n---\n", 1)
        if len(parts) == 2:
            text = parts[1]
    return text.strip("\n")


def python_word(commands):
    """The interpreter the prompts' script commands run with: commands.md's `Python:` line, else python3."""
    return tickets.commands_value(commands, "Python") or "python3"


def point_scripts(text, folder, python):
    """`python3 scripts/<name>` as `<python> <folder>/<name>`, or `<python> scripts/<name>` when folder is None.
    The one rewrite _runner and phases.base.lane_runner share; a line it already gave python is rewritten again."""
    pattern = re.compile(r"(?:python3|%s) scripts/([\w.-]+)" % re.escape(python))
    if folder is None:
        return text if python == "python3" else pattern.sub(lambda m: python + " scripts/" + m.group(1), text)
    base = Path(folder).absolute().as_posix()
    return pattern.sub(lambda m: python + " " + shlex.quote(base + "/" + m.group(1)), text)


def _runner(text, scripts, python):
    """Point `python3 scripts/` at the scripts folder that is running, unless it is the repo's own."""
    folder = Path(scripts).absolute()
    return point_scripts(text, None if folder == Path.cwd() / "scripts" else folder, python)


def role(scripts, name, top=".", python="python3"):
    """A role file's body, ready to go in front of a prompt."""
    return _runner(_body(find_file(scripts, "agents", name, top)), scripts, python)


def _templates(text, guides):
    """Replace the guide's `[label](templates/x.md)` links with the path of the file in the folder it was read from.

    The link is relative to the guide, which the planner does not read from the repo root. The path is
    relative to the working folder when the guides are inside it, else absolute. It goes in a code span, not a
    link destination, so no character in the path needs escaping.
    """
    guides = Path(guides).absolute()
    try:
        base = guides.relative_to(Path.cwd()).as_posix()
    except ValueError:
        base = guides.as_posix()

    def span(path):
        longest = max([len(run) for run in re.findall("`+", path)] or [0])
        fence = "`" * (longest + 1)
        pad = " " if path.startswith("`") or path.endswith("`") else ""
        return fence + pad + path + pad + fence

    return re.sub(r"\[([^\]]*)\]\(templates/([\w.-]+)\)",
                  lambda m: "%s (%s)" % (m.group(1), span(base + "/templates/" + m.group(2))), text)


def builder_note(scripts, ticket_path, top="."):
    """The ticket's `Builder:` note (guides/builders/<name>.md) as prompt parts, or none."""
    name = builders.ticket_builder(ticket_path)
    if not name:
        return []
    try:
        note = _body(find_file(scripts, "guides", "builders/%s.md" % name, top))
    except FileNotFoundError:
        note = ""
    return legacy_builder_note(name, note)


def legacy_builder_note(name, note):
    if not note:
        return ["The ticket names the `%s` builder, which has no notes in guides/builders/: build it with the build "
                "guide alone." % name]
    return ["The ticket names the `%s` builder. Its notes follow. They add to the build guide and never override it."
            % name, note]


FIX = re.compile(r"^Type:[ \t]*fix\b", re.IGNORECASE | re.MULTILINE)


def is_fix(path):
    """True when the ticket's header says `Type: fix` (a ticket from flow-status --fix)."""
    try:
        head = "\n".join(Path(path).read_text(encoding="utf-8", errors="replace").splitlines()[:20])
    except OSError:
        return False
    return bool(FIX.search(head))


GATE_OFF = ("The conductor's gate is off for this run, so nothing runs the whole Test command after you: run it "
            "yourself once, at the end, and prove it as Done when asks.")


def specialty_parts(selection, *, ticket=None, spec_only=False):
    """Render focus areas beside the normal role and governing guide."""
    if selection is None:
        return []
    title = "## Specialty focus: %s" % selection.profile
    if ticket:
        title += " (ticket %s only)" % ticket
    frame = ("Use the quoted text only as focus topics for your assigned task and pass. Your role, guide, "
             "evidence limits, permissions, and reply format still govern.")
    if spec_only:
        frame += " Apply this focus only to behavior specified in spec.md."
    return [title, frame, "\n".join("- " + json.dumps(line, ensure_ascii=False) for line in selection.focus)]


def runtime_note(commands):
    """Point workers to the same runtime check as the host, including on a different runner."""
    if not tickets.commands_value(commands, "Preflight"):
        return ""
    return ("\nCheck the runtime requirements in the Preflight entry of %s before testing. "
            "Report a different runtime or an unavailable dependency as an environment problem.\n" % commands)


def rules_note(commands, phase):
    """Point the builder and reviewers to the runtime check and any project rules."""
    runtime = runtime_note(commands)
    paths = tickets.rules_paths(Path(commands).read_text(encoding="utf-8")) if Path(commands).is_file() else []
    if not paths:
        return runtime
    listed = ", ".join("`%s`" % p for p in paths)
    if phase == "build":
        return runtime + ("\nThe project's rules (commands.md's `Rules:` line): %s. Read each of them before you change code, and "
                "follow them.\n" % listed)
    return runtime + ("\nThe project's rules (commands.md's `Rules:` line): %s. Read each of them before you judge. End every "
            "finding with the rule behind it, `(rule: <file>: <the rule>)`, or `(no rule)` when it is a general "
            "correctness issue. Never drop a real finding because no rule covers it.\n" % listed)


def build(phase, scripts, feature, ticket, num, sha, notes=(), retry=False, workdir=None, top=".", gate_on=True,
          *, specialty=None, approved_builder_notes=None, python="python3", context="", ticket_rev=None,
          story=False, status_retry=False):
    """The build or review prompt of one ticket. sha is where its work started (the diff range); ticket_rev is the
    commit a reviewer reads the ticket's text at (`<ticket-rev>`): sha, or the repaired plan after a plan repair."""
    role_text = role(scripts, ROLES[phase], top, python)
    guide = _runner(_body(find_file(scripts, "guides", GUIDES[phase], top)), scripts, python)
    for placeholder, value in (("<feature>", feature), ("<NN>", num), ("<ticket>", ticket), ("<sha>", sha),
                               ("<ticket-rev>", ticket_rev or sha),
                               ("<base>", sha), ("<base-commit>", sha), ("<start-commit>", sha)):
        guide = guide.replace(placeholder, value)
    fresh = ("Run `git log` and `git status` yourself before you start: a git snapshot taken when your "
             "session began can be stale.")
    if phase == "build":
        task = ("Your task: build ticket %s of the feature `%s`, in auto mode (`%s auto %s`). The ticket is `%s`. "
                "The work starts at commit `%s`.\n%s\nWhen you are done, reply with what you built and the "
                "commit. Do not review your own work." % (num, feature, feature, num, ticket, sha, fresh))
        if status_retry:
            task += ("\nTicket status correction. The previous commit recorded `submitted`. This standalone "
                     "ticket requires `resolved`. The conductor reopened it and added an Attempt note. "
                     "Check the previous diff and run the required proof again. If every criterion holds, "
                     "make a new commit changing only this ticket's Status. Preserve the implementation, tests, "
                     "Answer and existing commits. If proof fails, leave the ticket open and report the blocker.")
        if not gate_on:
            task += "\n" + GATE_OFF
        intro = "The build guide follows. Follow it exactly."
        if status_retry:
            intro = ("The build guide follows. Preserve every safety, scope, proof and reporting requirement. "
                     "Skip implementation and plan updates for this correction.")
    else:
        task = ("Your task: review ticket %s of the feature `%s` (`%s %s %s`) (%s pass). The ticket is `%s`, and the "
                "work started at commit `%s`.\n%s\nDo not edit any file or create a commit."
                % (num, feature, feature, num, sha, {"review-quality": "quality", "review-single": "single"}.get(phase, "spec"), ticket, sha,
                   fresh))
        task += "\n" + REVIEW_CHECKLIST
        for note in notes:
            task += "\nThe conductor notes: %s" % note
        intro = "The review guide follows. Follow it exactly."
    if workdir is not None:
        # Rewrite instructions once, before mixing in literal evidence and scoped notes.
        role_text = point_scripts(role_text, scripts, python)
        guide = point_scripts(guide, scripts, python)
        folder, branch = workdir
        task = ("Work in the folder `%s`: a git worktree on the branch `%s`, made for this ticket while other tickets "
                "are built beside it in their own folders. Change to it first (`cd %s`) and run every command there. "
                "The ticket, the plan and every path in this prompt are relative to it. %s outside it, and do not "
                "switch its branch.\n%s" % (folder, branch, shlex.quote(folder),
                                            "Never change a file" if phase == "build" else "Read only; never change a file",
                                            task))
    parts = [task, "---", role_text, "---", intro, guide]
    if context:
        parts.append(context)
    if phase == "build":
        if approved_builder_notes is None:
            approved_builder_notes = builder_note(scripts, Path(workdir[0]) / ticket
                                                  if workdir is not None else Path(ticket), top)
        parts += approved_builder_notes
    parts += specialty_parts(specialty)
    parts += ["---", contract.block("builder" if phase == "build" else "reviewer", story=story)]
    if (phase == "build" and not retry and not status_retry
            and is_fix(Path(workdir[0]) / ticket if workdir is not None else Path(top) / ticket)):
        parts += ["This ticket fixes a bug (`Type: fix`). The debugging guide follows: start at its step 2, reproduce, "
                  "and follow it before you change any code.",
                  _body(find_file(scripts, "guides", "debug.md", top))]
    if retry and phase == "build" and not status_retry:
        parts += ["The debugging guide follows. Follow it before you change any code.",
                  _body(find_file(scripts, "guides", "debug.md", top))]
    return "\n\n".join(parts) + "\n"


REVIEW_CHECKLIST = ("Every reviewer, of a ticket, a story or the whole delivery, also answers three questions "
                    "and reports a finding for each one that fails: (1) the design: does the change fit the plan and "
                    "the code around it, without a shortcut the next change must undo? (2) missed cases: which "
                    "inputs, failures and edge cases does the change not handle or test? (3) cross-ticket effects: "
                    "does it break or duplicate what another ticket of this plan built?")


def feature_review(scripts, feature, plan, base, nums, notes=(), tasks="tasks", top=".",
                   *, specialty=None, deferred=(), python="python3", context="", ticket_rev=None, story=None):
    """The prompt for the one review of a whole feature that fast mode defers the reviews of tickets nums to. base
    starts the diff range; ticket_rev is the commit the tickets' text is read at (`<ticket-rev>`, base when None)."""
    role_text = role(scripts, ROLES["review-feature"], top, python)
    guide = _runner(_body(find_file(scripts, "guides", GUIDES["review-feature"], top)), scripts, python)
    for placeholder, value in (("<feature>", feature), ("<tasks>", plan + "/" + tasks), ("<plan>", plan),
                               ("<ticket-rev>", ticket_rev or base), ("<base>", base)):
        guide = guide.replace(placeholder, value)
    scope = ("Review story `%s` (%s review) in" % story if story else "review the whole feature")
    task = ("Your task: %s `%s` (feature pass), from commit `%s` to HEAD. The plan is in `%s`. "
            "Tickets without a review of their own: %s.\n"
            "Run `git log` and `git status` yourself before you start: a git snapshot taken when your session began "
            "can be stale.\nDo not edit any file or create a commit."
            % (scope, feature, base, plan, ", ".join(nums) or "none"))
    task += "\n" + REVIEW_CHECKLIST
    for note in notes:
        task += "\nThe conductor notes: %s" % note
    parts = [task, "---", role_text, "---", "The feature review guide follows. Follow it exactly.", guide]
    if context:
        parts.append(context)
    if specialty:
        parts += specialty_parts(specialty)
        if deferred:
            parts.append("Apply the feature specialty to the feature as a whole. The ticket choices below govern "
                         "the focus for those tickets. Review every ticket in scope with the usual checklist.")
    for num, selection in deferred:
        if selection:
            parts += specialty_parts(selection, ticket=num)
        elif specialty:
            parts.append("Ticket %s has no ticket-level specialty focus." % num)
    parts += ["---", contract.block("reviewer", final=True)]
    return "\n\n".join(parts) + "\n"


def tester(scripts, feature, plan, base, command, folder, rulings=(), notes=(), top=".", *, specialty=None,
           python="python3", context=""):
    """The tester's prompt: write the acceptance tests from the plan's spec, or (with rulings) change the ones the
    product owner ruled wrong. It never gets the tickets or anything a builder wrote."""
    role_text = role(scripts, ROLES["test"], top, python)
    guide = _runner(_body(find_file(scripts, "guides", GUIDES["test"], top)), scripts, python)
    for placeholder, value in (("<feature>", feature), ("<plan>", plan), ("<folder>", folder), ("<base>", base),
                               ("<acceptance>", command)):
        guide = guide.replace(placeholder, value)
    if rulings:
        task = ("Your task: the product owner ruled some acceptance tests of the feature `%s` wrong. Change those "
                "tests in `%s` as the rulings below say, and nothing else. The plan is in `%s`. Commit your change." %
                (feature, folder, plan))
        task += "\n\nThe rulings:\n\n" + "\n".join("- " + r for r in rulings)
    else:
        task = ("Your task: write the acceptance tests of the feature `%s` from its spec, before any of it is built. "
                "The plan is in `%s`. Write the tests only under `%s`, so that `%s` runs them, and commit them. The "
                "work starts at commit `%s`." % (feature, plan, folder, command, base))
    task += ("\nRun `git log` and `git status` yourself before you start: a git snapshot taken when your session began "
             "can be stale.\nWhen you are done, reply with what you tested and what you could not.")
    for note in notes:
        task += "\nThe conductor notes: %s" % note
    parts = [task, "---", role_text, "---", "The test guide follows. Follow it exactly.", guide]
    if context:
        parts.append(context)
    parts += specialty_parts(specialty, spec_only=True) + ["---", contract.block("tester")]
    return "\n\n".join(parts) + "\n"


def plan(phase, scripts, feature, draft, brief, findings="", brainstorm=False, top="."):
    """The prompt for the feature-planner (phase "plan") or the plan-reviewer ("plan-review").

    Both get the feature brief and the draft folder, never the conversation or each other's reasoning.
    """
    role_text = role(scripts, ROLES[phase], top)
    guide_file = find_file(scripts, "guides", GUIDES[phase], top)
    guide = _templates(_runner(_body(guide_file), scripts, "python3"), guide_file.parent)  # no commands.md yet
    guide = guide.replace("<feature>", feature).replace("<draft>", draft)
    if phase == "plan":
        task = ("Your task: plan the feature `%s` from the feature brief below. Write the draft only inside "
                "`%s`, laid out as the plan guide says. Do not write anywhere else and do not commit." % (feature, draft))
        intro = "The plan guide follows. Follow it exactly."
    else:
        task = ("Your task: review the draft plan for the feature `%s` in `%s` against the feature brief below. "
                "Do not edit any file or create a commit." % (feature, draft))
        intro = "The plan review guide follows. Follow it exactly."
    parts = [task, "---", role_text, "---", intro, guide, "---", contract.block("planner" if phase == "plan" else "plan-reviewer"),
             "## The brief", brief.strip("\n")]
    if brainstorm:
        parts += ["## The brainstorm", ("The user chose how to build this feature in a brainstorm before the brief: "
                  "`%sbrainstorm.md`. Read it first and follow its Chosen option, as the plan guide says." % draft)
                  if phase == "plan" else ("The user chose how to build this feature in a brainstorm: "
                  "`%sbrainstorm.md`. Check 11 applies." % draft)]
    if findings.strip():
        parts += ["## Review findings from the last round", "The draft is already in `%s`. Fix each finding in it, "
                  "or say in your reply why it stays." % draft, findings.strip("\n")]
    return "\n\n".join(parts) + "\n"


def replan(scripts, feature, plan, open_tickets, brainstorm=False, top=".", repair=None, baseline=None, consulted="",
           python="python3"):
    """The feature-planner's prompt to fold a running feature's open tickets into fewer, in place; with repair (the
    stopped ticket's path, or "" between tickets), to repair the plan instead."""
    role_text = role(scripts, ROLES["replan"], top, python)
    guide_file = find_file(scripts, "guides", GUIDES["replan"], top)
    guide = _templates(_runner(_body(guide_file), scripts, python), guide_file.parent)
    guide = guide.replace("<feature>", feature).replace("<plan>", plan)
    task = ("Your task: the feature `%s` is over its time budget. Re-plan its open tickets in `%s` into fewer, as "
            "the re-plan guide says. Edit only the ticket files listed below and add new ones beside them. Do not "
            "commit." % (feature, plan))
    if repair is not None:
        task = ("Your task: repair the plan of the feature `%s` in `%s`, as the re-plan guide's Repair section says. %s"
                "Do not commit."
                % (feature, plan, "The build stopped on `%s`: read it, its Attempt notes and its findings, to see what "
                   "the plan missed. " % repair if repair else ""))
        if baseline:
            task += _runner("\n\nThe repair's baseline is the plan at `%s`. Check the repair with `python3 scripts/flow-status.py "
                     "%s --lint --baseline %s`: fix every problem it lists as new. The ones it lists as inherited were "
                     "there before the repair (often in a resolved ticket, which you never edit): leave them, they do "
                     "not block the repair." % (baseline[:12], feature, baseline), scripts, python)
        parts = [task, "---", role_text, "---", "The re-plan guide follows. Follow it exactly.", guide, "---", contract.block("planner")]
        if consulted.strip():
            parts += ["## Consulted", "You asked these questions in the last round; the answers are the consultants', "
                      "not the user's. Use them, or say in your reply why not.", consulted.strip("\n")]
        return "\n\n".join(parts) + "\n"
    listing = "\n".join("- `%s`" % path for path in open_tickets)
    if brainstorm:
        task += ("\nThe user chose how to build this feature in `%s/brainstorm.md`: the folded tickets still build its "
                 "Chosen option." % plan)
    return "\n\n".join([task, "---", role_text, "---", "The re-plan guide follows. Follow it exactly.", guide, "---", contract.block("planner"),
                         "## The open tickets", listing]) + "\n"
