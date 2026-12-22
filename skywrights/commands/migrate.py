"""skywrights migrate: move a Feature Flow 0.75.x install and its paused runs to the Skywrights names.

usage: skywrights migrate [--dry-run] [--home-only | --repo PATH]

The home part moves ~/.feature-flow (or $FEATURE_FLOW_HOME) aside to <name>.migrated-<UTC>, installs this
version into ~/.skywrights from the package (not by renaming old files), and lets the installer retire the old
~/.claude/skills/feature-flow and ~/.agents/skills/feature-flow folders: it removes only files that still hold the
bytes the old install recorded and keeps and names any you edited. The repo part (the current repository, or
--repo) renames <repo>/.feature-flow to <repo>/.skywrights after a tar backup, and rewrites the old names in the
handoff, prompt, progress and result files. It never rewrites the run state, its trust record, the delivery
record or the event log: they carry digests of the old flow code. The one exception is the saved execution
policy of a paused delivery: migrate_policy translates the `FLOW_*` keys in the delivery record and the driver
binding to the 0.76 shape, recomputes the approval digests that cover it (after verifying the old ones) and puts them in the run state's
delivery_digest line and the result file, and
refuses, changing nothing, a run whose policy holds a setting 0.76 cannot reproduce. A run paused at a handoff has a session file
whose TRUST digest covers the old files and can never match again; migrate sets it to `new`, the documented start
of a resumed session, so the next `skywrights run --resume <feature>` takes a fresh snapshot of the flow code (the
old files are not compared with the new ones) and the conductor's own checks still apply: if it stops with "flow
code changed", `skywrights resume <feature> --dry-run` shows what and `--accept-code` accepts it. A session that
is not at a handoff is left alone and named. Nothing is overwritten: when the target exists the command stops.
"""

import os
import shutil
import subprocess
import sys
import tarfile
import time

from skywrights.commands import install, migrate_policy
from skywrights.infra import git
from skywrights.infra.paths import agent_home, source_root, user_home

USAGE = "usage: skywrights migrate [--dry-run] [--home-only | --repo PATH]\n"
OLD, NEW = ".feature-flow", ".skywrights"
REWRITE = ((".feature-flow", ".skywrights"), ("feature_flow", "skywrights"), ("FEATURE_FLOW", "SKYWRIGHTS"),
           ("feature-flow", "skywrights"))
# files whose old names are display or path text; every other state file holds a digest of the old flow code
TEXT_STATE = ("handoff-", "prompt-", "progress-", "result-")
RECORDS = ("installed.txt", "installed.sha256", "install-manifest.json")


def _stamp():
    return time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())


def _rewrite(text):
    for old, new in REWRITE:
        text = text.replace(old, new)
    return text


def _rewrite_file(path, pairs=REWRITE):
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError):
        return False
    new = text
    for old, repl in pairs:
        new = new.replace(old, repl)
    if new == text:
        return False
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(new)
    return True


def _say(line):
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def _warn(line):
    sys.stderr.write(line + "\n")
    sys.stderr.flush()


def _fresh_session(path):
    """A 0.75 session file (FLOW_TRUST=, FLOW_SESSION=) that is at a handoff, rewritten with this release's keys and
    trust=new; a live session is named and left alone."""
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return
    if "HANDOFF=1" not in text.splitlines():
        _warn("repo: %s is not at a handoff (a session may still be running): finish that run with the old version" % path)
        return
    renamed = {"FLOW_TRUST": "trust", "FLOW_SESSION": "session"}
    lines = []
    for line in text.splitlines():
        key, equals, value = line.partition("=")
        key = renamed.get(key, key)
        lines.append("trust=new" if equals and key == "trust" else key + equals + value)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    os.chmod(path, 0o600)


def parse(argv):
    opts = {"dry": False, "home_only": False, "repo": None}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--dry-run":
            opts["dry"] = True
        elif a == "--home-only":
            opts["home_only"] = True
        elif a == "--repo" and i + 1 < len(argv):
            i += 1
            opts["repo"] = argv[i]
        elif a.startswith("--repo="):
            opts["repo"] = a[len("--repo="):]
        else:
            return None
        i += 1
    if opts["home_only"] and opts["repo"]:
        return None
    return opts


def migrate_home(dry):
    """Move the user install. Returns 0, or 2 when it stopped without changing anything."""
    old = os.environ.get("FEATURE_FLOW_HOME") or user_home() + "/" + OLD
    new = os.environ.get("SKYWRIGHTS_HOME") or user_home() + "/" + NEW
    skills = {"claude": agent_home("claude") + "/skills/feature-flow", "codex": agent_home("agents") + "/skills/feature-flow"}
    found = [name for name, folder in skills.items() if os.path.isdir(folder)]
    if not os.path.isdir(old) and not found:
        _say("home: no Feature Flow user install (%s) found: nothing to migrate" % old)
        return 0
    if os.path.exists(new):
        _warn("home: %s already exists: nothing was changed. Move it away or remove it, then run migrate again" % new)
        return 2
    agent = "all" if len(found) == 2 else (found[0] if found else "claude")
    backup = old + ".migrated-" + _stamp()
    _say("home: %s -> %s (the old folder is kept as %s)" % (old, new, backup))
    _say("home: install Skywrights into %s from this package (agent: %s) and retire %s"
         % (new, agent, ", ".join(skills[n] for n in found) or "no old skill folder"))
    if dry:
        return 0
    kept = []
    try:
        if os.path.isdir(old):
            os.rename(old, backup)
        os.makedirs(new)
        for name, folder in skills.items():
            if os.path.isdir(folder):
                shutil.copytree(folder, os.path.join(backup if os.path.isdir(backup) else new, "_skills-" + name))
        records = [(backup, new, "install-manifest.json", "install-manifest.json"),
                   (backup, new, "feature-flow.sha256", "skywrights.sha256")]
        for root in (agent_home("claude"), agent_home("agents")):
            records.append((root, root, "feature-flow.sha256", "skywrights.sha256"))
        for src, dst, was, now in records:
            if os.path.isfile(os.path.join(src, was)) and not os.path.exists(os.path.join(dst, now)):
                shutil.copyfile(os.path.join(src, was), os.path.join(dst, now))
                if dst != new:
                    kept.append(os.path.join(dst, now))
        rc = install.run(["--user", "--agent", agent], source_root(), _say, _warn)
    except OSError as err:
        _warn("home: %s" % err)
        rc = 1
    if rc != 0:
        shutil.rmtree(new, ignore_errors=True)
        for path in kept:
            if os.path.isfile(path):
                os.remove(path)
        if os.path.isdir(backup) and not os.path.exists(old):
            os.rename(backup, old)
        _warn("home: the install failed, so the old folder was put back: nothing changed")
        return 2
    _say("home: done. to roll back: rm -rf %s && mv %s %s, then reinstall the old version "
         "(pip install feature-flow-cli==0.75.11 && feature-flow install --user); the old skill folders it retired "
         "are copied in %s/_skills-*" % (new, backup, old, backup))
    return 0


def _git_dir(repo):
    try:
        done = subprocess.run(["git", "rev-parse", "--absolute-git-dir"], cwd=repo, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, universal_newlines=True)
    except OSError:
        return None
    path = done.stdout.strip()
    return path if done.returncode == 0 and os.path.isdir(path) else None


def migrate_repo(repo, dry):
    """Rename <repo>/.feature-flow. Returns 0, or 2 when it stopped without changing anything."""
    old, new = os.path.join(repo, OLD), os.path.join(repo, NEW)
    if not os.path.isdir(old):
        _say("repo: %s has no %s: nothing to migrate" % (repo, OLD))
        return 0
    if os.path.exists(new):
        _warn("repo: %s already exists: nothing was changed. Move it away or remove it, then run migrate again" % new)
        return 2
    tar = os.path.join(_git_dir(repo) or repo, "feature-flow-migrated-%s.tar" % _stamp())
    state = os.path.join(old, "state")
    todo = sorted(n for n in (os.listdir(state) if os.path.isdir(state) else []) if n.startswith(TEXT_STATE))
    _say("repo: back up %s to %s, then %s -> %s" % (old, tar, old, new))
    sessions = sorted(n for n in (os.listdir(state) if os.path.isdir(state) else []) if n.startswith("session-"))
    _say("repo: rewrite the old names in %d state file(s) (%s) and in the install records and .git/info/exclude (a tracked .gitignore is only reported); run state (but its "
         "delivery digest), its trust record, the delivery record (but its execution policy) and the event log are left as they are" % (len(todo), ", ".join(TEXT_STATE)))
    if sessions:
        _say("repo: set the TRUST digest to `new` in the session file(s) of a run paused at a handoff (%s); the old "
             "flow files are then not compared with the new ones" % ", ".join(sessions))
    try:
        files, digests = migrate_policy.prepare(state)
    except migrate_policy.Refusal as err:
        _warn("repo: %s: nothing was changed" % err)
        return 2
    if files:
        _say("repo: rewrite the 0.75 execution policy and the approval digests that cover it in %s (%d digest(s)); the "
             "old digests are verified first" % (", ".join(sorted(files)), len(digests)))
    if dry:
        return 0
    with tarfile.open(tar, "w") as archive:
        archive.add(old, arcname=OLD)
    os.rename(old, new)
    for name in todo:
        _rewrite_file(os.path.join(new, "state", name))
    migrate_policy.apply(os.path.join(new, "state"), files, digests)
    for name in sessions:
        _fresh_session(os.path.join(new, "state", name))
    for name in RECORDS:
        _rewrite_file(os.path.join(new, name), ((".feature-flow/", ".skywrights/"),))
    _rewrite_file(os.path.join(_git_dir(repo) or repo, "info", "exclude"),
                  ((".feature-flow", ".skywrights"), ("# feature-flow install (--private)", "# skywrights install (--private)"),
                   ("# end of feature-flow install", "# end of skywrights install")))
    ignore = os.path.join(repo, ".gitignore")
    if os.path.isfile(ignore) and OLD in open(ignore, encoding="utf-8", errors="replace").read():
        _say("repo: %s names %s: change it to %s and commit it (migrate does not edit tracked files)" % (ignore, OLD, NEW))
    _say("repo: done. to roll back: rm -rf %s && tar -xf %s -C %s" % (new, tar, repo))
    if os.path.isfile(os.path.join(new, "installed.txt")):
        _say("repo: this repository has its own install: run `skywrights install %s` to replace the old copies "
             "(it removes the unedited old ones and keeps any you changed)" % repo)
    runs = sorted(n[len("flow-"):-len(".state")] for n in os.listdir(os.path.join(new, "state"))
                  if n.startswith("flow-") and n.endswith(".state")) if os.path.isdir(os.path.join(new, "state")) else []
    for feature in runs:
        _say("repo: a run of %s can be resumed: `skywrights run --resume %s`; if it stops with "
             "'flow code changed', `skywrights resume %s --dry-run` shows what and `--accept-code` accepts it" % (feature, feature, feature))
    return 0


def main(argv):
    opts = parse(argv)
    if opts is None:
        sys.stderr.write(USAGE)
        return 2
    if opts["dry"]:
        _say("dry run: nothing will be changed")
    code = 0
    if not opts["repo"]:
        code = migrate_home(opts["dry"])
    if not opts["home_only"]:
        repo = opts["repo"] or git.toplevel()
        if repo:
            code = max(code, migrate_repo(os.path.abspath(str(repo)), opts["dry"]))
    return code
