"""CLI for block flow authoring and recorded evidence."""

import argparse
import json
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
    commands.add_parser("list", help="List available block types.")
    commands.add_parser("get", help="Show a block's schemas and scaffold.").add_argument("type", metavar="TYPE")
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
    for action, help_text in _EVIDENCE_HELP.items():
        commands.add_parser(action, help=help_text).add_argument("feature", metavar="FEATURE")
    mcp = commands.add_parser("mcp", help="Serve the read-only block tools over MCP stdio.")
    mcp.add_argument("--repo", metavar="PATH", help="Set the repository for evidence reads. Defaults to the current directory.")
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
    if args.action == "profiles":
        return block_api.profiles(block_api.project_root(), args.feature)
    if args.action == "mode":
        return block_api.get_mode(args.mode)
    if args.action == "list":
        return catalog_list()
    if args.action == "get":
        return block_api.get_block(args.type)

    flow = _read_flow(args.file)
    return block_api.validate(flow) if args.action == "validate" else block_api.explain(flow)


def _start_mcp(repo):
    from feature_flow.commands import block_mcp

    top = block_api.project_root(repo)
    if repo is not None and top is None:
        raise BlockCommandError("not_git_repo", "The --repo directory must be inside a Git repository.")
    try:
        block_mcp.run(top)
    except ImportError as exc:
        raise BlockCommandError(
            "mcp_unavailable",
            "Block MCP requires Python 3.10 or newer and the MCP extra. Install it with "
            "`python -m pip install 'feature-flow-cli[mcp]'` using the Python that runs Feature Flow.",
        ) from exc


def main(argv):
    try:
        args = _parser().parse_args(argv)
        if args.action == "mcp":
            _start_mcp(args.repo)
            return 0
        result = _run(args)
    except SystemExit as exc:
        return exc.code
    except BlockCommandError as exc:
        print(json.dumps(exc.as_dict()), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, allow_nan=False))
    return 1 if result.get("valid") is False else 0
