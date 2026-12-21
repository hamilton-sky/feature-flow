"""The install's ownership manifest and the undo journal the installer writes through.

The manifest is a versioned JSON file listing every file an install wrote: its path under a named root,
the sha256 of the bytes written, the owning profile and the package version. It sits next to the older
`installed.sha256` records, which are still written (an older installer reads those, and so does the
conductor's dirty-tree check). A file is replaced or removed only while its bytes match a recorded digest.

The journal remembers what each path held before the first write to it, so an install that fails half way
puts every file back. Leaf module: stdlib only.
"""

import json
import os
import stat

MANIFEST_REL = ".feature-flow/install-manifest.json"  # in a repo; the user install keeps it in the flow home
MANIFEST_NAME = "install-manifest.json"
FORMAT = 1
PROFILE = "full"


def load(path):
    """{root label: {relative path: sha256}} from a manifest this code understands, else {}.
    A damaged file or a newer format is never trusted: nothing is decided on its authority."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or data.get("manifest") != FORMAT:
            return {}
        found = {}
        for entry in data["files"]:
            found.setdefault(entry["root"], {})[entry["path"]] = entry["sha256"]
        return found
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def newer_format(path):
    """The manifest at path was written by a newer feature-flow than this one."""
    try:
        with open(path, encoding="utf-8") as f:
            number = json.load(f).get("manifest")
        return isinstance(number, int) and number > FORMAT
    except (OSError, ValueError, AttributeError):
        return False


def render(version, roots):
    """The manifest text: roots is {label: {relative path: sha256}}."""
    files = [{"root": label, "path": rel, "sha256": digest, "profile": PROFILE}
             for label in sorted(roots) for rel, digest in sorted(roots[label].items())]
    return json.dumps({"manifest": FORMAT, "version": version, "files": files}, indent=1) + "\n"


class Journal:
    """Before-images of the paths a run writes or removes, and the folders it creates."""

    def __init__(self):
        self.saved = {}
        self.made = []

    def note(self, path):
        """Remember path as it is now, once."""
        if path in self.saved:
            return
        try:
            mode = os.lstat(path).st_mode
        except OSError:
            self.saved[path] = None
            return
        if stat.S_ISLNK(mode):
            self.saved[path] = ("link", os.readlink(path))
        else:
            with open(path, "rb") as f:
                self.saved[path] = ("file", f.read(), stat.S_IMODE(mode))

    def makedirs(self, folder):
        missing = []
        while folder and not os.path.isdir(folder):
            missing.append(folder)
            folder = os.path.dirname(folder)
        if missing:
            os.makedirs(missing[0], exist_ok=True)
            self.made.extend(reversed(missing))

    def replace(self, tmp, dest):
        """Move the finished temp file onto dest after noting what dest held."""
        self.note(dest)
        os.replace(tmp, dest)

    def remove(self, path):
        self.note(path)
        os.remove(path)

    def rollback(self):
        """Put every noted path back, and drop the folders this run made. Best effort, never raises."""
        for path, before in reversed(list(self.saved.items())):
            try:
                if before is None:
                    if os.path.lexists(path):
                        os.remove(path)
                    continue
                tmp = path + ".restore"
                if os.path.lexists(tmp):
                    os.remove(tmp)
                if before[0] == "link":
                    os.symlink(before[1], tmp)
                else:
                    with open(tmp, "wb") as f:
                        f.write(before[1])
                    os.chmod(tmp, before[2])
                os.replace(tmp, path)
            except OSError:
                pass
        for folder in reversed(self.made):
            try:
                os.rmdir(folder)
            except OSError:
                pass
