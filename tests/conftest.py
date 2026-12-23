import subprocess
import sys
from pathlib import Path

import pytest

from skywrights.repo import Repo

PLAN = """# Export orders

**Goal:** people can download their orders as CSV.

**Done when:**
1. `pytest tests/export` shows that a comma in a name is quoted.
2. An empty list gives an empty file.

**Files:**
- `src/export/csv.py`: the export
- `tests/export/`: its tests

**Not included:**
- `src/util.py`
"""
COMMANDS = f"""Test: {sys.executable} -m pytest -q -p no:cacheprovider
Test workflow: ci.yml
Protected: migrations/, src/auth/
"""
FILES = {
    "src/__init__.py": "",
    "src/util.py": "def one():\n    return 1\n",
    "src/export/__init__.py": "",
    "src/export/csv.py": "def to_csv(rows):\n    raise NotImplementedError\n",
    "tests/test_util.py": "from src.util import one\n\n\ndef test_one():\n    assert one() == 1\n",
    "tests/export/test_old.py": "from src.util import one\n\n\ndef test_old():\n    assert one() + 1 == 2\n",
    "pyproject.toml": '[project]\nname = "x"\nversion = "0"\n\n[tool.pytest.ini_options]\npythonpath = ["."]\n',
    "skywrights/commands.md": COMMANDS,
    "skywrights/plans/export.md": PLAN,
}


class Project:
    """A small Git repo with a main branch, and a branch `work` for the change."""

    def __init__(self, folder: Path):
        self.folder = folder
        self.git("init", "-q", "-b", "main")
        self.commit("start", FILES)
        self.git("switch", "-q", "-c", "work")

    def git(self, *args):
        who = ("-c", "user.name=x", "-c", "user.email=x@example.com", "-c", "commit.gpgsign=false")
        done = subprocess.run(["git", *who, *args], cwd=self.folder, capture_output=True, text=True)
        assert done.returncode == 0, done.stderr
        return done.stdout.strip()

    def write(self, files):
        for name, text in files.items():
            path = self.folder / name
            if text is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)

    def commit(self, message, files):
        self.write(files)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def on_main(self, message, files):
        """Something is merged into main while the change is still open."""
        self.git("switch", "-q", "main")
        self.commit(message, files)
        self.git("switch", "-q", "work")

    @property
    def repo(self):
        return Repo(self.folder)


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)  # these tests also run there
    return Project(tmp_path)
