"""python3 scripts/flow.py <feature> <command>: the conductor's command line."""

import contextlib
import sys
import traceback
from pathlib import Path

from skywrights.plan import commands as plan_commands

from skywrights.infra import envvars, git, state, suggest
from skywrights.conductor import Conductor, NoPhase, Stop
from skywrights.conductor.planning import Planner
from skywrights.conductor import plan_steps, modefit
from skywrights.conductor import depth as story_depth
from skywrights.conductor import block_add_check, block_decide, block_lock, block_propose
from skywrights.conductor import budget as time_budget, repair as run_repair, resume as run_resume

USAGE = ("usage: python3 scripts/flow.py <feature> start | next [lane] | prompt [lane] [file] | verdict <file> [lane] | fast on|off | mode <mode>\n"
         "       python3 scripts/flow.py <feature> budget [<minutes>|+<minutes>|off] | replan-prompt [repair [<answers>]] | repair-check\n"
         "       python3 scripts/flow.py <feature> scouts [lane] | scout-prompt <k> [lane] | plan-scouts <brief> | plan-scout-prompt <k>\n"
         "       python3 scripts/flow.py <feature> consult-prompt architect|designer|po <question file>\n"
         "       python3 scripts/flow.py <feature> brainstorm-prompt scout|web|architect|designer|po|skeptic <question file>\n"
         "       python3 scripts/flow.py <feature> asked setup|options|plan | reset [NN] | resume [NN] [--from <commit>]\n"
         "       python3 scripts/flow.py <feature> decide <step> prompt|<file> [lane]\n"
         "       python3 scripts/flow.py <feature> propose <file>|approval=<digest>|discard=<digest>\n"
         "       python3 scripts/flow.py <feature> depth <story> lighten <reason...> | add|remove second-reviewer|reviewer-commands <reason...>\n"
         "       python3 scripts/flow.py <feature> plan-prompt <brief> [findings] | plan-review-prompt | plan-accept | plan-steps [<brief>]\n"
         "       python3 scripts/flow.py <feature> mode-fit [set <mode>]")
COMMANDS = ("start", "next", "prompt", "verdict", "plan-prompt", "plan-review-prompt", "plan-accept", "reset", "resume", "fast", "scouts",
            "scout-prompt", "plan-scouts", "plan-scout-prompt", "consult-prompt", "budget", "replan-prompt",
            "brainstorm-prompt", "asked", "repair-check", "mode", "add-check", "decide", "propose", "plan-steps", "depth", "mode-fit")
ARGS = {"verdict": (3, 4), "plan-prompt": (3, 4), "reset": (2, 3), "resume": (2, 3, 4, 5, 6, 7), "next": (2, 3), "prompt": (2, 3, 4), "fast": (3,), "scouts": (2, 3), "scout-prompt": (3, 4),
        "plan-scouts": (3,), "plan-scout-prompt": (3,), "consult-prompt": (4,), "brainstorm-prompt": (4,), "asked": (3,), "budget": (2, 3),
        "replan-prompt": (2, 3, 4), "mode": (3,), "add-check": (4,), "decide": (4, 5), "propose": (3,), "plan-steps": (2, 3), "mode-fit": (2, 4), "depth": (2,) + tuple(range(3, 400))}
WANTS = {"verdict": ("the file the reviewer's whole reply was saved to", "<file> [lane]"),
         "plan-prompt": ("the brief file", "<brief> [findings]"),
         "fast": ("on or off", "on|off"),
         "mode": ("the mode to switch to", "small|<the plan's mode>"),
         "scout-prompt": ("the scout's number from a SCOUT line", "<k> [lane]"),
         "plan-scouts": ("the brief file", "<brief>"),
         "plan-scout-prompt": ("the scout's number from a SCOUT line", "<k>"),
         "consult-prompt": ("the role and the question file", "architect|designer|po <question file>"),
         "asked": ("the stop", "setup|options|plan"),
         "brainstorm-prompt": ("the helper and the question file",
                               "scout|web|architect|designer|po|skeptic <question file>"),
         "decide": ("the step and its prompt or the reply file", "<step> prompt|<file> [lane]"),
         "propose": ("the proposal file, or the digest to approve or discard",
                     "<file>|approval=<digest>|discard=<digest>"),
         "mode-fit": ("set and the mode", "[set <mode>]"),
         "depth": ("the story, the action and the reason", "<story> lighten|add|remove [<block>] <reason...>")}
RUNNER_ONLY = ("next", "prompt", "verdict", "fast", "mode", "scouts", "scout-prompt", "budget", "replan-prompt",
               "repair-check", "add-check", "decide", "propose", "depth")


def main(argv=None, scripts=None):
    """With the trusted setting, report the hashes of the state the conductor left or a failed checkpoint check."""
    if envvars.refuse_legacy():
        return 2
    trusted = envvars.get("trusted") == "1"
    state.SEEN.clear()
    report = None
    try:
        args = list(sys.argv[1:] if argv is None else argv)
        if trusted:
            peek(args)
        return run(args, scripts, trusted)
    except block_lock.CheckpointChanged as err:
        # The runner must not publish a digest for a checkpoint this call never accepted.
        report = "checkpoint-changed"
        print("STOP %s" % err)
        return 1
    except SystemExit as err:  # say what the interpreter would say, but before the report
        if not trusted:
            raise
        if err.code is None or isinstance(err.code, int):
            return err.code or 0
        print(err.code, file=sys.stderr)
        return 1
    except BaseException:  # the traceback goes before the report, which stays the last stderr line
        if not trusted:
            raise
        traceback.print_exc()
        return 1
    finally:
        if trusted:
            sys.stdout.flush()
            sys.stderr.write("flow-state %s\n" % (report or state.reported()))
            sys.stderr.flush()


def peek(args):
    """Read the feature's state and findings files before anything can return early, so the report
    names the files that are there even after a usage error. Creates nothing."""
    if not args or not state.plain_feature(args[0]):
        return
    feature = args[0]
    top = git.toplevel()
    if top is not None:
        folder = top / state.STATE_DIR
        state.read_bytes(state.state_path(folder, feature), "state")
        state.read_bytes(state.file_path(folder, feature, "findings"), "findings")


def run(args, scripts, trusted):
    if len(args) < 2 or args[1] not in COMMANDS or not args[0] or args[0].startswith("-"):
        print(USAGE, file=sys.stderr)
        if len(args) >= 2 and args[0] in COMMANDS:
            sys.stderr.write("did you mean: flow.py %s %s?\n" % (args[1], args[0]))
        elif len(args) >= 2:
            sys.stderr.write(suggest.hint(args[1], COMMANDS))
        return 2
    feature, command = args[0], args[1]
    if not state.plain_feature(feature):
        print("the feature must be a plain folder name, not %s" % feature, file=sys.stderr)
        return 2
    if len(args) not in ARGS.get(command, (2,)):
        print(USAGE, file=sys.stderr)
        if "--after-build" in args:
            sys.stderr.write("--after-build is flow-trust.py's: flow-trust.py --after-build <ticket> <sha> %s next\n"
                             % feature)
        elif command in WANTS:
            sys.stderr.write("%s needs %s: %s %s\n" % (command, WANTS[command][0], command, WANTS[command][1]))
        return 2
    if command in RUNNER_ONLY and not trusted:
        print("STOP run the conductor through scripts/flow-trust.py, as the skill says")
        return 1
    if command == "plan-steps":
        try:
            lines = plan_steps.plan_steps(plan_steps.resolve_mode(feature, args[2] if len(args) == 3 else None))
        except ValueError as err:
            print("plan-steps: %s" % err, file=sys.stderr)
            return 2
        print("\n".join(lines))
        return 0
    if command == "mode-fit":
        return mode_fit(feature, args[2:])
    scripts = Path(scripts) if scripts else Path.cwd() / "scripts"
    conductor = None
    stack = contextlib.ExitStack()
    try:
        stack.enter_context(block_lock.serialized(feature, command, trusted))
        conductor = Conductor(feature, scripts)
        if command != "reset":  # a damaged state schedules and claims nothing; reset recovers it, keeping a copy
            conductor.all.check()
        if command == "verdict":
            line = conductor.verdict(*args[2:])
        elif command == "plan-prompt":
            line = conductor.plan_prompt(args[2], args[3] if len(args) == 4 else None)
        elif command == "plan-review-prompt":
            line = conductor.plan_review_prompt()
        elif command == "plan-accept":
            line = conductor.plan_accept()
        elif command == "prompt":
            rest = args[2:]
            to_file = "file" in rest
            rest = [a for a in rest if a != "file"]
            if len(rest) > 1:
                print(USAGE, file=sys.stderr)
                return 2
            line = conductor.prompt(*rest, to_file=to_file)
        elif command == "reset":
            line = conductor.reset(args[2] if len(args) == 3 else None)
        elif command == "resume":
            rest, start = args[2:], None
            accept_code, dry = "--accept-code" in rest, "--dry-run" in rest
            rest = [a for a in rest if a not in ("--accept-code", "--dry-run")]
            if "--from" in rest:
                at = rest.index("--from")
                if at + 1 >= len(rest):
                    sys.stderr.write("resume --from needs a commit: resume [NN] --from <commit>\n")
                    return 2
                start = rest[at + 1]
                rest = rest[:at] + rest[at + 2:]
            if len(rest) > 1 or (rest and not rest[0].isdigit()):
                print(USAGE, file=sys.stderr)
                return 2
            line = run_resume.resume(conductor, rest[0] if rest else None, start, accept_code, dry)
        elif command == "scouts":
            line = conductor.scouts(*args[2:])
        elif command == "scout-prompt":
            line = conductor.scout_prompt(*args[2:])
        elif command == "plan-scouts":
            line = conductor.plan_scouts(args[2])
        elif command == "plan-scout-prompt":
            line = conductor.plan_scout_prompt(args[2])
        elif command == "consult-prompt":
            line = conductor.consult_prompt(args[2], args[3])
        elif command == "asked":
            line = Planner(conductor).asked(args[2])
        elif command == "brainstorm-prompt":
            line = conductor.brainstorm_prompt(args[2], args[3])
        elif command == "fast":
            line = conductor.fast_switch(args[2])
        elif command == "mode":
            line = time_budget.mode_switch(conductor, args[2])
        elif command == "budget":
            line = conductor.budget_cmd(*args[2:])
        elif command == "repair-check":
            line = run_repair.repair_check(conductor)
        elif command == "add-check":
            check_id, action = args[2:]
            if action.startswith("reason="):
                line = block_add_check.add_check(conductor, check_id, action.removeprefix("reason="))
            elif action.startswith("approval="):
                line = block_add_check.add_check(conductor, check_id, approval=action.removeprefix("approval="))
            elif action.startswith("discard="):
                line = block_add_check.add_check(conductor, check_id, approval=action.removeprefix("discard="), discard=True)
            else:
                raise Stop("use skywrights blocks add-check to review and approve a check")
        elif command == "propose":
            action = args[2]
            if action.startswith("approval="):
                line = block_propose.propose(conductor, approval=action.removeprefix("approval="))
            elif action.startswith("discard="):
                line = block_propose.propose(conductor, approval=action.removeprefix("discard="), discard=True)
            else:
                line = block_propose.propose(conductor, action)
        elif command == "depth":
            line = story_depth.run(conductor, args[2:])
        elif command == "decide":
            line = block_decide.decide(conductor, args[2], args[3], args[4] if len(args) == 5 else None)
        elif command == "replan-prompt":
            line = conductor.replan_prompt(*args[2:])
        elif command == "start":
            line = conductor.start()
        else:
            line = conductor.next(*args[2:])
    except block_decide.Handout as handout:  # a line a phase could not return: a decision, or the build after it
        print(handout)
        return 0
    except block_propose.Refused as refused:  # a change the ratchet refused: recorded, and the run keeps its flow
        print(refused)
        return 1
    except story_depth.Refused as refused:  # a depth change the floor refused: logged, nothing changed
        print(refused)
        return 1
    except NoPhase as err:
        print(err, file=sys.stderr)
        return 2
    except Stop as stop:
        line = "STOP %s" % stop
        if conductor is not None:
            conductor.log("STOP " + " ".join(str(stop).split())[:200])
        print(line)
        return 1
    finally:
        stack.close()
    out = sys.stdout
    if command in ("plan-prompt", "plan-review-prompt", "plan-scout-prompt", "consult-prompt", "replan-prompt", "decide") and hasattr(out, "reconfigure"):
        # the plan guides hold non-ASCII text, which a Windows console code page cannot print
        out.reconfigure(encoding="utf-8")
    print(line, end="" if line.endswith("\n") else "\n", file=out)
    return 0


if __name__ == "__main__":
    sys.exit(main())


def mode_fit(feature, rest):
    """`mode-fit`: the MODE-FIT line for the draft plan (else the accepted one); `mode-fit set <mode>` rewrites the
    draft's Mode: line. Stateless, like plan-steps: the plan's files are all it reads."""
    draft = state.STATE_DIR / "draft" / feature
    folder = draft if draft.is_dir() else Path("plans") / feature
    try:
        if rest:
            if rest[0] != "set" or not draft.is_dir():
                raise ValueError("mode-fit set <mode> changes a draft plan only, and %s has none"
                                 % feature if rest[0] == "set" else "mode-fit takes set <mode>, not %s" % rest[0])
            print(modefit.set_mode(draft, rest[1].strip().lower()))
            return 0
        if not folder.is_dir() or not plan_commands.resolve(folder).is_file():
            raise ValueError("no plan for %s yet: run the planner first" % feature)
        print(modefit.line(folder))
        return 0
    except ValueError as err:
        print("mode-fit: %s" % err, file=sys.stderr)
        return 2
