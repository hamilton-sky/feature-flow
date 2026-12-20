"""The tester: writes the acceptance tests from spec.md before the build, or fixes the ones the product owner
ruled wrong. It is no ticket's phase and has no lane; the conductor judges its tests itself."""

from pathlib import Path
import tempfile

from feature_flow.conductor import buildchecks, prompts, step_context
from feature_flow.verify import acceptance, checks
from feature_flow.infra import git, state
from feature_flow.conductor import guards
from feature_flow.conductor.policy import engineering
from feature_flow.conductor.errors import NoPhase, Stop
from feature_flow.conductor.phases import specialty
from feature_flow.conductor.phases.base import Outcome, Phase
from feature_flow.conductor.store import NOTE_SEP


def _attempt_log(output):
    """Save bounded runner evidence for the next tester outside committed or exported records."""
    if not output.strip():
        return ""
    try:
        root = Path.cwd().resolve()
        folder = root / state.STATE_DIR / "acceptance-attempts"
        if folder.resolve() != folder:
            return ""
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder, suffix=".log", delete=False) as log:
            log.write(output if len(output) <= 8192 else output[:4096] + "\n... output omitted ...\n" + output[-4096:])
            return Path(log.name).relative_to(root).as_posix()
    except OSError:
        return ""


class Test(Phase):
    name = "test"
    lane_scoped = False
    who = "tester"
    takes_verdict = False

    @classmethod
    def hand_out(cls, ws, retry=False):
        """Hand the tester its task: write the acceptance tests, or (with rulings) fix the ones the product owner
        ruled wrong. Like the feature review, it is no ticket's phase and has no lane."""
        ws.count_run()
        if not retry:
            ws.all.update({"test_base": git.head(), "test_attempt": 0, "test_note": "",
                           "test_mode": "fix" if ws.all.get("accept_rulings") else "write"})
        ws.all.update({"phase": "test", "num": "accept", "ticket": ""})
        ws.all["test_attempt"] = ws.num_all("test_attempt") + 1
        guards.mark_relay(ws, ws.all)
        ws.snapshot_code()
        ws.save()
        return ws.emit("TEST %s %s" % (ws.plan.as_posix(), ws.all["test_base"]))

    @classmethod
    def judge(cls, ws):
        """The tester's commits may change only the acceptance folder. The Test command must still pass with them
        in place, and newly written tests must fail before anything is built."""
        ws.check_code()
        base = ws.all.get("test_base", "")
        if not git.is_clean():
            raise Stop("working tree is dirty after the tester of %s: its tests should have been committed" % ws.feature)
        folder = ws.scheduler().end.acceptance_folder()
        changed = [p for p in git._git("diff", "--name-only", "--no-renames", base, "HEAD").stdout.splitlines() if p.strip()]
        outside = [p for p in changed if not p.startswith(folder)]
        if outside:
            raise Stop("the tester of %s changed %s, outside %s, where only its acceptance tests may go. take its "
                       "commits out with `git reset --hard %s` and run next to hand the tests out again"
                       % (ws.feature, ", ".join(outside[:5]), folder, base[:12]))
        note = ""
        output = ""
        if not changed:
            note = "the last tester committed nothing under %s" % folder
        elif ws.gate_on:
            source, out, _ = buildchecks.Gate(quick=False).run(ws)  # one suite with the checkpoint's gate
            ws.log("TEST-GATE-FAIL" if source else "TEST-GATE-PASS")
            if source:
                note = ("with the acceptance tests committed, the gate fails. keep them where only the Acceptance "
                        "command runs them, never in what commands.md's Test command runs")
                output = out
        if not note and ws.all.get("test_mode") != "fix":
            result = ws.scheduler().end.run_acceptance()
            if checks.flow_status(ws.scripts, ws.feature, "--next").code != 10:  # waived after the last ticket
                commands = ws.show_head(ws.commands)
                note = acceptance.initial_problem(result, commands)
                if not note and (outcomes := acceptance.observed(commands)):
                    ws.log("TEST-CRITERIA " + outcomes)
                if note:
                    output = result.out
        if note:
            attempt_log = _attempt_log(output)
            specialty.judged(ws, "rework", note)
            ws.log("TEST-REWORK " + note)
            if ws.num_all("test_attempt") >= ws.max_retries:
                raise Stop("the tester of %s did not finish after %d attempt(s): %s"
                           % (ws.feature, ws.num_all("test_attempt"), note))
            ws.all["test_note"] = note + ("\nRead the private command output in %s" % attempt_log if attempt_log else "")
            return Outcome(cls.hand_out(ws, retry=True))
        specialty.judged(ws, "tests_accepted", "Conductor accepted the test changes in " + folder)
        ws.log("TEST-FIXED" if ws.all.get("test_mode") == "fix" else "TEST-WRITTEN")
        for key in ("phase", "test_base", "test_attempt", "test_note", "test_mode", "accept_rulings", "accept_sha"):
            ws.all[key] = ""
        if "approved_inputs" in ws.all:
            ws.all["approved_acceptance"] = engineering.acceptance_key(ws.plan)
        ws.save()
        return Outcome(ws.scheduler().resume())

    @classmethod
    def prompt(cls, ws):
        rulings = [r for r in ws.all.get("accept_rulings", "").split(NOTE_SEP) if r]
        end = ws.scheduler().end
        selected = specialty.select(ws, "tester", baseline=ws.all.get("test_base", ""))
        try:
            text = prompts.tester(ws.scripts, ws.feature, ws.plan.as_posix(), ws.all.get("test_base", ""),
                                  end.acceptance_command(), end.acceptance_folder(),
                                  rulings if ws.all.get("test_mode") == "fix" else (),
                                  [n for n in (ws.all.get("test_note", ""),) if n], ws.prompts_top,
                                  specialty=selected[0] if selected else None,
                                  python=prompts.python_word(ws.at(ws.commands)),
                                  context=step_context.of(ws.c, "tester"))
            text += prompts.runtime_note(ws.at(ws.commands))
        except FileNotFoundError as err:
            raise Stop(str(err))
        specialty.stage(ws, "test", selected)
        return text

    @classmethod
    def record(cls, ws, reply):
        raise NoPhase("the tester has no verdict: the conductor judges its tests itself. run next")

    @classmethod
    def scout_questions(cls, ws):
        raise NoPhase("no BUILD or REVIEW is pending for %s" % ws.feature)  # the tester gets no scouts
