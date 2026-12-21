"""Verify private CI receipts against trusted job inputs. Reads only the repo: no network, no GitHub."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

from skywrights.commands import delivery
from skywrights.infra import exits, git, plan_lock, state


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


def main(argv, drafter=None, doc=None):
    """skywrights publish without --draft. A full install passes drafter (publish.py) to open the draft."""
    parser = argparse.ArgumentParser(prog="skywrights publish", description=doc or __doc__)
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
        if args.draft and drafter is None:
            raise ValueError("--draft needs the full Skywrights install (publish.py is not in this one)")
        if (not state.plain_feature(args.feature) or not args.feature.isprintable() or git.toplevel() != top
                or (top / state.STATE_DIR).resolve() != top / state.STATE_DIR):
            raise ValueError("expected a feature and a private checkpoint in a Git worktree")
        with plan_lock.lock(top, "run/worktree", timeout=0):
            receipt = verify(top, args)
            if args.draft:
                receipt["draft"] = drafter(args)
        print(json.dumps(receipt))
        return 0
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.TimeoutExpired) as err:
        print("skywrights publish: %s" % err, file=sys.stderr)
        return exits.STOP
