"""Verify private CI receipts against trusted job inputs and optionally open a draft."""

import json
import os
from pathlib import Path
import re
import subprocess

from feature_flow.commands import delivery, delivery_verify
from feature_flow.commands.delivery_verify import verify  # noqa: F401
from feature_flow.infra import git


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
    return delivery_verify.main(argv, draft, __doc__)
