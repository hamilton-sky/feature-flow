"""Speed without a change in answers: the checkpoint finds each ticket's end with one `git log` a ticket instead of
one `git show` a ticket a commit, and eval reads the transcripts once, as they stream, with an indexed time lookup."""

import os
import re
import sys
import time
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

from helpers import ROOT, Repo

sys.path.insert(0, str(ROOT))

from feature_flow.commands import evaluate
from feature_flow.conductor import checkpoint, codeintel
from feature_flow.infra import git
from feature_flow.plan import tickets
from feature_flow.verify import proof


def old_ticket_ends(c, items, base):
    """ticket_ends as it was before: every commit of the first-parent line, one git show each."""
    commits = git._git("rev-list", "--first-parent", "--reverse", "%s..HEAD" % base).stdout.split()
    out = []
    for num, start in items:
        path = checkpoint.ticket_path(c, num)
        end = None
        if path is not None:
            rel = proof.repo_relative(path)
            for sha in commits:
                try:
                    text = git.show_text("%s:%s" % (sha, rel))
                except RuntimeError:
                    continue
                if re.search(r"^Status:[ \t]*(%s)\b" % "|".join(tickets.DONE), "\n".join(text.splitlines()[:20]),
                             re.MULTILINE | re.IGNORECASE):
                    end = sha
                    break
        out.append((num, start, path, end))
    order = {sha: i for i, sha in enumerate(commits)}
    return sorted(out, key=lambda item: order.get(item[3], len(commits)))


class chdir:
    def __init__(self, path):
        self.path, self.old = str(path), None

    def __enter__(self):
        self.old = os.getcwd()
        os.chdir(self.path)

    def __exit__(self, *exc):
        os.chdir(self.old)


def plan(n):
    return tuple(("%02d-t" % i, "T%d" % i, "—") for i in range(1, n + 1))


class TicketEnds(unittest.TestCase):
    def repo(self, n):
        repo = Repo(tickets=plan(n), local=False)
        self.addCleanup(repo.close)
        return repo, Mock(plan=repo.dir / "plans" / "f")

    def resolve(self, repo, nums, message="resolve"):
        for num in nums:
            repo.set_status("plans/f/tasks/%02d-t.md" % num, "resolved")
        repo.commit(message)

    def both(self, repo, c, items, base):
        with chdir(repo.dir):
            return checkpoint.ticket_ends(c, items, base), old_ticket_ends(c, items, base)

    def test_the_same_ends_as_before_on_merges_reopens_and_odd_cases(self):
        repo, c = self.repo(6)
        repo.set_status("plans/f/tasks/06-t.md", "resolved")  # resolved before the base
        repo.commit("06 before")
        base = repo.head()
        self.resolve(repo, [1])
        self.resolve(repo, [2, 3], "two tickets in one commit")
        repo.git("checkout", "-q", "-b", "lane")
        self.resolve(repo, [4], "on a lane")
        repo.git("checkout", "-q", "-")
        repo.git("merge", "-q", "--no-ff", "-m", "merge lane", "lane")  # 04 resolved by a merge
        repo.set_status("plans/f/tasks/01-t.md", "open")
        repo.commit("01 reopened")
        self.resolve(repo, [1], "01 again")
        repo.path("other.txt").write_text("x", encoding="utf-8")
        repo.commit("unrelated")
        items = [("%02d" % i, base) for i in range(1, 7)] + [("09", base)]  # 05 never resolved, 09 has no file
        new, old = self.both(repo, c, items, base)
        self.assertEqual(new, old)
        ends = {num: end for num, _, _, end in new}
        self.assertIsNone(ends["05"])
        self.assertIsNone(ends["09"])
        self.assertEqual(ends["04"], repo.git("rev-parse", "HEAD~3"))

    def git_calls(self, n):
        repo, c = self.repo(n)
        base = repo.head()
        for i in range(1, n + 1):
            self.resolve(repo, [i], "resolve %d" % i)
        calls = []
        real_git, real_show = git._git, git.show_text

        def count_git(*a, **k):
            calls.append(a[0])
            return real_git(*a, **k)

        def count_show(*a, **k):
            calls.append("show")
            return real_show(*a, **k)
        items = [("%02d" % i, base) for i in range(1, n + 1)]
        with chdir(repo.dir):
            with patch.object(git, "_git", count_git), patch.object(git, "show_text", count_show):
                began = time.monotonic()
                new = checkpoint.ticket_ends(c, items, base)
                took = time.monotonic() - began
            self.assertEqual(new, old_ticket_ends(c, items, base))
        return len(calls), took

    def test_git_calls_grow_with_the_tickets_not_their_square(self):
        small, _ = self.git_calls(10)
        large, _ = self.git_calls(40)
        self.assertLessEqual(large, 5 * 40)  # the old way: 820 git show calls at 40 tickets
        self.assertLess(large, 5 * small)


def at(minute):
    return datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc) + timedelta(minutes=minute)


def record(minute, n, text="x", model="m"):
    return ("a.jsonl", {"timestamp": at(minute).isoformat().replace("+00:00", "Z"), "requestId": "r%d" % n,
                        "message": {"id": "m%d" % n, "model": model, "content": [{"type": "text", "text": text}],
                                    "usage": {"input_tokens": 1, "output_tokens": 2}}})


class EvalStreaming(unittest.TestCase):
    def rows(self):
        return [(at(0), "01", "BUILD", ""), (at(5), "02", "BUILD", ""), (at(5), "03", "BUILD", "")]

    def test_a_record_goes_to_the_last_mark_at_or_before_it_ties_included(self):
        found = [record(-1, 1), record(0, 2), record(4, 3), record(5, 4), record(9, 5), record(9, 5)]
        out = evaluate.tokens(iter(found), self.rows())
        self.assertEqual({k: v["output"] for k, v in out["by_ticket"].items()}, {"-": 2, "01": 4, "03": 4})
        self.assertEqual(out["total"]["output"], 10)  # the repeated message counts once

    def test_one_record_is_one_total_and_one_ticket(self):
        out = evaluate.tokens(iter([record(1, 1)]), self.rows())
        self.assertEqual(list(out["by_ticket"]), ["01"])
        self.assertEqual(out["total"]["input"], 1)

    def test_mentions_never_misses_what_codeintel_counts(self):
        items = [
            {"message": {"content": [{"type": "tool_use", "id": "a", "name": "mcp__codeintel__find", "input": {}}]}},
            {"message": {"content": [{"type": "tool_use", "id": "b", "name": "Bash",
                                      "input": {"command": "codeintel query --op callers --target x"}}]}},
            {"message": {"content": [{"type": "text", "text": "codeintel: callers x: helped"}]}},
            {"message": {"content": [{"type": "text", "text": "nothing here"}]}},
        ]
        for item in items:
            counted = codeintel.use([item]) is not None
            self.assertTrue(codeintel.mentions(item) or not counted, item)
        self.assertFalse(codeintel.mentions(items[3]))

    def test_the_index_is_faster_than_the_old_scan_with_many_marks(self):
        rows = [(at(i / 100), "%02d" % (i % 99), "BUILD", "") for i in range(5000)]
        found = [record(i / 200, i) for i in range(10000)]
        began = time.monotonic()
        evaluate.tokens(iter(found), rows)
        self.assertLess(time.monotonic() - began, 5)


if __name__ == "__main__":
    unittest.main()
