"""The five commands."""

import argparse
import sys

from skywrights import __version__, book, compare
from skywrights.decide import main as decide
from skywrights.init import init
from skywrights.repo import Problem, Repo
from skywrights.review import some
from skywrights.rules import FIX, NEEDS, PASS, look

CODES = {PASS: 0, FIX: 1, NEEDS: 2}
CHECK = "compare your change with the plan and the rules"


def check():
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
    return CODES[answer.word]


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
            return check()
    except Problem as problem:
        print(f"skywrights: {problem}", file=sys.stderr)
        return 3
    return 0
