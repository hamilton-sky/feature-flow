"""feature-flow: the command an installed package puts on PATH (`uvx feature-flow-cli install .`).

It installs the flow into a repo and reads a plan. The flow itself runs from the repo, as
python3 scripts/flow.py, with the copy the installer put there.
"""

import os
import re
import sys
from importlib import import_module
from pathlib import Path

from feature_flow import __version__, cli
from feature_flow.commands import config, doctor
from feature_flow.commands import flow_status
from feature_flow.infra import git, state, suggest
from feature_flow.infra.paths import source_root

USAGE = """\
usage: feature-flow install [target-repo] [--agent claude|codex|all] [--user] [--private] [--force] [--dry-run]
       feature-flow uninstall [target-repo] [--user] [--force] [--dry-run]
       feature-flow status <feature> [--next | --counts | --check | --mermaid [plain] | --json]
       feature-flow view <feature> [--watch] [--no-open] [--out FILE]
       feature-flow reset <feature> [NN]
       feature-flow resume <feature> [NN] [--from <commit>] [--accept-code] [--dry-run]
       feature-flow doctor <feature> [--trust <digest> | --portable]
       feature-flow config [<feature>] [--all]
       feature-flow mode-fit <feature> [set <mode>]
       feature-flow report <feature>
       feature-flow eval <feature> [--later] [--out DIR] [--claude-home DIR]
       feature-flow models [feature] [--launcher claude|codex|subagent] [--role ROLE]
       feature-flow usage <feature> [<role> <tokens> [<model>]]
       feature-flow import <spec-kit or openspec folder, or its tasks.md> <feature> [--dry-run]
       feature-flow blocks list [--version N] | get TYPE [--version N] | validate FILE|- | explain FILE|- | mode MODE [--version N]
       feature-flow blocks progress FEATURE | replay FEATURE | consultations FEATURE
       feature-flow blocks add-check FEATURE CHECK_ID --after tickets [--reason TEXT | --approve DIGEST | --discard DIGEST]
       feature-flow blocks diff FILE|-
       feature-flow blocks pending FEATURE
       feature-flow blocks book [ID] [--markdown]
       feature-flow blocks propose FEATURE FILE | --approve DIGEST | --discard DIGEST
       feature-flow blocks mcp [--repo PATH] [--write]
       feature-flow run (--task TEXT | --ticket FILE | --plan DIR | --resume FEATURE) [--route ROUTE] [--dry-run]
       feature-flow publish FEATURE --delivery-id ID --attempt N --revision SHA --baseline SHA [--draft]
       feature-flow retro [FEATURE] [--format terminal|markdown|json] [--strict]
       feature-flow drive <feature> [--launcher claude|codex|fake:<script>] [--exit-codes] [--start | --from-state]
       feature-flow brainstorm-page <feature> [--style NAME] [--fragment] [--out FILE]
       feature-flow brainstorm-page <feature> --live DIR | --asks STATE | --answer STATE <n> <text> | --apply STATE <figure> <version> | --picks STATE
       feature-flow brainstorm-page <feature> --serve DIR [--port N] [--agent-label NAME] | --answer-graph STATE <n> <graph.json>
       feature-flow --version
install copies the skill, its roles, scripts and guides into a repo; --user installs them once for every repo, in ~/.claude, ~/.agents and ~/.feature-flow, and writes nothing into a repo. feature-flow install --help says more.
uninstall removes exactly what install wrote (files you edited are kept); --user removes the personal install in ~/.claude, ~/.agents and ~/.feature-flow.
status and view read plans/<feature>/ in the current directory, like scripts/flow-status.py and scripts/flow-view.py.
reset reopens a half-built ticket (or ticket NN), commits that, and clears the run, like scripts/flow.py <feature> reset.
resume carries on after an upgrade, a change to the flow's code or a reset: it keeps where the ticket started (else it
starts just before the ticket's failing test commit, or at --from), and with --accept-code accepts the flow code as it is
now. --dry-run says what it would do and changes nothing. Every check still runs.
doctor says where a run stands and the safe next command: phase, ticket, owner, the last step, pending findings, uncommitted
changes, the flow code, and with --trust a TRUST digest's diagnosis. --portable checks whether a fresh machine (a CI runner with .feature-flow/state/ restored) can carry on the run, and exits 1 when it cannot. Read-only.
config prints the mode and every setting a run of <feature> will use, its value and where it came from (without a
feature, what a new plan gets); --all adds the internal ones. Read-only.
mode-fit checks the drafted plan's mode against its own facts (ticket count, level 3 tickets, Sensitive: paths) and
prints `MODE-FIT ok|raise|lighter <mode>: <reason>`; set <mode> rewrites the draft's Mode: line. It needs a plan.
report prints what a run did (builds, reviews, failed checks, stops) from its log in .feature-flow/state/. Read-only.
given a Spec Kit or OpenSpec task list, `import` starts plans/<feature>/ with one ticket per phase or section.
blocks lists and inspects block types, validates or explains flow JSON, prints built-in mode flow definitions, and reads recorded feature evidence through the CLI or MCP. diff classifies a flow against its mode's template, pending shows the decisions and the change waiting for an answer, book reads the book of blocks, and propose sends a change to the running flow.
blocks add-check reviews a named check from the approved plan, then commits and continues after confirmation.
drive runs the routine build loop itself and ends with one `WAKE <reason>: <what to do>` line when the orchestrator is needed. It needs FLOW_TRUST and FLOW_SESSION. Every WAKE also writes .feature-flow/state/result-<feature>.json; --exit-codes (or FLOW_UNATTENDED=1) gives each reason its own exit code.
brainstorm-page writes the feature's brainstorm as a review page beside it: a section sidebar, a theme switch, diagrams you can edit. --live writes a page and its state.json to publish as an artifact that people save versions in and ask Claude through; --asks, --answer and --apply are the session's side of it.
eval records a field run in plans/<feature>/eval.json: cost, tokens, what each check caught, where it needed you, and your verdict from eval-verdict.md.
"""


def _parts(version):
    return tuple(int(n) for n in re.findall(r"\d+", version)[:3])


def repo_conductor(top):
    """The version of the conductor a run in top uses (scripts/flow.py loads feature_flow beside scripts/, or from
    .feature-flow/), or None when the repo has no conductor of its own (a --user install)."""
    if not (top / "scripts" / "flow.py").is_file():
        return None
    for root in (top, top / ".feature-flow"):
        init = root / "feature_flow" / "__init__.py"
        if init.is_file():
            found = re.search(r'__version__\s*=\s*"([^"]+)"', init.read_text(encoding="utf-8", errors="replace"))
            return found.group(1) if found else None
    return None


def warn_old_conductor(top, write=sys.stderr.write):
    """Say so when the run in top uses a conductor older than this feature-flow: the run keeps the repo's copy."""
    theirs = repo_conductor(Path(top))
    if theirs and _parts(theirs) < _parts(__version__):
        write("note: this repo's runs use its own conductor, feature-flow %s, older than this feature-flow %s. a "
              "fix in the newer version does not reach the run until the repo's copy is updated (feature-flow "
              "install . in a repo that installed it; in feature-flow's own repo, between features, merge main)\n"
              % (theirs, __version__))


COMMANDS = ("models", "run", "publish", "retro", "install", "uninstall", "status", "view", "reset", "resume", "doctor", "config", "mode-fit", "report", "eval", "usage", "import", "blocks", "drive", "brainstorm-page", "--version",
            "--help")


class _Missing(Exception):
    pass


def _front(name):
    """An optional front end, imported when its command runs; a module this install lacks ends the command."""
    try:
        return import_module(name)
    except ModuleNotFoundError as err:
        if err.name and (name == err.name or name.startswith(err.name + ".")):
            raise _Missing(name) from err
        raise


def main(argv=None):
    try:
        return _main(argv)
    except _Missing as err:
        sys.stderr.write("feature-flow: this command needs the full Feature Flow install (%s is not in this one)\n" % err)
        return 2


def _main(argv):
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help", "help"):
        out = sys.stdout if args else sys.stderr
        out.write(USAGE)
        return 0 if args else 2
    command, rest = args[0], args[1:]
    if command in ("-V", "--version"):
        print("feature-flow " + __version__)
        return 0
    if command == "install":
        return _front("feature_flow.commands.install").main(source_root(), rest)
    if command == "uninstall":
        return _front("feature_flow.commands.uninstall").main(rest)
    if command in ("status", "reset", "resume", "report", "doctor"):
        warn_old_conductor(git.toplevel() or Path.cwd())
    if command == "doctor":
        return doctor.main(rest)
    if command == "config":
        return config.main(rest)
    if command == "mode-fit":
        if len(rest) not in (1, 3) or not state.plain_feature(rest[0]) or (len(rest) == 3 and rest[1] != "set"):
            sys.stderr.write(USAGE)
            return 2
        return cli.mode_fit(rest[0], rest[1:])
    if command == "status":
        if len(rest) == 2 and rest[1] == "--json" and state.plain_feature(rest[0]):
            import json
            from feature_flow.commands import delivery, delivery_report

            top = Path.cwd().resolve()
            if delivery.path(top, rest[0]).is_file():
                try:
                    print(json.dumps(delivery_report.status(top, rest[0])))
                    return 0
                except (ValueError, OSError, RuntimeError) as err:
                    try:
                        direct = not delivery.read(top, rest[0]).get("approvals")
                    except (ValueError, OSError, AttributeError):
                        direct = False
                    if direct:
                        err = "%s: a direct (Quick) delivery has no ticket graph; read its result with `retro %s`" % (
                            err, rest[0])
                    print("feature-flow status: %s" % err, file=sys.stderr)
                    return 2
        return flow_status.main(rest)
    if command == "view":
        return _front("feature_flow.pages.view").main(rest, here=os.path.join(source_root(), "scripts"))
    if command == "report":
        return _front("feature_flow.commands.report").main(rest)
    if command == "eval":
        return _front("feature_flow.commands.evaluate").main(rest)
    if command == "models":
        from feature_flow.commands import model_policy

        return model_policy.main(rest)
    if command == "usage":
        from feature_flow.infra import usage

        return usage.main(rest, git.toplevel() or Path.cwd())
    if command == "import":
        return _front("feature_flow.commands.importer").main(rest)
    if command == "blocks":
        from feature_flow.commands import blocks

        return blocks.main(rest)
    if command == "run":
        from feature_flow.commands import run

        return run.main(rest)
    if command == "publish":
        try:
            publish = _front("feature_flow.commands.publish")
        except _Missing:
            from feature_flow.commands import delivery_verify as publish
        return publish.main(rest)
    if command == "retro":
        from feature_flow.commands import retro

        return retro.main(rest)
    if command == "drive":
        from feature_flow.commands import drive

        return drive.main(rest)
    if command == "brainstorm-page":
        return _front("feature_flow.pages.brainstorm_page").main(rest)
    if command == "reset":
        if not rest or len(rest) > 2:
            sys.stderr.write(USAGE)
            return 2
        return cli.main(rest[:1] + ["reset"] + rest[1:], scripts=Path.cwd() / "scripts")
    if command == "resume":
        if not rest or len(rest) > 6:
            sys.stderr.write(USAGE)
            return 2
        return cli.main(rest[:1] + ["resume"] + rest[1:], scripts=Path.cwd() / "scripts")
    sys.stderr.write("unknown command: %s\n%s%s" % (command, suggest.hint(command, COMMANDS), USAGE))
    return 2
