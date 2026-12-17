"""feature-flow drive <feature> [--launcher claude|codex|subagent|fake:<script>]: run the routine build loop by itself.

drive is a client of the conductor, as `feature-flow blocks propose` is: every conductor call goes through
flow-trust.py with the release's pin and loader, and the TRUST digest of one call is passed to the next. It starts
each agent through a launcher (launch.py) and hands control back with one WAKE line only when the run needs the
orchestrator: a question for the user, a STOP, a re-plan, a handoff, DONE, or what drive cannot run itself.

usage: FLOW_TRUST=<digest> FLOW_SESSION=<token> feature-flow drive <feature> [--launcher NAME] [--depth "<args>"]...
                                                                       [--exit-codes]
       feature-flow drive <feature> --start | --from-state [--launcher NAME] [--exit-codes]
       feature-flow drive <feature> --print-timeout

--start runs `start` itself (FLOW_TRUST=new, FLOW_DRIVER=agent) and --from-state reads the digest and token from
.feature-flow/state/session-<feature>, which drive keeps current with either flag or FLOW_UNATTENDED=1
(drive_session.py), so a shell can run drive with no session around it. FLOW_DRIVE_MINUTES=<n> ends the run with
WAKE time, between steps, once n minutes have passed.

Every WAKE also writes .feature-flow/state/result-<feature>.json (drive_result.py). With --exit-codes or
FLOW_UNATTENDED=1 the exit code names the reason: 0 done, 10 ask-user, 11 replan, 12 stop, 13 limit, 14 time,
15 handoff, 16 launcher, 17 any other; without them drive exits 0 after a WAKE, as before.
With FLOW_UNATTENDED=1, FLOW_ON_ASK_USER=po and FLOW_ON_REPAIR=allow let drive go past those stops by itself
(drive_unattended.py); every default is stop.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from feature_flow.infra import redaction
from feature_flow.commands import block_api, blocks, doctor, drive_result, drive_session, drive_spawn, drive_unattended, launch, model_metrics, model_policy
from feature_flow.infra import proc as processes
from feature_flow.infra import state
from feature_flow.conductor import paired
from feature_flow.conductor.policy import engineering

USAGE = "usage: FLOW_TRUST=<digest> FLOW_SESSION=<token> feature-flow drive <feature> [--launcher claude|codex|subagent|fake:<script>] [--depth \"<story> <action> ... <reason>\"]... [--exit-codes] [--start | --from-state] | feature-flow drive <feature> --print-timeout"
PROMPT_FILE = re.compile(r"^PROMPT-FILE (.+) ([0-9a-f]{64})$")
ADVISED = ("tester", "reviewer")  # an ASK for these goes to flow-advisor
AGENT_TIMEOUT = 3600  # seconds one step's agents may run before drive gives up with WAKE launcher
MAX_CALLS = 2000  # conductor calls one drive run may make before it hands back
ASK_WORDS, DECIDE_WORDS = 5, 4  # words of an ASK / DECIDE line without a lane word
PROGRESS_SECONDS = 180  # default FLOW_PROGRESS
TICKET_PATH = re.compile(r"/(\d\d)-[^/\s]*\.md")


class Usage(Exception):
    """A usage error: exit 2 with the reason on stderr and no WAKE line."""


class Wake(Exception):
    def __init__(self, reason, text, line="", reset=None):
        Exception.__init__(self, text)
        self.reason, self.text, self.line = reason, " ".join(text.split()), line
        self.reset = reset  # a `limit` wake: when the usage limit resets, as the launcher said it, or None


def wake_for(line, feature):
    """(reason, what to do) when the conductor line needs the orchestrator, else None for a routine step."""
    words = line.split()
    kind = words[0] if words else ""
    lane = {"BUILD": len(words) > 4, "REVIEW": len(words) > 4 and words[-1] != "pair", "TEST": False,
            "ASK": len(words) > ASK_WORDS, "DECIDE": len(words) > DECIDE_WORDS}
    if kind == "DONE":
        return "done", "%s. Record the run with flow-status.py %s --eval and report it, as the skill says" % (line, feature)
    if kind == "HANDOFF":
        return "handoff", "%s. Tell the user to open a new session and type exactly the line after HANDOFF" % line
    if kind == "ASK-HUMAN":
        return "ask-user", "%s. Run decide <step> prompt, ask the user its question, and carry on as the skill says" % line
    if kind == "STOP":
        reason = line[len("STOP"):].strip()
        if reason.startswith(engineering.APPROVAL):
            return "ask-user", reason
        if "asks you" in reason:
            return "ask-user", "%s. Ask the user, as the skill says, then run drive again" % reason
        if "replan-prompt" in reason:
            return "replan", "%s. Run the re-plan or repair the skill describes, then drive again" % reason
        return "stop", "%s. Report it and show python3 scripts/flow-status.py %s" % (reason, feature)
    if kind == "WAIT":
        return "waiting", "Wait for the active worker, then check the conductor again"
    if kind in lane and lane[kind]:
        return "lanes", "%s. drive runs one lane: start with FLOW_LANES=1 to use it, or run the lanes by hand" % line
    if kind in ("BUILD", "REVIEW", "ASK", "TEST", "DECIDE") and len(words) >= {"BUILD": 4, "REVIEW": 4, "ASK": 5,
                                                                               "TEST": 3, "DECIDE": 4}[kind]:
        return None
    return "unknown", "the conductor said %r, which drive does not know. Handle it as the skill says" % line


def progress_interval(environ):
    """Seconds between PROGRESS lines from FLOW_PROGRESS: 180 when unset, 0 for off; ValueError names a bad value."""
    value = environ.get("FLOW_PROGRESS")
    if value is None or value == "":
        return PROGRESS_SECONDS
    if not value.isascii() or not value.isdigit():
        raise ValueError("FLOW_PROGRESS must be a whole number of seconds (0 turns it off), not %r" % value)
    return int(value)


def call_timeout(environ):
    """Seconds one conductor call may run before drive gives up with WAKE stop: three gate timeouts and five minutes
    (the gate and the Done when checks may each run the whole timeout). FLOW_GATE_TIMEOUT is read as settings.py reads
    it, a whole number of minutes, 30 when unset; 0 (no limit) counts as 30. ValueError names a bad value."""
    value = environ.get("FLOW_GATE_TIMEOUT", "")
    try:
        minutes = int(value) if value.strip() else 30
    except ValueError:
        raise ValueError("FLOW_GATE_TIMEOUT must be a whole number of minutes, not %s" % value)
    return (3 * (minutes if minutes > 0 else 30) + 5) * 60


def _say(line):
    """Print a line the console's encoding may not hold (a limit message's middle dot on a Windows code page)."""
    try:
        print(line, flush=True)
    except UnicodeEncodeError:
        encoding = getattr(sys.stdout, "encoding", None) or "ascii"
        print(line.encode(encoding, "replace").decode(encoding), flush=True)


def _utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Driver:
    def __init__(self, feature, top, runner, launcher, environ, interval=None, depths=(), exit_codes=False,
                 start=False, keep_session=False, resume_handoff=False):
        self.feature, self.top, self.runner, self.launcher = feature, top, runner, launcher
        self.exit_codes = exit_codes or drive_result.unattended(environ)  # one exit code per WAKE reason
        self.released = resume_handoff
        self.start = start or resume_handoff
        if resume_handoff:  # Keep the pinned digest, but take a fresh lease after the previous owner released it.
            environ = environ.copy()
            environ.pop("FLOW_SESSION", None)
            environ.pop("FLOW_TAKEOVER", None)
        self.keep_session = keep_session or start or drive_result.unattended(environ)  # write session-<feature>
        limit = drive_session.minutes(environ)  # FLOW_DRIVE_MINUTES
        self.deadline = time.monotonic() + limit if limit else None
        self.limit_minutes = limit // 60 if limit else 0
        self.environ = environ
        self.call_timeout = call_timeout(environ)
        self.depths = list(depths)  # the --depth values: one `depth` call each, before the loop
        self.interval = progress_interval(environ) if interval is None else interval
        self.ticket, self.step, self.since = "-", "next", time.monotonic()
        self.due = self.since + self.interval
        self.digest = "new" if start else environ["FLOW_TRUST"]
        self.trusted = True  # false once the runner printed something other than TRUST first
        self.edits = []
        self.model_usage = []
        self.state = state.state_dir(top)
        self.handoff = self.state / ("handoff-%s.md" % feature)
        self.progress_log = self.state / ("progress-%s.log" % feature)
        self.replies = 0
        self.calls = 0
        self.feed, self.line, self.pending = None, "", False  # a picked-up spawn step, the step's line, a file to remove

    # -- progress: drive waits in slices and prints a line when one is due, so it needs no thread

    def mark(self, step, ticket=None):
        """drive is now in this step (of this ticket, when given): the minutes count from here. The next PROGRESS line
        stays due when it was: a run of short steps still prints one every interval."""
        self.step, self.since = step, time.monotonic()
        if ticket is not None:
            self.ticket = ticket

    def log(self, text):
        with open(str(self.progress_log), "a", encoding="utf-8") as out:
            out.write("%s %s\n" % (_utc_now(), redaction.text(text)))

    def tick(self):
        now = time.monotonic()
        if not self.interval or now < self.due:
            return
        while self.due <= now:
            self.due += self.interval
        line = "PROGRESS %s ticket %s %s %d min" % (self.feature, self.ticket, self.step, (now - self.since) // 60)
        print(line, flush=True)
        self.log(line)

    def patient(self, wait, seconds):
        """wait(timeout) until it returns, printing a progress line each interval; TimeoutExpired after seconds."""
        deadline = time.monotonic() + seconds
        while True:
            now = time.monotonic()
            left = deadline - now
            slice_ = min(left, max(0.0, self.due - now)) if self.interval else left
            try:
                return wait(max(0.0, slice_))
            except subprocess.TimeoutExpired:
                self.tick()
                if time.monotonic() >= deadline:
                    raise

    # -- the conductor, through flow-trust.py

    def call(self, *args, after=None):
        """One conductor call. Returns the lines after TRUST; a first line that is not TRUST is a stop."""
        before = ["--after-build", after[0], after[1]] if after else []
        argv = [sys.executable, "-I", "-c", blocks._RUNNER_LOADER, str(self.runner), blocks._RUNNER_PIN]
        env = dict(self.environ, FLOW_TRUST=self.digest)
        env["FLOW_ROLE_DISPATCH"] = "external" if self.launcher.name == "subagent" else "local"
        try:
            proc = subprocess.Popen(argv + before + [self.feature] + list(args), stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, encoding="utf-8", errors="replace", env=env,
                                    cwd=str(self.top))
            try:
                stdout, stderr = self.patient(lambda t: proc.communicate(timeout=t), self.call_timeout)
            except BaseException:
                proc.kill()
                proc.communicate()
                raise
        except subprocess.TimeoutExpired:
            raise Wake("stop", "flow-trust.py did not answer in %d seconds" % self.call_timeout, "")
        except (OSError, ValueError) as err:
            raise Wake("stop", "cannot run flow-trust.py: %s" % err, "")
        done = subprocess.CompletedProcess(proc.args, proc.returncode, stdout, stderr)
        lines = done.stdout.splitlines()
        found = blocks._TRUST_LINE.match(lines[0] + "\n") if lines else None
        if not found:
            self.trusted = False
            text = done.stdout.strip() or done.stderr.strip() or "flow-trust.py printed no TRUST line"
            for line in text.splitlines():
                print(redaction.text(line))
            raise Wake("stop", text, text)
        self.trusted = True
        previous_digest, self.digest = self.digest, found.group(1)
        if self.pending:
            # A truncated paired verdict still belongs to the original external dispatch.
            if any(line.startswith(paired.RETRY) for line in lines[1:]):
                if previous_digest != self.digest:
                    drive_spawn.refresh_digest(self.state, self.feature, previous_digest, self.digest)
            else:
                self.pending = False
                drive_spawn.remove(self.state, self.feature)
        self.released = args[0] == "next" and any(line.startswith("HANDOFF ") for line in lines[1:])
        self.write_resume()
        if self.keep_session and self.environ.get("FLOW_SESSION"):
            drive_session.write(self.state, self.feature, self.digest, self.environ["FLOW_SESSION"], self.released)
        return lines[1:]

    def action(self, lines):
        """The one line to act on: FLOW-EDIT lines are printed and kept, a STOP or any wake line ends the run."""
        rest = []
        for line in lines:
            if line.startswith("FLOW-EDIT"):
                self.edits.append(line)
                print(redaction.text(line))
            elif line.strip():
                rest.append(line)
        line = rest[0] if rest else ""
        print(redaction.text(line))
        found = wake_for(line, self.feature)
        if found:
            raise Wake(found[0], found[1], line)
        return line

    def checked(self, lines):
        """The lines of a call that must not stop the run: a STOP among them is a wake."""
        for line in lines:
            if line.startswith("STOP"):
                print(redaction.text(line))
                found = wake_for(line, self.feature)
                raise Wake(found[0], found[1], line)
        return lines

    # -- agents

    def reply_file(self):
        self.replies += 1
        return self.state / ("reply-%s-%d.txt" % (self.feature, self.replies))

    def start_all(self, jobs, targets=None):
        """Start every (agent, prompt) at once, wait for all; the replies come back in order. Each agent runs as its
        own process with its prompt and its output in files, so none waits on another's pipe. With the subagent
        launcher nothing starts: the step is handed back as WAKE spawn."""
        calls = [model_metrics.start(self.model_usage, self.launcher, agent, self.ticket) for agent, _ in jobs]
        if self.launcher.name == "subagent":
            raise Wake("spawn", drive_spawn.hand_out(self.state, self.feature, self.digest, self.step, self.line, jobs,
                                                     self.launcher, targets), self.line)
        files = [self.reply_file() for _ in jobs]
        procs, streams = [], []
        completed = False
        env = launch._environment()
        try:
            for (agent, prompt), reply in zip(jobs, files):
                if reply.is_file():
                    reply.unlink()
                argv = self.launcher.command(agent, prompt, self.top, reply)
                stdin, stdout, stderr = tempfile.TemporaryFile(), tempfile.TemporaryFile(), tempfile.TemporaryFile()
                streams.append((stdin, stdout, stderr))
                stdin.write(prompt.encode("utf-8"))
                stdin.seek(0)
                procs.append(subprocess.Popen(launch.resolved(argv), stdin=stdin, stdout=stdout, stderr=stderr,
                                              cwd=str(self.top), env=env, start_new_session=sys.platform != "win32"))
            deadline = time.monotonic() + AGENT_TIMEOUT
            cut = self.deadline is not None and self.deadline < deadline  # FLOW_DRIVE_MINUTES ends first
            deadline = min(deadline, self.deadline) if cut else deadline
            for proc in procs:
                self.patient(proc.wait, max(0.0, deadline - time.monotonic()))
            replies = []
            for (agent, prompt), reply, proc, (_, stdout, stderr), call in zip(jobs, files, procs, streams, calls):
                stdout.seek(0)
                said = stdout.read().decode("utf-8", errors="replace")
                stderr.seek(0)
                done = subprocess.CompletedProcess(proc.args, proc.returncode, said,
                                                   stderr.read().decode("utf-8", errors="replace"))
                model_metrics.finish(call, self.launcher, agent, done, self.top, self.feature, "drive")
                self.limited(agent, done)
                if launch.failed(self.launcher, done):
                    raise Wake("launcher", "%s through %s failed (exit %s)" %
                               (agent, self.launcher.name, done.returncode), "")
                replies.append(self.launcher.reply(done, reply) or "")
            completed = True
            return replies
        except (OSError, ValueError) as err:
            raise Wake("launcher", "cannot start %s through %s: %s. Install or fix that command, or pass --launcher"
                       % (jobs[min(len(procs), len(jobs) - 1)][0], self.launcher.name, err), "")
        except subprocess.TimeoutExpired:
            if cut:
                self.out_of_time("%s was stopped before it finished; its step is repeated" % jobs[0][0])
            raise Wake("launcher", "%s through %s did not finish in %d seconds. Check that command, or pass --launcher"
                       % (jobs[0][0], self.launcher.name, AGENT_TIMEOUT), "")
        finally:
            for proc in procs:
                # A launcher may exit before its children while a sibling times out.
                if not completed and (sys.platform != "win32" or proc.poll() is None):
                    processes.kill_tree(proc)
                    proc.wait()
            for pair in streams:
                for stream in pair:
                    stream.close()
            for reply in files:
                if reply.is_file():
                    reply.unlink()

    def out_of_time(self, what=None):
        """FLOW_DRIVE_MINUTES has run out: WAKE time, between steps."""
        if self.deadline is not None and time.monotonic() >= self.deadline:
            raise Wake("time", "drive ran for FLOW_DRIVE_MINUTES=%d minutes%s. Run drive again to carry on (with "
                       "--from-state on a fresh machine)" % (self.limit_minutes, ": " + what if what else ""), "")

    def limited(self, agent, done):
        """A usage or rate limit stopped the agent: WAKE limit before its reply reaches the conductor, so no attempt,
        verdict or answer is recorded and the next drive repeats the step."""
        check = getattr(self.launcher, "limit", None)
        found = check(done) if check else None
        if found:
            message, reset = found
            raise Wake("limit", "%s through %s stopped on a usage or rate limit: %s. Run drive again %s; the step is "
                       "repeated, not counted as a failed attempt" % (agent, self.launcher.name, message,
                                                                    "after it resets (%s)" % reset if reset else
                                                                    "once the limit has reset"), "", reset)

    def scouts(self):
        self.mark("scouts")
        lines = self.checked(self.call("scouts"))
        found = [line.split(None, 3) for line in lines if line.startswith("SCOUT ")]
        if not found:
            return
        for parts in found:
            if len(parts) != 4:
                raise Wake("unknown", "the conductor said %r, which drive does not know. Handle it as the skill says"
                           % " ".join(parts), " ".join(parts))
        jobs, targets = [], []
        for _, k, agent, target in found:
            where = self.top / target
            if not where.resolve().is_relative_to(self.top.resolve()):
                raise Wake("stop", "the conductor named a scout file outside the repo: %s" % target, "")
            text = "\n".join(self.checked(self.call("scout-prompt", k))) + "\n"
            jobs.append((agent, text))
            targets.append(where)
        for target, reply in zip(targets, self.start_all(jobs, targets)):
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(reply, encoding="utf-8")

    def prompt_text(self):
        """`prompt file`: the one-line prompt for each PROMPT-FILE line."""
        lines = self.checked(self.call("prompt", "file"))
        found = [PROMPT_FILE.match(line) for line in lines]
        found = [match for match in found if match]
        if not found:
            raise Wake("unknown", "prompt file printed no PROMPT-FILE line: %r" % "\n".join(lines), "\n".join(lines))
        return ["Read %s in full (its sha256 is %s) and follow it as your whole prompt." % match.groups()
                for match in found]

    def agent_step(self, agent, saved=None, scouts=True, step="build"):
        """Scouts, then the prompt files, then the agent(s); keep paired replies in their assigned files."""
        feed, self.feed = self.feed, None  # a picked-up step: its scouts are filed, or its agents have replied
        if feed and feed.step != "scouts":
            replies = feed.replies
        else:
            if scouts and not feed:
                self.scouts()
            self.mark(step)
            prompts = self.prompt_text()
            replies = self.start_all([(agent, text) for text in prompts])
        after = None
        if step == "build" and any(engineering.marked(text) for text in replies):
            saved = "flow-build-%s.txt" % self.feature
            words = self.line.split()
            after = (words[1], words[3])
        if saved:
            if step == "review" and len(replies) == 2:
                if feed and feed.step != "scouts":
                    path = feed.paths[0]
                else:
                    paths = [self.state / Path(drive_spawn.PROMPT_LINE.match(p).group(1)).with_suffix(".reply").name
                             for p in prompts]
                    for job, body in zip(paths, replies):
                        drive_spawn.write_private(job, body)
                    path = paths[0]
            else:
                path = self.state / saved
                drive_spawn.write_private(path, "\n".join(replies))
            lines = self.checked(self.call("verdict", str(path), after=after))
            correction = next((line for line in lines if line.startswith(paired.RETRY)), "")
            if correction:
                if self.launcher.name == "subagent":
                    action = "Then rerun the driver with the original session."
                else:
                    action = "Submit verdict %s with the original session, then resume." % path
                raise Wake("stop", correction + " " + action, self.line)

    # -- the loop

    def loop(self):
        after = None
        while True:
            self.calls += 1
            if self.calls > MAX_CALLS:
                raise Wake("stop", "drive made %d rounds with the conductor without finishing" % MAX_CALLS, "")
            if self.feed:
                line = self.feed.line
            else:
                self.out_of_time()
                self.mark("next")
                line = self.action(self.call("next", after=after))
            self.line = line
            words = line.split()
            found = TICKET_PATH.search(line)
            self.ticket = found.group(1) if found else "-"
            after = None
            kind = words[0]
            if kind == "BUILD":
                self.agent_step("ticket-builder")
                after = (words[1], words[3])
            elif kind == "REVIEW":
                self.agent_step("ticket-reviewer", "flow-review-%s.txt" % self.feature, step="review")
            elif kind == "ASK":
                role = words[1]
                self.agent_step("flow-advisor" if role in ADVISED else "flow-" + role,
                                "flow-ask-%s.txt" % self.feature, step="ask")
            elif kind == "TEST":
                self.agent_step("flow-tester", scouts=False, step="test")
            else:
                self.decide(words[1], words[3])

    def decide(self, role, step):
        feed, self.feed = self.feed, None
        self.mark("decide")
        if feed:
            reply = feed.replies[0]
        else:
            text = "\n".join(self.checked(self.call("decide", step, "prompt"))) + "\n"
            reply = self.start_all([(role, text)])[0]
        path = self.state / ("flow-decide-%s.txt" % self.feature)
        path.write_text(reply, encoding="utf-8")
        self.checked(self.call("decide", step, str(path)))

    def run(self):
        try:
            cli = getattr(self.launcher, "name", None)
            if cli in ("claude", "codex") and not shutil.which(cli):
                raise Wake("launcher", "cannot start %s through %s: it is not on PATH. Install or fix that command, "
                           "or pass --launcher" % (cli, cli), "")
            if self.start:
                self.start_run()
            self.pick_up()
            self.depth_calls()
            policy = drive_unattended.from_driver(self)  # FLOW_UNATTENDED=1: what drive may do with no person
            while True:
                try:
                    self.loop()
                except Wake as wake:
                    if policy is None or not policy.handle(wake):
                        raise
        except Wake as wake:
            return self.finish(wake)
        except (Exception, KeyboardInterrupt) as err:  # any other failure still ends in one WAKE line
            return self.finish(Wake("stop", "drive failed: %s: %s. Report it and show python3 scripts/flow-status.py %s"
                                    % (type(err).__name__, err, self.feature), ""))

    def start_run(self):
        """--start: take the feature with `start`, as an agent-driven run, and keep its token for every later call."""
        self.mark("start")
        saved = dict(self.environ)
        self.environ.setdefault("FLOW_DRIVER", "agent")
        try:
            lines = self.checked(self.call("start"))
        finally:
            driver = self.environ.get("FLOW_DRIVER")
            self.environ = saved
        found = [line.split()[1] for line in lines if line.startswith("OK ") and len(line.split()) == 2]
        if not found:
            raise Wake("stop", "start did not take %s: %s" % (self.feature, " ".join(lines) or "no reply"),
                       "\n".join(lines))
        self.environ["FLOW_SESSION"] = found[0]
        print("STARTED %s driver %s" % (self.feature, driver))
        drive_session.write(self.state, self.feature, self.digest, found[0])

    def depth_calls(self):
        """One `depth` call for each --depth value, its reply lines printed; a refusal is printed and the run goes
        on, a STOP is a wake. A picked-up spawn file stays pending for the step's own first call."""
        pending, self.pending = self.pending, False
        try:
            for value in self.depths:
                self.mark("depth")
                for line in self.checked(self.call("depth", *value.split())):
                    if line.strip():
                        print(line, flush=True)
        finally:
            self.pending = pending

    def pick_up(self):
        """A pending spawn file: carry its step on with the saved replies, before any conductor call."""
        try:
            self.feed = drive_spawn.pick_up(self.state, self.top, self.feature, self.digest,
                                            lambda line: wake_for(line, self.feature), self.launcher)
        except drive_spawn.Handback as err:
            raise Wake(err.reason, err.text, err.line)
        self.pending = self.feed is not None

    # -- the handoff file

    def resume_line(self):
        if self.released and self.keep_session:
            return "feature-flow drive %s --from-state" % self.feature
        token = self.environ.get("FLOW_SESSION")
        if not token:  # --start before start has answered: there is no run to resume yet
            return "feature-flow drive %s --start" % self.feature
        return "FLOW_TRUST=%s FLOW_SESSION=%s feature-flow drive %s" % (self.digest, token, self.feature)

    def write_atomic(self, text):
        self.state.mkdir(parents=True, exist_ok=True)
        handle, name = tempfile.mkstemp(dir=str(self.state), prefix=".handoff-", suffix=".tmp")  # mode 0600
        try:
            with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as out:
                out.write(text)
            os.replace(name, str(self.handoff))
        except BaseException:
            if os.path.exists(name):
                os.unlink(name)
            raise

    def write_resume(self):
        if not self.handoff.is_file() or self.handoff.is_symlink():
            return self.write_handoff("WAKE none yet: drive is running", "")
        text = self.handoff.read_text(encoding="utf-8")
        text, count = re.subn(r"(?ms)^(## Resume\n\n).*?(\n\n## )",
                              lambda m: m.group(1) + self.resume_line() + m.group(2), text, count=1)
        if not count:  # the section was edited or damaged: rebuild the whole file
            return self.write_handoff("WAKE none yet: drive is running", "")
        self.write_atomic(text)

    def stands(self):
        script = doctor.scripts_folder(self.top, require_package=True) / "flow-status.py"
        argv = [sys.executable, "-I", str(script), self.feature]
        if not script.is_file():  # a personal install has no scripts/flow-status.py: the package prints the same table
            code = "import sys; sys.path.insert(0, %r); from feature_flow.command import main; sys.exit(main(sys.argv[1:]))"
            argv = [sys.executable, "-I", "-c", code % str(Path(__file__).resolve().parents[2]), "status", self.feature]
        env = {k: v for k, v in self.environ.items() if k not in launch.SESSION_VARIABLES}
        done = subprocess.run(argv, capture_output=True, encoding="utf-8",
                              errors="replace", cwd=str(self.top), env=env)
        return done.stdout.strip() or done.stderr.strip() or "no status"

    def followups(self):
        path = self.top / (self.environ.get("FLOW_DIR") or "plans") / self.feature / "followups.md"
        try:
            inside = path.resolve().is_relative_to(self.top.resolve())
            text = path.read_text(encoding="utf-8").strip() if inside and path.is_file() else ""
        except OSError:
            text = ""
        return text or "none"

    def write_handoff(self, wake_line, line):
        edits = "\n".join(self.edits) or "none"
        self.write_atomic("# Handoff: %s\n\nUpdated: %s\n\n## Resume\n\n%s\n\n## Last wake\n\n%s\n%s\n\n## Flow edits\n\n"
                          "%s\n\n## Where the run stands\n\n%s\n\n## Open follow-ups\n\n%s\n"
                          % (self.feature, _utc_now(), self.resume_line(), wake_line, line, edits, self.stands(),
                             self.followups()))

    def finish(self, wake):
        self.interval = 0  # no PROGRESS line comes after the WAKE line
        line = redaction.text("WAKE %s: %s" % (wake.reason, wake.text), self.environ.get("FLOW_SESSION"))
        try:
            self.write_handoff(line, redaction.text(wake.line))
        except (Exception, KeyboardInterrupt) as err:
            line += " (handoff not written: %s)" % " ".join(str(err).split())
        try:
            self.log(line)
        except (Exception, KeyboardInterrupt) as err:
            line += " (progress log not written: %s)" % " ".join(str(err).split())
        code = drive_result.exit_code(wake.reason) if self.exit_codes else 0
        try:
            result = drive_result.record(self.top, self.feature, self.environ, wake, code, _utc_now(),
                                         evaluate=drive_result.unattended(self.environ))
            if getattr(self.launcher, "router", None):
                result.update(model_policy=self.launcher.router.policy, model_usage=model_metrics.safe(self.model_usage),
                              model_binding=self.launcher.router.fingerprint())
            drive_result.write(self.state, self.feature, result)
        except (Exception, KeyboardInterrupt) as err:
            line += " (result file not written: %s)" % " ".join(str(err).split())
        if self.trusted:
            print("TRUST %s" % self.digest)
        _say(line)
        return code


def _parse(argv):
    """(feature, launcher name or None, the --depth values, whether --print-timeout was given, the flags given of
    --exit-codes, --start and --from-state)."""
    feature, name, depths, show, flags = None, None, [], False, set()
    args = list(argv)
    while args:
        arg = args.pop(0)
        if arg == "--launcher":
            if not args:
                raise Usage("--launcher needs a value")
            name = args.pop(0)
        elif arg == "--depth":
            if not args or not args[0].strip():
                raise Usage('--depth needs a value: "<story> <action> ... <reason>"')
            depths.append(args.pop(0))
        elif arg == "--print-timeout":
            show = True
        elif arg in ("--exit-codes", "--start", "--from-state"):
            flags.add(arg)
        elif arg.startswith("-") or feature is not None:
            raise Usage("unexpected argument %s" % arg)
        else:
            feature = arg
    if feature is None:
        raise Usage("a feature name is needed")
    if {"--start", "--from-state"} <= flags:
        raise Usage("--start and --from-state cannot be used together: --start takes the feature, --from-state "
                    "carries on a run already taken")
    return feature, name, depths, show, flags


def main(argv):
    try:
        feature, name, depths, show, flags = _parse(argv)
        if not state.plain_feature(feature) or not feature.isprintable():
            raise Usage("the feature must be a plain folder name, not %s" % feature)
        try:
            timeout = call_timeout(os.environ)
        except ValueError as err:
            raise Usage(str(err))
        if show:
            print("CALL-TIMEOUT %d" % timeout)
            return 0
        top = block_api.project_root()
        if top is None or Path.cwd().resolve() != top:
            raise Usage("run drive from the top of the feature's Git worktree")
        if os.environ.get("FLOW_TRUSTED") == "1":
            raise Usage("drive runs through flow-trust.py itself: start it directly, not inside flow-trust.py")
        environ = dict(os.environ)
        resume_handoff = False
        if "--from-state" in flags:
            try:
                session = drive_session.read(state.state_dir(top), feature)
                resume_handoff = bool(session.pop("HANDOFF", None))
                environ.update(session)
            except (drive_session.Refused, OSError) as err:
                raise Usage(str(err))
        for name_ in ("FLOW_TRUST", "FLOW_SESSION"):
            if not environ.get(name_) and "--start" not in flags:
                raise Usage("%s is not set: pass the latest TRUST digest and the session token from start, or use "
                            "--start or --from-state" % name_)
        try:
            drive_session.minutes(environ)
            drive_unattended.settings(environ)
        except ValueError as err:
            raise Usage(str(err))
        try:
            interval = progress_interval(os.environ)
        except ValueError as err:
            raise Usage(str(err))
        try:
            name = name or os.environ.get("FLOW_LAUNCHER") or "claude"
            launcher = launch.get(name)
            launcher.router = model_policy.for_feature(launcher.name, top, feature, environ)
            model_policy.check_binding(launcher.router, top, feature, "--from-state" in flags)
        except (ValueError, OSError) as err:
            raise Usage(str(err))
        runner = doctor.scripts_folder(top, require_package=True) / "flow-trust.py"
        if not runner.is_file():
            raise Usage("flow-trust.py is not installed: %s" % runner)
    except Usage as err:
        sys.stderr.write("feature-flow drive: %s\n%s\n" %
                         (redaction.text(str(err), os.environ.get("FLOW_SESSION")), USAGE))
        return 2
    return Driver(feature, top, runner.resolve(), launcher, environ, interval, depths, "--exit-codes" in flags,
                  "--start" in flags, "--from-state" in flags, resume_handoff).run()
