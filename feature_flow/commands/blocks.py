"""CLI for the version-one block catalog, flow definitions and recorded progress."""

import argparse
import json
import sys
from pathlib import Path


class _BlockCommandError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _BlockCommandError("usage", message)


def _parser():
    parser = _Parser(
        prog="feature-flow blocks",
        description="Inspect and preview version-one block flows.",
        epilog="Results are JSON on stdout. Invalid flows return exit code 1. "
        "Command errors return exit code 2 with JSON on stderr. "
        "Validation and explanation require the blocks extra.",
    )
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("list", help="List available block types.")
    commands.add_parser("get", help="Show a block's schemas and scaffold.").add_argument("type", metavar="TYPE")
    for action, help_text in (
        ("validate", "Check flow JSON from a file or standard input."),
        ("explain", "Preview steps, ownership and dependencies from flow JSON."),
    ):
        command = commands.add_parser(action, help=help_text)
        command.add_argument("file", metavar="FILE|-", help="Read the named file or use - for standard input.")
    mode = commands.add_parser("mode", help="Print a built-in mode as a flow JSON document.")
    mode.add_argument("mode", metavar="MODE", help="One of fix, small, feature, careful or explore.")
    progress = commands.add_parser("progress", help="Show the recorded blocks, results and next action for a feature.")
    progress.add_argument("feature", metavar="FEATURE")
    return parser


def _reject_constant(value):
    raise ValueError(f"{value} is not a JSON value")


def _read_flow(filename):
    try:
        source = sys.stdin.buffer.read() if filename == "-" else Path(filename).read_bytes()
    except OSError as exc:
        raise _BlockCommandError("read_error", f"Cannot read {filename}: {exc}") from exc
    try:
        return json.loads(source.decode("utf-8-sig"), parse_constant=_reject_constant)
    except (ValueError, RecursionError) as exc:
        raise _BlockCommandError("invalid_json", f"Invalid JSON in {filename}: {exc}") from exc


def _lookup(load, name, code):
    try:
        return load(name)
    except ValueError as exc:
        raise _BlockCommandError(code, str(exc)) from exc


def _run(args):
    if args.action == "progress":
        from feature_flow.infra import git
        from feature_flow.plan.block_progress import collect

        top = git.toplevel()
        if top is None:
            raise _BlockCommandError("not_git_repo", "Run this command inside a git repository.")
        return _lookup(lambda feature: collect(top, feature), args.feature, "invalid_feature")

    if args.action == "mode":
        from feature_flow.plan.block_modes import mode_flow

        return _lookup(mode_flow, args.mode, "unknown_mode")

    from feature_flow.plan import block_catalog

    if args.action == "list":
        return block_catalog.catalog_list()
    if args.action == "get":
        return _lookup(block_catalog.catalog_get, args.type, "unknown_block")

    flow = _read_flow(args.file)
    check_flow = block_catalog.validate_flow if args.action == "validate" else block_catalog.explain_flow
    try:
        return check_flow(flow)
    except block_catalog.BlockValidationUnavailable as exc:
        raise _BlockCommandError("validator_unavailable", str(exc)) from exc


def main(argv):
    try:
        result = _run(_parser().parse_args(argv))
    except SystemExit as exc:
        return exc.code
    except _BlockCommandError as exc:
        print(json.dumps({"error": {"code": exc.code, "message": str(exc)}}), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, allow_nan=False))
    return 1 if result.get("valid") is False else 0
