"""Verify private CI receipts against trusted job inputs and optionally open a draft."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from feature_flow.commands import delivery
from feature_flow.infra import git, plan_lock, state


def verify(top, args):
    """Only accept the latest attempt at an independently supplied revision and scope."""
    feature = args.feature
    saved = delivery.read(top, feature)
    if not saved or saved["delivery_id"] != args.delivery_id or not saved.get("latest"):
        raise ValueError("expected delivery not found")
    attempt = saved["latest"]
    outcome = attempt["outcome"]
    if (attempt.get("execution_mode") != "ci" or attempt["attempt"] != args.attempt
            or outcome.get("revision") != args.revision or not delivery.current_success(top, feature, saved)):
        raise ValueError("expected a clean, current, completed CI attempt with consistent evidence")
    if args.quick_file:
        if (args.approval or args.ticket or attempt.get("strategy") != "direct"
                or attempt.get("base") != args.baseline or set(attempt["scope"]) != set(args.quick_file)):
            raise ValueError("Quick evidence differs from the independently allowed file list")
    elif (attempt.get("strategy") != "planned" or not args.ticket
          or args.approval != attempt["approval_digest"] or args.baseline != attempt["delivery_base"]
          or attempt["obligations"]["test_evidence"] != "required"
          or set(args.ticket) != set(attempt["approved_scope"])):
        raise ValueError("approved scope or policy differs from the job inputs")
    if args.result is not None or args.run_exit is not None or args.draft:
        if (args.run_exit != 0 or not args.result or args.result.is_symlink() or not args.result.is_file()):
            raise ValueError("expected successful producer --run-exit and a regular --result file")
        producer = json.loads(args.result.read_text(encoding="utf-8"))
        fields = ("attempt", "strategy", "execution_mode", "approval_digest", "approved_scope", "delivery_base",
                  "scope", "base", "verification", "outcome", "evidence", "event_digest", "event_cutoff")
        if (not isinstance(producer, dict) or producer.get("feature") != feature
                or producer.get("delivery_id") != args.delivery_id or producer.get("status") != "completed"
                or type(producer.get("exit_code")) is not int or producer["exit_code"] != 0
                or producer.get("revision") != args.revision
                or (args.ticket and producer.get("feature_accepted") is not True)
                or (args.quick_file and producer.get("head") != args.revision)
                or any(producer.get(k) != attempt.get(k) for k in fields)):
            raise ValueError("producer stdout differs from the saved delivery receipt")
    return dict(delivery_id=args.delivery_id, attempt=args.attempt, revision=args.revision,
                strategy=attempt["strategy"], verified=True)


def gh(*args):
    done = subprocess.run(["gh", *args], stdin=subprocess.DEVNULL, text=True, capture_output=True,
                          env=dict(os.environ, GH_PROMPT_DISABLED="1"), timeout=60)
    if done.returncode:
        raise ValueError("GitHub operation failed. Check the remote branch, draft and job permissions")
    return done.stdout.strip()


def check_base(args):
    """Do not include unrelated branch work before the approved baseline in a draft."""
    sha = gh("api", "repos/%s/git/ref/heads/%s" % (args.repo, args.base), "--jq", ".object.sha")
    if not delivery._sha(sha):
        raise ValueError("cannot verify the target branch")
    common = git._git("merge-base", "--all", sha, args.revision, check=False)
    bases = common.stdout.splitlines()
    if common.returncode or len(bases) != 1:
        raise ValueError("fetch full history for both branches before creating a draft")
    top = Path.cwd()
    plan = None if args.quick_file else ((top / (os.getenv("FLOW_DIR") or "plans") / args.feature)
                                        .relative_to(top).as_posix())
    if git.changed_paths(bases[0], args.baseline, exclude=plan):
        raise ValueError("the proposed draft includes work outside the reviewed baseline")


def draft(args):
    """Use the already published branch. Never push, mark ready, merge or deploy."""
    repo, head, base = args.repo, args.head, args.base
    if (not repo or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo)
            or head == base or any(not b or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_./-]*", b)
                                   or ".." in b for b in (head, base))):
        raise ValueError("provide --repo OWNER/REPO and distinct --head and --base branches")

    def current():
        remote = gh("api", "repos/%s/git/ref/heads/%s" % (repo, head), "--jq", ".object.sha")
        if remote != args.revision:
            raise ValueError("published branch differs from the verified commit")
        check_base(args)
        rows = json.loads(gh("pr", "list", "--repo", repo, "--head", head, "--state", "open",
                             "--json", "url,isDraft,headRefOid,isCrossRepository,headRefName,baseRefName"))
        if not isinstance(rows, list):
            raise ValueError("could not confirm existing drafts")
        if not rows:
            return None
        if (len(rows) != 1 or not isinstance(rows[0], dict) or rows[0].get("isCrossRepository") is not False
                or rows[0].get("isDraft") is not True or rows[0].get("headRefName") != head
                or rows[0].get("baseRefName") != base or rows[0].get("headRefOid") != remote
                or not isinstance(rows[0].get("url"), str) or not rows[0]["url"]):
            raise ValueError("existing pull request differs from the requested draft")
        return rows[0]["url"]

    existing = current()
    if existing:
        return existing
    gh("pr", "create", "--repo", repo, "--draft", "--head", head, "--base", base,
       "--title", "Review " + args.feature,
       "--body", "Feature Flow verified the submitted change. Independent CI and maintainer review are required.")
    url = current()
    if not url:
        raise ValueError("draft creation could not be confirmed. Inspect the branch before retrying")
    return url


def main(argv):
    parser = argparse.ArgumentParser(prog="feature-flow publish", description=__doc__)
    parser.add_argument("feature")
    for key in ("delivery-id", "revision", "baseline"):
        parser.add_argument("--" + key, required=True)
    parser.add_argument("--attempt", required=True, type=int)
    parser.add_argument("--approval")
    parser.add_argument("--ticket", action="append")
    parser.add_argument("--quick-file", action="append")
    parser.add_argument("--result", type=Path, help="private JSON stdout from the producing job")
    parser.add_argument("--run-exit", type=int, help="producing process exit status")
    parser.add_argument("--draft", action="store_true", help="requires --run-exit and --result")
    for key in ("repo", "head", "base"):
        parser.add_argument("--" + key)
    args = parser.parse_args(argv)
    top = Path.cwd().resolve()
    try:
        if (not state.plain_feature(args.feature) or not args.feature.isprintable() or git.toplevel() != top
                or (top / state.STATE_DIR).resolve() != top / state.STATE_DIR):
            raise ValueError("expected a feature and a private checkpoint in a Git worktree")
        with plan_lock.lock(top, "run/worktree", timeout=0):
            receipt = verify(top, args)
            if args.draft:
                receipt["draft"] = draft(args)
        print(json.dumps(receipt))
        return 0
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.TimeoutExpired) as err:
        print("feature-flow publish: %s" % err, file=sys.stderr)
        return 12
