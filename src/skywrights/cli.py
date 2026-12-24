"""The five commands."""

import argparse
import sys

from skywrights import __version__, book, compare, review
from skywrights.decide import _review
from skywrights.decide import main as decide
from skywrights.init import init
from skywrights.repo import COMMANDS, Problem, Repo, settings
from skywrights.review import some
from skywrights.rules import FIX, NEEDS, PASS, look

CODES = {PASS: 0, FIX: 1, NEEDS: 2}
CHECK = "compare your change with the plan and the rules"


def check(reviewing=False, ask=review.ask):
    repo = Repo()
    main = repo.main()
    answer = look(repo, main, "HEAD", repo.working_tree())
    print(f"Compared with {main.split('/', 2)[2]}. Files that aren't committed yet are included.")
    print("Plan: " + (answer.plan or "none named"))
    for title, items in (
        ("Only the person can settle this", answer.needs),
        ("To fix", answer.fix),
        ("The reviewer will be asked", [f"{question} {some(places)}".strip() for question, places in answer.ask]),
        ("Good to know", answer.notes),
    ):
        if items:
            print("", title + ":", *("- " + item for item in items), sep="\n")
    print(f"\nFiles and plan: {answer.word}.")
    if not answer.free:
        print("This didn't run your tests. Run them.")
    if not reviewing:
        if not answer.free:
            print("Nobody reviewed it yet. `skywrights check --review` starts a reviewer here.")
        return CODES[answer.word]
    return max(CODES[answer.word], _local_review(repo, main, answer, ask))


def _local_review(repo, main, answer, ask):
    """A fresh reviewer on this computer, for repos where the job on GitHub has no key. Only commits count."""
    if repo.working_tree() != repo.git("rev-parse", "HEAD^{tree}").strip():
        print("\nThe reviewer sees only what is committed. Commit first, then ask again.")
        return CODES[NEEDS]
    who = settings(repo.show(main, COMMANDS)).get("Reviewer", "claude")
    print(f"\nStarting a fresh reviewer ({who}). It can take a few minutes.")
    pull = {"head": {"sha": repo.git("rev-parse", "HEAD").strip()}, "title": "", "body": ""}
    tests = "nothing: this review ran on a computer, so nobody knows if the tests passed. Judge the code"
    word, found, problem = _review(repo, main, pull, answer, tests, who, ask)
    if problem:
        print(f"Review: not done: {problem}")
        if "no key" in problem:
            print("On your own computer: run `claude setup-token` and set CLAUDE_CODE_OAUTH_TOKEN to what it prints.")
        return CODES[NEEDS]
    print(f"Review: {word}.", *("- " + " ".join(item.split()) for item in found), sep="\n")
    return CODES[word]


def search(words):
    found = book.search(" ".join(words), root=book.top())
    for place, why in found:
        print(f"open {place:<35} {why}" if place.endswith(".md") else f"skywrights get {place:<26} {why}")
    if not found:
        print("Nothing found. Try one or two other words, or `skywrights book --full`.")


def parse(argv):
    parser = argparse.ArgumentParser("skywrights", description="A book for coding agents, and a small check.")
    parser.add_argument("--version", action="version", version="skywrights " + __version__)
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    commands.add_parser("init", help="set up this repo, or bring it up to date")
    command = commands.add_parser("book", help="the contents: which page to open when")
    command.add_argument("--full", action="store_true", help="with every section")
    command = commands.add_parser("get", help="one page, or one section of it as PAGE:SECTION")
    command.add_argument("name")
    command = commands.add_parser("search", help="where the book says something about these words")
    command.add_argument("words", nargs="+")
    command = commands.add_parser(
        "check", help=CHECK, description=CHECK + ". Exit code: 0 pass, 1 fix it, 2 needs you."
    )
    kind = command.add_mutually_exclusive_group()
    kind.add_argument("--tests", action="store_true", help="for the test job on GitHub: the two test comparisons")
    kind.add_argument("--decide", action="store_true", help="for the job on GitHub: decide about one pull request")
    kind.add_argument("--review", action="store_true", help="also start a fresh reviewer here, on what is committed")
    return parser.parse_args(argv)


def main(argv=None):
    asked = parse(argv)
    try:
        if asked.command == "init":
            init(Repo())
        elif asked.command == "book":
            print(book.contents(asked.full))
        elif asked.command == "get":
            print(book.get(asked.name))
        elif asked.command == "search":
            search(asked.words)
        elif asked.decide:
            decide()
        elif asked.tests:
            compare.report(Repo())
        else:
            return check(asked.review)
    except Problem as problem:
        print(f"skywrights: {problem}", file=sys.stderr)
        return 3
    return 0
