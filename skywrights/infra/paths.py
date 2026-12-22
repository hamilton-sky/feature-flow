"""Where the flow's own files are: the install source, the personal home, the scripts and guides folders."""

import hashlib
import os
import shutil
import tempfile
from pathlib import Path

import skywrights

BUNDLE = "_bundle"
_RUNTIME = {}
ENGINE_MARKER = "ENGINE"  # a file only the engine-only build carries (tools/build_engine.py)


def source_root():
    """Where the skills, roles, guides and scripts are: the copy inside an installed package, else the checkout."""
    package = os.path.dirname(os.path.abspath(skywrights.__file__))
    bundle = os.path.join(package, BUNDLE)
    return bundle if os.path.isdir(bundle) else os.path.dirname(package)


def user_home():
    home = os.environ.get("HOME") or os.environ.get("USERPROFILE") or os.path.expanduser("~")
    if not os.path.isabs(home) or os.path.dirname(os.path.normpath(home)) == os.path.normpath(home):
        raise OSError("Set HOME or USERPROFILE to a personal folder before installing or uninstalling")
    return home


def agent_home(name):
    return os.environ.get(name.upper() + "_HOME") or user_home() + "/." + name


def flow_home():
    """The personal home folder of the flow: $SKYWRIGHTS_HOME or ~/.skywrights."""
    return os.environ.get("SKYWRIGHTS_HOME") or user_home() + "/.skywrights"


def engine_build():
    """True in the engine-only wheel, which has no installer: it lays its own runner out on first use."""
    return os.path.isfile(os.path.join(os.path.dirname(os.path.abspath(skywrights.__file__)), ENGINE_MARKER))


def _runtime_files(package, bundle):
    """(path inside the runtime, source file) for what `install --user` copies: scripts/, guides/, agents/ and
    the package without its bundle, whose files install.py and this wheel place at the same names."""
    found = []
    for folder in ("scripts", "guides", "agents"):
        for source in sorted(Path(bundle, folder).rglob("*")):
            if source.is_file() and "__pycache__" not in source.parts:
                found.append((Path(folder, source.relative_to(Path(bundle, folder))), source))
    for source in sorted(Path(package).rglob("*")):
        rel = source.relative_to(package)
        if source.is_file() and rel.parts[0] != BUNDLE and "__pycache__" not in rel.parts and source.suffix != ".pyc":
            found.append((Path("skywrights", rel), source))
    return found


def runtime_scripts():
    """The scripts folder of the engine wheel's runner layout, written beside the personal home on first use.

    The trusted runner hashes and loads the package it finds next to scripts/, so the layout is a real copy of
    what `install --user` makes, named by version and content and written under flow_home()/engine/ so it never
    shares a path with an install. A folder that cannot be written is returned anyway: the caller then says the
    runner is missing, with its path."""
    home = flow_home()
    kept = _RUNTIME.get(home)
    if kept and (kept / "flow-trust.py").is_file():
        return kept
    package = Path(skywrights.__file__).resolve().parent
    files = _runtime_files(package, package / BUNDLE)
    digest = hashlib.sha256()
    for rel, source in files:
        digest.update(rel.as_posix().encode("utf-8") + b"\0" + hashlib.sha256(source.read_bytes()).digest())
    root = Path(home) / "engine" / ("%s-%s" % (skywrights.__version__, digest.hexdigest()[:12]))
    if (root / "scripts" / "flow-trust.py").is_file():
        _RUNTIME[home] = root / "scripts"
        return root / "scripts"
    try:
        root.parent.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix=root.name + ".", dir=str(root.parent)))
        try:
            for rel, source in files:
                (staging / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(str(source), str(staging / rel))
            try:
                os.replace(str(staging), str(root))
            except OSError:
                if not (root / "scripts" / "flow-trust.py").is_file():  # lost a race to an identical copy: fine
                    raise
        finally:
            shutil.rmtree(str(staging), ignore_errors=True)
    except OSError:
        return root / "scripts"
    _RUNTIME[home] = root / "scripts"
    return root / "scripts"


def scripts_folder(top, *, require_package=False):
    """The scripts folder the run uses: the repo's own, else the personal install's (the engine wheel's own
    runtime when this is the engine-only build), else, with no personal install, the one this CLI ships."""
    top = Path(top)
    if (top / "scripts" / "flow.py").is_file():
        if not require_package or any(
            (root / "skywrights" / "__init__.py").is_file() for root in (top, top / ".skywrights")
        ):
            return top / "scripts"
    if engine_build():
        return runtime_scripts()
    home = Path(flow_home()) / "scripts"
    if (home / "flow-trust.py").is_file():
        return home
    # No personal install (a plugin-only setup): use the runner this CLI ships, laid out as the engine does.
    package = Path(skywrights.__file__).resolve().parent
    if (package / BUNDLE / "scripts" / "flow-trust.py").is_file():
        return runtime_scripts()
    if (package.parent / "scripts" / "flow-trust.py").is_file():  # a checkout or plugin folder: package beside
        return package.parent / "scripts"
    return home


def guides_home(top):
    """The folder whose guides/templates/ this install uses: beside the package (a checkout, or .skywrights/
    in a repo install), the package's own bundle, else the repo's .skywrights/."""
    here = Path(skywrights.__file__).resolve().parent
    for root in (here.parent, here / "_bundle"):
        if (root / "guides" / "templates").is_dir():
            return root
    return Path(top) / ".skywrights"
