"""Keep local reviewer evidence outside transient state cleared by reset."""

import hashlib
import os
from pathlib import Path

from feature_flow.infra import git, redaction, state


def folder(state_dir, feature):
    return Path(state_dir) / "review-history" / feature


def retained(state_dir, feature):
    root = folder(state_dir, feature)
    if any(path.is_symlink() for path in (root, root.parent, root.parent.parent, root.parent.parent.parent)):
        return []
    return sorted(path for path in root.glob("*.md") if path.is_file() and not path.is_symlink())


def save(ws, findings, *, final=False):
    if not state.plain_feature(ws.feature):
        return
    root = folder(ws.state_file.parent, ws.feature)
    if any(path.is_symlink() for path in (root, root.parent, root.parent.parent, root.parent.parent.parent)):
        return
    subject = "feature" if final else "ticket %s" % ws.get("num")
    counter = "final_round" if final else "round"
    if final and ws.all.get("story_review"):
        name = ws.all["story_review"].split()[0]
        subject, counter = "story " + name, "story_round." + name
    revision = git.commit_sha(ws.get("review_sha") or "HEAD", cwd=ws.folder) or "unavailable"
    text = ("# Reviewer evidence\n\nSubject: %s\nRole: reviewer\nLane: %d\n"
            "Review round: %d\nReviewed revision: %s\n\n%s\n"
            % (subject, ws.lane, ws.num(counter) + 1, revision, findings.rstrip()))
    data = redaction.diagnostic(text, os.environ.get("FLOW_SESSION")).encode("utf-8")
    key = hashlib.sha256(data).hexdigest()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        fd = os.open(root / (key + ".md"), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
    except FileExistsError:
        pass
    return key


def read(state_dir, feature, key):
    """Read an outstanding review only from its original content-addressed file."""
    path = folder(state_dir, feature) / (key + ".md")
    if path not in retained(state_dir, feature):
        raise ValueError("restore missing review history")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != key:
        raise ValueError("restore the original review findings")
    return data.decode("utf-8")
