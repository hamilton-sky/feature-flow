#!/usr/bin/env python3
"""The trusted check in front of every conductor call.

usage: SKYWRIGHTS_INTERNAL='{"trust": "<last TRUST digest | new>", "session": "<token>"}' python3 -I scripts/flow-trust.py [--after-build <ticket> <sha>] <feature> <command> [args...]
       [SKYWRIGHTS_INTERNAL='{"trust": "<digest>"}'] python3 -I scripts/flow-trust.py <feature> --diagnose

SKYWRIGHTS_INTERNAL is the one private channel: a JSON object of text values that this runner passes on to the
conductor (trust, session, takeover, trust_accept, invoke, auto). The session token stays out of the command line
this way. Any FLOW_* variable stops the call: no FLOW_* name is read since 0.76.0.

It hashes the flow's own files (the conductor, its package, guides, roles, skills and the run
state), refuses to call the conductor when they differ from the digest the session passed as
"trust", runs the conductor, and prints `TRUST <digest>` for the session to pass next time.
It stops when the flow's code changed during the call, or when the run state is not what the
conductor reported saving. When the digest does not match it says why, as far as the evidence
allows: an older digest whose code half still matches (`"trust_accept": "saved-state"`, on the
user's yes, carries on when the run state is as the last call saved it), files that really
changed, or that it cannot tell. A supervisor completes an accepted call even if the caller is
interrupted. Its verified reply can be recovered with "trust_accept": "completed-step".
`--diagnose` in place of the command says the same and runs nothing. After a BUILD, `--after-build <ticket> <sha>` accepts a code change
(never a state change) when the ticket at <sha> has `Floor: allow flow-edit`.

It imports nothing from the repo, on purpose: it is the code that decides whether the flow's
files on disk were changed, so it must not run any of them. The skill's loader checks this
file's sha256 against the hash pinned in the skill and runs those same bytes with `exec`, so
nothing a subagent can write decides the check. Standard library only, Python 3.9+.
"""
import sys

if not (sys.flags.isolated or getattr(sys.flags, "safe_path", 0)):
    first = sys.path.pop(0)  # our own folder, out of the way: nothing there may shadow a module
    import os

    own = os.path.dirname(os.path.realpath(globals().get("__file__") or sys.argv[1]))
    if os.path.normcase(os.path.realpath(first or os.curdir)) != os.path.normcase(own):
        sys.path.insert(0, first)  # not our own folder (started some other way): put it back
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path

USAGE = ("STOP usage: SKYWRIGHTS_INTERNAL='{\"trust\": \"<last TRUST digest | new>\", \"session\": \"<token>\"}' python3 -I scripts/flow-trust.py "
         "[--after-build <ticket> <sha>] <feature> <command> [args...]")
NO_TRUST = "STOP pass trust in SKYWRIGHTS_INTERNAL: the last TRUST digest, or new on this session's first call"
CHANGED = "STOP flow files changed since the last step: %s"
STALE = ("STOP the TRUST digest you passed looks like an older one: %s. pass the digest from the last TRUST line. if "
         "that is lost, show the user the run state (.skywrights/state/flow-<feature>.state), and only on their yes "
         "run the same command again with trust_accept saved-state in SKYWRIGHTS_INTERNAL")
UNKNOWN = ("STOP the TRUST digest does not match, and the evidence cannot say why: %s. run `skywrights doctor %s` "
           "and show the user; do not carry on until they have looked")
ACCEPTED = "TRUST-ACCEPTED saved-state: the flow code is unchanged since the digest; accepted the run state %s"
NEW_FEATURE = ("STOP no earlier conductor call for %s in this repo, so the trust digest cannot be its digest: a TRUST digest "
               "belongs to one feature. on a feature's first call pass trust new in SKYWRIGHTS_INTERNAL")
UNREADABLE = ("STOP cannot read the ticket %s at %s, so no flow edit can be accepted. pass the ticket's path in the "
              "repo and a commit: --after-build <ticket path> <sha>")
CHANNEL = "SKYWRIGHTS_INTERNAL"
OLD_NAMES = ("STOP %s %s set, and no FLOW_* variable is read since 0.76.0. unset %s. "
             "docs/commands-and-settings.md#from-075-settings maps each old name to its replacement")
KILLED = "STOP the conductor was killed by signal %d"
DURING = "STOP flow code changed during %s: %s"
STATE_CHANGED = "STOP the run state was changed by something other than the conductor during %s"
NO_REPORT = "STOP the conductor did not report its state (it crashed?) during %s"
SCRIPTS = ("flow.py", "flow-status.py", "gate.py", "floor-guard.py", "flow-view.py", "flow-trust.py")
GUIDES = ("build.md", "review.md", "review-quality.md", "review-single.md", "review-feature.md", "plan.md", "plan-review.md", "replan.md", "test.md", "debug.md")  # prompts.GUIDES + debug.md
SKILL_GUIDES = ("brainstorm.md", "brief.md", "fix.md", "show.md")  # read by the skills themselves
LENSES = ("positive.md", "researcher.md", "open-minded.md", "artistic.md", "ux.md", "security.md")  # guides/lenses/
BUILDERS = ("frontend.md", "backend.md", "docs.md")  # guides/builders/, builders.NAMES
TEMPLATES = ("brainstorm.md", "commands.md", "learnings.md", "map.md", "spec.md", "ticket.md", "ui-mockup.md")  # guides/templates/
ROLES = ("ticket-builder.md", "ticket-reviewer.md", "feature-planner.md", "plan-reviewer.md", "flow-scout.md",
         "flow-web.md", "flow-advisor.md", "flow-architect.md", "flow-designer.md", "flow-po.md", "flow-skeptic.md", "flow-tester.md",
         "flow-lens.md")  # prompts.ROLES
OWNED = (".skywrights/skywrights", ".skywrights/guides", ".skywrights/agents",
         ".claude/skills/skywrights", ".agents/skills/skywrights", ".agents/flow-roles")
STATE_DIR = Path(".skywrights") / "state"
STATE_KINDS = ("state", "findings")
RECEIPT_LIMIT = 4 * 1024 * 1024
STEP_RUNNING = "another trusted conductor step is still running for %s; wait and run --diagnose"
STEP_COMPLETED = ("the previous trusted step (%s) completed. show the user the run state and, on their approval, "
                  "repeat the exact command with the same trust and session and "
                  "trust_accept completed-step in SKYWRIGHTS_INTERNAL to retrieve its verified reply")
STEP_UNKNOWN = ("the interrupted step has no verifiable reply for this checkout and checkpoint. run "
                "`skywrights doctor %s` and show the user the state, findings and Git changes before continuing")
BOOTSTRAP = (
    "import hashlib,sys;"
    "b=open(sys.argv[1],'rb').read().replace(b'\\r\\n',b'\\n');"
    "sys.exit('flow-trust.py changed before the supervisor started') if hashlib.sha256(b).hexdigest()!=sys.argv[2] "
    "else exec(compile(b,'flow-trust','exec'),{'__name__':'__main__','_SUPERVISING':True})"
)


def channel():
    """The private channel (SKYWRIGHTS_INTERNAL) as a dict of text values; empty when it is unset or not a JSON object."""
    try:
        data = json.loads(os.environ.get(CHANNEL) or "{}")
    except ValueError:
        return {}
    return {key: str(value) for key, value in data.items()} if isinstance(data, dict) else {}


def legacy():
    """The FLOW_* variables set: none is read since 0.76.0, so any of them stops the call."""
    return sorted(key for key in os.environ if key.startswith("FLOW_"))


def started():
    """(the folder this file is in, its own arguments), for both ways it can be started:
    directly (`__file__` set) or as `exec` of its bytes by the skill's loader, where
    sys.argv is ['-c', <this file>, <pinned sha>, args...]."""
    if "__file__" in globals():
        return Path(__file__).resolve().parent, sys.argv[1:]
    return Path(sys.argv[1]).resolve().parent, sys.argv[3:]


def parse(args):
    """(feature, command, the conductor's other args, (ticket, sha) or None), or None on a usage error."""
    after = None
    if "--after-build" in args:  # before the feature, as the usage says, or anywhere after it
        at = args.index("--after-build")
        if len(args) < at + 3:
            return None
        after = (args[at + 1], args[at + 2])
        args = args[:at] + args[at + 3:]
    if len(args) < 2:
        return None
    feature = args[0]
    if not feature or not feature.isprintable() or feature.startswith("-") or feature in (".", "..") or any(c in feature for c in "/\\:"):
        return None
    return feature, args[1], args[2:], after


def toplevel():
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, universal_newlines=True)
    except OSError:
        out = None
    if out is not None and out.returncode == 0 and out.stdout.strip():
        return Path(out.stdout.strip()).resolve()
    return Path(os.getcwd()).resolve()


def home(variable, name):
    """$variable, else $HOME/name with an unset HOME read as empty, as the installer does."""
    return Path(os.environ.get(variable) or os.environ.get("HOME", "") + "/" + name).resolve()


def tree(folder, chain=frozenset()):
    """Every file under folder, skipping __pycache__/ and *.pyc. Linked folders are followed,
    since Python imports through them, and listed themselves so adding one changes the hash;
    one that loops back to a folder on its own path is listed but not entered again."""
    real = os.path.realpath(str(folder))
    if real in chain:
        return []
    try:
        names = sorted(os.listdir(str(folder)))
    except OSError:
        return []
    found = []
    for entry in names:
        path = folder / entry
        if path.is_symlink() and path.is_dir():
            found.append(path)
        if path.is_dir():
            if entry != "__pycache__":
                found += tree(path, chain | {real})
        elif not entry.endswith(".pyc"):
            found.append(path)
    return found


def code_files(here, top):
    """The flow's code files, as spec.md § Design "What is hashed" lists them (missing ones are skipped later)."""
    parent = here.parent
    found = [here / name for name in SCRIPTS] + tree(parent / "skywrights")
    found += [parent / "guides" / name for name in GUIDES + SKILL_GUIDES] + [parent / "agents" / name for name in ROLES]
    found += [parent / "guides" / "templates" / name for name in TEMPLATES]
    found += [parent / "guides" / "lenses" / name for name in LENSES]
    found += [parent / "guides" / "builders" / name for name in BUILDERS]
    found += tree(parent / "packages" / "forkboard" / "forkboard")  # the review page in a checkout or the plugin
    for rel in OWNED:
        found += tree(top / rel)
    found += [top / ".claude" / "agents" / name for name in ROLES]
    claude = home("CLAUDE_HOME", ".claude")
    found += tree(claude / "skills" / "skywrights") + [claude / "agents" / name for name in ROLES]
    found += tree(home("AGENTS_HOME", ".agents") / "skills" / "skywrights")
    found += tree(home("SKYWRIGHTS_HOME", ".skywrights"))
    return [path for path in found if not under(path, top / STATE_DIR)]


def state_files(top, feature):
    return [top / STATE_DIR / ("flow-%s.%s" % (feature, kind)) for kind in STATE_KINDS]


def under(path, folder):
    try:
        path.relative_to(folder)
        return True
    except ValueError:
        return False


def roots(here):
    """The places the flow's code outside the repo is installed in, each with the label its files are named by, so
    the same version installed again at another path (a fresh CI runner, another Python) hashes the same."""
    return [("<install>", here.parent), ("<claude-home>", home("CLAUDE_HOME", ".claude")),
            ("<agents-home>", home("AGENTS_HOME", ".agents")),
            ("<skywrights-home>", home("SKYWRIGHTS_HOME", ".skywrights"))]


def name(path, top, places=()):
    """In-repo paths relative and POSIX; a path under one of places (the deepest that holds it) as `<label>/rest`;
    any other absolute POSIX."""
    if under(path, top):
        return path.relative_to(top).as_posix()
    held = [(len(root.parts), label, root) for label, root in places if under(path, root)]
    if held:
        _, label, root = max(held)
        return "%s/%s" % (label, path.relative_to(root).as_posix())
    return path.as_posix()


def hash_files(paths, top, places=()):
    """{name: sha256 of the file} for the paths that are files; a linked folder hashes as
    the sha256 of `link <its real path>`, and a link to nothing as `link <its target text>`,
    so swapping either is noticed."""
    each = {}
    for path in paths:
        if path.is_dir():
            each[name(path, top, places)] = link_hash(os.path.realpath(str(path)))
        elif path.is_file():
            try:
                each[name(path, top, places)] = hashlib.sha256(path.read_bytes()).hexdigest()
            except OSError:
                each[name(path, top, places)] = "unreadable"
        elif path.is_symlink():
            try:
                each[name(path, top, places)] = link_hash(os.readlink(str(path)))
            except OSError:
                each[name(path, top, places)] = "unreadable"
    return each


def link_hash(target):
    return hashlib.sha256(("link " + target).encode("utf-8", "surrogateescape")).hexdigest()


def snapshot(here, top, feature):
    """(code {name: sha256}, state {name: sha256})."""
    return hash_files(code_files(here, top), top, roots(here)), hash_files(state_files(top, feature), top)


def part(each):
    whole = hashlib.sha256()
    for key in sorted(each):
        whole.update(key.encode("utf-8") + b"\0" + each[key].encode("ascii") + b"\0")
    return whole.hexdigest()[:16]


def digest(code, state):
    return "%s.%s" % (part(code), part(state))


def trust_path(top, feature):
    return top / STATE_DIR / ("flow-%s.trust" % feature)


def changed(before, after):
    return sorted(key for key in set(before) | set(after) if before.get(key) != after.get(key))


def saved_list(top, feature):
    """The per-file list the last call wrote, or None when there is none or it does not parse."""
    try:
        before = json.loads(trust_path(top, feature).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(before, dict) or not all(isinstance(v, str) for v in before.values()):
        return None
    return before


def diagnose(top, feature, trust, code, state):
    """(kind, why) for a trust digest that is not the digest of the files now. kind is
    `stale` (an older digest: the code half proves the flow code is unchanged since it, and the
    run state is what the last call saved), `changed` (files really changed since the digest:
    the saved list hashes to the digest's code half, so the names it gives are proven), or
    `unknown` (the evidence cannot say which). The saved list is never trusted on its own: a
    conclusion that rests on it says so."""
    halves = trust.split(".")
    if len(halves) != 2 or not all(len(h) == 16 and all(c in "0123456789abcdef" for c in h) for h in halves):
        return "unknown", "%s is not a TRUST digest (<16 hex>.<16 hex>)" % (trust[:40] or "(empty)")
    saved = saved_list(top, feature)
    names = set(name(path, top) for path in state_files(top, feature))
    saved_code = None if saved is None else {k: v for k, v in saved.items() if k not in names}
    saved_state = None if saved is None else {k: v for k, v in saved.items() if k in names}
    if saved is not None and part(saved_code) == halves[0] and part(saved_state) == halves[1]:
        return "changed", ", ".join(changed(saved, dict(code, **state)))  # the list is the digest's: names proven
    if halves[0] == part(code):
        if saved is not None and saved_state == state and part(saved_code) == part(code):
            return "stale", ("the flow code is as it was at that digest (checked against the digest itself). the run "
                             "state differs from it and is what the last conductor call saved by %s, which is not "
                             "proof: a digest from an earlier call looks like this, and so would a state and list both "
                             "rewritten since" % name(trust_path(top, feature), top))
        return "unknown", ("the flow code is as it was at that digest, but the run state is not what the last "
                           "conductor call saved%s, so nothing says whether the conductor or something else wrote it"
                           % ("" if saved is not None else " (there is no saved list to compare)"))
    if saved_code is not None and part(saved_code) == halves[0]:
        return "changed", ", ".join(changed(saved_code, code))  # the list's code half is the digest's: proven
    if saved is None:
        return "unknown", "the flow code is not what the digest says, and there is no saved list to name what changed"
    if part(saved_code) == part(code):
        return "unknown", ("the digest matches neither the files now nor the last saved list: it may be from before "
                           "an accepted change (an upgrade, a resume), or the list was rewritten")
    return "unknown", ("the digest matches neither the files now nor the last saved list. the list, unchecked, names "
                       "%s" % (", ".join(changed(saved_code, code)) or "nothing"))


def named_changes(top, feature, now):
    """The paths that differ from the per-file list the last call wrote. That list is untrusted:
    it only names paths once the digest has already decided to stop."""
    try:
        before = json.loads(trust_path(top, feature).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        before = None
    if not isinstance(before, dict):
        return "(no earlier list to name them)"
    names = changed(before, now)
    return ", ".join(names) if names else "(the earlier list names none of them)"


def replace_file(path, text):
    """Write a new regular file beside path and move it into place, so a symlink planted at path is replaced, never followed."""
    handle, temp = tempfile.mkstemp(dir=str(path.parent), prefix=".flow-trust-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as out:
            out.write(text)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp, str(path))
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def write_list(top, feature, each):
    folder = top / STATE_DIR
    folder.mkdir(parents=True, exist_ok=True)
    ignore = folder / ".gitignore"
    if ignore.is_symlink() or not ignore.is_file():
        replace_file(ignore, "*\n")
    replace_file(trust_path(top, feature), json.dumps(each, sort_keys=True, indent=1) + "\n")


def run_conductor(here, feature, command, rest, trust, step, expected_state):
    """Run flow.py isolated, with a fresh empty pycache_prefix so no planted .pyc is loaded."""
    cache = tempfile.mkdtemp(prefix="flow-trust-pycache-")
    try:
        args = [sys.executable, "-I", "-B", "-X", "pycache_prefix=" + cache, str(here / "flow.py"), feature, command] + rest
        env = dict(os.environ)
        env[CHANNEL] = json.dumps(dict(channel(), trusted="1", trust=trust, trust_step=step,
                                       trust_step_state=expected_state), sort_keys=True)
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            result = subprocess.run(args, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err)
            out_size, err_size = out.tell(), err.tell()
            out.seek(0)
            err.seek(0)
            if out_size + err_size <= RECEIPT_LIMIT - 4096:
                result.stdout, result.stderr = out.read(), err.read()
            else:
                # Preserve the conductor's final state report even if it emits an unusually large reply.
                err.seek(max(0, err_size - 4096))
                _, report = split_report(err.read())
                result.stdout = b"STOP the conductor reply exceeded 4 MiB; inspect the run state and logs\n"
                result.stderr = (report + "\n").encode("ascii", "replace") if report else b""
                if result.returncode == 0:
                    result.returncode = 1
            return result
    finally:
        shutil.rmtree(cache, ignore_errors=True)


def read_ticket(top, ticket, sha):
    """The ticket's text at sha, or None when it cannot be read: a bad sha, a path outside the top, a
    failed git call or a missing blob. Read with --no-replace-objects so a `git replace` cannot swap the blob."""
    if not all(c in "0123456789abcdefABCDEF" for c in sha) or not 4 <= len(sha) <= 64:
        return None
    path = Path(ticket)
    if path.is_absolute():
        if not under(path.resolve(), top):
            return None
        path = path.resolve().relative_to(top)
    try:
        out = subprocess.run(["git", "--no-replace-objects", "cat-file", "blob", "%s:%s" % (sha, path.as_posix())],
                             cwd=str(top), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return None
    if out.returncode != 0:
        return None
    return out.stdout.decode("utf-8", "replace")


def allows_flow_edit(top, ticket, sha):
    """True when the ticket's blob at sha has a `Floor:` line that lists flow-edit. The Floor line is
    parsed as floorguard.allow_line does: the first one in the first 20 lines."""
    text = read_ticket(top, ticket, sha)
    if text is None:
        return False
    for line in text.split("\n")[:20]:
        if line.startswith("Floor:"):
            allow = re.sub(r"^floor:[ \t]*allow[ \t]*", "", line.lower(), count=1)
            return "flow-edit" in allow.replace(",", " ").split()
    return False


def flow_edit(top, feature, trust, after, code, state):
    """The code paths a flow-edit build may change, or None when the change is not accepted:
    the state part must match exactly, and the ticket at its base must allow flow-edit.
    The .trust list only names the paths."""
    if after is None or trust.split(".")[1:] != [part(state)]:
        return None
    if not allows_flow_edit(top, after[0], after[1]):
        return None
    return named_changes(top, feature, dict(code, **state))


def state_as_saved(report, state, top, feature):
    """True when the conductor's `flow-state <state> <findings>` line matches both files now."""
    fields = (report or "").split()
    if len(fields) != 3 or fields[0] != "flow-state":
        return False
    for path, said in zip(state_files(top, feature), fields[1:]):
        if (None if said == "none" else said) != state.get(name(path, top)):
            return False
    return True


def split_report(err):
    """(stderr without the conductor's final `flow-state` line, that line or None)."""
    lines = err.splitlines(True)
    if lines and lines[-1].startswith(b"flow-state "):
        return b"".join(lines[:-1]), lines[-1].strip().decode("ascii", "replace")
    return err, None


def with_digest(out, command, feature, trusted):
    """The conductor's stdout given the digest when it is the one-line `HANDOFF <invoke> <feature>`
    reply of `next`, so the next session can pass it as trust on its first call. Any other
    output (a prompt that quotes such a line, say) is left alone. The line ending is kept."""
    text = out.rstrip(b"\r\n")
    if (command == "next" and text.startswith(b"HANDOFF ") and b"\n" not in text and b"\r" not in text
            and text.endswith(b" " + feature.encode("utf-8", "surrogateescape"))):
        return text + b" " + trusted.encode("ascii") + out[len(text):]
    return out


def summary(top, feature):
    """The run state's main keys as one line, so the user sees what trust_accept saved-state accepted."""
    try:
        text = state_files(top, feature)[0].read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "(none)"
    pairs = dict(line.split("=", 1) for line in text.splitlines() if "=" in line)
    keys = ("phase", "num", "ticket", "base", "plan_sha", "repair_sha", "owner")
    return " ".join("%s=%s" % (k, pairs[k][:16]) for k in keys if pairs.get(k)) or "(empty)"


def step_path(top, feature):
    return top / STATE_DIR / ("flow-%s.step" % feature)


def read_step(top, feature):
    """An absent record and an unreadable or malformed record have different recovery paths."""
    path = step_path(top, feature)
    if path.is_symlink() or (path.exists() and not path.is_file()):
        return {}
    try:
        with path.open("rb") as handle:
            step = json.loads(handle.read(2 * RECEIPT_LIMIT))
    except FileNotFoundError:
        return None
    except (OSError, ValueError, RecursionError):
        return {}
    return step if isinstance(step, dict) else {}


def write_step(top, feature, step):
    replace_file(step_path(top, feature), json.dumps(step) + "\n")


def receipt_pin(top, feature, create=False):
    """Keep the commitment outside the checkout so a repo edit cannot rewrite a checked reply."""
    parent = Path(tempfile.gettempdir()).resolve()
    if under(parent, top):
        raise OSError("the runner needs a temporary directory outside the worktree")
    user = str(os.getuid()) if hasattr(os, "getuid") else hashlib.sha256(
        os.fsencode(Path.home())).hexdigest()[:16]
    folder = parent / ("skywrights-receipts-" + user)
    if create:
        folder.mkdir(mode=0o700, exist_ok=True)
    access = folder.lstat()
    if folder.is_symlink() or not folder.is_dir() or (
        os.name != "nt" and (access.st_uid != os.getuid() or access.st_mode & 0o077)
    ):
        raise OSError("the trusted receipt directory must be private")
    key = hashlib.sha256(json.dumps([str(top), feature]).encode("ascii")).hexdigest()
    return folder / key


def receipt_hash(step):
    return hashlib.sha256(json.dumps(step, sort_keys=True).encode("ascii")).hexdigest()


def pinned_receipt(top, feature, step):
    try:
        path = receipt_pin(top, feature)
        if path.is_symlink() or not path.is_file():
            return False
        with path.open(encoding="ascii") as handle:
            return handle.read(65) == receipt_hash(step) + "\n"
    except (OSError, ValueError):
        return False


def checkout(top):
    """Fingerprint a clean worktree, ignoring edits to Git-ignored run artifacts."""
    args = ["git", "status", "--porcelain=v2", "--branch", "--untracked-files=normal", "-z"]
    # Recovery needs only the small branch header. Large or dirty status output is ineligible.
    with tempfile.TemporaryFile() as out:
        result = subprocess.run(args, cwd=top, env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"), stdout=out,
                                stderr=subprocess.DEVNULL)
        if result.returncode != 0 or out.tell() > 4096:
            return None
        out.seek(0)
        entries = out.read().split(b"\0")
    if any(entry and not entry.startswith(b"# ") for entry in entries):
        return None
    head = [entry.decode("utf-8", "surrogateescape") for entry in entries
            if entry.startswith((b"# branch.oid ", b"# branch.head "))]
    return [str(top), *head] if len(head) == 2 else None


def invocation(top, feature, command, rest, after):
    # Keep the token, the arguments and environment settings out of the journal's readable metadata.
    flow = {key: value for key, value in channel().items() if not key.startswith("trust")}
    flow.update((key, value) for key, value in os.environ.items() if key.startswith("GIT_"))
    flow["trust"] = channel().get("trust", "")
    context = [str(top), str(Path.cwd().resolve()), feature, command, rest, after, flow]
    return hashlib.sha256(json.dumps(context, sort_keys=True).encode("ascii")).hexdigest()


class Busy(Exception):
    """An operating-system lock is held by another supervisor or conductor."""


@contextmanager
def locked(top, feature, kind, create=True):
    folder = top / STATE_DIR
    path = folder / ("flow-%s.%s" % (feature, kind))
    if folder.resolve() != folder or path.is_symlink() or (path.exists() and not path.is_file()):
        raise OSError("the trusted state directory and lock must be regular paths")
    if create:
        folder.mkdir(parents=True, exist_ok=True)
        ignore = folder / ".gitignore"
        if ignore.is_symlink() or not ignore.is_file():
            replace_file(ignore, "*\n")
    try:
        handle = path.open("a+b" if create else "r+b")
    except FileNotFoundError:
        if create:
            raise
        yield
        return
    with handle:
        try:
            if os.name == "nt":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as err:
            raise Busy from err
        yield


def pack(code, out, err=b""):
    return [code, base64.b64encode(out).decode("ascii"), base64.b64encode(err).decode("ascii")]


def unpack(result):
    code, out, err = result
    if type(code) is not int or not 0 <= code <= 255:
        raise ValueError("invalid conductor exit status")
    return code, base64.b64decode(out, validate=True), base64.b64decode(err, validate=True)


def recovery(top, feature, step, trust, code, state, after=None):
    current = digest(code, state)
    code_matches = trust == "new" or trust.split(".")[0] == current.split(".")[0]
    if not code_matches and after is not None:
        # The ordinary flow-edit path can allow code changes. The original state's digest still has to match.
        before = step.get("before")
        code_matches = (isinstance(before, str) and before.split(".")[1:] == trust.split(".")[1:]
                        and allows_flow_edit(top, *after))
    if (code_matches and step.get("trust") == trust and step.get("after") == current
            and step.get("worktree") is not None and step["worktree"] == checkout(top)
            and step.get("result") is not None
            and isinstance(step.get("command"), str) and step["command"].isprintable()
            and pinned_receipt(top, feature, step)):
        try:
            _, out, _ = unpack(step["result"])
            if out.startswith(("TRUST %s\n" % step["after"]).encode("ascii")):
                return "completed-step", STEP_COMPLETED % step["command"]
        except (TypeError, ValueError):
            pass
    return "interrupted", STEP_UNKNOWN % feature


def diagnosis(here, top, feature, trust, after):
    """Write no state, even when an earlier call is still in flight."""
    try:
        # On Windows, even a read handle can block the writer's atomic replacement.
        with locked(top, feature, "supervisor-lock", create=False), locked(top, feature, "lock", create=False):
            kind, why = diagnose_locked(here, top, feature, trust, after)
    except Busy:
        kind, why = "running", STEP_RUNNING % feature
    except OSError:
        kind, why = "interrupted", STEP_UNKNOWN % feature
    sys.stdout.write("TRUST-DIAGNOSIS %s %s\n" % (kind, why))
    return 0


def diagnose_locked(here, top, feature, trust, after):
    step = read_step(top, feature)
    code, state = snapshot(here, top, feature)
    if step is not None:
        saved_after = step.get("flow_edit")
        if after is None and isinstance(saved_after, list) and len(saved_after) == 2 and all(
            isinstance(value, str) for value in saved_after
        ):
            after = saved_after
        return recovery(top, feature, step, trust, code, state, after)
    if trust and trust != "new":
        if digest(code, state) == trust:
            return "ok", "the digest matches the flow's files and the run state now"
        return diagnose(top, feature, trust, code, state)
    saved = saved_list(top, feature)
    if saved is None:
        return "nodigest", "no digest given, and no saved list from an earlier call to compare with"
    names = changed(saved, dict(code, **state))
    return "nodigest", ("no digest given. against the saved list (not proof): %s" %
                        ("nothing changed since the last call" if not names else "changed " + ", ".join(names)))


def refusal(message):
    return pack(1, ("STOP " + message + "\n").encode("utf-8")), False


def supervise(here, top, feature, command, rest, after, trust):
    """Admit a new command or replay the old one under the supervisor lock."""
    request = invocation(top, feature, command, rest, after)
    with locked(top, feature, "lock"):
        before, state = snapshot(here, top, feature)
        step = read_step(top, feature)
        if step is not None:
            kind, why = recovery(top, feature, step, trust, before, state, after)
            if kind == "completed-step" and channel().get("trust_accept") == "completed-step":
                if step.get("request") != request:
                    return refusal("recovery requires the original command, arguments, session and flow settings")
                write_list(top, feature, dict(before, **state))
                return step["result"], True
            return refusal(why)
        if channel().get("trust_accept") == "completed-step":
            return refusal("there is no outstanding completed step to recover")
        edited = None
        accepted = None
        original_trust = trust
        if trust != "new" and digest(before, state) != trust:
            edited = flow_edit(top, feature, trust, after, before, state)
            if edited is None:
                if after is not None and read_ticket(top, *after) is None:
                    return refusal((UNREADABLE % (after[0][:200], after[1][:64]))[5:])
                if not trust_path(top, feature).is_file() and not any(path.exists() for path in state_files(top, feature)):
                    return refusal((NEW_FEATURE % feature)[5:])
                kind, why = diagnose(top, feature, trust, before, state)
                if kind == "stale" and channel().get("trust_accept") == "saved-state":
                    accepted = summary(top, feature)
                    trust = digest(before, state)
                else:
                    text = STALE % why if kind == "stale" else CHANGED % why if kind == "changed" else UNKNOWN % (why, feature)
                    return refusal(text[5:])
        receipt_pin(top, feature, create=True)
        step = {"id": os.urandom(16).hex(), "trust": original_trust, "command": command, "request": request,
                "before": digest(before, state)}
        if edited is not None:
            step["flow_edit"] = list(after)
        write_step(top, feature, step)

    result = run_conductor(here, feature, command, rest, trust, step["id"], part(state))
    with locked(top, feature, "lock"):
        return checked_result(here, top, feature, command, result, before, step, edited, accepted)


def checked_result(here, top, feature, command, result, before, step, edited, accepted):
    code, state = snapshot(here, top, feature)
    err, report = split_report(result.stderr)
    if code != before:
        stop = DURING % (command, ", ".join(changed(before, code)))
    elif result.returncode < 0:
        stop = KILLED % -result.returncode
    elif report is None:
        stop = NO_REPORT % command
    elif not state_as_saved(report, state, top, feature) or read_step(top, feature) != step:
        stop = STATE_CHANGED % command
    else:
        stop = None
    out = result.stdout
    if stop:
        return pack(1, (stop + "\n").encode("utf-8") + out, err), False
    trusted = digest(code, state)
    lines = ["TRUST %s" % trusted]
    if edited is not None:
        lines.append("FLOW-EDIT %s" % edited)
    if accepted is not None:
        lines.append(ACCEPTED % accepted)
    out = ("\n".join(lines) + "\n").encode("utf-8") + with_digest(out, command, feature, trusted)
    reply = pack(result.returncode, out, err)
    step.update(after=trusted, worktree=checkout(top))
    if len(out) + len(err) <= RECEIPT_LIMIT:
        step["result"] = reply
    # A receipt becomes recoverable only after its external commitment and local record are published.
    replace_file(receipt_pin(top, feature, create=True), receipt_hash(step) + "\n")
    write_step(top, feature, step)
    write_list(top, feature, dict(code, **state))
    return reply, True


def worker(here, top, feature, command, rest, after, trust):
    try:
        with locked(top, feature, "supervisor-lock"):
            reply, complete = supervise(here, top, feature, command, rest, after, trust)
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()
            # The caller acknowledges only after it has forwarded stdout and stderr.
            if complete and sys.stdin.buffer.read(1) == b"1":
                step_path(top, feature).unlink(missing_ok=True)
                receipt_pin(top, feature).unlink(missing_ok=True)
    except BrokenPipeError:
        pass  # The caller died. Leave the record for a reviewed recovery.
    except Busy:
        print(json.dumps(refusal(STEP_RUNNING % feature)[0]), flush=True)
    except OSError as err:
        print(json.dumps(refusal("cannot complete the trusted step for %s: %s" % (feature, err))[0]), flush=True)
    return 0


def launch(here, feature, command, rest, after):
    path = str(here / "flow-trust.py")
    pin = (hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
           if "__file__" in globals() else sys.argv[2])
    invoke = [sys.executable, "-I", "-c", BOOTSTRAP, path, pin, feature, command, *rest]
    if after:
        invoke.extend(["--after-build", *after])
    detached = ({"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
                if os.name == "nt" else {"start_new_session": True})
    process = subprocess.Popen(invoke, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               **detached)
    try:
        line = process.stdout.readline()
        if not line:
            print("STOP the trusted supervisor did not report; run --diagnose")
            return 1
        code, out, err = unpack(json.loads(line))
        sys.stdout.buffer.write(out)
        sys.stdout.buffer.flush()
        sys.stderr.buffer.write(err)
        sys.stderr.buffer.flush()
        try:
            process.stdin.write(b"1")
            process.stdin.flush()
        except BrokenPipeError:
            pass
        process.wait()
        return code
    except KeyboardInterrupt:
        print("STOP stopped waiting for the trusted step; it can finish in the background. Run --diagnose.",
              file=sys.stderr)
        return 130
    finally:
        process.stdout.close()
        try:
            process.stdin.close()
        except BrokenPipeError:
            pass


def main():
    here, args = started()
    old = legacy()
    if old:
        print(OLD_NAMES % (", ".join(old), "is" if len(old) == 1 else "are", "it" if len(old) == 1 else "them"))
        return 2
    parsed = parse(args)
    if parsed is None:
        print(USAGE)
        return 1
    feature, command, rest, after = parsed
    trust = channel().get("trust", "")
    if command == "--diagnose":
        return diagnosis(here, toplevel(), feature, trust, after)
    if not trust:
        print(NO_TRUST)
        return 1
    if globals().get("_SUPERVISING"):
        return worker(here, toplevel(), feature, command, rest, after, trust)
    try:
        return launch(here, feature, command, rest, after)
    except (OSError, ValueError) as err:
        print("STOP cannot run the trusted supervisor: %s" % err)
        return 1


if __name__ == "__main__":
    sys.exit(main())
