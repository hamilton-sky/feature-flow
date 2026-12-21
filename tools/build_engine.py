"""Build the engine-only distribution from this checkout.

usage: python tools/build_engine.py [--outdir DIR] [--stage DIR] [--isolation]

The engine is the same source with the optional front ends left out: Forkboard and the pages, the installer,
uninstaller, importers, evaluation and report, Block Flow authoring and its MCP host, the provider clients and
the privileged publisher. It keeps the prompts, role files, schemas and templates it needs offline, and lays its
own runner out on first use (feature_flow.infra.paths.runtime_scripts), so no `install --user` step exists.

It is a second build of the SAME distribution name, import package, scripts and version (read from
feature_flow/__init__.py): an alternative install, never one beside the full one. `pip install` of either wheel
replaces the other; `pip uninstall feature-flow-cli` removes whichever is there.

The tree is staged in a temporary folder and built there with `python -m build`; the checkout is not touched.
Without --isolation the build uses the setuptools already installed (no network), which an offline run needs.
"""

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# modules (a dotted module or package) the engine wheel leaves out. The first group is feature_flow.commands'
# optional front ends (tests/py/test_engine_imports.py OPTIONAL); the second is what only those use.
EXCLUDED = (
    "feature_flow.pages", "feature_flow._forkboard",
    "feature_flow.commands.install", "feature_flow.commands.uninstall", "feature_flow.commands.importer",
    "feature_flow.commands.evaluate", "feature_flow.commands.report", "feature_flow.commands.blocks",
    "feature_flow.commands.block_api", "feature_flow.commands.block_mcp", "feature_flow.commands.block_mcp_write",
    "feature_flow.commands.publish", "feature_flow.commands.launch_providers",
    "feature_flow.commands.block_mcp_schemas", "feature_flow.commands.eval_blocks", "feature_flow.commands.released",
    "feature_flow.plan.block_book", "feature_flow.plan.block_history",
)
KEPT_SECTIONS = ("build-system", "project", "project.urls", "project.scripts", "tool.setuptools.dynamic")
SCRIPT_FILES = ("flow.py", "flow-status.py", "gate.py", "floor-guard.py", "flow-trust.py")

PYPROJECT_TAIL = """
# the engine: the same import package, with its guides, roles and runner scripts inside as _bundle
[tool.setuptools]
packages = [
%(packages)s
]
include-package-data = false

[tool.setuptools.package-dir]
"feature_flow._bundle.guides" = "guides"
"feature_flow._bundle.agents" = "agents"
"feature_flow._bundle.scripts" = "scripts"

[tool.setuptools.package-data]
"feature_flow" = ["ENGINE"]
"feature_flow.plan" = ["block_data/v1/*.json", "block_data/v1/blocks/*.json", "block_data/v1/examples/*.json", "block_data/v2/*.json", "block_data/v2/blocks/*.json", "block_data/v3/*.json", "block_data/v3/blocks/*.json"]
"feature_flow._bundle.guides" = ["**/*"]
"feature_flow._bundle.agents" = ["*.md"]
"feature_flow._bundle.scripts" = ["*.py"]
"""
MANIFEST = """graft guides
graft agents
include scripts/*.py
recursive-include feature_flow/plan/block_data *.json
include LICENSE README.md feature_flow/ENGINE
global-exclude .DS_Store *.pyc
"""


def excluded(module):
    return any(module == name or module.startswith(name + ".") for name in EXCLUDED)


def sections(text):
    """{header: lines} of a TOML file, keeping each table's own lines; comments and blanks before a header go with it."""
    found, name = {}, ""
    for line in text.splitlines():
        header = re.match(r"^\[\[?([^\]]+)\]\]?\s*$", line)
        if header:
            name = header.group(1)
            found[name] = [line]
        elif name:
            found[name].append(line)
    return found


def trailing_comments(text):
    """text without the comment lines at its end: they describe the next table, which the engine does not copy."""
    lines = text.rstrip().splitlines()
    while lines and (lines[-1].startswith("#") or not lines[-1].strip()):
        lines.pop()
    return "\n".join(lines)


def stage_files(stage):
    """Copy the engine's files from the checkout into stage."""
    package = stage / "feature_flow"
    for source in sorted((ROOT / "feature_flow").rglob("*")):
        rel = source.relative_to(ROOT / "feature_flow")
        parts = rel.parts
        if source.is_dir() or "__pycache__" in parts or source.suffix == ".pyc" or parts[0] == "_bundle":
            continue
        module = ".".join(("feature_flow",) + tuple(parts[:-1]) + (() if source.name == "__init__.py" else (source.stem,)))
        if source.suffix == ".py" and excluded(module):
            continue
        if source.suffix != ".py" and excluded(".".join(("feature_flow",) + tuple(parts[:-1]))):
            continue
        (package / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(str(source), str(package / rel))
    (package / "ENGINE").write_text("engine\n", encoding="utf-8")
    shutil.copytree(str(ROOT / "guides"), str(stage / "guides"), ignore=shutil.ignore_patterns(".DS_Store"))
    shutil.copytree(str(ROOT / "agents"), str(stage / "agents"), ignore=shutil.ignore_patterns(".DS_Store"))
    (stage / "scripts").mkdir()
    for name in SCRIPT_FILES:
        shutil.copyfile(str(ROOT / "scripts" / name), str(stage / "scripts" / name))
    for name in ("LICENSE", "README.md"):
        shutil.copyfile(str(ROOT / name), str(stage / name))
    (stage / "MANIFEST.in").write_text(MANIFEST, encoding="utf-8")


def write_pyproject(stage):
    kept = sections((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    missing = [name for name in KEPT_SECTIONS if name not in kept]
    if missing:
        raise SystemExit("pyproject.toml has no [%s]" % "], [".join(missing))
    packages = ["feature_flow"] + sorted(
        ".".join(path.relative_to(stage).parts[:-1]) for path in (stage / "feature_flow").rglob("__init__.py")
        if path.parent != stage / "feature_flow")
    packages += ["feature_flow._bundle.guides", "feature_flow._bundle.agents", "feature_flow._bundle.scripts"]
    text = "\n".join(trailing_comments("\n".join(kept[name])) + "\n" for name in KEPT_SECTIONS)
    text += PYPROJECT_TAIL % {"packages": "\n".join('    "%s",' % name for name in packages)}
    (stage / "pyproject.toml").write_text(text, encoding="utf-8")


def build(outdir, stage=None, isolation=False):
    """Stage the engine and build its wheel and sdist into outdir; returns (the wheel, the sdist)."""
    outdir = Path(outdir).resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    holder = None if stage else tempfile.TemporaryDirectory()
    try:
        stage = Path(stage or holder.name).resolve()
        stage.mkdir(parents=True, exist_ok=True)
        stage_files(stage)
        write_pyproject(stage)
        argv = [sys.executable, "-m", "build", "--outdir", str(outdir)] + ([] if isolation else ["--no-isolation"])
        done = subprocess.run(argv + [str(stage)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              universal_newlines=True)
        if done.returncode:
            raise SystemExit("python -m build failed:\n" + done.stdout[-3000:])
    finally:
        if holder:
            holder.cleanup()
    return next(outdir.glob("*.whl")), next(outdir.glob("*.tar.gz"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--outdir", default=str(ROOT / "dist" / "engine"))
    parser.add_argument("--stage", help="keep the staged tree here (default: a temporary folder)")
    parser.add_argument("--isolation", action="store_true", help="let build fetch its own setuptools (needs network)")
    args = parser.parse_args(argv)
    wheel, sdist = build(args.outdir, args.stage, args.isolation)
    print(wheel)
    print(sdist)
    return 0


if __name__ == "__main__":
    sys.exit(main())
