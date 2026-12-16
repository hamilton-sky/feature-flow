"""CLI for block flow authoring and recorded evidence."""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from feature_flow.commands import block_api
from feature_flow.commands.block_api import BlockCommandError
from feature_flow.plan.block_catalog import catalog_list


_EVIDENCE_HELP = {
    "progress": "Show the recorded blocks, results and next action for a feature.",
    "replay": "Show the recorded execution timeline for a feature.",
    "consultations": "Show recorded consultations for a feature.",
}

# This is the same loader and runner pin used by the Feature Flow skill.
_RUNNER_PIN = "5c9ce12ee8c5cf1ec69381723728abe514c39ed1c11dd2a5178bfdccc8cd6d82"
_RUNNER_LOADER = (
    "import hashlib,sys;"
    "b=open(sys.argv[1],'rb').read().replace(b'\\r\\n',b'\\n');"
    "sys.exit(exec(compile(b,'flow-trust','exec')) if hashlib.sha256(b).hexdigest()==sys.argv[2] "
    "else 'flow-trust.py does not match this Feature Flow release')"
)
_TRUST_LINE = re.compile(r"TRUST ([0-9a-f]{16}\.[0-9a-f]{16})\n")


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise BlockCommandError("usage", message)


def _parser():
    parser = _Parser(
        prog="feature-flow blocks",
        description="Inspect and preview block flows and read feature evidence.",
        epilog="Inspection results are JSON on stdout. Invalid flows return exit code 1. "
        "Command errors return exit code 2 with JSON on stderr. "
        "Validation and explanation require the blocks extra. The MCP server requires the mcp extra.",
    )
    commands = parser.add_subparsers(dest="action", required=True)
    versioned = (("--version",), {"type": int, "choices": (1, 2, 3), "help": "The catalog version (default: 1)."})
    commands.add_parser("list", help="List available block types.").add_argument(*versioned[0], **versioned[1])
    get = commands.add_parser("get", help="Show a block's schemas and scaffold.")
    get.add_argument("type", metavar="TYPE")
    get.add_argument(*versioned[0], **versioned[1])
    for action, help_text in (
        ("validate", "Check flow JSON from a file or standard input."),
        ("explain", "Preview steps, ownership and dependencies from flow JSON."),
    ):
        command = commands.add_parser(action, help=help_text)
        command.add_argument("file", metavar="FILE|-", help="Read the named file or use - for standard input.")
    commands.add_parser("profiles", help="List role specialties and focus topics.").add_argument(
        "feature", nargs="?", help="Include local profiles from this feature's plan.")
    mode = commands.add_parser("mode", help="Print a built-in mode as a flow JSON document.")
    mode.add_argument("mode", metavar="MODE", help="One of fix, small, feature, careful or explore.")
    mode.add_argument("--version", type=int, choices=(1, 2, 3), help="3 prints the version 3 template (default: 1).")
    add_check = commands.add_parser(
        "add-check", help="Review an approved check addition and commit it on confirmation.",
        description="Preview an approved check after tickets. Approve the displayed digest to commit and continue.",
    )
    add_check.add_argument("feature", metavar="FEATURE")
    add_check.add_argument("check_id", metavar="CHECK_ID")
    add_check.add_argument("--after", choices=("tickets",), required=True)
    action = add_check.add_mutually_exclusive_group()
    action.add_argument("--reason", help="Why the check belongs in this feature.")
    action.add_argument("--approve", metavar="DIGEST", help="Approve the exact draft previously shown for review.")
    action.add_argument("--discard", metavar="DIGEST", help="Discard the exact uncommitted draft shown for review.")
    propose = commands.add_parser(
        "propose", help="Propose a change to the running flow; a ratchet adopts, holds or refuses it.",
        description="Send {reason, flow} or a version 3 {reason, edit: {id, inputs}} proposal. "
        "Stricter changes the flow allows are adopted, "
        "others wait for the user's yes: approve or discard the waiting change by its digest.",
    )
    propose.add_argument("feature", metavar="FEATURE")
    propose.add_argument("file", metavar="FILE", nargs="?", help="The proposal file.")
    waiting = propose.add_mutually_exclusive_group()
    waiting.add_argument("--approve", metavar="DIGEST", help="Commit the waiting change with this digest.")
    waiting.add_argument("--discard", metavar="DIGEST", help="Restore the files of the waiting change with this digest.")
    book = commands.add_parser("book", help="Read the book of blocks: its chapters, or one page.")
    book.add_argument("page", metavar="ID", nargs="?", help="A page id. Omit it to list the chapters.")
    book.add_argument("--markdown", action="store_true", help="Print the whole book as the text of guides/flow-book.md.")
    book.add_argument("--version", type=int, choices=(1, 2, 3), help="3 adds the program chapters (default: 2).")
    for action, help_text in _EVIDENCE_HELP.items():
        commands.add_parser(action, help=help_text).add_argument("feature", metavar="FEATURE")
    commands.add_parser("diff", help="Classify flow JSON against its mode's template.").add_argument(
        "file", metavar="FILE|-", help="Read the named file or use - for standard input.")
    commands.add_parser("pending", help="Show the decisions and the change waiting for an answer.").add_argument(
        "feature", metavar="FEATURE")
    mcp = commands.add_parser("mcp", help="Serve the block tools over MCP stdio: read-only unless --write.")
    mcp.add_argument("--repo", metavar="PATH", help="Set the repository for evidence reads. Defaults to the current directory.")
    mcp.add_argument("--write", action="store_true",
                     help="Also offer diff, pending and the tools that save a draft, propose a change and record a decision.")
    return parser


def _reject_constant(value):
    raise ValueError(f"{value} is not a JSON value")


def _read_flow(filename):
    try:
        source = sys.stdin.buffer.read() if filename == "-" else Path(filename).read_bytes()
    except OSError as exc:
        raise BlockCommandError("read_error", f"Cannot read {filename}: {exc}") from exc
    try:
        return json.loads(source.decode("utf-8-sig"), parse_constant=_reject_constant)
    except (ValueError, RecursionError) as exc:
        raise BlockCommandError("invalid_json", f"Invalid JSON in {filename}: {exc}") from exc


def _run(args):
    if args.action in _EVIDENCE_HELP:
        return block_api.read_evidence(args.action, block_api.project_root(), args.feature)
    if args.action == "pending":
        return block_api.pending(block_api.project_root(), args.feature)
    if args.action == "profiles":
        return block_api.profiles(block_api.project_root(), args.feature)
    if args.action == "mode":
        return block_api.get_mode(args.mode, args.version)
    if args.action == "book":
        if args.markdown and args.page is not None:
            raise BlockCommandError("usage", "--markdown prints the whole book; give no page id.")
        return block_api.book_markdown(args.version) if args.markdown else block_api.book(args.page, args.version)
    if args.action == "list":
        return catalog_list(args.version or 1)
    if args.action == "get":
        return block_api.get_block(args.type, args.version)

    flow = _read_flow(args.file)
    return getattr(block_api, args.action)(flow)


def _start_mcp(repo, write=False):
    from feature_flow.commands import block_mcp

    top = block_api.project_root(repo)
    if repo is not None and top is None:
        raise BlockCommandError("not_git_repo", "The --repo directory must be inside a Git repository.")
    try:
        block_mcp.run(top, write)
    except ImportError as exc:
        raise BlockCommandError(
            "mcp_unavailable",
            "Block MCP requires Python 3.10 or newer and the MCP extra. Install it with "
            "`python -m pip install 'feature-flow-cli[mcp]'` using the Python that runs Feature Flow.",
        ) from exc


def _add_check(args):
    from feature_flow.commands.doctor import scripts_folder
    from feature_flow.infra.state import plain_feature

    if not plain_feature(args.feature) or not args.feature.isprintable():
        raise BlockCommandError("invalid_feature", "The feature must be a plain folder name.")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", args.check_id):
        raise BlockCommandError("invalid_check_id", "Use a named check ID from the approved commands.md.")
    digest = args.approve if args.approve is not None else args.discard
    if digest is not None and not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise BlockCommandError("invalid_approval", "Use the 64-character APPROVAL digest from the reviewed draft.")
    if args.reason is not None and (not args.reason.strip() or not args.reason.strip().isprintable()):
        raise BlockCommandError("invalid_reason", "Provide a nonempty, single-line reason.")
    top = block_api.project_root()
    if top is None:
        raise BlockCommandError("not_git_repo", "Run from the feature's Git worktree.")
    if Path.cwd().resolve() != top:
        raise BlockCommandError("not_worktree_root", "Run from the top of the feature's Git worktree.")
    runner = scripts_folder(top, require_package=True) / "flow-trust.py"
    if not runner.is_file():
        raise BlockCommandError("runner_unavailable", "Install Feature Flow's trusted runner before adding a check.")
    if not os.environ.get("FLOW_SESSION") or not os.environ.get("FLOW_TRUST"):
        raise BlockCommandError("session_required", "Pass FLOW_SESSION and the latest FLOW_TRUST for the active run.")

    command = [sys.executable, "-I", "-c", _RUNNER_LOADER, str(runner.resolve()), _RUNNER_PIN,
               args.feature, "add-check", args.check_id]
    if digest is not None:
        action = "approval=" if args.approve is not None else "discard="
        return _trusted_check(command, action + digest).returncode
    interactive = sys.stdin.isatty() and sys.stdout.isatty()
    reason = args.reason
    if reason is None and interactive:
        try:
            reason = input("Why does this check belong in the feature? ")
        except EOFError:
            return 1
    result = _trusted_check(command, "reason=" + (reason or ""))
    if result.returncode:
        return result.returncode
    trust = _TRUST_LINE.match(result.stdout)
    approval = re.search(r"\nAPPROVAL ([0-9a-f]{64})\n\Z", result.stdout)
    if trust and "\nALREADY scheduled Block Flow check " in result.stdout:
        return 0
    if not trust or not approval:
        raise BlockCommandError("missing_review", "The trusted runner did not return a check preview.")
    if not interactive:
        print("Use --approve to commit and continue, or --discard to restore the original. Pass the APPROVAL digest and latest TRUST.")
        return 0
    while True:
        try:
            answer = input("Commit this exact change and continue the run? [y/N] ").strip().lower()
        except EOFError:
            return 0
        if answer in ("y", "yes", "", "n", "no"):
            action = "approval=" if answer in ("y", "yes") else "discard="
            env = dict(os.environ, FLOW_TRUST=trust[1])
            env.pop("FLOW_TRUST_ACCEPT", None)
            return _trusted_check(command, action + approval[1], env=env).returncode


def _propose(args):
    from feature_flow.commands.doctor import scripts_folder
    from feature_flow.infra.state import plain_feature

    if not plain_feature(args.feature) or not args.feature.isprintable():
        raise BlockCommandError("invalid_feature", "The feature must be a plain folder name.")
    digest = args.approve if args.approve is not None else args.discard
    if (args.file is None) == (digest is None):
        raise BlockCommandError("invalid_arguments", "Give a proposal FILE, or --approve DIGEST, or --discard DIGEST.")
    if digest is not None and not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise BlockCommandError("invalid_approval", "Use the 64-character digest the proposal printed.")
    top = block_api.project_root()
    if top is None:
        raise BlockCommandError("not_git_repo", "Run from the feature's Git worktree.")
    if Path.cwd().resolve() != top:
        raise BlockCommandError("not_worktree_root", "Run from the top of the feature's Git worktree.")
    runner = scripts_folder(top, require_package=True) / "flow-trust.py"
    if not runner.is_file():
        raise BlockCommandError("runner_unavailable", "Install Feature Flow's trusted runner before proposing a change.")
    if not os.environ.get("FLOW_SESSION") or not os.environ.get("FLOW_TRUST"):
        raise BlockCommandError("session_required", "Pass FLOW_SESSION and the latest FLOW_TRUST for the active run.")
    command = [sys.executable, "-I", "-c", _RUNNER_LOADER, str(runner.resolve()), _RUNNER_PIN, args.feature, "propose"]
    if digest is None:
        action = str(Path(args.file).resolve())  # an absolute path never starts with approval= or discard=
    else:
        action = ("approval=" if args.approve is not None else "discard=") + digest
    return _trusted_check(command, action).returncode


def _trusted_check(command, action, env=None):
    try:
        result = subprocess.run(command + [action], capture_output=True, encoding="utf-8", errors="replace", env=env)
    except (OSError, ValueError) as err:
        raise BlockCommandError("runner_unavailable", "Cannot run the Feature Flow trusted runner: %s" % err) from err
    output = result.stdout
    if result.returncode == 0 and action.startswith("approval="):
        trust = _TRUST_LINE.match(output)
        feature, check_id = command[-3], command[-1]
        committed = "\nCOMMITTED Block Flow check " + check_id + "\n"
        prefix, separator, continuation = output.rpartition(committed)
        if trust and separator and re.fullmatch(r"HANDOFF [^\n]+ " + re.escape(feature) + r"\n", continuation):
            # The trusted runner appends the digest for bare next; this wrapper also prints the commit receipt.
            output = prefix + separator + continuation.rstrip("\n") + " " + trust[1] + "\n"
    sys.stdout.write(output)
    sys.stderr.write(result.stderr)
    return result


def main(argv):
    try:
        args = _parser().parse_args(argv)
        if args.action == "mcp":
            _start_mcp(args.repo, args.write)
            return 0
        if args.action == "add-check":
            return _add_check(args)
        if args.action == "propose":
            return _propose(args)
        result = _run(args)
    except SystemExit as exc:
        return exc.code
    except BlockCommandError as exc:
        print(json.dumps(exc.as_dict()), file=sys.stderr)
        return 2
    if isinstance(result, str):
        # As UTF-8 bytes: text mode on Windows would turn each \n into \r\n (and use the console's code
        # page), so `blocks book --markdown > guides/flow-book.md` would not reproduce the committed file.
        out = getattr(sys.stdout, "buffer", None)
        if out is None:
            sys.stdout.write(result)
        else:
            sys.stdout.flush()
            out.write(result.encode("utf-8"))
            out.flush()
        return 0
    print(json.dumps(result, indent=2, allow_nan=False))
    return 1 if result.get("valid") is False else 0
