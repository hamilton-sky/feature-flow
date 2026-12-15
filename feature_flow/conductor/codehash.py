"""A fingerprint of the code and prompt files a conductor run uses, so a change during a build shows."""

import hashlib
import json
import os
from pathlib import Path

import feature_flow
from feature_flow.conductor import prompts
from feature_flow.infra import git

# feature-flow's own scripts; any other .py file in the same folder is the repo's own code
SCRIPTS = ("flow.py", "flow-status.py", "gate.py", "floor-guard.py", "flow-view.py", "flow-trust.py")


def _files(scripts):
    package = Path(feature_flow.__file__).resolve().parent  # the whole package, wherever this module sits
    found = [p for p in package.rglob("*.py") if "__pycache__" not in p.parts]
    folder = Path(scripts).resolve()
    found += [folder / name for name in SCRIPTS if (folder / name).is_file()]
    for phase in ("build", "review", "review-quality", "review-single", "review-feature", "test"):
        for folder, names in (("agents", prompts.ROLES), ("guides", prompts.GUIDES)):
            try:
                found.append(prompts.find_file(scripts, folder, names[phase]).resolve())
            except FileNotFoundError:
                pass
    for name in ("flow-scout.md", "flow-web.md", "flow-architect.md", "flow-advisor.md", "flow-designer.md", "flow-po.md"):  # also in prompts
        try:
            found.append(prompts.find_file(scripts, "agents", name).resolve())
        except FileNotFoundError:
            pass
    try:
        found.append(prompts.find_file(scripts, "guides", "debug.md").resolve())
    except FileNotFoundError:
        pass
    return sorted(set(found))


def _places(scripts):
    """Where the flow's code outside the repo sits, each with the label its files are named by, so the same version
    installed again at another path (a fresh CI runner, another Python) gives the same fingerprint."""
    return [("<package>", Path(feature_flow.__file__).resolve().parent.parent), ("<install>", Path(scripts).resolve().parent)]


def _name(path, top, places=()):
    try:
        return path.relative_to(top).as_posix()
    except ValueError:
        pass
    held = []
    for label, root in places:
        try:
            held.append((len(root.parts), label, path.relative_to(root).as_posix()))
        except ValueError:
            continue
    if held:
        _, label, rest = max(held)
        return "%s/%s" % (label, rest)
    return path.as_posix()


def flow_code(scripts, cwd=None):
    """(the sha256 over every file's path and bytes, {path relative to the repo: sha256 of the file}); the repo
    is the one cwd is in (None: the working folder); a file outside it is named by where it is installed
    (`<package>/...`, `<install>/...`), else by its absolute path."""
    top = git.toplevel(cwd=cwd)
    top = top.resolve() if top is not None else Path(cwd if cwd is not None else os.getcwd()).resolve()
    each = {}
    places = _places(scripts)
    for path in _files(scripts):
        try:
            each[_name(path, top, places)] = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError:
            each[_name(path, top, places)] = ""
    whole = hashlib.sha256()
    for name in sorted(each):
        whole.update(name.encode("utf-8") + b"\0" + each[name].encode("ascii") + b"\0")
    return whole.hexdigest(), each


def changed(before, now):
    """The names that differ between two {name: sha256} maps, sorted."""
    return sorted(name for name in set(before) | set(now) if before.get(name) != now.get(name))


def dump(each):
    return json.dumps(each, sort_keys=True)


def load(text):
    try:
        value = json.loads(text)
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}
