"""The subagent fallback of `drive`: hand an agent step back as `WAKE spawn`, and pick the saved replies up.

With SKYWRIGHTS_LAUNCHER=subagent drive starts no agent. It writes each role's prompt file and names a reply file, records
the half-done step in .skywrights/state/spawn-<feature>.json, and wakes the orchestrator, who spawns the roles as
its own subagents and saves their replies. The next drive reads that file first and carries the step on.
Standard library only.
"""

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

PROMPT_LINE = re.compile(r"^Read (.+) in full \(its sha256 is ([0-9a-f]{64})\) and follow it as your whole prompt\.$")
SHA = re.compile(r"^[0-9a-f]{64}$")
KINDS = {"build": ("BUILD",), "review": ("REVIEW",), "ask": ("ASK",), "test": ("TEST",), "decide": ("DECIDE",),
         "scouts": ("BUILD", "REVIEW", "ASK")}


class Handback(Exception):
    """drive must end here with one WAKE line of this reason; line is the recorded conductor line, when known."""

    def __init__(self, reason, text, line=""):
        Exception.__init__(self, text)
        self.reason, self.text, self.line = reason, " ".join(text.split()), line


class Resume:
    """A recorded step whose replies are all saved: its conductor line, its step and its replies in order."""

    def __init__(self, step, line, replies, paths=()):
        self.paths = paths
        self.step, self.line, self.replies = step, line, replies


def pending_path(state, feature):
    return Path(state) / ("spawn-%s.json" % feature)


def dispatch_digest(state, feature):
    """Pin the portable assignment itself. Only the separate reply files may change."""
    path = pending_path(state, feature)
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("restore the original dispatch file")
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def check_dispatch(state, feature, saved):
    last = next((a for a in reversed(saved["attempts"]) if a.get("event_digest")), {})
    expected = last.get("dispatch_digest")
    if (last.get("terminal_reason") == "dispatch_required" and not expected
            or dispatch_digest(state, feature) != expected):
        raise ValueError("restore the original pending dispatch from the latest driver handoff")


def _inside(path, folder):
    try:
        return Path(path).resolve().is_relative_to(Path(folder).resolve())
    except (OSError, RuntimeError, ValueError):
        return False


def _wake_text(agents):
    parts = []
    for item in agents:
        effort = " (effort %s)" % item["effort"] if item.get("effort") else ""
        model = " (model %s)" % item["model"] if item.get("model") else ""
        parts.append("%s%s: Read %s in full (its sha256 is %s) and follow it as your whole prompt, and save its whole "
                     "reply to %s" % (item["agent"], model + effort, item["prompt"], item["sha256"], item["reply"]))
    return "; ".join(parts + ["then resume with skywrights run --resume"])


def write_private(path, text):
    handle, name = tempfile.mkstemp(dir=str(path.parent), prefix=".spawn-", suffix=".tmp")  # mode 0600
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as out:
            out.write(text)
        os.replace(name, str(path))
    except BaseException:
        if os.path.exists(name):
            os.unlink(name)
        raise


def hand_out(state, feature, digest, step, line, jobs, launcher, targets=None):
    """Write the prompt files and the pending spawn file for jobs [(agent, prompt)], and return the text of the
    WAKE spawn line. A prompt that is already `Read <file> in full (its sha256 is <sha>) ...` keeps its file; any
    other prompt is written to a file of its own. targets (scouts only) are the repo files the replies go into."""
    state = Path(state).resolve()
    agents = []
    for n, (agent, prompt) in enumerate(jobs, 1):
        found = PROMPT_LINE.match(prompt.strip())
        if found:
            path, sha = found.group(1), found.group(2)
        else:
            file = state / ("spawn-%s-prompt-%d.md" % (feature, n))
            data = prompt.encode("utf-8")
            write_private(file, prompt)
            path, sha = file.as_posix(), hashlib.sha256(data).hexdigest()
        reply = state / ("spawn-%s-%d.txt" % (feature, n))
        if step == "review" and len(jobs) == 2:
            reply = state / Path(path).with_suffix(".reply").name
        if reply.is_file() or reply.is_symlink():
            reply.unlink()
        choice = launcher.choice(agent)
        item = {"agent": agent, "model": choice.model, "tier": choice.tier, "provider": choice.provider,
                "effort": choice.effort, "prompt": path, "sha256": sha, "reply": reply.as_posix()}
        if targets:
            item["target"] = str(targets[n - 1])
        agents.append(item)
    portable = []
    for item in agents:
        saved = dict(item, prompt=Path(item["prompt"]).resolve().relative_to(state).as_posix(),
                     reply=Path(item["reply"]).relative_to(state).as_posix())
        if "target" in item:
            saved["target"] = Path(item["target"]).resolve().relative_to(state.parents[1]).as_posix()
        portable.append(saved)
    record = {"schema": 2, "digest": digest, "line": line, "step": step, "agents": portable}
    write_private(pending_path(state, feature), json.dumps(record, indent=2) + "\n")
    return _wake_text(agents)


def _refuse(path, why, line=""):
    return Handback("stop", "the pending spawn file %s %s. Check it, then remove it or resume with skywrights run --resume"
                    " and the right session" % (path, why), line)


def _read(path, state, top, digest, routine):
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise _refuse(path, "cannot be read (%s)" % err)
    if not isinstance(record, dict):
        raise _refuse(path, "is not a JSON object")
    if record.get("schema", 1) not in (1, 2):
        raise _refuse(path, "has an unknown schema")
    if record.get("digest") != digest:
        raise _refuse(path, "was written for another trust digest than the one passed")
    step, line, agents = record.get("step"), record.get("line"), record.get("agents")
    if not isinstance(step, str) or step not in KINDS or not isinstance(line, str) or not isinstance(agents, list) or not agents:
        raise _refuse(path, "does not have a step, a line and agents")
    if (line.split() or [""])[0] not in KINDS[step] or routine(line) is not None:
        raise _refuse(path, "names a conductor line (%r) that is not a step of this kind" % line)
    for item in agents:
        keys = ("agent", "prompt", "sha256", "reply")
        if not isinstance(item, dict) or not all(isinstance(item.get(k), str) and item[k] for k in keys):
            raise _refuse(path, "has an agent without %s" % ", ".join(keys), line)
        if not SHA.match(item["sha256"]):
            raise _refuse(path, "has a bad sha256", line)
        for key in ("prompt", "reply"):
            if record.get("schema") == 2:
                relative = Path(item[key])
                if relative.anchor or ".." in relative.parts:
                    raise _refuse(path, "has an invalid relative %s file" % key, line)
                # Match the forward-slash paths emitted by the initial handoff on every OS.
                item[key] = (state / relative).as_posix()
            if not _inside(item[key], state) or Path(item[key]).is_symlink():
                raise _refuse(path, "names a %s file outside .skywrights/state/: %s" % (key, item[key]), line)
        try:
            prompt_matches = hashlib.sha256(Path(item["prompt"]).read_bytes()).hexdigest() == item["sha256"]
        except OSError:
            prompt_matches = False
        if not prompt_matches:
            raise _refuse(path, "has a missing or changed prompt", line)
        if step == "scouts":
            target = item.get("target")
            if not isinstance(target, str) or not target or not _inside(top / target, top):
                raise _refuse(path, "has a scout file outside the repo", line)
            if record.get("schema") == 2 and (Path(target).anchor or ".." in Path(target).parts):
                raise _refuse(path, "has an invalid relative scout file", line)
    return step, line, agents


def pending(state, top, feature, digest, routine):
    """Validate the saved dispatch without reading or copying its replies."""
    path = pending_path(state, feature)
    if path.is_symlink():
        raise _refuse(path, "is a link")
    if path.is_file():
        return _read(path, Path(state), Path(top), digest, routine)
    return None


def pick_up(state, top, feature, digest, routine, launcher=None):
    """None when no step is pending. A Resume when every reply is saved: a scout step's replies are already in
    their scout files. Handback stop for a file that is not trusted; Handback spawn for the roles still missing."""
    saved = pending(state, top, feature, digest, routine)
    if saved is None:
        return None
    path = pending_path(state, feature)
    step, line, agents = saved
    if launcher:
        if launcher.name != "subagent":
            raise _refuse(path, "requires the subagent launcher", line)
        for item in agents:
            choice = launcher.choice(item["agent"])
            if any(item.get(key) != getattr(choice, key) for key in ("model", "effort", "tier", "provider") if key in item):
                raise _refuse(path, "does not match the pending model assignment", line)
    replies, missing = [], []
    for item in agents:
        try:
            reply = Path(item["reply"])
            text = reply.read_text(encoding="utf-8", errors="replace") if reply.is_file() else ""
        except OSError:
            text = ""
        if text.strip():
            replies.append(text)
        else:
            missing.append(item)
    if missing:
        raise Handback("spawn", _wake_text(missing), line)
    if step == "scouts":
        for item, text in zip(agents, replies):
            target = Path(top) / item["target"]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
    return Resume(step, line, replies, [Path(item["reply"]) for item in agents])


def refresh_digest(state, feature, previous, current):
    """Carry a still-pending dispatch across a trust refresh acknowledged by the pinned runner."""
    path = pending_path(state, feature)
    if path.is_symlink():
        raise ValueError("pending review dispatch became a link")
    record = json.loads(path.read_text(encoding="utf-8"))
    if record.get("digest") != previous or record.get("step") != "review":
        raise ValueError("pending review dispatch changed during the correction")
    record["digest"] = current
    write_private(path, json.dumps(record, indent=2) + "\n")


def remove(state, feature):
    pending_path(state, feature).unlink()
